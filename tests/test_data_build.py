"""data.build: bank table schema, units, rest-of-system reconciliation, determinism (ADR-0014)."""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
from pathlib import Path

import pandas as pd
import pytest
import yaml

from financeos.data import build as B
from financeos.data.bank_extracts import CELL_UNITS, FIELDS, load_extract, load_verified, parse_cell
from financeos.data.snb import SNB_CATEGORIES, SnbError, load_bank_list, load_cube

ROOT = Path(__file__).resolve().parents[1]
BANKS = ROOT / "data" / "external" / "banks" / "2025"
SNB = ROOT / "data" / "external" / "snb" / "2026-10-03"
SNB_LIST = ROOT / "data" / "external" / "banks" / "snb_list_2025.yaml"
CODES = [c for c, _, _ in SNB_CATEGORIES]


@pytest.fixture(scope="module")
def built(banks_dir: Path) -> B.BankBuild:
    return B.build(banks_dir, SNB, SNB_LIST)  # banks_dir: tests/conftest.py (ADR-0023)


@pytest.fixture(scope="module")
def parent_2025() -> dict[tuple[str, ...], float]:
    return load_cube(SNB / "babilpobgua.csv")


# ---------- schema ----------

def test_schema_columns_and_rows(built: B.BankBuild) -> None:
    t = built.table
    assert tuple(t.columns) == B.COLUMNS
    v1 = yaml.safe_load(B.sample_path(B.DEFAULT_SAMPLE).read_text())["banks"]
    assert sorted(t.loc[t.node_type == "bank", "bank_id"]) == sorted(v1) and len(v1) == 10  # ADR-0081
    assert list(t.loc[t.node_type == "rest_of_system", "snb_category"]) == CODES
    assert list(t.loc[t.node_type == "bank", "bank_id"]) == sorted(t.loc[t.node_type == "bank", "bank_id"])
    for f in B.VALUE_FIELDS:
        assert t[f].dtype == "float64", f
    assert set(t.scope) <= {"group", "parent", "snb_parent_aggregate", "snb_group_aggregate"}
    assert t.snapshot_date.astype(str).unique().tolist() == ["2025-12-31"]


def test_field_status_and_imputed_fields(built: B.BankBuild) -> None:
    for _, r in built.table.iterrows():
        assert set(r.field_status) == set(B.STATUS_FIELDS)
        assert set(r.field_status.values()) <= set(B.STATUSES)
        assert r.imputed_fields == sorted(f for f, s in r.field_status.items() if s != "observed")
        for f in B.VALUE_FIELDS:
            assert math.isnan(r[f]) == (r.field_status[f] == "missing"), (r.bank_id, f)
        assert (r.mortgage_by_region is None) == (r.field_status["mortgage_by_region"] == "missing")
    banks = built.table[built.table.node_type == "bank"]
    for _, r in banks.iterrows():
        assert r.field_status["corporate_loans"] == "proxy"
        assert r.field_status["securities"] == "proxy"
        assert r.field_status["deposits_retail"] == r.field_status["deposits_wholesale"] == "missing"
        assert r.field_status["mortgage_by_region"] == "assumption"


def test_bank_values_come_from_verified_extracts(built: B.BankBuild, banks_dir: Path) -> None:
    verified = load_verified(banks_dir)
    banks = built.table[built.table.node_type == "bank"].set_index("bank_id")
    for b in banks.index:
        vals = verified[b]
        for field, (src, _, _) in B.SNB_BACKED.items():
            assert banks.loc[b, field] == vals[src], (b, field)
        for field, src in B.BANK_ONLY.items():
            assert banks.loc[b, field] == vals[src], (b, field)
    # ADR-0012 point 7: interbank = due from/to banks, repo excluded
    assert banks.loc["zkb", "interbank_assets"] == 2525.0
    assert banks.loc["zkb", "interbank_liabilities"] == 31784.0


# ---------- anonymity (Hard Rule 6) ----------

