"""Bank table (schema ``bank``, docs/03_DATA_SPEC.md section 7, ADR-0014).

Sample banks come only from verified extract fields (``load_verified``). One rest-of-system node per SNB
bank category = SNB parent-company aggregate minus the sample banks of that category, so that totals over
all nodes equal the SNB aggregate "Banks in Switzerland". Consolidation mismatches (group-scope banks
subtracted from a parent-company aggregate) are reported in ``BankBuild.reconciliation`` and
``BankBuild.cross_category``, never corrected silently.

Units: amounts in CHF millions, ratios as decimals. Sources: bank annual reports + Pillar 3 at
31.12.2025 (ADR-0012), SNB snapshot ``data/external/snb/2026-10-03`` (babilpobgua, babilpobgka,
babilhypisdpua, bastrbwa, verzbankenkonzern).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from financeos.provenance import REPO_ROOT
from financeos.data.bank_extracts import (
    INTRAGROUP_PAIRS,
    BankExtract,
    ExtractError,
    load_extract,
    load_verified,
)
from financeos.data.snb import (
    ALL_BANKS,
    CODE_BY_GROUP,
    SNB_CATEGORIES,
    SnbError,
    cube_dimension_items,
    load_bank_list,
    domestic_shares,
    ListedBank,
    load_cube,
    verify_snapshot,
)
from financeos.data.floors import (
    FLOOR_FIELDS,
    REQUIREMENT_FIELDS,
    FloorDataError,
    cross_checks,
    floor_fields,
    load_capital_requirements,
    load_irb_floor,
    load_regulatory_capital,
    theta_zero_reconciliation,
)
from financeos.network.reconstruct import IntragroupPosition, InterbankMarginals, interbank_marginals

REPO = REPO_ROOT  # repository, or the bundled inputs of an installed package (ADR-0094)
DEFAULT_BANKS_DIR = REPO / "data" / "external" / "banks" / "2025"
# Named bank samples (ADR-0081): which extracts of the year directory are sample banks. v1 = the 10 banks of
# ADR-0012 (every result up to pd_pilot_v2); v2 = v1 + the 20 banks of ADR-0080.
SAMPLES_DIR = REPO / "data" / "external" / "banks" / "samples"
DEFAULT_SAMPLE = "2025_v1"
REST_BASES = ("parent", "by_scope")  # ADR-0083


def sample_path(name: str) -> Path:
    """The sample file of a named sample (``2025_v1``, ``2025_v2``)."""
    path = SAMPLES_DIR / f"{name}.yaml"
    if not path.exists():
        raise BuildError(f"unknown bank sample {name!r} ({path} not found)")
    return path
DEFAULT_SNB_LIST = REPO / "data" / "external" / "banks" / "snb_list_2025.yaml"
DEFAULT_SNB_DIR = REPO / "data" / "external" / "snb" / "2026-10-03"

# Pre-set reconciliation tolerance (spec section 7): totals over all nodes vs SNB A30, relative.
RECONCILE_RTOL = 1e-9

# bank field -> (extract field, status for sample banks, SNB parent-cube item for rest nodes)
# Status "proxy" = nearest published line, ADR-0014 point 2. Equity in the cube: see ``_cube_value``.
SNB_BACKED: dict[str, tuple[str, str, str]] = {
    "total_assets": ("total_assets", "observed", "TOT"),
    "equity": ("total_equity", "observed", "EQUITY"),
    "mortgages": ("mortgage_loans", "observed", "HYP"),
    "corporate_loans": ("due_from_customers", "proxy", "FKU"),
    "securities": ("financial_investments", "proxy", "FAN"),
    "interbank_assets": ("due_from_banks", "observed", "FBA"),
    "interbank_liabilities": ("due_to_banks", "observed", "VBA"),
    "customer_deposits": ("customer_deposits", "observed", "VKE"),
    "liquid_assets": ("liquid_assets", "observed", "FMI"),
}
# Fields with no SNB counterpart: observed for sample banks, missing for rest nodes.
BANK_ONLY: dict[str, str] = {
    "cet1_ratio": "cet1_ratio",
    "rwa": "rwa",
    "hqla": "hqla",
    "lcr": "lcr",
    "nsfr": "nsfr",
    "cet1_capital": "cet1_capital",
    "leverage_ratio": "leverage_ratio",
}
NOT_PUBLISHED = ("deposits_retail", "deposits_wholesale")  # ADR-0014 point 3
# Liabilities to third parties in the SNB cubes; equity = TOT1 minus their sum (ADR-0014 point 4).
THIRD_PARTY_LIABILITIES = ("VBA", "WFG1", "VKE", "HGE1", "WBW1", "FFV1", "KOB", "APF", "REA1", "SON1", "RUE")

VALUE_FIELDS = ("total_assets", "equity", "cet1_ratio", "rwa", "hqla", "lcr", "nsfr", "mortgages",
                "corporate_loans", "securities", "interbank_assets", "interbank_liabilities",
                "deposits_retail", "deposits_wholesale", "customer_deposits", "liquid_assets",
                "cet1_capital", "leverage_ratio")
# PD-bias channel fields (spec 2.2.4, 2.2.6; ADR-0052 pts 9-10, ADR-0053 pts 2, 5; ADR-0054)
IRB_FIELDS = ("irb_share_mortgage", "irb_share_corporate", "rwa_irb", "provision_basis")
# Floors and requirement (ADR-0057, ADR-0058, ADR-0060 pt 1; data.floors)
STATUS_FIELDS = VALUE_FIELDS + ("mortgage_by_region",) + IRB_FIELDS + FLOOR_FIELDS + REQUIREMENT_FIELDS
COLUMNS = ("node_type", "bank_id", "label_public", "group", "snb_category", "scope", "snapshot_date",
           "total_assets", "equity", "cet1_ratio", "rwa", "hqla", "lcr", "nsfr", "mortgages",
           "mortgage_by_region", "corporate_loans", "securities", "interbank_assets", "interbank_liabilities",
           "deposits_retail", "deposits_wholesale", "customer_deposits", "liquid_assets", "cet1_capital",
           "leverage_ratio", "irb_approach", "irb_share_mortgage", "irb_share_corporate", "rwa_irb",
           "provision_basis", *FLOOR_FIELDS, *REQUIREMENT_FIELDS, "capital_requirement_lower_bound",
           "field_status", "imputed_fields")
IRB_APPROACHES = ("irb", "sa_only", "unknown")  # ADR-0053 pt 2; unknown -> standardised (ADR-0052 pt 9)
# G127: per-bank provision basis not read yet; RelV-FINMA Art. 25 mapping in ADR-0053 pt 5. Until read, every
# sample bank is `incurred` (no model provisions; the provisions use is a diagnostic, off in the main spec).
DEFAULT_PROVISION_BASIS = "incurred"
STATUSES = ("observed", "proxy", "assumption", "derived", "missing")


class BuildError(ValueError):
    """Inputs inconsistent (snapshot dates, SNB list match, partition of SNB categories)."""


@dataclass(frozen=True)
class BankBuild:
    table: pd.DataFrame  # schema ``bank``, one row per node
    reconciliation: pd.DataFrame  # per SNB category x SNB-backed field (G45)
    cross_category: pd.DataFrame  # SNB-listed banks inside a group-scope sample bank, other category
    mortgage_share_year: int  # year of the canton x category shares used (ADR-0014 point 5)
    home_canton: pd.DataFrame  # cantonal sample banks: home-canton allocation and whether it was capped
    inputs: dict[str, str]  # input file -> sha256
    # Network marginals per method (ADR-0018): "creditor_exact" (main), "debtor_exact", "proportional".
    # Empty if they cannot be built (e.g. a missing interbank value); the reason is in ``interbank_error``.
    interbank: dict[str, InterbankMarginals]
    interbank_error: str | None
    # ADR-0022 / ADR-0023: positions removed per intragroup mode ("parent_removed" = main, used in
    # ``interbank`` for creditor_exact and debtor_exact; "group_removed" = robustness b), the per-bank check
    # against the SNB list, and why a mode could not be formed (missing or unverified fields).
    intragroup: dict[str, tuple[IntragroupPosition, ...]]
    intragroup_check: pd.DataFrame
    intragroup_missing: dict[str, list[str]]
    # Robustness rows of ADR-0022 point 4 (creditor_exact): "intragroup_kept" (a), "intragroup_group_removed"
    # (b). A row that cannot be built is absent and its reason is in ``interbank_variant_errors``.
    interbank_variants: dict[str, InterbankMarginals]
    interbank_variant_errors: dict[str, str]
    # IRB coverage per sample bank (ADR-0052 pt 9, ADR-0053 pt 2): label, approach, IRB EAD, book, share
    # before and after clipping to [0, 1], clipped flag. Empty if the coverage file is absent.
    irb_coverage: pd.DataFrame
    # Floor / requirement cross-table checks (ADR-0060 pt 2: C1-C5 hard, R1 reported) and the theta = 0
    # reconciliation per IRB bank and mortgage floor (pt 4). Empty without the files.
    floor_checks: pd.DataFrame = dataclasses.field(default_factory=pd.DataFrame)
    floor_reconciliation: pd.DataFrame = dataclasses.field(default_factory=pd.DataFrame)


def label_public(bank_id: str) -> str:
    """Anonymous, stable label (spec 7.4): 'B-' + 4 upper-case hex of sha256('financeos:' + bank_id)."""
    return "B-" + hashlib.sha256(f"financeos:{bank_id}".encode()).hexdigest()[:4].upper()


def _cube_value(cube: dict[tuple[str, ...], float], year: str, item: str, code: str) -> float:
    def get(i: str) -> float:
        return cube.get((year, i, "T", code), 0.0)  # absent cell = not published = 0 for that item

    if item == "EQUITY":
        if (year, "TOT1", "T", code) not in cube:
            return math.nan
        return get("TOT1") - sum(get(i) for i in THIRD_PARTY_LIABILITIES)
    if (year, item, "T", code) not in cube:
        return math.nan
    return get(item)


def _mortgage_shares(snb_dir: Path, year: int) -> tuple[int, dict[str, dict[str, float]], list[str]]:
    """Canton shares per SNB category from babilhypisdpua, latest year <= ``year`` with all 26 cantons."""
    cube = load_cube(snb_dir / "babilhypisdpua.csv")
    cantons = [c for c in cube_dimension_items(snb_dir / "babilhypisdpua.dimensions.json", "INLANDAUSLAND",
                                               "CHE") if c != "CHE1"]
    codes = cube_dimension_items(snb_dir / "babilhypisdpua.dimensions.json", "BANKENGRUPPE")
    years = sorted({int(k[0]) for k in cube if int(k[0]) <= year}, reverse=True)
    for y in years:
        shares: dict[str, dict[str, float]] = {}
        for code in codes:
            vals = [cube.get((str(y), k, code)) for k in cantons]
            if code != "S10" and all(v is not None for v in vals):
                total = sum(v for v in vals if v is not None)
                shares[code] = {k: (v or 0.0) / total for k, v in zip(cantons, vals, strict=True)}
        if shares:
            return y, shares, cantons
    raise SnbError("babilhypisdpua: no year with canton x category values")


def _allocate_cantonal(
    banks: dict[str, tuple[float, str]], room: dict[str, float], share: dict[str, float]
) -> dict[str, dict[str, float]]:
    """Regional split of cantonal sample banks (ADR-0014 point 5), independent of bank order.

    Pass 1: each bank's mortgages go to its home canton, capped at the category's room there
    (share_{G10,k} x SNB G10 mortgages). Pass 2: each bank's excess is spread over the other cantons in
    proportion to the room left after pass 1 (all excesses against the same room vector). If no room is
    left, category shares are used instead (the report then shows negative cantons). ``room`` is drawn
    down in place; ``banks`` maps bank_id -> (mortgages, home canton).
    """
    out = {b: dict.fromkeys(room, 0.0) for b in banks}
    for b, (m, canton) in banks.items():
        out[b][canton] = min(m, max(room[canton], 0.0))
    for b in banks:
        for k, v in out[b].items():
            room[k] -= v
    left = {k: max(v, 0.0) for k, v in room.items()}
    for b, (m, canton) in banks.items():
        excess = m - out[b][canton]
        if excess <= 0:
            continue
        weights = {k: v for k, v in left.items() if k != canton}
        if sum(weights.values()) <= 0:
            weights = {k: share[k] for k in weights}
        wsum = sum(weights.values())
        for k, w in weights.items():
            add = excess * w / wsum
            out[b][k] += add
            room[k] -= add
    return out


# Kind of each extract field pair in ``INTRAGROUP_PAIRS`` (same order).
INTRAGROUP_KINDS = ("parent", "subsidiary", "affiliated")


def _intragroup_positions(
    extracts: dict[str, BankExtract], verified: dict[str, dict[str, float | None]],
    uid_of: dict[str, str | None], listed: dict[str, ListedBank],
    scope_uid: dict[str, str] | None = None,
) -> tuple[dict[str, tuple[IntragroupPosition, ...]], pd.DataFrame, dict[str, list[str]]]:
    """Intragroup positions per mode from verified extract fields and the SNB list (ADR-0022, ADR-0023).

    Parent link and its category come from the SNB list (column "UID of the highest group entity in
    Switzerland" differs from the bank's own UID; category = column "Bank category of highest group
    entity"). A cited parent position for a bank without such a link, or a structural zero for a bank with
    one, is a ``BuildError``. A missing or unverified value makes the mode unavailable (listed in the
    third return value), never 0. Subsidiary / affiliated positions (robustness b) have the bank's own
    category as counterpart category (ADR-0022 point 4). ``scope_uid``: banks whose group-scope extract is
    the consolidated group headed by the SNB's highest group entity (SNB-list key ``scope_uid``, ADR-0081);
    the parent link is then inside the extract and the parent pair is a structural zero.
    """
    scope_uid = scope_uid or {}
    parent: list[IntragroupPosition] = []
    group: list[IntragroupPosition] = []
    missing: dict[str, list[str]] = {"parent_removed": [], "group_removed": []}
    rows: list[dict[str, Any]] = []
    for b in sorted(extracts):
        ex, vals = extracts[b], verified[b]
        label, code = label_public(b), CODE_BY_GROUP[ex.category]
        uid = uid_of[b]
        lb = listed.get(uid) if uid is not None else None
        has_parent = lb is not None and lb.has_parent
        in_scope = lb is not None and scope_uid.get(b) == lb.parent_uid
        if has_parent and in_scope and ex.consolidation == "group":
            has_parent = False  # the highest group entity is the extract's own consolidation scope
        parent_code = CODE_BY_GROUP[lb.parent_group] if lb is not None and has_parent else None
        row: dict[str, Any] = {"label": label, "category": code,
                               "snb_list": "no UID" if lb is None else ("parent" if has_parent else "none"),
                               "parent_category": parent_code}
        for (fa, fl), kind in zip(INTRAGROUP_PAIRS, INTRAGROUP_KINDS, strict=True):
            x, y = vals.get(fa), vals.get(fl)
            row[f"{kind}_due_from"], row[f"{kind}_due_to"] = x, y
            if x is None or y is None:
                why = "not extracted" if fa not in ex.fields else "missing or not verified"
                missing["group_removed"].append(f"{label} {kind} ({why})")
                if kind == "parent":
                    missing["parent_removed"].append(f"{label} parent ({why})")
                continue
            if kind == "parent":
                cited = bool(ex.fields[fa].sources and ex.fields[fl].sources)
                if not has_parent and (x > 0 or y > 0):
                    raise BuildError(f"{b}: parent-bank positions given but the SNB list shows no other "
                                     "highest group entity (ADR-0023)")
                if has_parent and not cited:
                    raise BuildError(f"{b}: the SNB list shows a highest group entity; the parent-bank "
                                     "positions must cite the related-party note, not a structural zero")
                if has_parent:
                    assert parent_code is not None
                    pos = IntragroupPosition(label, code, parent_code, float(x), float(y), kind)
                    parent.append(pos)
                    group.append(pos)
            elif x > 0 or y > 0:
                group.append(IntragroupPosition(label, code, code, float(x), float(y), kind))
        rows.append(row)
    modes = {"kept": (), "parent_removed": tuple(parent), "group_removed": tuple(group)}
    return modes, pd.DataFrame(rows), missing


def load_irb_coverage(path: Path, extracts: dict[str, BankExtract], verified: dict[str, dict[str, Any]],
                      known: set[str] | None = None) -> dict[str, dict[str, Any]]:
    """Read `irb_coverage_<year>.yaml` (ADR-0053 pt 2). Every sample bank must have an entry with an approach
    in IRB_APPROACHES; IRB banks need rwa_irb and both IRB EAD values; every stated total RWA must equal the
    verified extract's RWA (rtol RECONCILE_RTOL), so the file belongs to the same snapshot."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    banks = data.get("banks") if isinstance(data, dict) else None
    if not isinstance(banks, dict):
        raise BuildError(f"{path.name}: no `banks` mapping")
    out: dict[str, dict[str, Any]] = {}
    for b in extracts:
        e = banks.get(b)
        if not isinstance(e, dict) or e.get("approach") not in IRB_APPROACHES:
            raise BuildError(f"{path.name}: {b} needs an approach in {IRB_APPROACHES}")
        total = e.get("rwa_total")
        if total is not None:
            rwa = verified[b]["rwa"]
            if rwa is None or not math.isclose(float(total["value"]), float(rwa), rel_tol=RECONCILE_RTOL):
                raise BuildError(f"{path.name}: {b} rwa_total {total['value']} != extract rwa {rwa}")
        if e["approach"] == "irb":
            for k in ("rwa_irb", "irb_ead_mortgage", "irb_ead_corporate"):
                v = e.get(k)
                if not isinstance(v, dict) or not isinstance(v.get("value"), int | float) or v["value"] < 0:
                    raise BuildError(f"{path.name}: IRB bank {b} needs a non-negative {k}.value")
        out[b] = e
    # entries of banks outside the sample are allowed only for banks with a verified extract (ADR-0081)
    extra = sorted(set(banks) - set(extracts) - (known or set()))
    if extra:
        raise BuildError(f"{path.name}: entries for banks without a verified extract: {extra}")
    return out


def _irb_row(entry: dict[str, Any] | None, mortgages: float, corporate: float,
             label: str) -> tuple[dict[str, Any], dict[str, str], dict[str, Any] | None]:
    """IRB fields, their status and a coverage record of one sample bank (ADR-0052 pt 9, ADR-0053 pt 2).

    irb: share = clip(IRB EAD / book, 0, 1) `derived`, rwa_irb `observed`; sa_only: 0 `derived` (stated in
    the disclosure); unknown or no file: 0 `assumption` (standardised, ADR-0052 pt 9), rwa_irb missing.
    provision_basis `incurred` / `assumption` for every bank (G127)."""
    approach = "unknown" if entry is None else entry["approach"]
    vals: dict[str, Any] = {"irb_approach": approach, "provision_basis": DEFAULT_PROVISION_BASIS}
    st: dict[str, str] = {"provision_basis": "assumption"}
    rec = None
    if approach == "irb":
        assert entry is not None
        rec = {"label": label, "approach": approach}
        for seg, book in (("mortgage", mortgages), ("corporate", corporate)):
            ead = float(entry[f"irb_ead_{seg}"]["value"])
            raw = ead / book if book > 0 else (math.inf if ead > 0 else 0.0)
            vals[f"irb_share_{seg}"] = float(min(max(raw, 0.0), 1.0))
            st[f"irb_share_{seg}"] = "derived"
            rec.update({f"ead_{seg}": ead, f"book_{seg}": book, f"raw_share_{seg}": raw,
                        f"clipped_{seg}": raw > 1.0})
        vals["rwa_irb"], st["rwa_irb"] = float(entry["rwa_irb"]["value"]), "observed"
    elif approach == "sa_only":
        for seg in ("mortgage", "corporate"):
            vals[f"irb_share_{seg}"], st[f"irb_share_{seg}"] = 0.0, "derived"
        vals["rwa_irb"], st["rwa_irb"] = 0.0, "derived"
    else:
        for seg in ("mortgage", "corporate"):
            vals[f"irb_share_{seg}"], st[f"irb_share_{seg}"] = 0.0, "assumption"
        vals["rwa_irb"], st["rwa_irb"] = math.nan, "missing"
    return vals, st, rec


def _floor_row(b: str, row: dict[str, Any], floors: dict[str, dict[str, Any]] | None,
               caps: dict[str, dict[str, Any]] | None, coverage: dict[str, dict[str, Any]],
               check_rows: list[dict[str, Any]], recon_rows: list[dict[str, Any]]
               ) -> tuple[dict[str, Any], dict[str, str]]:
    """Floor and requirement fields of one sample bank (ADR-0060 pt 1) and its checks (pt 2, 4); missing
    without the files. A failing hard check raises BuildError."""
    if caps is None:
        vals: dict[str, Any] = {f: math.nan for f in (*FLOOR_FIELDS, *REQUIREMENT_FIELDS)}
        vals["capital_requirement_lower_bound"] = False
        return vals, {f: "missing" for f in (*FLOOR_FIELDS, *REQUIREMENT_FIELDS)}
    approach = row["irb_approach"]
    if approach == "irb" and floors is None:
        approach = "irb_without_floor_file"
    floor = None if floors is None else floors.get(b)
    try:
        vals, st = floor_fields("irb" if floor is not None else approach, floor, caps[b], row["rwa"])
    except FloorDataError as err:
        raise BuildError(f"{b}: {err}") from None
    kind = "irb" if floor is not None else approach
    checks = cross_checks(row["label_public"], kind, floor, coverage.get(b), caps[b], row["rwa"], vals)
    bad = [c for c in checks if c["hard"] and not c["passed"]]
    if bad:
        raise BuildError(f"{b}: cross-table check failed (ADR-0060 pt 2): "
                         + "; ".join(f"{c['check']} {c['what']}: {c['lhs']} vs {c['rhs']}" for c in bad))
    check_rows.extend(checks)
    if floor is not None and not math.isnan(vals["rwa_pre_output_floor"]):
        recon_rows.extend(theta_zero_reconciliation(row["label_public"], vals, row["rwa"], floor))
    return vals, st


def build(
    banks_dir: str | Path,
    snb_dir: str | Path,
    snb_list: str | Path,
    irb_coverage: str | Path | None = None,
    irb_floor: str | Path | None = None,
    capital_requirements: str | Path | None = None,
    sample: str | Path | None = DEFAULT_SAMPLE,
) -> BankBuild:
    """Build the bank table, reconciliation report and cross-category list from committed inputs.

    irb_coverage: the IRB coverage file (ADR-0053 pt 2); None = `<banks_dir>/../irb_coverage_<year>.yaml` if
    it exists, otherwise every sample bank is `unknown` (standardised, status `assumption`).
    irb_floor / capital_requirements: `irb_floor_<year>.yaml` / `capital_requirements_<year>.yaml` (ADR-0060
    pt 1); None = next to the coverage file if it exists, otherwise the floor and requirement fields are
    missing.
    sample: a named sample (``2025_v1``), a sample file, or None = every extract in ``banks_dir``
    (ADR-0081)."""
    banks_dir, snb_dir, snb_list = Path(banks_dir), Path(snb_dir), Path(snb_list)
    inputs = {f"snb/{k}": v for k, v in verify_snapshot(snb_dir).items()}
    verified = load_verified(banks_dir)  # raises if any YAML changed since verification
    known = set(verified)
    rest_basis = "parent"  # ADR-0083: without a sample file, the historical parent-company basis
    if sample is not None:
        spath = Path(sample) if Path(sample).suffix == ".yaml" else sample_path(str(sample))
        sample_doc = yaml.safe_load(spath.read_text(encoding="utf-8"))
        listed = sample_doc["banks"]
        rest_basis = sample_doc.get("rest_basis", "parent")
        if rest_basis not in REST_BASES:
            raise BuildError(f"{spath.name}: rest_basis {rest_basis!r} not in {REST_BASES}")
        unknown = sorted(set(listed) - set(verified))
        if unknown or len(set(listed)) != len(listed):
            raise BuildError(f"{spath.name}: banks without a verified extract or listed twice: {unknown}")
        verified = {b: verified[b] for b in sorted(listed)}
        inputs[f"banks/samples/{spath.name}"] = hashlib.sha256(spath.read_bytes()).hexdigest()
    extracts = {b: load_extract(banks_dir / f"{b}.yaml") for b in verified}
    for b, ex in extracts.items():
        inputs[f"banks/{b}.yaml"] = ex.file_sha256()
    report_bytes = (banks_dir / "verification.json").read_bytes()
    inputs["banks/verification.json"] = hashlib.sha256(report_bytes).hexdigest()
    inputs[f"banks/{snb_list.name}"] = hashlib.sha256(snb_list.read_bytes()).hexdigest()
    if not extracts:
        raise BuildError(f"{banks_dir}: no extract files")

    dates = {ex.snapshot_date for ex in extracts.values()}
    if len(dates) != 1:
        raise BuildError(f"extracts have different snapshot dates: {sorted(dates)}")
    snapshot: date = dates.pop()
    year = str(snapshot.year)
    irb_path = banks_dir.parent / f"irb_coverage_{year}.yaml" if irb_coverage is None else Path(irb_coverage)
    coverage: dict[str, dict[str, Any]] = {}
    if irb_path.exists():
        coverage = load_irb_coverage(irb_path, extracts, verified, known)
        inputs[f"banks/{irb_path.name}"] = hashlib.sha256(irb_path.read_bytes()).hexdigest()
    elif irb_coverage is not None:
        raise BuildError(f"IRB coverage file {irb_path} not found")
    irb_records: list[dict[str, Any]] = []
    floor_path = banks_dir.parent / f"irb_floor_{year}.yaml" if irb_floor is None else Path(irb_floor)
    req_path = (banks_dir.parent / f"capital_requirements_{year}.yaml" if capital_requirements is None
                else Path(capital_requirements))
    floors: dict[str, dict[str, Any]] | None = None
    caps: dict[str, dict[str, Any]] | None = None
    try:
        if floor_path.exists() and coverage:
            irb_banks = {b for b, e in coverage.items() if e["approach"] == "irb"}
            floors = load_irb_floor(floor_path, irb_banks)
            inputs[f"banks/{floor_path.name}"] = hashlib.sha256(floor_path.read_bytes()).hexdigest()
        elif irb_floor is not None:
            raise BuildError(f"IRB floor file {floor_path} not found (or no coverage file)")
        if req_path.exists():
            caps = load_capital_requirements(req_path, set(extracts))
            inputs[f"banks/{req_path.name}"] = hashlib.sha256(req_path.read_bytes()).hexdigest()
            # ADR-0084: regulatory capital (requirement-view numerator), next to the requirement file
            cap_path = req_path.parent / f"regulatory_capital_{year}.yaml"
            if cap_path.exists():
                for b, kcap in load_regulatory_capital(cap_path, set(extracts)).items():
                    caps[b]["regulatory_capital"] = kcap
                inputs[f"banks/{cap_path.name}"] = hashlib.sha256(cap_path.read_bytes()).hexdigest()
        elif capital_requirements is not None:
            raise BuildError(f"capital requirements file {req_path} not found")
    except FloorDataError as err:
        raise BuildError(str(err)) from None
    check_rows: list[dict[str, Any]] = []
    recon_rows: list[dict[str, Any]] = []

    # SNB bank list: UID, name and category must match each sample bank (identifiers only).
    match = yaml.safe_load(snb_list.read_text(encoding="utf-8"))
    listed = load_bank_list(snb_dir / "verzbankenkonzern.en.xlsx", match["sheet"])
    if not match["sheet"].startswith(year):
        raise BuildError(f"{snb_list.name}: sheet {match['sheet']!r} is not for {year}")
    uid_of: dict[str, str | None] = {}
    scope_uid: dict[str, str] = {}
    for b, ex in extracts.items():
        entry = match["banks"].get(b)
        if entry is None:
            raise BuildError(f"{snb_list.name}: no entry for {b}")
        uid = entry.get("uid")
        if uid is not None:
            lb = listed.get(uid)
            if lb is None:
                raise BuildError(f"{b}: UID {uid} not in SNB list {match['sheet']}")
            if lb.name != entry.get("snb_name") or lb.group != ex.category:
                raise BuildError(f"{b}: SNB list has {lb.name!r} ({lb.group}), extract says {ex.category}")
        elif not entry.get("reason"):
            raise BuildError(f"{snb_list.name}: {b} has no UID and no reason")
        uid_of[b] = uid
        if entry.get("scope_uid"):
            scope_uid[b] = str(entry["scope_uid"])

    parent = load_cube(snb_dir / "babilpobgua.csv")
    group_cube = load_cube(snb_dir / "babilpobgka.csv")
    share_year, shares, cantons = _mortgage_shares(snb_dir, snapshot.year)

    # Partition check: the nine categories sum to A30 for every SNB-backed item.
    for field, (_, _, item) in SNB_BACKED.items():
        total = _cube_value(parent, year, item, ALL_BANKS)
        parts = sum(_cube_value(parent, year, item, code) for code, _, _ in SNB_CATEGORIES)
        if not math.isclose(parts, total, rel_tol=RECONCILE_RTOL, abs_tol=1e-6):
            raise BuildError(f"SNB categories do not sum to A30 for {field}: {parts} vs {total}")

    # Rest-node basis per category (ADR-0083): `by_scope` uses the SNB group-basis aggregate for a category
    # with a group-scope sample bank, else the parent-company aggregate; `parent` always the latter.
    group_scope_codes = {CODE_BY_GROUP[ex.category] for ex in extracts.values()
                         if ex.consolidation == "group"}
    cube_of = {code: (group_cube if rest_basis == "by_scope" and code in group_scope_codes else parent)
               for code, _, _ in SNB_CATEGORIES}

    # Canton room per category: share_{c,k} x SNB_c mortgages; sample allocations draw it down and the
    # remainder is the rest node's regional split (ADR-0014 point 5).
    room = {code: {k: _cube_value(cube_of[code], year, "HYP", code) * s for k, s in sh.items()}
            for code, sh in shares.items() if code in CODE_BY_GROUP.values()}
    home: list[dict[str, Any]] = []
    home_of: dict[str, str] = {}
    for b, ex in sorted(extracts.items()):
        m_b = verified[b]["mortgage_loans"]
        if ex.category == "cantonal" and m_b is not None:
            uid = uid_of[b]
            canton = listed[uid].canton if uid else ""
            if canton not in cantons:
                raise BuildError(f"{b}: home canton {canton!r} not a canton code")
            home_of[b] = canton
    g10 = CODE_BY_GROUP["cantonal"]
    cantonal_split = (
        _allocate_cantonal({b: (float(verified[b]["mortgage_loans"] or 0.0), c) for b, c in home_of.items()},
                           room[g10], shares[g10])
        if home_of and g10 in room else {}
    )
    rows: list[dict[str, Any]] = []
    for b in sorted(extracts):
        ex, vals = extracts[b], verified[b]
        status: dict[str, str] = {}
        row: dict[str, Any] = {
            "node_type": "bank", "bank_id": b, "label_public": label_public(b), "group": ex.category,
            "snb_category": CODE_BY_GROUP[ex.category], "scope": ex.consolidation, "snapshot_date": snapshot,
        }
        for field, (src, st, _) in SNB_BACKED.items():
            v = vals[src]
            row[field], status[field] = (math.nan, "missing") if v is None else (float(v), st)
        for field, src in BANK_ONLY.items():
            v = vals[src]
            row[field], status[field] = (math.nan, "missing") if v is None else (float(v), "observed")
        for field in NOT_PUBLISHED:
            row[field], status[field] = math.nan, "missing"
        # Regional mortgages (ADR-0014 point 5).
        m = row["mortgages"]
        code = row["snb_category"]
        region: dict[str, float] | None
        if math.isnan(m):
            region = None
        elif b in cantonal_split:
            region = cantonal_split[b]
            canton = home_of[b]
            home.append({"label": row["label_public"], "canton": canton, "mortgages": m,
                         "home_alloc": region[canton], "home_share": region[canton] / m if m else math.nan,
                         "capped": region[canton] < m})
        elif code in room:
            region = {k: m * s for k, s in shares[code].items()}
            for k, v in region.items():
                room[code][k] -= v
        else:
            region = None
        row["mortgage_by_region"] = region
        status["mortgage_by_region"] = "missing" if region is None else "assumption"
        irb_vals, irb_st, rec = _irb_row(coverage.get(b), row["mortgages"], row["corporate_loans"],
                                         row["label_public"])
        row.update(irb_vals)
        status.update(irb_st)
        if rec is not None:
            irb_records.append(rec)
        fl_vals, fl_st = _floor_row(b, row, floors, caps, coverage, check_rows, recon_rows)
        row.update(fl_vals)
        status.update(fl_st)
        row["field_status"] = status
        rows.append(row)

    recon: list[dict[str, Any]] = []
    for code, group, _ in SNB_CATEGORIES:
        members = [r for r in rows if r["snb_category"] == code]
        status = {}
        row = {
            "node_type": "rest_of_system", "bank_id": f"rest_{group}", "label_public": f"ROS-{code}",
            "group": group, "snb_category": code,
            "scope": "snb_group_aggregate" if cube_of[code] is group_cube else "snb_parent_aggregate",
            "snapshot_date": snapshot,
        }
        for field, (_, _, item) in SNB_BACKED.items():
            snb_v = _cube_value(cube_of[code], year, item, code)
            in_sample = [r[field] for r in members]
            sample_sum = math.nan if any(math.isnan(x) for x in in_sample) else float(sum(in_sample))
            rest = snb_v - sample_sum
            row[field] = rest
            status[field] = "missing" if math.isnan(rest) else "derived"
            grp_v = _cube_value(group_cube, year, item, code)
            flags = []
            if any(r["scope"] == "group" for r in members) and cube_of[code] is parent:
                flags.append("scope_mix")
            if rest < -RECONCILE_RTOL * abs(snb_v):
                flags.append("negative_rest")
            recon.append({
                "snb_category": code, "field": field, "basis": row["scope"], "snb_used": snb_v,
                "snb_parent": _cube_value(parent, year, item, code), "snb_group": grp_v,
                "sample_sum": sample_sum, "rest": rest,
                "group_minus_parent": grp_v - _cube_value(parent, year, item, code),
                "n_sample": len(members), "sample_labels": ",".join(r["label_public"] for r in members),
                "sample_scopes": ",".join(r["scope"] for r in members), "issues": ",".join(flags),
            })
        for field in BANK_ONLY:
            row[field], status[field] = math.nan, "missing"
        for field in NOT_PUBLISHED:
            row[field], status[field] = math.nan, "missing"
        m = row["mortgages"]
        region = None
        if code in room and not math.isnan(m):
            region = dict(room[code])
            if min(region.values()) < -RECONCILE_RTOL * abs(m):
                entry = next(e for e in recon if e["snb_category"] == code and e["field"] == "mortgages")
                entry["issues"] = ",".join(x for x in (entry["issues"], "negative_region") if x)
        row["mortgage_by_region"] = region
        status["mortgage_by_region"] = "missing" if region is None else "assumption"
        row.update({"irb_approach": None, "irb_share_mortgage": math.nan, "irb_share_corporate": math.nan,
                    "rwa_irb": math.nan, "provision_basis": None})
        status.update({f: "missing" for f in IRB_FIELDS})  # rest nodes: no RWA, no capital use (spec 2.2.4)
        row.update({f: math.nan for f in (*FLOOR_FIELDS, *REQUIREMENT_FIELDS)})
        row["capital_requirement_lower_bound"] = False
        status.update({f: "missing" for f in (*FLOOR_FIELDS, *REQUIREMENT_FIELDS)})
        row["field_status"] = status
        rows.append(row)

    for r in rows:
        r["imputed_fields"] = sorted(f for f in STATUS_FIELDS if r["field_status"][f] != "observed")
    table = pd.DataFrame([{c: r[c] for c in COLUMNS} for r in rows], columns=list(COLUMNS))

    cross: list[dict[str, Any]] = []
    for r in rows:
        uid = uid_of.get(r["bank_id"]) if r["node_type"] == "bank" else None
        if uid is None or r["scope"] != "group":
            continue
        for lb in sorted(listed.values(), key=lambda x: x.uid):
            if lb.parent_uid == uid and lb.uid != uid:
                cross.append({
                    "parent_label": r["label_public"], "parent_category": r["snb_category"],
                    "subsidiary_uid": lb.uid, "subsidiary_category": CODE_BY_GROUP[lb.group],
                    "other_category": CODE_BY_GROUP[lb.group] != r["snb_category"],
                })
    cross_df = pd.DataFrame(cross, columns=["parent_label", "parent_category", "subsidiary_uid",
                                            "subsidiary_category", "other_category"])
    home_df = pd.DataFrame(home, columns=["label", "canton", "mortgages", "home_alloc", "home_share",
                                          "capped"])
    ib_shares = domestic_shares(snb_dir / "babilpobgua.csv", snapshot.year)
    intragroup, ig_check, ig_missing = _intragroup_positions(extracts, verified, uid_of, listed, scope_uid)
    interbank: dict[str, InterbankMarginals] = {}
    interbank_error = None
    try:
        if ig_missing["parent_removed"]:
            raise ValueError("intragroup positions (ADR-0022) missing for "
                             + "; ".join(ig_missing["parent_removed"]))
        main = intragroup["parent_removed"]
        interbank = {m: interbank_marginals(table, ib_shares, method=m, intragroup=main)
                     for m in ("creditor_exact", "debtor_exact")}
        # the proportional placeholder (ADR-0018 4b) has no EXT, so no intragroup netting (ADR-0023)
        interbank["proportional"] = interbank_marginals(table, ib_shares, method="proportional")
    except ValueError as err:  # reported in the manifest and the report, never patched
        interbank, interbank_error = {}, str(err)
    variants: dict[str, InterbankMarginals] = {}
    variant_errors: dict[str, str] = {}
    for name, mode in (("intragroup_kept", "kept"), ("intragroup_group_removed", "group_removed")):
        try:
            if mode == "group_removed" and ig_missing["parent_removed"]:
                raise ValueError("parent-bank positions missing: " + "; ".join(ig_missing["parent_removed"]))
            variants[name] = interbank_marginals(table, ib_shares, method="creditor_exact",
                                                 intragroup=intragroup[mode])
        except ValueError as err:
            variant_errors[name] = str(err)
    return BankBuild(table, pd.DataFrame(recon), cross_df, share_year, home_df, dict(sorted(inputs.items())),
                     interbank, interbank_error, intragroup, ig_check, ig_missing, variants, variant_errors,
                     pd.DataFrame(irb_records), pd.DataFrame(check_rows), pd.DataFrame(recon_rows))


def build_bank_table(
    banks_dir: str | Path = DEFAULT_BANKS_DIR,
    snb_dir: str | Path = DEFAULT_SNB_DIR,
    snb_list: str | Path = DEFAULT_SNB_LIST,
) -> pd.DataFrame:
    """The ``bank`` table (CHF mn, decimals) built from the committed snapshot; see ``build``."""
    return build(banks_dir, snb_dir, snb_list).table


def _canonical(x: Any) -> Any:
    if isinstance(x, float):
        return None if math.isnan(x) else float(repr(x)) if math.isfinite(x) else str(x)
    if isinstance(x, dict):
        return {str(k): _canonical(v) for k, v in sorted(x.items())}
    if isinstance(x, list | tuple):
        return [_canonical(v) for v in x]
    if isinstance(x, date):
        return x.isoformat()
    return x


def table_digest(table: pd.DataFrame) -> str:
    """sha256 of a canonical JSON serialisation (column order, row order, NaN -> null)."""
    records = [{c: _canonical(rec[c]) for c in table.columns} for rec in table.to_dict(orient="records")]
    payload = json.dumps({"columns": list(table.columns), "rows": records}, sort_keys=True,
                         ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


REPORT_FIELDS = ("total_assets", "equity", "mortgages", "interbank_assets", "interbank_liabilities",
                 "customer_deposits")


def _fmt(x: float) -> str:
    if math.isnan(x):
        return "n/a"
    return "0" if abs(x) < 0.5 else f"{x:,.0f}".replace(",", "'")


def render_report(bb: BankBuild, manifest: dict[str, Any]) -> str:
    """Markdown reconciliation report (spec 7.3, G45). Anonymous labels only; numbers from ``bb``."""
    t = bb.table
    banks = t[t.node_type == "bank"]
    lines = [
        f"# Bank table reconciliation {manifest['snapshot_date']} (generated, do not edit)",
        "",
        f"Generated by `scripts/build_bank_table.py` at git `{manifest['git_hash']}`; table digest "
        f"`{manifest['table_digest'][:16]}`; inputs listed with sha256 in `manifest.json`. Spec "
        "`docs/03_DATA_SPEC.md` section 7, ADR-0014. CHF mn. Rest node = SNB parent-company cube "
        "(babilpobgua) minus the sample banks of the category; SNB group = consolidated cube (babilpobgka).",
        "",
        "## 1. Sample banks: scope",
        "",
        "| label | SNB category | scope | imputed fields |",
        "| --- | --- | --- | --- |",
    ]
    for _, r in banks.sort_values("label_public").iterrows():
        imputed = ", ".join(r.imputed_fields)
        lines.append(f"| {r.label_public} | {r.snb_category} | {r.scope} | {imputed} |")
    lines += ["", "## 2. Reconciliation per SNB category", "",
              "`scope_mix`: a group-scope bank is subtracted from a parent-company aggregate (G45). "
              "`negative_rest`: residual below zero, kept as is. `negative_region`: a canton of the rest "
              "node is negative. `basis`: the SNB aggregate the rest node is computed from (ADR-0083).",
              "",
              "| category | field | basis | SNB parent | SNB group | group - parent | sample | rest | n "
              "| issues |",
              "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    rec = bb.reconciliation
    for _, r in rec[rec.field.isin(REPORT_FIELDS)].iterrows():
        lines.append(
            f"| {r.snb_category} | {r.field} | {r.basis.removeprefix('snb_')} | {_fmt(r.snb_parent)} | "
            f"{_fmt(r.snb_group)} | "
            f"{_fmt(r.group_minus_parent)} | {_fmt(r.sample_sum)} | {_fmt(r.rest)} | {r.n_sample} | "
            f"{r['issues']} |")
    flagged = rec[rec["issues"].str.contains("negative")]
    lines += ["", "Negative residuals (all fields):", ""]
    if flagged.empty:
        lines.append("- none")
    for _, r in flagged.iterrows():
        lines.append(f"- {r.snb_category} {r.field}: rest {_fmt(r.rest)} ({r['issues']})")
    lines += ["", "## 3. SNB-listed banks consolidated by group-scope sample banks", "",
              "Their balance sheets are inside the sample bank's figures and also inside their own SNB "
              "category's aggregate: the parent's category rest is understated and the subsidiary's "
              "category rest overstated by their (unknown) size.", "",
              "| sample bank | its category | subsidiary category | other category |",
              "| --- | --- | --- | --- |"]
    for _, r in bb.cross_category.iterrows():
        lines.append(f"| {r.parent_label} | {r.parent_category} | {r.subsidiary_category} | "
                     f"{'yes' if r.other_category else 'no'} |")
    if bb.cross_category.empty:
        lines.append("| none | | | |")
    lines += ["", "## 4. Regional mortgages (ADR-0014 point 5, [ASSUMPTION])", "",
              f"Canton x category shares from babilhypisdpua {bb.mortgage_share_year} (latest year with "
              f"category values; snapshot year {manifest['snapshot_date'][:4]}). Cantonal banks: home "
              "canton first, capped at the cantonal-bank category's amount in that canton.", "",
              "| label | home canton | mortgages | in home canton | share | capped |",
              "| --- | --- | ---: | ---: | ---: | --- |"]
    for _, r in bb.home_canton.sort_values("label").iterrows():
        lines.append(f"| {r.label} | {r.canton} | {_fmt(r.mortgages)} | {_fmt(r.home_alloc)} | "
                     f"{r.home_share:.1%} | {'yes' if r.capped else 'no'} |")
    lines += ["", "## 5. Totals over all nodes vs SNB 'Banks in Switzerland' (A30)", "",
              "| field | all nodes | relative difference |", "| --- | ---: | ---: |"]
    for f, d in manifest["reconciliation_a30"].items():
        lines.append(f"| {f} | {_fmt(d['nodes'])} | {d['rel_diff']:.1e} |")
    lines += _interbank_section(bb)
    lines += _irb_section(bb)
    lines += _floor_section(bb)
    return "\n".join(lines) + "\n"


def _floor_section(bb: BankBuild) -> list[str]:
    """Report section 8: floors, requirements, cross-table checks, theta = 0 reconciliation (ADR-0057,
    ADR-0058, ADR-0060). Anonymous labels only; every number from the committed cells."""
    t = bb.table[bb.table.node_type == "bank"].sort_values("label_public")
    if "capital_requirement" not in t or t["capital_requirement"].isna().all():
        return []

    def f(x: Any, nd: int = 0) -> str:
        if x is None or (isinstance(x, float) and math.isnan(x)):
            return "n/a"
        return _fmt(float(x)) if nd == 0 else f"{float(x):.{nd}f}"

    lines = ["", "## 8. Floors, requirements and cross-table checks (ADR-0057, ADR-0058, ADR-0060)", "",
             "Book anchors of the IRB banks (CHF mn): pre-floor IRB RWA (CR6, or CMS2 a where the floor is "
             "shown outside the class rows) and the SA-BIZ recalculation (CMS2 b); corporate = F-IRB other "
             "corporate + F-IRB specialised lending (slotting excluded). A = KM1 4a + CMS2 (d - c), the "
             "output-floor base (SA banks: A = RWA). Requirement r = the full going-concern requirement as "
             "stated, else KM1 12e (lower bound); headroom = disclosed total capital ratio - r.", "",
             "| label | approach | P mortgage | S mortgage | P corporate | S corporate | OV1 5a | KM1 4a | "
             "A | f_OF applied | r | r lower bound | total capital ratio | headroom (pp) |",
             "| --- | --- " + "| ---: " * 9 + "| --- | ---: | ---: |"]
    for _, r in t.iterrows():
        head = r.total_capital_ratio - r.capital_requirement
        cells = [r.label_public, r.irb_approach, f(r.rwa_irb_mortgage_prefloor), f(r.rwa_sa_mortgage),
                 f(r.rwa_irb_corporate_prefloor), f(r.rwa_sa_corporate), f(r.sectoral_floor_adj),
                 f(r.rwa_pre_output_floor), f(r.rwa_sa_total), f(r.output_floor_applied, 3),
                 f(r.capital_requirement, 4), "yes" if r.capital_requirement_lower_bound else "no",
                 f(r.total_capital_ratio, 4), f(100 * head, 2)]
        lines.append("| " + " | ".join(str(x) for x in cells) + " |")
    ck = bb.floor_checks
    if not ck.empty:
        lines += ["", "Cross-table checks: C1-C5 fail the build beyond 2 CHF mn (two rounded cells); R1 is "
                  "reported only.", "", "| label | check | what | lhs | rhs | diff | passed |",
                  "| --- | --- | --- | ---: | ---: | ---: | --- |"]
        for _, c in ck.sort_values(["label", "check"]).iterrows():
            cells = [c.label, c.check, c.what, f(c.lhs, 1), f(c.rhs, 1), f(c["diff"], 1),
                     "yes" if c.passed else "NO (reported)"]
            lines.append("| " + " | ".join(str(x) for x in cells) + " |")
    rc = bb.floor_reconciliation
    if not rc.empty:
        lines += ["", "Theta = 0 reconciliation (ADR-0060 pt 4; reported, never substituted for the data): "
                  "the model floor adjustment max(0, f_m S_m - P_m) against OV1 5a (and against its mortgage "
                  "part where the bank discloses the class split), the rebuilt RWA max(KM1 4a - 5a + model "
                  "adjustment, f_OF A) against the reported RWA, and the factor f_m S_m / P_m by which the "
                  "mortgage IRB RWA must rise before the floor stops binding (ADR-0057 table).", "",
                  "| label | f_m | model adjustment | OV1 5a | diff | 5a mortgage part | diff to part | "
                  "rebuilt RWA | RWA | diff | rel. diff | pass-through factor |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for _, c in rc.sort_values(["label", "mortgage_floor"]).iterrows():
            cells = [c.label, f"{c.mortgage_floor:g}", f(c.model_floor_adj, 1), f(c.ov1_5a), f(c.adj_diff, 1),
                     f(c.ov1_5a_mortgage_part), f(c.adj_diff_mortgage_part, 1), f(c.rebuilt_rwa, 1), f(c.rwa),
                     f(c.rwa_diff, 1), f"{100 * c.rwa_rel_diff:.2f}%", f"{c.pass_through_factor:.3f}"]
            lines.append("| " + " | ".join(str(x) for x in cells) + " |")
    return lines


def _irb_section(bb: BankBuild) -> list[str]:
    """Report section 7: IRB coverage (ADR-0052 pt 9, ADR-0053 pt 2). Anonymous labels only."""
    t = bb.table[bb.table.node_type == "bank"].sort_values("label_public")
    lines = ["", "## 7. IRB coverage and provision basis (PD-bias channel, ADR-0052 pt 9, ADR-0053, "
             "ADR-0054)", "",
             "irb_share_<s> = IRB EAD (Pillar 3 CR6, after CRM and CCF) / on-balance book, clipped to [0, 1] "
             "[ASSUMPTION: EAD includes converted off-balance exposures, the book is on-balance]. "
             "`unknown` = no entity-level evidence, treated as standardised (share 0, status assumption). "
             "Provision basis `incurred` for every bank until the provisioning notes are read (G127).", "",
             "| label | approach | irb_share_mortgage | irb_share_corporate | rwa_irb | provision basis |",
             "| --- | --- | ---: | ---: | ---: | --- |"]
    for _, r in t.iterrows():
        lines.append(f"| {r.label_public} | {r.irb_approach} | {r.irb_share_mortgage:.4f} | "
                     f"{r.irb_share_corporate:.4f} | {_fmt(r.rwa_irb)} | {r.provision_basis} |")
    cov = bb.irb_coverage
    if not cov.empty:
        lines += ["", "Raw shares before clipping (IRB banks):", ""]
        for _, r in cov.sort_values("label").iterrows():
            lines.append(f"- {r.label}: mortgage {r.raw_share_mortgage:.4f}, "
                         f"corporate {r.raw_share_corporate:.4f}"
                         + (" (corporate clipped to 1: CR6 corporate EAD exceeds the corporate proxy book)"
                            if r.clipped_corporate else "")
                         + (" (mortgage clipped to 1)" if r.clipped_mortgage else ""))
    return lines


def _intragroup_lines(bb: BankBuild, m: InterbankMarginals) -> list[str]:
    """Report section 6.1 (ADR-0022 point 5): removed positions, SNB-list check, category values netted."""
    lines = ["", "### 6.1 Intragroup positions removed from the network (ADR-0022)", "",
             "SNB list (verzbankenkonzern, column 'UID of the highest group entity in Switzerland'): "
             "`parent` = another entity heads the bank's group in Switzerland, its category from column "
             "'Bank category of highest group entity'; `none` = the bank heads its own group; `no UID` = not "
             "in the list (reason in snb_list). Positions from the related-party note (extract fields, "
             "ADR-0023); n/a = not extracted. Main specification removes the parent positions only.", "",
             "| label | category | SNB list | parent category | parent due from | parent due to | "
             "subsidiary due from / to | affiliated due from / to |",
             "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |"]

    def amt(x: Any) -> str:
        return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else _fmt(float(x))

    for _, r in bb.intragroup_check.sort_values("label").iterrows():
        pc = r.parent_category if isinstance(r.parent_category, str) else ""
        lines.append(f"| {r.label} | {r.category} | {r.snb_list} | {pc} | {amt(r.parent_due_from)} | "
                     f"{amt(r.parent_due_to)} | {amt(r.subsidiary_due_from)} / {amt(r.subsidiary_due_to)} | "
                     f"{amt(r.affiliated_due_from)} / {amt(r.affiliated_due_to)} |")
    net = (m.share_source or {}).get("intragroup_netting")
    if not net:
        return lines + ["", "No position removed."]
    before = net["before"]
    cats = sorted(set(net["claims_removed"]) | set(net["liabilities_removed"]))
    after = (m.share_source or {})["categories"]
    lines += ["", "Category values netted (bank side in its category, mirror side in the parent's category; "
              "[ASSUMPTION] the positions are domestic). CHF mn.", "",
              "| category | FBA domestic before | removed | after | FBA total after | VBA domestic before | "
              "removed | after | VBA total after |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for c in [*cats, ALL_BANKS]:
        ra = net["claims_removed"].get(c, 0.0) if c != ALL_BANKS else sum(net["claims_removed"].values())
        rl = (net["liabilities_removed"].get(c, 0.0) if c != ALL_BANKS
              else sum(net["liabilities_removed"].values()))
        lines.append(f"| {c} | {_fmt(before['claims_domestic'][c])} | {_fmt(ra)} | "
                     f"{_fmt(after[c]['claims_domestic'])} | {_fmt(after[c]['claims_total'])} | "
                     f"{_fmt(before['liabilities_domestic'][c])} | {_fmt(rl)} | "
                     f"{_fmt(after[c]['liabilities_domestic'])} | {_fmt(after[c]['liabilities_total'])} |")
    return lines


def _interbank_section(bb: BankBuild) -> list[str]:
    """Report section 6 (ADR-0018 point 5, ADR-0022 point 5): intragroup netting, shares, T_A, T_L, EXT."""
    head = ["", "## 6. Interbank network marginals (ADR-0018, ADR-0022)"]
    if bb.interbank_error is not None or "creditor_exact" not in bb.interbank:
        return head + ["", f"Not built: {bb.interbank_error}"] + _robustness_lines(bb)
    m = bb.interbank["creditor_exact"]
    src = m.share_source or {}
    cats = src.get("categories", {})
    lines = head + _intragroup_lines(bb, m)
    lines += ["", "### 6.2 Domestic shares and network volume", "",
              f"Domestic shares per SNB category from {src.get('source')} {src.get('year')} "
              "(INLANDAUSLAND I / T; FBA = due from banks, VBA = due to banks), after the intragroup netting "
              "of 6.1 [ASSUMPTION: one share per category]. Main method `creditor_exact`: the network "
              "volume T_A = sum of domestic claims; each node owes l_i x T_A / T_L inside the network and "
              "the rest of its domestic liabilities, all foreign liabilities to banks and the removed "
              "intragroup liabilities to the external creditor EXT; removed intragroup claims stay external "
              "assets at book. No balance-sheet number changes.", "",
              "| category | FBA domestic | FBA total | claims share | VBA domestic | VBA total | "
              "liabilities share |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for code, v in cats.items():
        lines.append(f"| {code} | {_fmt(v['claims_domestic'])} | {_fmt(v['claims_total'])} | "
                     f"{v['claims_share']:.4f} | {_fmt(v['liabilities_domestic'])} | "
                     f"{_fmt(v['liabilities_total'])} | {v['liabilities_share']:.4f} |")
    ext_total = _fmt(float(m.ext_liabilities.sum()))
    vol = float(m.assets.sum())
    top_a, top_l = float(m.assets.max()) / vol, float(m.liabilities.max()) / vol
    lines += ["", f"T_A (domestic claims, all nodes) = {_fmt(m.total_claims_domestic)}; T_L (domestic "
              f"liabilities, all nodes) = {_fmt(m.total_liabilities_domestic)}; in-network share of domestic "
              f"liabilities T_A / T_L = {m.factor:.4f}; owed to EXT in total = {ext_total}. Largest node "
              f"share of the network volume: claims {top_a:.3f}, liabilities {top_l:.3f}.",
              "", "| label | reported due from banks | intragroup claims | network claims | foreign claims | "
              "reported due to banks | intragroup liabilities | network liabilities | EXT domestic | "
              "EXT foreign | EXT total |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    assert m.reported_assets is not None and m.reported_liabilities is not None
    assert m.foreign_assets is not None and m.foreign_liabilities is not None and m.ext_domestic is not None
    zero = np.zeros(len(m.labels))
    ig_a = m.intragroup_assets if m.intragroup_assets is not None else zero
    ig_l = m.intragroup_liabilities if m.intragroup_liabilities is not None else zero
    ext = m.ext_liabilities
    for i in sorted(range(len(m.labels)), key=lambda k: m.labels[k]):
        lines.append(f"| {m.labels[i]} | {_fmt(m.reported_assets[i])} | {_fmt(ig_a[i])} | "
                     f"{_fmt(m.assets[i])} | {_fmt(m.foreign_assets[i])} | "
                     f"{_fmt(m.reported_liabilities[i])} | {_fmt(ig_l[i])} | "
                     f"{_fmt(m.liabilities[i])} | {_fmt(m.ext_domestic[i])} | "
                     f"{_fmt(m.foreign_liabilities[i])} | {_fmt(ext[i])} |")
    return lines + _robustness_lines(bb)


def _robustness_lines(bb: BankBuild) -> list[str]:
    lines = ["", "### 6.3 Robustness (ADR-0018 point 4, ADR-0022 point 4)", "",
             "Network volume, factor and total owed to EXT. Main intragroup treatment (parent positions "
             "removed) for creditor_exact and debtor_exact; `proportional` is the old placeholder without "
             "EXT and without netting (ADR-0023). `intragroup_kept` = (a), PR #9 behaviour; "
             "`intragroup_group_removed` = (b), subsidiary and affiliated positions also removed.", "",
             "| row | network volume | factor | EXT total |", "| --- | ---: | ---: | ---: |"]
    for name, mm in [*bb.interbank.items(), *bb.interbank_variants.items()]:
        lines.append(f"| {name} | {_fmt(float(mm.assets.sum()))} | {mm.factor:.4f} | "
                     f"{_fmt(float(mm.ext_liabilities.sum()))} |")
    for name in bb.interbank_variant_errors:
        lines.append(f"| {name} | not built | | |")
    if bb.interbank_variant_errors:
        lines += [""] + [f"- {name} not built: {err}" for name, err in bb.interbank_variant_errors.items()]
    missing = bb.intragroup_missing.get("group_removed", [])
    if missing and "intragroup_group_removed" not in bb.interbank_variant_errors:
        lines += ["", "Positions not extracted (not removed in (b)): " + ", ".join(missing) + "."]
    return lines


def write_outputs(
    bb: BankBuild, out_dir: str | Path, report_path: str | Path, git_hash: str
) -> dict[str, Any]:
    """Write bank.parquet, reconciliation.csv, manifest.json and the Markdown report; return the manifest."""
    out_dir, report_path = Path(out_dir), Path(report_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    t = bb.table
    snapshot = str(t.snapshot_date.iloc[0])
    a30 = {}
    for f in SNB_BACKED:
        nodes = float(t[f].sum())
        snb = float(bb.reconciliation.loc[bb.reconciliation.field == f, "snb_used"].sum())  # ADR-0083
        a30[f] = {"nodes": nodes, "snb": snb, "rel_diff": abs(nodes - snb) / abs(snb) if snb else 0.0}
    manifest: dict[str, Any] = {
        "table": "bank", "spec": "docs/03_DATA_SPEC.md section 7", "adr": "ADR-0014",
        "git_hash": git_hash, "snapshot_date": snapshot, "units": "CHF mn; ratios as decimals",
        "rows": len(t), "table_digest": table_digest(t), "mortgage_share_year": bb.mortgage_share_year,
        "reconcile_rtol": RECONCILE_RTOL, "reconciliation_a30": a30, "inputs": bb.inputs,
        "interbank": {name: m.provenance() for name, m in bb.interbank.items()},
        "interbank_error": bb.interbank_error,
        "intragroup": {
            "adr": "ADR-0022, ADR-0023", "main_mode": "parent_removed",
            "positions": {mode: [asdict(p) for p in pos] for mode, pos in bb.intragroup.items()},
            "snb_list_check": [{k: _canonical(v) for k, v in r.items()}
                               for r in bb.intragroup_check.to_dict(orient="records")],
            "missing": bb.intragroup_missing,
            "variants": {name: m.provenance() for name, m in bb.interbank_variants.items()},
            "variant_errors": bb.interbank_variant_errors,
        },
    }
    t.to_parquet(out_dir / "bank.parquet", index=False)
    bb.reconciliation.to_csv(out_dir / "reconciliation.csv", index=False)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n",
                                           encoding="utf-8")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_report(bb, manifest), encoding="utf-8")
    return manifest


__all__ = ["BankBuild", "BuildError", "ExtractError", "SnbError", "build", "build_bank_table",
           "label_public", "render_report", "table_digest", "write_outputs", "COLUMNS", "STATUSES",
           "RECONCILE_RTOL"]
