"""Offline readers for the committed SNB snapshot (ADR-0010): provenance check, cubes, bank list.

Cube CSVs (data.snb.ch export) are ``;``-separated with a 3-line preamble; values are CHF millions
(provenance.json, cross-checked: babilpobgua TOT A30 equals bastrbwa balance sheet total). The bank list
(verzbankenkonzern.en.xlsx) is read with the standard library (zip + XML), so no Excel dependency is needed.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

# SNB bank categories in cube order. Their sum is A30 "Banks in Switzerland" (checked by
# ``check_partition``). Key = category name used in the extract files (``bank_extracts.CATEGORIES``),
# plus ``foreign_branches`` (no sample bank can be a branch).
SNB_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("G10", "cantonal", "Cantonal banks"),
    ("G15", "big", "Big banks"),
    ("G20", "regional", "Regional and savings banks"),
    ("G25", "raiffeisen", "Raiffeisen banks"),
    ("G35", "stock_exchange", "Stock exchange banks"),
    ("G45", "other_banking", "Other banking institutions"),
    ("A10", "private", "Private bankers"),
    ("G65", "foreign_controlled", "Foreign-controlled banks"),
    ("G70", "foreign_branches", "Branches of foreign banks"),
)
ALL_BANKS = "A30"
CODE_BY_GROUP = {group: code for code, group, _ in SNB_CATEGORIES}
GROUP_BY_LIST_NAME = {name.lower(): group for _, group, name in SNB_CATEGORIES}


class SnbError(ValueError):
    """Snapshot file missing, changed since retrieval, or not in the expected format."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_snapshot(snb_dir: str | Path) -> dict[str, str]:
    """Check every file listed in ``provenance.json`` against its recorded sha256; return the hashes."""
    snb_dir = Path(snb_dir)
    prov = json.loads((snb_dir / "provenance.json").read_text(encoding="utf-8"))
    hashes: dict[str, str] = {}
    for name, meta in sorted(prov["files"].items()):
        path = snb_dir / name
        if not path.exists():
            raise SnbError(f"{name}: listed in provenance.json but missing")
        digest = sha256_file(path)
        if digest != meta["sha256"]:
            raise SnbError(f"{name}: sha256 {digest} differs from provenance.json {meta['sha256']}")
        hashes[name] = digest
    return hashes


def load_cube(path: str | Path) -> dict[tuple[str, ...], float]:
    """All non-empty values of a cube CSV, keyed by (Date, dim1, dim2, ...); values in CHF mn."""
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh, delimiter=";"))
    header_at = next((i for i, r in enumerate(rows) if r and r[0] == "Date"), None)
    if header_at is None or rows[header_at][-1] != "Value":
        raise SnbError(f"{path.name}: no 'Date ... Value' header")
    width = len(rows[header_at])
    out: dict[tuple[str, ...], float] = {}
    for r in rows[header_at + 1:]:
        if len(r) < width or not r[-1].strip():
            continue  # empty cell: not published
        out[tuple(r[: width - 1])] = float(r[width - 1])
    return out


def cube_dimension_items(dimensions_path: str | Path, dim_id: str, parent_id: str | None = None) -> list[str]:
    """Item ids of one dimension (or of one parent item inside it), in published order."""
    dims = json.loads(Path(dimensions_path).read_text(encoding="utf-8"))["dimensions"]
    dim = next((d for d in dims if d["id"] == dim_id), None)
    if dim is None:
        raise SnbError(f"dimension {dim_id!r} not in {dimensions_path}")
    items = dim["dimensionItems"]
    if parent_id is not None:
        parent = next((i for i in items if i["id"] == parent_id), None)
        if parent is None:
            raise SnbError(f"item {parent_id!r} not in dimension {dim_id!r}")
        items = parent["dimensionItems"]
    return [i["id"] for i in items]


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def read_xlsx_sheet(path: str | Path, sheet: str) -> list[dict[str, str]]:
    """Rows of one worksheet as {column letter: text}; minimal reader (shared strings, inline, numbers)."""
    with zipfile.ZipFile(path) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        node = next((s for s in wb.iter(f"{{{_NS['m']}}}sheet") if s.get("name") == sheet), None)
        if node is None:
            raise SnbError(f"sheet {sheet!r} not in {Path(path).name}")
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = next(r.get("Target") for r in rels if r.get("Id") == node.get(_RNS))
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
        root = ET.fromstring(z.read("xl/" + str(target).lstrip("/").removeprefix("xl/")))
    rows = []
    for row in root.iter(f"{{{_NS['m']}}}row"):
        cells: dict[str, str] = {}
        for c in row.findall("m:c", _NS):
            v = c.find("m:v", _NS)
            if c.get("t") == "s" and v is not None and v.text is not None:
                text = shared[int(v.text)]
            elif v is not None:
                text = v.text or ""
            else:
                text = "".join(t.text or "" for t in c.iter(f"{{{_NS['m']}}}t"))
            cells[re.sub(r"\d", "", c.get("r", ""))] = text
        rows.append(cells)
    return rows


@dataclass(frozen=True)
class ListedBank:
    """One row of the SNB bank list (verzbankenkonzern): bank and its highest group entity in CH."""

    uid: str
    name: str
    group: str  # category key (``SNB_CATEGORIES``)
    canton: str
    parent_uid: str
    parent_name: str


_LIST_HEADER = {"A": "UID 1)", "B": "Name", "C": "Bank category", "E": "Canton", "G": "UID of the highest"}


def load_bank_list(path: str | Path, sheet: str) -> dict[str, ListedBank]:
    """SNB bank list sheet, keyed by UID. The header row is checked so a layout change fails loudly."""
    rows = read_xlsx_sheet(path, sheet)
    header = next((r for r in rows if r.get("A") == "UID 1)"), None)
    if header is None or any(not header.get(col, "").startswith(txt) for col, txt in _LIST_HEADER.items()):
        raise SnbError(f"{sheet}: unexpected header {header}")
    out: dict[str, ListedBank] = {}
    for r in rows:
        if not r.get("A", "").startswith("CHE-"):
            continue
        cat = r.get("C", "").strip().lower()
        if cat not in GROUP_BY_LIST_NAME:
            raise SnbError(f"{sheet}: unknown bank category {r.get('C')!r}")
        out[r["A"]] = ListedBank(r["A"], r.get("B", ""), GROUP_BY_LIST_NAME[cat], r.get("E", ""),
                                 r.get("G", ""), r.get("H", ""))
    return out