def test_anonymous_labels(built: B.BankBuild) -> None:
    t = built.table
    assert t.label_public.is_unique
    banks = t[t.node_type == "bank"]
    assert all(re.fullmatch(r"B-[0-9A-F]{4}", x) for x in banks.label_public)
    assert all(re.fullmatch(r"ROS-[A-Z]\d{2}", x) for x in t[t.node_type == "rest_of_system"].label_public)
    names = [load_extract(p).name.lower() for p in BANKS.glob("*.yaml")]
    for label in t.label_public:
        assert not any(tok in label.lower() for n in names for tok in n.split() if len(tok) > 3)
    assert B.label_public("zkb") == B.label_public("zkb") != B.label_public("bcv")


# ---------- rest of system reconciles with SNB ----------

def test_totals_over_all_nodes_equal_snb_a30(built: B.BankBuild, parent_2025: dict) -> None:
    t = built.table
    for field, (_, _, item) in B.SNB_BACKED.items():
        expected = B._cube_value(parent_2025, "2025", item, "A30")
        assert math.isfinite(expected)
        assert t[field].sum() == pytest.approx(expected, rel=B.RECONCILE_RTOL), field


def test_per_category_rest_equals_snb_minus_sample(built: B.BankBuild, parent_2025: dict) -> None:
    t = built.table
    for code in CODES:
        nodes = t[t.snb_category == code]
        for field, (_, _, item) in B.SNB_BACKED.items():
            snb = B._cube_value(parent_2025, "2025", item, code)
            assert nodes[field].sum() == pytest.approx(snb, rel=B.RECONCILE_RTOL, abs=1e-6), (code, field)


def test_snb_total_assets_cross_check_with_structural_cube(parent_2025: dict) -> None:
    # Unit check: babilpobgua (CHF mn) total assets equals bastrbwa "Balance sheet total" for all banks.
    structural = load_cube(SNB / "bastrbwa.csv")
    assert parent_2025[("2025", "TOT", "T", "A30")] == pytest.approx(structural[("2025", "D0_1", "D1_0")])


def test_reconciliation_report_shows_consolidation_mismatch(built: B.BankBuild) -> None:
    r = built.reconciliation
    assert len(r) == len(CODES) * len(B.SNB_BACKED)
    g10 = r[(r.snb_category == "G10") & (r.field == "total_assets")].iloc[0]
    assert "scope_mix" in g10["issues"]  # group-scope cantonal banks minus parent-company aggregate
    assert g10["group_minus_parent"] == pytest.approx(g10["snb_group"] - g10["snb_parent"])
    neg = r[r["issues"].str.contains("negative_rest")]
    for _, row in neg.iterrows():
        assert row["rest"] < 0  # kept and flagged, never clipped
    # Group-scope cantonal banks that consolidate SNB-listed banks of other categories are listed.
    labels = built.table.set_index("bank_id").label_public
    other = built.cross_category[built.cross_category.other_category]
    assert {labels["bkb"], labels["bcv"]} <= set(other.parent_label)


# ---------- regional mortgages (ADR-0014 point 5) ----------

def test_mortgage_by_region_sums_and_is_non_negative(built: B.BankBuild) -> None:
    for _, r in built.table.iterrows():
        if r.mortgage_by_region is None:
            assert r.snb_category in ("A10", "G70")
            continue
        assert len(r.mortgage_by_region) == 26
        assert sum(r.mortgage_by_region.values()) == pytest.approx(r.mortgages, rel=1e-9, abs=1e-6)
        assert min(r.mortgage_by_region.values()) >= -1e-6 * max(1.0, r.mortgages), r.label_public


def test_cantonal_banks_home_canton_from_snb_list(built: B.BankBuild) -> None:
    match = yaml.safe_load(SNB_LIST.read_text(encoding="utf-8"))
    listed = load_bank_list(SNB / "verzbankenkonzern.en.xlsx", match["sheet"])
    banks = built.table[(built.table.node_type == "bank") & (built.table.group == "cantonal")]
    home = built.home_canton.set_index("label")
    for _, r in banks.iterrows():
        canton = listed[match["banks"][r.bank_id]["uid"]].canton
        assert home.loc[r.label_public, "canton"] == canton
        region = r.mortgage_by_region
        assert max(region, key=lambda k: region[k]) == canton or bool(home.loc[r.label_public, "capped"])
    assert built.mortgage_share_year == 2022  # latest year with canton x category values in this snapshot


