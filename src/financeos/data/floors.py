"""Floor and requirement fields of the bank table, with cross-table checks (ADR-0057, ADR-0058, ADR-0060).

Reads `irb_floor_<year>.yaml` (Pillar 3 OV1 / CR6 / CMS2 cells of the IRB banks) and
`capital_requirements_<year>.yaml` (KM1 and going-concern tables of every sample bank). Units: CHF mn for RWA
(CHF thousand cells are converted), decimals for floors, requirements and capital ratios. Nothing here is
calibrated: every value is a copied cell or a sum / difference of copied cells (status `observed` /
`derived`). A first step of the disclosure layer (ADR-0059 pt 3, G133): the checks C1-C5 fail the build beyond
`CHECK_TOL`; R1 / R2 are reported, never hidden.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import yaml

SEGMENTS = ("mortgage", "corporate")
CHECK_TOL = 2.0  # CHF mn: two rounded cells (ADR-0060 pt 2)
FLOOR_FIELDS = (
    "rwa_irb_mortgage_prefloor",
    "rwa_irb_corporate_prefloor",
    "rwa_sa_mortgage",
    "rwa_sa_corporate",
    "sectoral_floor_adj",
    "rwa_pre_output_floor",
    "rwa_sa_total",
    "output_floor_applied",
    "corporate_floor_adj",
)
REQUIREMENT_FIELDS = ("capital_requirement", "total_capital_ratio", "regulatory_capital")
# numerator of the requirement view (ADR-0084): going-concern eligible capital where the requirement is a
# going-concern one (systemically important banks), else KM1 row 3 total capital
CAPITAL_ORDER = ("going_concern_capital_eligible", "total_capital_km1")
CAPITAL_RATIO_TOL = 6e-4  # KM1 row 3 / row 4 vs row 7, printed with one or two decimals
# requirement priority (ADR-0058 pt 1): the full requirement as the bank states it, else KM1 12e (lower bound)
REQUIREMENT_ORDER = (
    "total_requirement_incl_pillar2_text",
    "going_concern_total_requirement_footnote",
    "going_concern_total_requirement",
    "total_target_12e",
)
LOWER_BOUND_SOURCE = "total_target_12e"
# CMS2 rows of the model's corporate segment: F-IRB other corporate + F-IRB specialised lending (slotting is
# not IRB for the channel, ADR-0053 pt 2)
CORPORATE_CLASSES = ("corporate_other", "specialised")
UNIT_FACTOR = {"CHF mn": 1.0, "CHF thousand": 1e-3}


class FloorDataError(ValueError):
    """The floor or requirement file is inconsistent with itself, the other tables or the sample."""


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, int | float) and not isinstance(x, bool) else None


def load_irb_floor(path: Path, irb_banks: set[str]) -> dict[str, dict[str, Any]]:
    """Every IRB bank needs an entry with OV1 5a, CMS2 mortgage / corporate_other / total rows and the
    `cms2_class_rows_prefloor` flag; no entry for a non-IRB bank."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    banks = data.get("banks") if isinstance(data, dict) else None
    if not isinstance(banks, dict):
        raise FloorDataError(f"{path.name}: no `banks` mapping")
    extra = sorted(set(banks) - irb_banks)
    if extra:
        raise FloorDataError(f"{path.name}: entries for banks that are not IRB in the coverage file: {extra}")
    for b in sorted(irb_banks):
        e = banks.get(b)
        if not isinstance(e, dict):
            raise FloorDataError(f"{path.name}: IRB bank {b} has no entry (ADR-0057 pt 1)")
        if not isinstance(e.get("cms2_class_rows_prefloor"), bool):
            raise FloorDataError(f"{path.name}: {b} needs cms2_class_rows_prefloor (ADR-0060 pt 1)")
        for k in ("ov1_sectoral_floor_adjustment", "cms2_mortgage", "cms2_corporate_other", "cms2_total"):
            if not isinstance(e.get(k), dict):
                raise FloorDataError(f"{path.name}: {b} needs {k}")
    return banks


def _entry_value(entries: list[dict[str, Any]], field: str) -> tuple[float | None, dict[str, Any] | None]:
    for x in entries:
        if x.get("field") == field:
            v = _num(x.get("value"))
            if v is None:
                return None, x
            unit = x.get("unit", "pct")
            if unit in UNIT_FACTOR:
                v *= UNIT_FACTOR[unit]
            elif unit != "pct":
                raise FloorDataError(f"unknown unit {unit!r} for {field}")
            return v, x
    return None, None


