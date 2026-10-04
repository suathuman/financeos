"""Per-bank extraction files (ADR-0010, ADR-0012): schema, cell parsing and page checks.

One YAML file per bank in ``data/external/banks/<year>/<bank_id>.yaml``. Every field value carries the
document, the 1-based PDF page index, the row label and the verbatim cell text it was read from. The page
check (``scripts/verify_bank_extracts.py``, local only, needs the PDFs) re-reads that page and asserts
that label and cell appear on it and that the cell parses to the stored value. Only fields that passed
the check are used by the model (``load_verified``).

Units: amounts in CHF millions, ratios as decimals (0.1494 for 14.94 %).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

AMOUNT_FIELDS = (
    "total_assets",
    "total_equity",
    "liquid_assets",
    "due_from_banks",
    "due_from_customers",
    "mortgage_loans",
    "financial_investments",
    "due_to_banks",
    "customer_deposits",
    "bonds_and_mortgage_bond_loans",
    "cet1_capital",
    "rwa",
    "hqla",
)
RATIO_FIELDS = ("cet1_ratio", "leverage_ratio", "lcr", "nsfr")
FIELDS = AMOUNT_FIELDS + RATIO_FIELDS
# Optional intragroup interbank positions (ADR-0022, ADR-0023), CHF mn, from the related-party note:
# "of which: due from / to banks" of the qualified shareholders (parent), subsidiaries and affiliated
# entities. Given in pairs. A bank without such a counterpart may state value 0 with a ``reason`` and no
# source ("structural zero"; ``financeos.data.build`` checks the parent case against the SNB list).
INTRAGROUP_PAIRS: tuple[tuple[str, str], ...] = (
    ("parent_bank_due_from_banks", "parent_bank_due_to_banks"),
    ("subsidiary_due_from_banks", "subsidiary_due_to_banks"),
    ("affiliated_due_from_banks", "affiliated_due_to_banks"),
)
INTRAGROUP_FIELDS = tuple(f for pair in INTRAGROUP_PAIRS for f in pair)
OPTIONAL_FIELDS = INTRAGROUP_FIELDS
# Status written by the page check for a structural zero (nothing to check on a page).
STRUCTURAL_ZERO = "structural-zero"
# Comment line that opens the block of ADR-0022 fields added to page-checked extracts (ADR-0023).
ADR0022_MARK = "  # ADR-0022 intragroup fields"

# Factor that converts a parsed cell into the stored unit (CHF mn for amounts, decimal for ratios).
CELL_UNITS: dict[str, float] = {
    "CHF": 1e-6,
    "CHF 1000": 1e-3,
    "CHF mn": 1.0,
    "CHF bn": 1e3,
    "%": 1e-2,
}
# SNB bank groups (bank list 2020: "Cantonal banks", "Big banks", "Regional and savings banks",
# "Raiffeisen banks", "Other banking institutions", "Stock exchange banks", foreign-controlled,
# private bankers).
CATEGORIES = ("cantonal", "big", "regional", "raiffeisen", "other_banking", "stock_exchange",
              "foreign_controlled", "private")
CONSOLIDATION = ("group", "parent")


class ExtractError(ValueError):
    """Invalid extraction file."""


@dataclass(frozen=True)
class Source:
    """One printed cell: document, 1-based PDF page index, row label and verbatim cell text."""

    doc: str
    page: int
    label: str
    cell: str
    cell_unit: str


@dataclass(frozen=True)
class FieldValue:
    name: str
    value: float | None
    sources: tuple[Source, ...]  # one cell, or the parts of a sum (``parts:``); empty if missing
    reason: str | None  # why the value is missing (value is None)
    manual_check: str | None  # how a "weak" page match was confirmed by eye


@dataclass(frozen=True)
class BankExtract:
    bank_id: str
    name: str
    category: str
    snapshot_date: date
    consolidation: str
    documents: dict[str, dict[str, str]]
    fields: dict[str, FieldValue]
    path: Path

    def file_sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


_SPACES = re.compile(r"\s+")
_APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "′": "'", "`": "'"})
_DASHES = str.maketrans({"–": "-", "−": "-", "—": "-"})


def normalise(text: str) -> str:
    """Collapse whitespace (incl. non-breaking/thin spaces) and unify apostrophes and minus signs."""
    text = text.replace(" ", " ").replace(" ", " ").replace(" ", " ")
    return _SPACES.sub(" ", text.translate(_APOSTROPHES).translate(_DASHES)).strip()


def parse_cell(cell: str) -> float:
    """Parse a verbatim number cell: 1'234'567 / 1 234 567 / 1,234.5 / 14.94% / (12) / -12 / 14,94 / –."""
    s = normalise(cell).replace("%", "").strip()
    if s == "-":
        return 0.0  # a lone dash is printed for a nil line item
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
    if s.startswith("-"):
        negative, s = True, s[1:].strip()
    s = s.replace("'", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        raise ExtractError(f"cell {cell!r} is not a plain number")
    x = float(s)
    return -x if negative else x


def _req(d: dict[str, Any], key: str, where: str) -> Any:
    if key not in d:
        raise ExtractError(f"{where}: missing key {key!r}")
    return d[key]


def _source(name: str, raw: dict[str, Any], docs: dict[str, Any], where: str) -> Source:
    doc, page = _req(raw, "doc", where), _req(raw, "page", where)
    label, cell, unit = _req(raw, "label", where), _req(raw, "cell", where), _req(raw, "cell_unit", where)
    if doc not in docs:
        raise ExtractError(f"{where}: doc {doc!r} not in documents")
    if not isinstance(page, int) or isinstance(page, bool) or page < 1:
        raise ExtractError(f"{where}: page must be a 1-based PDF page index")
    if not (isinstance(label, str) and label and isinstance(cell, str) and cell):
        raise ExtractError(f"{where}: label and cell must be non-empty strings (quote the cell)")
    if unit not in CELL_UNITS:
        raise ExtractError(f"{where}: cell_unit must be one of {list(CELL_UNITS)}")
    if (name in RATIO_FIELDS) != (unit == "%"):
        raise ExtractError(f"{where}: ratios use cell_unit '%', amounts a CHF unit")
    parse_cell(cell)
    return Source(doc, page, label, cell, unit)


_SOURCE_KEYS = {"doc", "page", "label", "cell", "cell_unit"}


def _field(name: str, raw: Any, docs: dict[str, Any], where: str) -> FieldValue:
    if not isinstance(raw, dict):
        raise ExtractError(f"{where}: expected a mapping")
    allowed = _SOURCE_KEYS | {"value", "parts", "reason", "note", "manual_check"}
    extra = set(raw) - allowed
    if extra:
        raise ExtractError(f"{where}: unknown keys {sorted(extra)}")
    value = _req(raw, "value", where)
    if value is None:
        reason = raw.get("reason")
        if not isinstance(reason, str) or not reason:
            raise ExtractError(f"{where}: a missing value needs a 'reason'")
        if set(raw) & (_SOURCE_KEYS | {"parts"}):
            raise ExtractError(f"{where}: a missing value cannot cite a source")
        return FieldValue(name, None, (), reason, None)
    if "reason" in raw:
        # Structural zero (intragroup fields only): no counterpart exists, so there is no cell to cite.
        reason = raw["reason"]
        if name not in INTRAGROUP_FIELDS:
            raise ExtractError(f"{where}: only intragroup fields may give a value with a 'reason'")
        if not isinstance(reason, str) or not reason:
            raise ExtractError(f"{where}: reason must be a non-empty string")
        if isinstance(value, bool) or value != 0:
            raise ExtractError(f"{where}: a value with a 'reason' must be 0 (structural zero)")
        if set(raw) & (_SOURCE_KEYS | {"parts", "manual_check"}):
            raise ExtractError(f"{where}: a structural zero cannot cite a source")
        return FieldValue(name, 0.0, (), reason, None)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ExtractError(f"{where}: value must be a number")
    if "parts" in raw:
        # A line item printed only as separate lines (e.g. bonds and mortgage-bond loans): value = sum.
        if set(raw) & _SOURCE_KEYS:
            raise ExtractError(f"{where}: give either parts or a single source, not both")
        parts = raw["parts"]
        if not isinstance(parts, list) or len(parts) < 2 or not all(isinstance(p, dict) for p in parts):
            raise ExtractError(f"{where}: parts must be a list of at least two sources")
        for i, p in enumerate(parts):
            if set(p) - _SOURCE_KEYS:
                raise ExtractError(f"{where}.parts[{i}]: unknown keys {sorted(set(p) - _SOURCE_KEYS)}")
        sources = tuple(_source(name, p, docs, f"{where}.parts[{i}]") for i, p in enumerate(parts))
    else:
        sources = (_source(name, raw, docs, where),)
    expected = sum(parse_cell(src.cell) * CELL_UNITS[src.cell_unit] for src in sources)
    if abs(expected - float(value)) > 1e-9 * max(1.0, abs(expected)):
        raise ExtractError(f"{where}: value {value} does not equal the cited cell(s) = {expected}")
    manual = raw.get("manual_check")
    if manual is not None and not (isinstance(manual, str) and manual):
        raise ExtractError(f"{where}: manual_check must be a non-empty string")
    return FieldValue(name, float(value), sources, None, manual)


def load_extract(path: str | Path) -> BankExtract:
    """Parse and validate one extraction file (offline: no PDF access)."""
    path = Path(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    where = path.name
    if not isinstance(raw, dict):
        raise ExtractError(f"{where}: top level must be a mapping")
    allowed = {"bank_id", "name", "category", "snapshot_date", "consolidation", "documents", "fields",
               "notes"}
    extra = set(raw) - allowed
    if extra:
        raise ExtractError(f"{where}: unknown keys {sorted(extra)}")
    bank_id = _req(raw, "bank_id", where)
    if bank_id != path.stem:
        raise ExtractError(f"{where}: bank_id {bank_id!r} must equal the file name")
    category, consolidation = _req(raw, "category", where), _req(raw, "consolidation", where)
    if category not in CATEGORIES:
        raise ExtractError(f"{where}: category must be one of {CATEGORIES}")
    if consolidation not in CONSOLIDATION:
        raise ExtractError(f"{where}: consolidation must be one of {CONSOLIDATION}")
    snap = _req(raw, "snapshot_date", where)
    if not isinstance(snap, date):
        raise ExtractError(f"{where}: snapshot_date must be an ISO date")
    docs = _req(raw, "documents", where)
    if not isinstance(docs, dict) or not docs:
        raise ExtractError(f"{where}: documents must be a non-empty mapping")
    for doc_id, d in docs.items():
        if not isinstance(d, dict):
            raise ExtractError(f"{where}: documents.{doc_id} must be a mapping")
        for key in ("title", "url", "sha256", "retrieved"):
            _req(d, key, f"{where}: documents.{doc_id}")
        if not re.fullmatch(r"[0-9a-f]{64}", str(d["sha256"])):
            raise ExtractError(f"{where}: documents.{doc_id}.sha256 must be 64 hex chars")
    fields_raw = _req(raw, "fields", where)
    if not isinstance(fields_raw, dict):
        raise ExtractError(f"{where}: fields must be a mapping")
    unknown = set(fields_raw) - set(FIELDS) - set(OPTIONAL_FIELDS)
    missing = set(FIELDS) - set(fields_raw)
    if unknown or missing:
        raise ExtractError(f"{where}: unknown fields {sorted(unknown)}, missing fields {sorted(missing)}")
    for pair in INTRAGROUP_PAIRS:
        if (pair[0] in fields_raw) != (pair[1] in fields_raw):
            raise ExtractError(f"{where}: give both or neither of {list(pair)}")
    names = FIELDS + tuple(n for n in OPTIONAL_FIELDS if n in fields_raw)
    fields = {n: _field(n, fields_raw[n], docs, f"{where}: fields.{n}") for n in names}
    return BankExtract(
        bank_id=bank_id,
        name=str(_req(raw, "name", where)),
        category=category,
        snapshot_date=snap,
        consolidation=consolidation,
        documents={k: {kk: str(vv) for kk, vv in v.items()} for k, v in docs.items()},
        fields=fields,
        path=path,
    )


def _cell_pattern(cell: str) -> re.Pattern[str]:
    """Match ``cell`` only as a whole number: not glued to further digits or separators."""
    return re.compile(r"(?<![\d'.,])" + re.escape(cell) + r"(?!\d|['.,]\d)")


def check_page(page_text: str, src: Source) -> tuple[str, list[str]]:
    """Check one cited cell against the layout text of its page.

    Returns ("pass", []) if label and cell appear on the same text line (the table row),
    ("weak", [...]) if both appear on the page but not on one line (needs ``manual_check``),
    ("fail", [...]) otherwise. The cell must stand as a whole number (``1'654`` does not match
    inside ``11'654``). Numbers grouped with spaces stay ambiguous at text level (``654 593`` inside
    ``1 654 593``); the column of every value is therefore also reviewed (ADR-0012 point 5).
    """
    label, pattern = normalise(src.label), _cell_pattern(normalise(src.cell))
    lines = [normalise(line) for line in page_text.splitlines()]
    if any(label in line and pattern.search(line) for line in lines):
        return "pass", []
    text = normalise(page_text)
    problems = []
    if label not in text:
        problems.append(f"label {src.label!r} not on page {src.page}")
    if not pattern.search(text):
        problems.append(f"cell {src.cell!r} not on page {src.page} as a whole number")
    if problems:
        return "fail", problems
    return "weak", [f"label and cell on page {src.page} but not on one line"]


def load_verified(directory: str | Path) -> dict[str, dict[str, float | None]]:
    """Field values that passed the page check, per bank; others are None.

    Uses ``verification.json`` written by ``scripts/verify_bank_extracts.py``. A bank whose YAML changed
    after verification (sha256 mismatch) is rejected as a whole. A structural zero (intragroup field,
    value 0 with a reason, no source) is used only if the check recorded it as ``STRUCTURAL_ZERO`` for
    this very file. Optional fields absent from the YAML are absent from the result.
    """
    directory = Path(directory)
    report = json.loads((directory / "verification.json").read_text(encoding="utf-8"))
    out: dict[str, dict[str, float | None]] = {}
    for path in sorted(directory.glob("*.yaml")):
        ex = load_extract(path)
        entry = report["banks"].get(ex.bank_id)
        if entry is None or entry["yaml_sha256"] != ex.file_sha256():
            raise ExtractError(f"{path.name}: not verified or changed since verification; rerun the check")
        status = entry["fields"]
        ok = {n for n, fv in ex.fields.items() if fv.sources and status.get(n) in ("pass", "pass-manual")}
        ok |= {n for n, fv in ex.fields.items()
               if status.get(n) == STRUCTURAL_ZERO and fv.value == 0 and not fv.sources and fv.reason}
        out[ex.bank_id] = {n: (fv.value if n in ok else None) for n, fv in ex.fields.items()}
    return out


def without_adr0022_block(text: str) -> str:
    """The extract text without the marked ADR-0022 block (marker line up to the next top-level key).

    For extracts verified before the block was added this returns the page-checked text byte for byte;
    ``load_verified`` still checks its sha256 against ``verification.json``, so nothing unverified passes.
    Used by the clearing cross-check report and the tests while the local page check is pending (ADR-0023).
    """
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.startswith(ADR0022_MARK)), None)
    if start is None:
        return text
    end = next((i for i in range(start + 1, len(lines)) if lines[i][:1] not in (" ", "")), len(lines))
    return "".join(lines[:start] + lines[end:])