def test_allocate_cantonal_is_order_independent_and_conserving() -> None:
    share = {"AA": 0.5, "BB": 0.3, "CC": 0.2}
    banks = {"x": (70.0, "AA"), "y": (40.0, "BB")}
    room1 = {k: 100.0 * s for k, s in share.items()}
    room2 = dict(room1)
    a = B._allocate_cantonal(banks, room1, share)
    b = B._allocate_cantonal(dict(reversed(list(banks.items()))), room2, share)
    assert a == b and room1 == room2
    assert a["x"]["AA"] == 50.0 and a["y"]["BB"] == 30.0  # capped at the category's room
    for bank, (m, _) in banks.items():
        assert sum(a[bank].values()) == pytest.approx(m)
    assert sum(room1.values()) == pytest.approx(100.0 - 110.0)


# ---------- determinism ----------

def test_deterministic_output(built: B.BankBuild, banks_dir: Path) -> None:
    again = B.build(banks_dir, SNB, SNB_LIST)
    pd.testing.assert_frame_equal(built.table, again.table)
    pd.testing.assert_frame_equal(built.reconciliation, again.reconciliation)
    assert B.table_digest(built.table) == B.table_digest(again.table)
    assert built.inputs == again.inputs
    changed = built.table.copy()
    changed.loc[0, "total_assets"] += 1.0
    assert B.table_digest(changed) != B.table_digest(built.table)


# ---------- input guards, unit conversion on a synthetic bank ----------

def test_changed_snb_file_is_rejected(tmp_path: Path) -> None:
    snb = tmp_path / "snb"
    shutil.copytree(SNB, snb)
    with (snb / "bastrbwa.csv").open("a", encoding="utf-8") as fh:
        fh.write("\n")
    with pytest.raises(SnbError, match="sha256"):
        B.build(BANKS, snb, SNB_LIST)


SHA = "0" * 64