def load_capital_requirements(path: Path, banks: set[str]) -> dict[str, dict[str, Any]]:
    """Per sample bank: rwa (KM1 4, CHF mn), rwa_pre_floor (KM1 4a or None), requirement (decimal or None),
    lower_bound, its source field and page, total capital ratio (decimal or None)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw = data.get("banks") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        raise FloorDataError(f"{path.name}: no `banks` mapping")
    if not banks <= set(raw):
        raise FloorDataError(f"{path.name}: no entry for sample banks {sorted(banks - set(raw))}")
    out = {}
    for b, e in ((b, raw[b]) for b in sorted(banks)):
        entries = e.get("entries") or []
        rwa, _ = _entry_value(entries, "rwa")
        pre, _ = _entry_value(entries, "rwa_pre_floor")
        req, src, page = None, None, None
        for f in REQUIREMENT_ORDER:
            v, x = _entry_value(entries, f)
            if v is not None:
                req, src, page = v / 100.0, f, (x or {}).get("page")
                break
        tcr, _ = _entry_value(entries, "total_capital_ratio")
        out[b] = {
            "rwa": rwa,
            "rwa_pre_floor": pre,
            "requirement": req,
            "requirement_source": src,
            "requirement_page": page,
            "lower_bound": src == LOWER_BOUND_SOURCE,
            "total_capital_ratio": None if tcr is None else tcr / 100.0,
        }
    return out


def load_regulatory_capital(path: Path, banks: set[str]) -> dict[str, tuple[float, str]]:
    """Per sample bank with an entry: (capital CHF mn, source field) by CAPITAL_ORDER (ADR-0084)."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")).get("banks")
    if not isinstance(raw, dict):
        raise FloorDataError(f"{path.name}: no `banks` mapping")
    out = {}
    for b in sorted(banks & set(raw)):
        entries = raw[b].get("entries") or []
        for f in CAPITAL_ORDER:
            v, _ = _entry_value(entries, f)
            if v is not None:
                out[b] = (v, f)
                break
    return out


def _cell(e: dict[str, Any], key: str, col: str = "value") -> float | None:
    v = e.get(key)
    return _num(v.get(col)) if isinstance(v, dict) else None


def book_anchors(e: dict[str, Any]) -> dict[str, tuple[float, str]]:
    """Pre-floor IRB RWA and SA equivalent per model segment with status (ADR-0060 pt 1): CR6 subtotal where
    given (pre-floor by construction), else the CMS2 column a class row when the bank shows the floor outside
    the class rows; SA equivalent = CMS2 column b."""
    prefloor_cms2 = bool(e["cms2_class_rows_prefloor"])

    def pre(cls: str) -> float | None:
        cr6 = _cell(e, f"cr6_rwa_{cls}")
        if cr6 is not None:
            return cr6
        if prefloor_cms2:
            return _cell(e, f"cms2_{cls}", "a")
        return None

    out: dict[str, tuple[float, str]] = {}
    pm = pre("mortgage")
    if pm is None:
        raise FloorDataError("no pre-floor mortgage IRB RWA (CR6, or CMS2 a with class rows pre-floor)")
    out["rwa_irb_mortgage_prefloor"] = (pm, "observed")
    out["rwa_sa_mortgage"] = (float(_cell(e, "cms2_mortgage", "b") or 0.0), "observed")
    pc, sc, n = 0.0, 0.0, 0
    for cls in CORPORATE_CLASSES:
        if not isinstance(e.get(f"cms2_{cls}"), dict):
            continue
        p = pre(cls)
        if p is None:
            raise FloorDataError(f"no pre-floor IRB RWA for {cls}")
        pc += p
        sc += float(_cell(e, f"cms2_{cls}", "b") or 0.0)
        n += 1
    st = "observed" if n == 1 else "derived"
    out["rwa_irb_corporate_prefloor"] = (pc, st)
    out["rwa_sa_corporate"] = (sc, st)
    return out


