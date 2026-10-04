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
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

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
    parent_uid: str  # "UID of the highest group entity in Switzerland" (own UID if none above it)
    parent_name: str
    parent_group: str  # category key of that highest group entity (column I)

    @property
    def has_parent(self) -> bool:
        """True if a different entity heads this bank's group in Switzerland (ADR-0022, ADR-0023)."""
        return bool(self.parent_uid) and self.parent_uid != self.uid


_LIST_HEADER = {"A": "UID 1)", "B": "Name", "C": "Bank category", "E": "Canton", "G": "UID of the highest",
                "I": "Bank category of highest group entity"}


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
        parent_cat = r.get("I", "").strip().lower()
        for c in (cat, parent_cat):
            if c not in GROUP_BY_LIST_NAME:
                raise SnbError(f"{sheet}: unknown bank category {c!r} in row {r.get('A')}")
        out[r["A"]] = ListedBank(r["A"], r.get("B", ""), GROUP_BY_LIST_NAME[cat], r.get("E", ""),
                                 r.get("G", ""), r.get("H", ""), GROUP_BY_LIST_NAME[parent_cat])
    return out


# Interbank lines in babilpobgua split by INLANDAUSLAND: T = total, I = domestic, A = foreign (ADR-0018).
INTERBANK_CLAIMS = "FBA"  # Amounts due from banks
INTERBANK_LIABILITIES = "VBA"  # Amounts due to banks


@dataclass(frozen=True)
class DomesticShares:
    """Domestic shares of interbank positions per SNB bank category (ADR-0018 point 1).

    Values in CHF mn read from the parent-company cube babilpobgua (dimension INLANDAUSLAND, items I and T)
    for one year. ``claims_*`` = FBA (due from banks), ``liabilities_*`` = VBA (due to banks). Keys are
    SNB category codes (``SNB_CATEGORIES``) plus ``ALL_BANKS`` (A30). A share is domestic / total.
    """

    year: str
    source: str
    claims_domestic: dict[str, float]
    claims_total: dict[str, float]
    liabilities_domestic: dict[str, float]
    liabilities_total: dict[str, float]
    # Set by ``net_intragroup`` (ADR-0022): values before netting and the amounts removed per category.
    netting: dict[str, Any] | None = None

    def claims_share(self, code: str) -> float:
        return _share(self.claims_domestic, self.claims_total, code)

    def liabilities_share(self, code: str) -> float:
        return _share(self.liabilities_domestic, self.liabilities_total, code)

    def as_dict(self) -> dict[str, object]:
        """Provenance record: source, year, per-category values and shares (CHF mn, decimals)."""
        codes = list(self.claims_total)
        return {
            "source": self.source, "year": self.year, "intragroup_netting": self.netting,
            "dimension": "INLANDAUSLAND I/T", "claims_item": INTERBANK_CLAIMS,
            "liabilities_item": INTERBANK_LIABILITIES,
            "categories": {c: {"claims_domestic": self.claims_domestic[c],
                               "claims_total": self.claims_total[c],
                               "claims_share": self.claims_share(c),
                               "liabilities_domestic": self.liabilities_domestic[c],
                               "liabilities_total": self.liabilities_total[c],
                               "liabilities_share": self.liabilities_share(c)} for c in codes},
        }


def _share(dom: dict[str, float], tot: dict[str, float], code: str) -> float:
    if code not in tot:
        raise SnbError(f"no interbank values for SNB category {code!r}")
    # A category with no interbank position has no share; 0 is harmless because every node of that
    # category then has a zero position too (checked against the cube by ``domestic_shares``).
    return dom[code] / tot[code] if tot[code] > 0 else 0.0