def _write_bank(directory: Path, bank_id: str, category: str, total_assets_cell: str, unit: str,
                status_override: dict[str, str] | None = None) -> None:
    fields: dict[str, object] = {n: {"value": None, "reason": "not published"} for n in FIELDS}
    value = parse_cell(total_assets_cell) * CELL_UNITS[unit]
    fields["total_assets"] = {"value": value, "doc": "ar", "page": 1, "label": "Total",
                              "cell": total_assets_cell, "cell_unit": unit}
    fields["cet1_ratio"] = {"value": 0.1494, "doc": "ar", "page": 2, "label": "CET1", "cell": "14.94%",
                            "cell_unit": "%"}
    fields["mortgage_loans"] = {"value": 1.5, "doc": "ar", "page": 1, "label": "Hyp", "cell": "1'500",
                                "cell_unit": "CHF 1000"}
    data = {
        "bank_id": bank_id, "name": "Synthetic", "category": category, "snapshot_date": "2025-12-31",
        "consolidation": "parent",
        "documents": {"ar": {"title": "AR", "url": "https://example.org/ar.pdf", "sha256": SHA,
                             "retrieved": "2026-10-03"}},
        "fields": fields,
    }
    path = directory / f"{bank_id}.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False).replace("'2025-12-31'", "2025-12-31"),
                    encoding="utf-8")
    report_path = directory / "verification.json"
    report = json.loads(report_path.read_text()) if report_path.exists() else {"banks": {}}
    statuses = {n: "pass" for n in ("total_assets", "cet1_ratio", "mortgage_loans")}
    statuses.update(status_override or {})
    report["banks"][bank_id] = {"yaml_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                "fields": statuses}
    report_path.write_text(json.dumps(report), encoding="utf-8")


def _snb_list(tmp_path: Path, banks: dict[str, dict[str, str]]) -> Path:
    path = tmp_path / "snb_list.yaml"
    path.write_text(yaml.safe_dump({"sheet": "2025_Banks_group_entities", "banks": banks}), encoding="utf-8")
    return path


def test_unit_conversion_and_unverified_fields(tmp_path: Path) -> None:
    banks = tmp_path / "banks"
    banks.mkdir()
    # Synthetic bank mapped to an existing SNB-list entry (cantonal, ZH) only to satisfy the list check.
    _write_bank(banks, "synth", "cantonal", "212'345'612", "CHF 1000", {"mortgage_loans": "fail"})
    lst = _snb_list(tmp_path, {"synth": {"uid": "CHE-108.954.607", "snb_name": "Zürcher Kantonalbank"}})
    out = B.build(banks, SNB, lst, sample=None)  # every extract of the directory (ADR-0081)
    row = out.table.set_index("bank_id").loc["synth"]
    assert row.total_assets == pytest.approx(212345.612)  # CHF 1000 -> CHF mn
    assert row.cet1_ratio == pytest.approx(0.1494)  # % -> decimal
    assert math.isnan(row.mortgages) and row.field_status["mortgages"] == "missing"  # failed check: unused
    assert row.mortgage_by_region is None
    rest = out.table.set_index("bank_id").loc["rest_cantonal"]
    assert math.isnan(rest.mortgages)  # never a partial subtraction
    assert math.isnan(rest.equity)  # synthetic bank has no equity
    assert not math.isnan(rest.total_assets)
    # synthetic bank without interbank values: marginals not built, reason recorded (ADR-0018 point 5)
    assert out.interbank == {} and out.interbank_error and "missing" in out.interbank_error
    assert "Not built" in B.render_report(out, {"snapshot_date": "2025-12-31", "git_hash": "x",
                                                "table_digest": "0" * 16, "reconciliation_a30": {}})


def test_snb_list_category_mismatch_is_rejected(tmp_path: Path) -> None:
    banks = tmp_path / "banks"
    banks.mkdir()
    _write_bank(banks, "synth", "big", "1'000", "CHF mn")
    lst = _snb_list(tmp_path, {"synth": {"uid": "CHE-108.954.607", "snb_name": "Zürcher Kantonalbank"}})
    with pytest.raises(B.BuildError, match="SNB list"):
        B.build(banks, SNB, lst, sample=None)


def test_write_outputs_round_trip(built: B.BankBuild, tmp_path: Path) -> None:
    manifest = B.write_outputs(built, tmp_path / "out", tmp_path / "report.md", "test")
    back = pd.read_parquet(tmp_path / "out" / "bank.parquet")
    assert list(back.columns) == list(B.COLUMNS) and len(back) == len(built.table)
    assert back.total_assets.sum() == pytest.approx(built.table.total_assets.sum())
    saved = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert saved["table_digest"] == B.table_digest(built.table) == manifest["table_digest"]
    assert all(d["rel_diff"] <= B.RECONCILE_RTOL for d in saved["reconciliation_a30"].values())
    report = (tmp_path / "report.md").read_text()
    names = [load_extract(p).name for p in BANKS.glob("*.yaml")]
    assert not any(n in report for n in names)  # labels only (Hard Rule 6)
    # ADR-0018 point 5: shares, T_A, T_L and EXT per node in the manifest and the report
    ib = saved["interbank"]
    assert set(ib) == {"creditor_exact", "debtor_exact", "proportional"} and saved["interbank_error"] is None
    main = ib["creditor_exact"]
    assert main["total_claims_domestic_T_A"] < main["total_liabilities_domestic_T_L"]
    assert set(main["nodes"]["ext_liabilities"]) == set(built.table.label_public)
    assert set(main["category_shares"]["categories"]) == {*CODES, "A30"}
    assert "## 6. Interbank network marginals (ADR-0018, ADR-0022)" in report and "EXT total" in report
    assert "### 6.1 Intragroup positions removed" in report and "intragroup_group_removed" in report
    ig = saved["intragroup"]
    assert ig["main_mode"] == "parent_removed" and len(ig["positions"]["parent_removed"]) == 1
    assert set(ig["variants"]) == {"intragroup_kept"}
    assert "negative" in ig["variant_errors"]["intragroup_group_removed"]
    B.write_outputs(built, tmp_path / "out2", tmp_path / "report2.md", "test")
    assert (tmp_path / "report.md").read_bytes() == (tmp_path / "report2.md").read_bytes()


# ---------- interbank marginals for network reconstruction (ADR-0016) ----------

def test_bank_table_feeds_network_reconstruction(built: B.BankBuild) -> None:
    import numpy as np

    from financeos.network.reconstruct import (
        ensemble,
        interbank_marginals,
        maximum_entropy,
        minimum_density,
        n_links,
    )

    from financeos.data.snb import domestic_shares

    shares = domestic_shares(SNB / "babilpobgua.csv", 2025)
    m = interbank_marginals(built.table, shares)
    assert m.labels == tuple(built.table.label_public)
    # ADR-0018 facts: the nodes add up to the SNB domestic values of all banks (A30), CHF mn
    assert m.total_claims_domestic == pytest.approx(shares.claims_domestic["A30"], rel=1e-9)
    assert m.total_liabilities_domestic == pytest.approx(shares.liabilities_domestic["A30"], rel=1e-9)
    assert m.factor == pytest.approx(m.total_claims_domestic / m.total_liabilities_domestic)
    old = interbank_marginals(built.table, method="proportional")
    t = built.table
    assert old.factor == pytest.approx(t.interbank_assets.sum() / t.interbank_liabilities.sum())
    lo, hi = minimum_density(m.assets, m.liabilities), maximum_entropy(m.assets, m.liabilities)
    for X in [lo, hi, *ensemble(m.assets, m.liabilities, n_draws=3, seed=0)]:
        assert np.allclose(X.sum(1), m.assets, rtol=1e-8) and np.allclose(X.sum(0), m.liabilities, rtol=1e-8)
        assert np.all(np.diag(X) == 0) and np.all(X >= 0)
        assert n_links(lo) <= n_links(X) <= n_links(hi)
    # zero-volume rest node (ROS-G25, G50) stays isolated
    empty = [i for i, lab in enumerate(m.labels) if m.assets[i] == 0 and m.liabilities[i] == 0]
    assert all(np.all(lo[i] == 0) and np.all(lo[:, i] == 0) for i in empty)


# ---------- IRB coverage (PD-bias channel; ADR-0052 pt 9, ADR-0053 pt 2, ADR-0054) ----------

IRB_FILE = ROOT / "data" / "external" / "banks" / "irb_coverage_2025.yaml"


def test_irb_fields_from_the_coverage_file(built: B.BankBuild) -> None:
    """irb: share = clip(CR6 IRB EAD / book, 0, 1) derived, rwa_irb observed; sa_only: 0 derived; unknown: 0
    assumption (standardised); rest nodes missing; provision basis incurred (G127)."""
    cov = yaml.safe_load(IRB_FILE.read_text())["banks"]
    t = built.table
    for _, r in t.iterrows():
        st = r.field_status
        if r.node_type != "bank":
            assert pd.isna(r.irb_approach) and pd.isna(r.provision_basis)
            assert all(st[f] == "missing" for f in B.IRB_FIELDS)
            assert math.isnan(r.irb_share_mortgage) and math.isnan(r.rwa_irb)
            continue
        e = cov[r.bank_id]
        assert r.irb_approach == e["approach"]
        assert r.provision_basis == "incurred" and st["provision_basis"] == "assumption"
        if e["approach"] == "irb":
            for seg, book in (("mortgage", r.mortgages), ("corporate", r.corporate_loans)):
                want = min(max(e[f"irb_ead_{seg}"]["value"] / book, 0.0), 1.0)
                assert r[f"irb_share_{seg}"] == want and st[f"irb_share_{seg}"] == "derived"
            assert r.rwa_irb == e["rwa_irb"]["value"] and st["rwa_irb"] == "observed"
            assert 0 < r.rwa_irb < r.rwa
        else:
            assert r.irb_share_mortgage == r.irb_share_corporate == 0.0
            kind = "derived" if e["approach"] == "sa_only" else "assumption"
            assert st["irb_share_mortgage"] == st["irb_share_corporate"] == kind
            assert (r.rwa_irb == 0.0) if kind == "derived" else math.isnan(r.rwa_irb)
    approaches = t.loc[t.node_type == "bank", "irb_approach"].value_counts().to_dict()
    assert approaches == {"sa_only": 6, "irb": 3, "unknown": 1}  # ADR-0053 pt 2
    assert set(built.irb_coverage.label) == set(t.loc[t.irb_approach == "irb", "label_public"])
    assert any(built.irb_coverage.clipped_corporate)  # CR6 corporate EAD > corporate proxy book (reported)
    assert f"banks/{IRB_FILE.name}" in built.inputs
    assert "## 7. IRB coverage" in B.render_report(built, {"snapshot_date": "2025-12-31", "git_hash": "x",
                                                           "table_digest": "0" * 16,
                                                           "reconciliation_a30": {}})


def test_irb_file_is_checked(tmp_path: Path, banks_dir: Path) -> None:
    """A stated total RWA that differs from the extract, a missing approach, an IRB bank without EAD or an
    explicit missing file are refused."""
    data = yaml.safe_load(IRB_FILE.read_text())
    bad = json.loads(json.dumps(data))
    bad["banks"]["bcv"]["rwa_total"]["value"] = 1.0
    (tmp_path / "a.yaml").write_text(yaml.safe_dump(bad))
    with pytest.raises(B.BuildError, match="rwa_total"):
        B.build(banks_dir, SNB, SNB_LIST, irb_coverage=tmp_path / "a.yaml")
    bad = json.loads(json.dumps(data))
    del bad["banks"]["lukb"]
    (tmp_path / "b.yaml").write_text(yaml.safe_dump(bad))
    with pytest.raises(B.BuildError, match="lukb"):
        B.build(banks_dir, SNB, SNB_LIST, irb_coverage=tmp_path / "b.yaml")
    bad = json.loads(json.dumps(data))
    del bad["banks"]["zkb"]["irb_ead_corporate"]
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(bad))
    with pytest.raises(B.BuildError, match="irb_ead_corporate"):
        B.build(banks_dir, SNB, SNB_LIST, irb_coverage=tmp_path / "c.yaml")
    with pytest.raises(B.BuildError, match="not found"):
        B.build(banks_dir, SNB, SNB_LIST, irb_coverage=tmp_path / "missing.yaml")