def floor_fields(
    approach: str, floor: dict[str, Any] | None, cap: dict[str, Any], rwa: float
) -> tuple[dict[str, Any], dict[str, str]]:
    """Bank-table floor and requirement fields of one sample bank with their status (ADR-0060 pt 1)."""
    vals: dict[str, Any] = {f: math.nan for f in FLOOR_FIELDS}
    st: dict[str, str] = {f: "missing" for f in FLOOR_FIELDS}
    pre = cap["rwa_pre_floor"]
    if pre is not None:
        vals["rwa_pre_output_floor"], st["rwa_pre_output_floor"] = pre, "observed"
    if approach == "irb":
        assert floor is not None
        for k, (v, s) in book_anchors(floor).items():
            vals[k], st[k] = v, s
        vals["sectoral_floor_adj"] = float(_cell(floor, "ov1_sectoral_floor_adjustment") or 0.0)
        st["sectoral_floor_adj"] = "observed"
        vals["corporate_floor_adj"], st["corporate_floor_adj"] = corporate_floor_adj(floor)
        of = _cell(floor, "ov1_output_floor_applied")
        if of is None:
            of = _cell(floor, "output_floor_applied_text")
        if of is not None:
            vals["output_floor_applied"], st["output_floor_applied"] = of, "observed"
        if pre is not None:
            c, d = _cell(floor, "cms2_total", "c"), _cell(floor, "cms2_total", "d")
            if c is not None and d is not None:
                vals["rwa_sa_total"], st["rwa_sa_total"] = pre + (d - c), "derived"
    elif approach == "sa_only":
        vals["rwa_sa_total"], st["rwa_sa_total"] = rwa, "derived"  # SA-BIZ only, stated in the disclosure
    vals["capital_requirement"] = math.nan if cap["requirement"] is None else cap["requirement"]
    st["capital_requirement"] = "missing" if cap["requirement"] is None else "observed"
    vals["capital_requirement_lower_bound"] = bool(cap["lower_bound"])
    tcr = cap["total_capital_ratio"]
    vals["total_capital_ratio"] = math.nan if tcr is None else tcr
    st["total_capital_ratio"] = "missing" if tcr is None else "observed"
    kcap = cap.get("regulatory_capital")
    vals["regulatory_capital"] = math.nan if kcap is None else kcap[0]
    st["regulatory_capital"] = "missing" if kcap is None else "observed"
    if kcap is not None and kcap[1] == "total_capital_km1" and tcr is not None and cap["rwa"]:
        # KM1 row 3 / row 4 must reproduce row 7 (ADR-0084 pt 1)
        if abs(kcap[0] / cap["rwa"] - tcr) > CAPITAL_RATIO_TOL:
            raise FloorDataError(f"KM1 total capital / RWA {kcap[0] / cap['rwa']:.4f} != row 7 {tcr:.4f}")
    return vals, st


def corporate_floor_adj(floor: dict[str, Any]) -> tuple[float, str]:
    """Sectoral-floor adjustment on the model's corporate book (ADR-0085): CMS2 a - CR6 summed over other
    corporate and specialised lending where the bank discloses both per class (status derived); else NaN
    (missing: the split of OV1 5a is not identified, ADR-0085 pt 2)."""
    parts = []
    for cls in ("corporate_other", "specialised"):
        a, cr6 = _cell(floor, f"cms2_{cls}", "a"), _cell(floor, f"cr6_rwa_{cls}")
        if a is None or cr6 is None:
            return math.nan, "missing"
        parts.append(a - cr6)
    return float(sum(parts)), "derived"


def _rec(label: str, check: str, lhs: float, rhs: float, hard: bool, what: str) -> dict[str, Any]:
    diff = lhs - rhs
    return {
        "label": label,
        "check": check,
        "lhs": lhs,
        "rhs": rhs,
        "diff": diff,
        "tol": CHECK_TOL,
        "hard": hard,
        "passed": abs(diff) <= CHECK_TOL,
        "what": what,
    }