def domestic_shares(cube_path: str | Path, year: int | str, rtol: float = 1e-9) -> DomesticShares:
    """Read FBA/VBA domestic and total values per SNB category from babilpobgua for ``year``.

    Checks (any failure raises ``SnbError``): every category and A30 published for I, A and T;
    0 <= I <= T; I + A = T; the categories add up to A30 (all within ``rtol``, relative to the total).
    """
    path = Path(cube_path)
    cube = load_cube(path)
    y = str(year)
    codes = [c for c, _, _ in SNB_CATEGORIES] + [ALL_BANKS]
    out: dict[str, dict[str, float]] = {}
    for item in (INTERBANK_CLAIMS, INTERBANK_LIABILITIES):
        for io in ("I", "A", "T"):
            vals = {}
            for c in codes:
                key = (y, item, io, c)
                if key not in cube:
                    raise SnbError(f"{path.name}: {item} {io} {c} {y} not published")
                vals[c] = cube[key]
            out[f"{item}{io}"] = vals
        for c in codes:
            dom, frg, tot = out[f"{item}I"][c], out[f"{item}A"][c], out[f"{item}T"][c]
            tol = rtol * max(abs(tot), 1.0)
            if dom < -tol or dom > tot + tol or abs(dom + frg - tot) > tol:
                raise SnbError(f"{path.name}: {item} {c} {y}: domestic {dom}, foreign {frg}, total {tot} "
                               "inconsistent")
        for io in ("I", "T"):
            parts = sum(out[f"{item}{io}"][c] for c in codes[:-1])
            whole = out[f"{item}{io}"][ALL_BANKS]
            if abs(parts - whole) > rtol * max(abs(whole), 1.0):
                raise SnbError(f"{path.name}: {item} {io} {y}: categories sum to {parts}, A30 is {whole}")
    return DomesticShares(year=y, source=path.name,
                          claims_domestic=out["FBAI"], claims_total=out["FBAT"],
                          liabilities_domestic=out["VBAI"], liabilities_total=out["VBAT"])


def net_intragroup(shares: DomesticShares, claims_removed: dict[str, float],
                   liabilities_removed: dict[str, float]) -> DomesticShares:
    """Remove intragroup positions from the category values (ADR-0022 point 2, ADR-0023).

    ``claims_removed[c]`` (CHF mn) is subtracted from FBA domestic (I) and total (T) of category ``c``,
    ``liabilities_removed[c]`` from VBA I and T [ASSUMPTION ADR-0022: the removed positions are domestic].
    A30 is reduced by the sums, so the categories still add up to A30; the shares are then recomputed as
    netted I / netted T. A negative removal or a negative netted value raises ``SnbError`` (never
    clipped). The values before netting and the removals are kept in ``netting`` for provenance.
    """
    out = {k: dict(v) for k, v in (("cd", shares.claims_domestic), ("ct", shares.claims_total),
                                   ("ld", shares.liabilities_domestic), ("lt", shares.liabilities_total))}
    for side, removed, keys in (("claims (FBA)", claims_removed, ("cd", "ct")),
                                ("liabilities (VBA)", liabilities_removed, ("ld", "lt"))):
        for code, x in removed.items():
            if code == ALL_BANKS or code not in shares.claims_total:
                raise SnbError(f"intragroup netting: {code!r} is not an SNB category")
            if not x >= 0:
                raise SnbError(f"intragroup netting: negative or undefined removal {x} for {side} {code}")
            for k in keys:
                out[k][code] -= x
                if ALL_BANKS in out[k]:  # always in cube data; synthetic test shares may omit it
                    out[k][ALL_BANKS] -= x
                if out[k][code] < 0 or out[k].get(ALL_BANKS, 0.0) < 0:
                    which = "domestic" if k.endswith("d") else "total"
                    raise SnbError(f"intragroup netting: {side} {which} of {code} becomes negative "
                                   f"({out[k][code]:.6g} CHF mn after removing {x:.6g}); ADR-0022 point 2")
    netting = {"adr": "ADR-0022", "claims_removed": dict(claims_removed),
               "liabilities_removed": dict(liabilities_removed),
               "before": {"claims_domestic": dict(shares.claims_domestic),
                          "claims_total": dict(shares.claims_total),
                          "liabilities_domestic": dict(shares.liabilities_domestic),
                          "liabilities_total": dict(shares.liabilities_total)}}
    return replace(shares, claims_domestic=out["cd"], claims_total=out["ct"], liabilities_domestic=out["ld"],
                   liabilities_total=out["lt"], netting=netting)