def test_without_coverage_file_every_bank_is_standardised(tmp_path: Path, banks_dir: Path) -> None:
    banks = tmp_path / "2025"
    shutil.copytree(banks_dir, banks)
    t = B.build(banks, SNB, SNB_LIST).table
    b = t[t.node_type == "bank"]
    assert (b.irb_approach == "unknown").all() and (b.irb_share_mortgage == 0.0).all()
    assert all(r["irb_share_corporate"] == "assumption" for r in b.field_status)


# --- floors and requirements (ADR-0057, ADR-0058, ADR-0060) -------------------------------------------------

FLOOR_FILE = ROOT / "data" / "external" / "banks" / "irb_floor_2025.yaml"
REQ_FILE = ROOT / "data" / "external" / "banks" / "capital_requirements_2025.yaml"


def test_floor_and_requirement_fields(built: B.BankBuild) -> None:
    """ADR-0060 pt 1: book anchors from CR6 / CMS2 (observed cells, derived sums), OV1 5a, KM1 4a, the
    output-floor base, the applied output floor, and the requirement with its lower-bound flag; SA banks:
    base = RWA; rest nodes missing."""
    fl = yaml.safe_load(FLOOR_FILE.read_text())["banks"]
    t = built.table
    for _, r in t.iterrows():
        st = r.field_status
        if r.node_type != "bank":
            assert all(st[f] == "missing" for f in (*B.FLOOR_FIELDS, *B.REQUIREMENT_FIELDS))
            continue
        if r.irb_approach == "irb":
            e = fl[r.bank_id]
            mort = e["cr6_rwa_mortgage"]["value"] if "cr6_rwa_mortgage" in e else e["cms2_mortgage"]["a"]
            assert r.rwa_irb_mortgage_prefloor == mort and st["rwa_irb_mortgage_prefloor"] == "observed"
            assert r.rwa_sa_mortgage == e["cms2_mortgage"]["b"]
            assert r.sectoral_floor_adj == e["ov1_sectoral_floor_adjustment"]["value"]
            tot = e["cms2_total"]
            assert r.rwa_sa_total == r.rwa_pre_output_floor + tot["d"] - tot["c"]
            assert st["rwa_sa_total"] == "derived"
            assert 0.7 <= r.output_floor_applied <= 0.8
            # pre-floor books below the OV1 IRB lines, floor binding on mortgages at 60% (ADR-0057)
            assert r.rwa_irb_mortgage_prefloor + r.rwa_irb_corporate_prefloor <= r.rwa_irb + 2
            assert r.rwa_irb_mortgage_prefloor < 0.6 * r.rwa_sa_mortgage
        elif r.irb_approach == "sa_only":
            assert r.rwa_sa_total == r.rwa and math.isnan(r.rwa_irb_mortgage_prefloor)
    req = t.set_index("bank_id")
    want = {"bcv": (0.14, False), "zkb": (0.1384, False), "raiffeisen": (0.14602, False),
            "ubs_ch": (0.1526, False), "bekb": (0.1346, True), "bkb": (0.131, True), "lukb": (0.1321, True),
            "migros": (0.1373, True), "sgkb": (0.133, True)}
    for b, (r_i, lb) in want.items():  # ADR-0058 pt 1 values
        assert req.loc[b, "capital_requirement"] == pytest.approx(r_i, abs=1e-12)
        assert bool(req.loc[b, "capital_requirement_lower_bound"]) is lb
    assert math.isnan(req.loc["postfinance", "capital_requirement"])
    assert req.loc["postfinance", "field_status"]["capital_requirement"] == "missing"
    for k in (FLOOR_FILE.name, REQ_FILE.name):
        assert f"banks/{k}" in built.inputs