def cross_checks(
    label: str,
    approach: str,
    floor: dict[str, Any] | None,
    cov: dict[str, Any] | None,
    cap: dict[str, Any],
    rwa: float,
    vals: dict[str, Any],
) -> list[dict[str, Any]]:
    """C1-C5 (hard) and R1 (reported) for one sample bank (ADR-0060 pt 2)."""
    out = []
    if cap["rwa"] is not None:
        out.append(_rec(label, "C5", cap["rwa"], rwa, True, "KM1 row 4 = total RWA of the verified extract"))
    if approach != "irb":
        return out
    assert floor is not None and cov is not None
    rwa_irb = float(cov["rwa_irb"]["value"])
    adj = float(vals["sectoral_floor_adj"])
    a, b = _cell(floor, "cms2_total", "a"), _cell(floor, "cms2_total", "b")
    c, d = _cell(floor, "cms2_total", "c"), _cell(floor, "cms2_total", "d")
    slot = _cell(floor, "cms2_specialised_slotting", "a") or 0.0
    assert a is not None and b is not None and c is not None and d is not None
    out.append(
        _rec(label, "C1", a, rwa_irb + slot + adj, True, "CMS2 total a = OV1 lines 3 + 5 + slotting + 5a")
    )
    out.append(_rec(label, "C2", c - a, d - b, True, "CMS2 c - a = d - b (SA part identical)"))
    classes = ("mortgage", *CORPORATE_CLASSES)
    pairs = [(_cell(floor, f"cms2_{k}", "a"), _cell(floor, f"cr6_rwa_{k}")) for k in classes]
    full = [(x, y) for x, y in pairs if x is not None and y is not None]
    if len(full) == len(pairs):
        spread = float(sum(x - y for x, y in full))
        out.append(_rec(label, "C3", spread, adj, True, "sum of class differences CMS2 a - CR6 = OV1 5a"))
    books = float(vals["rwa_irb_mortgage_prefloor"]) + float(vals["rwa_irb_corporate_prefloor"])
    rec = _rec(label, "C4", books, rwa_irb, True, "pre-floor IRB RWA of the two books <= OV1 lines 3 + 5")
    rec["passed"] = books <= rwa_irb + CHECK_TOL
    out.append(rec)
    pre = cap["rwa_pre_floor"]
    if pre is not None:
        of_adj = _cell(floor, "ov1_output_floor_adjustment")
        if of_adj is not None:
            out.append(_rec(label, "R1a", rwa - pre, of_adj, False, "KM1 4 - 4a vs OV1 line 28"))
        f_of, base = vals["output_floor_applied"], vals["rwa_sa_total"]
        if not (math.isnan(f_of) or math.isnan(base)):
            out.append(
                _rec(
                    label, "R1b", rwa, max(pre, f_of * base), False, "rwa vs max(KM1 4a, f_OF x rwa_sa_total)"
                )
            )
    return out


def theta_zero_reconciliation(
    label: str,
    vals: dict[str, Any],
    rwa: float,
    floor: dict[str, Any] | None = None,
    mortgage_floors: tuple[float, ...] = (0.60, 0.65, 0.70, 0.725),
) -> list[dict[str, Any]]:
    """ADR-0060 pt 4 (reported): per mortgage floor f_m the model floor adjustment max(0, f_m S_m - P_m) vs
    OV1 5a (and vs the mortgage part of 5a where the class split is disclosed, CMS2 a - CR6 of the mortgage
    row) and the rebuilt total max(KM1 4a - 5a + model adjustment, f_OF A) vs rwa."""
    pm, sm = float(vals["rwa_irb_mortgage_prefloor"]), float(vals["rwa_sa_mortgage"])
    adj, pre = float(vals["sectoral_floor_adj"]), float(vals["rwa_pre_output_floor"])
    f_of, base = float(vals["output_floor_applied"]), float(vals["rwa_sa_total"])
    part = math.nan
    if floor is not None and not floor.get("cms2_class_rows_prefloor", True):
        a_m, cr6_m = _cell(floor, "cms2_mortgage", "a"), _cell(floor, "cr6_rwa_mortgage")
        if a_m is not None and cr6_m is not None:
            part = a_m - cr6_m
    out = []
    for fm in mortgage_floors:
        model_adj = max(0.0, fm * sm - pm)
        pre_model = pre - adj + model_adj
        total = max(pre_model, f_of * base) if not (math.isnan(f_of) or math.isnan(base)) else pre_model
        out.append(
            {
                "label": label,
                "mortgage_floor": fm,
                "model_floor_adj": model_adj,
                "ov1_5a": adj,
                "adj_diff": model_adj - adj,
                "ov1_5a_mortgage_part": part,
                "adj_diff_mortgage_part": model_adj - part,
                "rebuilt_pre_output_floor": pre_model,
                "km1_4a": pre,
                "rebuilt_rwa": total,
                "rwa": rwa,
                "rwa_diff": total - rwa,
                "rwa_rel_diff": (total - rwa) / rwa,
                "pass_through_factor": fm * sm / pm,
            }
        )
    return out


__all__ = [
    "CHECK_TOL",
    "FLOOR_FIELDS",
    "FloorDataError",
    "REQUIREMENT_FIELDS",
    "book_anchors",
    "cross_checks",
    "floor_fields",
    "load_capital_requirements",
    "load_regulatory_capital",
    "load_irb_floor",
    "theta_zero_reconciliation",
]
