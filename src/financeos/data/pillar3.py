"""Pillar 3 disclosure layer (ADR-0082, G133): one loader for the table readings and cross-table checks.

Reads the hand-checked YAML files of KM1 requirement rows (``capital_requirements_<year>.yaml`` and staged
additions) and IRB coverage (OV1), normalises units (amounts CHF mn, ratios as decimals, as in
``bank_extracts``) and checks that the tables agree with each other. Read-only: nothing here changes the bank
table. The CMS2 / OV1 floor identities of the IRB banks are checked in the build (``data.floors``, C1-C5,
ADR-0060 pt 2); this module covers KM1 for sample and staged banks. A failed check is fixed by re-reading the
page, never by widening a tolerance.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

# KM1 fields read per bank; the YAML names of the requirement files.
KM1_FIELDS = (
    "rwa",
    "rwa_pre_floor",
    "total_capital_ratio",
    "annex8_buffer_12a",
    "ccyb_44_44a_12b",
    "cet1_target_12c",
    "t1_target_12d",
    "total_target_12e",
)
AMOUNT_UNITS = {"CHF mn": 1.0, "CHF thousand": 1e-3, "CHF 1000": 1e-3}
MINIMUM_TOTAL = 0.08  # the 8% minimum named in the label of KM1 row 12e
RATIO_TOL = 1e-4  # 0.01 percentage points (ratios are printed with at most two decimals)
AMOUNT_TOL = 1.5  # CHF mn: one unit of rounding on each side of a sum printed in CHF mn


class Pillar3Error(ValueError):
    """A requirement file does not follow the schema."""


@dataclass(frozen=True)
class Km1:
    bank_id: str
    values: Mapping[str, float | None]  # KM1_FIELDS; amounts CHF mn, ratios decimal
    category_stated: int | None


@dataclass(frozen=True)
class Check:
    bank_id: str
    check: str
    lhs: float | None
    rhs: float | None
    ok: bool
    note: str = ""


def _entry_value(entry: dict[str, Any], where: str) -> float | None:
    value, unit = entry.get("value"), entry.get("unit")
    if value is None:
        return None
    if unit == "pct":
        return float(value) / 100.0
    if unit in AMOUNT_UNITS:
        return float(value) * AMOUNT_UNITS[unit]
    raise Pillar3Error(f"{where}: unknown unit {unit!r}")


def load_km1(paths: Iterable[str | Path]) -> dict[str, Km1]:
    """KM1 rows per bank from one or more requirement files; a bank may appear in one file only."""
    out: dict[str, Km1] = {}
    for path in paths:
        banks = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["banks"]
        for bank_id, raw in banks.items():
            if bank_id in out:
                raise Pillar3Error(f"{bank_id}: in more than one requirement file")
            where = f"{Path(path).name}:{bank_id}"
            values: dict[str, float | None] = dict.fromkeys(KM1_FIELDS)
            for entry in raw.get("entries") or []:
                if entry.get("field") in values:
                    values[entry["field"]] = _entry_value(entry, f"{where}:{entry['field']}")
            cat = (raw.get("finma_category") or {}).get("value")
            out[bank_id] = Km1(bank_id, values, None if cat is None else int(cat))
    return out


def load_ov1_totals(irb_coverage: str | Path, staged: Iterable[str | Path] = ()) -> dict[str, float]:
    """OV1 total RWA (CHF mn) per bank from the IRB coverage file and the `irb` blocks of staged files."""
    out: dict[str, float] = {}
    for bank_id, raw in yaml.safe_load(Path(irb_coverage).read_text(encoding="utf-8"))["banks"].items():
        total = (raw.get("rwa_total") or {}).get("value")
        if total is not None:
            out[bank_id] = float(total)
    for path in staged:
        for bank_id, raw in yaml.safe_load(Path(path).read_text(encoding="utf-8"))["banks"].items():
            total = ((raw.get("irb") or {}).get("rwa_total") or {}).get("value")
            if total is not None:
                out[bank_id] = float(total)
    return out


def check_km1_targets(km1: Mapping[str, Km1]) -> list[Check]:
    """12e = 8% + 12a + 12b and 12c <= 12d <= 12e, where the rows are printed."""
    out = []
    for b, k in sorted(km1.items()):
        a, c, e = (k.values[f] for f in ("annex8_buffer_12a", "ccyb_44_44a_12b", "total_target_12e"))
        if a is None or c is None or e is None:
            continue
        rhs = MINIMUM_TOTAL + a + c
        out.append(Check(b, "km1_target_sum", e, rhs, abs(e - rhs) <= RATIO_TOL, "12e vs 8% + 12a + 12b"))
        c12, d12 = k.values["cet1_target_12c"], k.values["t1_target_12d"]
        if c12 is not None and d12 is not None:
            out.append(Check(b, "km1_target_order", c12, e, c12 <= d12 <= e, "12c <= 12d <= 12e"))
    return out


def category_map(km1: Mapping[str, Km1]) -> dict[float, set[int]]:
    """12a -> stated FINMA categories, from the banks that state theirs (built from data, no typed table)."""
    seen: dict[float, set[int]] = {}
    for k in km1.values():
        a = k.values["annex8_buffer_12a"]
        if a is not None and k.category_stated is not None:
            seen.setdefault(round(a, 6), set()).add(k.category_stated)
    return seen


def check_categories(km1: Mapping[str, Km1]) -> tuple[list[Check], dict[str, tuple[int | None, str]]]:
    """Each 12a value maps to one stated category. Returns checks and per bank (category, how known)."""
    cmap = category_map(km1)
    checks = [
        Check("*", "category_from_12a", a, float(len(cats)), len(cats) == 1, f"12a {a:.4f} -> {sorted(cats)}")
        for a, cats in sorted(cmap.items())
    ]
    categories: dict[str, tuple[int | None, str]] = {}
    for b, k in sorted(km1.items()):
        a = k.values["annex8_buffer_12a"]
        cats = cmap.get(round(a, 6), set()) if a is not None else set()
        if k.category_stated is not None:
            categories[b] = (k.category_stated, "stated")
        elif len(cats) == 1:
            categories[b] = (next(iter(cats)), "inferred")
        else:
            categories[b] = (None, "unknown")
    return checks, categories


def check_rwa(
    km1: Mapping[str, Km1], ov1_total: Mapping[str, float], extract_rwa: Mapping[str, float | None]
) -> list[Check]:
    """KM1 row 4 = OV1 total = the bank extract's rwa, for each pair that is present."""
    out = []
    for b in sorted(set(km1) | set(ov1_total) | set(extract_rwa)):
        k = km1.get(b)
        km1_rwa = None if k is None else k.values["rwa"]
        for name, lhs, rhs in (
            ("rwa_km1_ov1", km1_rwa, ov1_total.get(b)),
            ("rwa_km1_extract", km1_rwa, extract_rwa.get(b)),
        ):
            if lhs is not None and rhs is not None:
                out.append(Check(b, name, lhs, rhs, abs(lhs - rhs) <= AMOUNT_TOL))
    return out


def run_checks(
    banks_dir: str | Path, year: str = "2025"
) -> tuple[list[Check], dict[str, tuple[int | None, str]]]:
    """All checks on the committed files of ``banks_dir`` (sample and staging); no PDFs needed."""
    banks = Path(banks_dir)
    staged = banks / "staging" / f"capital_requirements_{year}_additions.yaml"
    extra = [staged] if staged.exists() else []
    km1 = load_km1([banks / f"capital_requirements_{year}.yaml", *extra])
    cov = banks / f"irb_coverage_{year}.yaml"
    extract_rwa: dict[str, float | None] = {}
    for d in (banks / year, banks / "staging" / year):
        for f in sorted(d.glob("*.yaml")):
            raw = yaml.safe_load(f.read_text(encoding="utf-8"))
            extract_rwa[raw["bank_id"]] = (raw["fields"].get("rwa") or {}).get("value")
    cat_checks, categories = check_categories(km1)
    checks = (
        check_km1_targets(km1)
        + cat_checks
        + check_rwa(km1, load_ov1_totals(cov, extra), extract_rwa)
    )
    return checks, categories