def test_cross_table_checks_pass_and_are_reported(built: B.BankBuild) -> None:
    ck = built.floor_checks
    hard = ck[ck.hard]
    assert hard.passed.all()
    irb = set(built.table.loc[built.table.irb_approach == "irb", "label_public"])
    for c in ("C1", "C2", "C4"):
        assert set(hard.loc[hard.check == c, "label"]) == irb
    assert (hard.check == "C3").sum() == 1  # only one bank discloses both CR6 and CMS2 class rows
    assert (hard.check == "C5").sum() == 10
    rep = B.render_report(built, {"snapshot_date": "2025-12-31", "git_hash": "x", "table_digest": "0" * 16,
                                  "reconciliation_a30": {}})
    assert "## 8. Floors, requirements" in rep and "Theta = 0 reconciliation" in rep


def test_pass_through_factor_table_of_adr_0057(built: B.BankBuild) -> None:
    """ADR-0057: the mortgage IRB RWA must rise by f_m S_m / P_m before the floor stops binding:
    1.417 / 1.859 / 2.314 at 60% and 1.712 / 2.246 / 2.796 at 72.5% (zkb / raiffeisen / bcv), from the
    data."""
    t = built.table.set_index("bank_id")
    want = {"zkb": (1.417, 1.712), "raiffeisen": (1.859, 2.246), "bcv": (2.314, 2.796)}
    rc = built.floor_reconciliation
    for b, (f60, f725) in want.items():
        r = t.loc[b]
        assert round(0.60 * r.rwa_sa_mortgage / r.rwa_irb_mortgage_prefloor, 3) == f60
        assert round(0.725 * r.rwa_sa_mortgage / r.rwa_irb_mortgage_prefloor, 3) == f725
        got = rc[(rc.label == r.label_public) & (rc.mortgage_floor == 0.60)].pass_through_factor.item()
        assert round(got, 3) == f60


def test_floor_file_inconsistency_fails_the_build(tmp_path: Path, banks_dir: Path) -> None:
    """A changed OV1 5a breaks C1 (CMS2 total a = OV1 3 + 5 + slotting + 5a); a missing IRB entry is
    refused."""
    data = yaml.safe_load(FLOOR_FILE.read_text())
    bad = json.loads(json.dumps(data))
    bad["banks"]["raiffeisen"]["ov1_sectoral_floor_adjustment"]["value"] = 28000
    (tmp_path / "f.yaml").write_text(yaml.safe_dump(bad))
    with pytest.raises(B.BuildError, match="C1"):
        B.build(banks_dir, SNB, SNB_LIST, irb_floor=tmp_path / "f.yaml")
    bad = json.loads(json.dumps(data))
    del bad["banks"]["bcv"]
    (tmp_path / "g.yaml").write_text(yaml.safe_dump(bad))
    with pytest.raises(B.BuildError, match="bcv"):
        B.build(banks_dir, SNB, SNB_LIST, irb_floor=tmp_path / "g.yaml")


# ---------- named samples (ADR-0081) ----------

# bank-table digest of main 9a057f2, before the switch
V1_DIGEST = "5739e2dbe43b6b9daa3e27c5896cbf4360e744a43e8799f74c0d508877a3f149"


def test_sample_v1_is_the_default_and_unchanged(built: B.BankBuild) -> None:
    # every column that existed before ADR-0084 is unchanged: drop the fields added since
    added = ("regulatory_capital", "corporate_floor_adj")  # ADR-0084, ADR-0085
    t = built.table.drop(columns=list(added)).copy()
    t["field_status"] = [{k: v for k, v in d.items() if k not in added} for d in t.field_status]
    t["imputed_fields"] = [[f for f in fs if f not in added] for fs in t.imputed_fields]
    assert B.table_digest(t) == V1_DIGEST
    assert "banks/samples/2025_v1.yaml" in built.inputs


def test_sample_v2_builds_with_rest_basis_by_scope(banks_dir: Path) -> None:
    """ADR-0083: v2 uses the SNB group-basis aggregate for categories with a group-scope sample bank. With 21
    cantonal banks the parent basis left a negative cantonal rest node (G152); the group basis does not."""
    bb = B.build(banks_dir, SNB, SNB_LIST, sample="2025_v2")
    t = bb.table
    assert (t.node_type == "bank").sum() == 30
    assert set(t.loc[t.node_type == "bank", "bank_id"]) >= {"valiant", "baloise", "zlb"}
    rec = bb.reconciliation
    basis = dict(zip(rec.snb_category, rec.basis, strict=True))
    assert basis["G10"] == basis["G20"] == basis["G25"] == "snb_group_aggregate"
    assert basis["G15"] == "snb_parent_aggregate"  # no group-scope sample bank among the big banks
    rest = t[t.node_type == "rest_of_system"].set_index("bank_id")
    negative = {(b, f) for b in rest.index for f in B.VALUE_FIELDS if rest.loc[b, f] < -0.05}
    assert negative == {("rest_raiffeisen", "equity")}  # -94.8, the same residual as in v1
    # nodes sum to the aggregates the rest nodes were computed from
    for f in B.SNB_BACKED:
        used = rec.loc[rec.field == f, "snb_used"].sum()
        assert t[f].sum() == pytest.approx(used, rel=1e-9), f


def test_v1_keeps_the_parent_basis(built: B.BankBuild) -> None:
    assert set(built.reconciliation.basis) == {"snb_parent_aggregate"}


def test_unknown_sample_and_unlisted_bank_are_rejected(banks_dir: Path, tmp_path: Path) -> None:
    with pytest.raises(B.BuildError, match="unknown bank sample"):
        B.build(banks_dir, SNB, SNB_LIST, sample="2025_v9")
    bad = tmp_path / "s.yaml"
    bad.write_text(yaml.safe_dump({"year": 2025, "banks": ["zkb", "nobank"]}), encoding="utf-8")
    with pytest.raises(B.BuildError, match="without a verified extract"):
        B.build(banks_dir, SNB, SNB_LIST, sample=bad)


def test_scope_uid_allows_structural_zero_only_for_its_group(banks_dir: Path, tmp_path: Path) -> None:
    """Valiant: the SNB's highest group entity is the extract's consolidation scope, so the parent pair is a
    structural zero; without `scope_uid` the build asks for a cited related-party note (ADR-0023)."""
    lst = yaml.safe_load(SNB_LIST.read_text(encoding="utf-8"))
    del lst["banks"]["valiant"]["scope_uid"]
    path = tmp_path / "snb_list.yaml"
    path.write_text(yaml.safe_dump(lst, allow_unicode=True), encoding="utf-8")
    with pytest.raises(B.BuildError, match="valiant: the SNB list shows a highest group entity"):
        B.build(banks_dir, SNB, path, sample="2025_v2")
