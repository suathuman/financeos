"""Intragroup positions removed from the network (ADR-0022, ADR-0023; spec 03 section 5.0)."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from dataclasses import fields as dc_fields
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from conftest import COMMITTED_BANKS, strip_pending_block
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.data import build as B
from financeos.data.bank_extracts import INTRAGROUP_FIELDS, STRUCTURAL_ZERO, ExtractError, load_extract
from financeos.data.snb import ALL_BANKS, DomesticShares, SnbError, domestic_shares, net_intragroup
from financeos.engine.clearing import eisenberg_noe
from financeos.network.reconstruct import (
    IntragroupPosition,
    InterbankMarginals,
    acvp_sparse,
    interbank_marginals,
    maximum_entropy,
    minimum_density,
)

ROOT = Path(__file__).resolve().parents[1]
SNB = ROOT / "data" / "external" / "snb" / "2026-10-03"
SNB_LIST = ROOT / "data" / "external" / "banks" / "snb_list_2025.yaml"
CUBE = SNB / "babilpobgua.csv"
P = IntragroupPosition

# ---------- synthetic system: categories consistent with the nodes (rest = category - sample) ----------

TABLE = pd.DataFrame({
    "label_public": ["B-1", "B-2", "B-3", "ROS-G10", "ROS-G15"],
    "node_type": ["bank", "bank", "bank", "rest_of_system", "rest_of_system"],
    "snb_category": ["G10", "G15", "G15", "G10", "G15"],
    "interbank_assets": [40.0, 30.0, 20.0, 60.0, 80.0],
    "interbank_liabilities": [30.0, 50.0, 30.0, 70.0, 90.0],
})


def _shares(dom_claims: dict[str, float], dom_liabs: dict[str, float], table: pd.DataFrame = TABLE
            ) -> DomesticShares:
    """Category totals = sums of the table's nodes; domestic values given; A30 = sum of categories."""
    ct = table.groupby("snb_category").interbank_assets.sum().to_dict()
    lt = table.groupby("snb_category").interbank_liabilities.sum().to_dict()
    cd, ld = dict(dom_claims), dict(dom_liabs)
    for d in (ct, lt, cd, ld):
        d[ALL_BANKS] = sum(d.values())
    return DomesticShares(year="2099", source="synthetic", claims_domestic=cd, claims_total=ct,
                          liabilities_domestic=ld, liabilities_total=lt)


SH = _shares({"G10": 60.0, "G15": 100.0}, {"G10": 80.0, "G15": 150.0})
# B-2 (G15) has its parent in G15 (c' = c); B-1 (G10) has a parent in G15 (c' != c).
POS = (P("B-2", "G15", "G15", 5.0, 25.0, "parent"),
       P("B-1", "G10", "G15", 4.0, 6.0, "parent"))


def _check_split(m: InterbankMarginals, rtol: float = 1e-12) -> None:
    """No reported balance-sheet number changes (ADR-0018 points 2-3, ADR-0022 point 3)."""
    assert m.reported_assets is not None and m.reported_liabilities is not None
    assert m.foreign_assets is not None and m.asset_reclass is not None
    ig_a = m.intragroup_assets if m.intragroup_assets is not None else 0.0
    scale = 1e-9 * float(m.reported_assets.sum() + m.reported_liabilities.sum())
    back = m.assets - m.asset_reclass + m.foreign_assets + ig_a
    assert np.allclose(back, m.reported_assets, rtol=rtol, atol=scale)
    assert np.allclose(m.liabilities + m.ext_liabilities, m.reported_liabilities, rtol=rtol, atol=scale)
    for x in (m.assets, m.liabilities, m.foreign_assets, m.foreign_liabilities, m.ext_domestic,
              m.asset_reclass, m.ext_liabilities, m.intragroup_assets, m.intragroup_liabilities):
        if x is not None:
            assert np.all(x >= -scale)


# ---------- netting ----------

def test_removals_per_node_and_category():
    m = interbank_marginals(TABLE, SH, intragroup=POS)
    assert m.intragroup_assets is not None and m.intragroup_liabilities is not None
    # bank side: own positions; ROS-G15: mirror of both (claims = their due_to, liabilities = due_from)
    assert np.allclose(m.intragroup_assets, [4.0, 5.0, 0.0, 0.0, 25.0 + 6.0])
    assert np.allclose(m.intragroup_liabilities, [6.0, 25.0, 0.0, 0.0, 5.0 + 4.0])
    net = (m.share_source or {})["intragroup_netting"]
    assert net["claims_removed"] == {"G10": 4.0, "G15": 36.0}
    assert net["liabilities_removed"] == {"G10": 6.0, "G15": 34.0}


@pytest.mark.invariant
@pytest.mark.parametrize("method", ["creditor_exact", "debtor_exact"])
def test_netted_category_sums_and_rest_rule(method):
    m = interbank_marginals(TABLE, SH, method=method, intragroup=POS)
    cats = TABLE.snb_category.to_numpy()
    ros = TABLE.node_type.to_numpy() == "rest_of_system"
    assert m.claims_share is not None and m.liabilities_share is not None
    net_a = TABLE.interbank_assets.to_numpy() - m.intragroup_assets
    net_l = TABLE.interbank_liabilities.to_numpy() - m.intragroup_liabilities
    dom_a, dom_l = net_a * m.claims_share, net_l * m.liabilities_share
    netted = {"G10": (60.0 - 4.0, 80.0 - 6.0), "G15": (100.0 - 36.0, 150.0 - 34.0)}
    totals = {"G10": (100.0 - 4.0, 100.0 - 6.0), "G15": (130.0 - 36.0, 170.0 - 34.0)}
    for c, (da, dl) in netted.items():
        sel = cats == c
        assert dom_a[sel].sum() == pytest.approx(da, rel=1e-12)
        assert dom_l[sel].sum() == pytest.approx(dl, rel=1e-12)
        assert m.claims_share[sel][0] == pytest.approx(da / totals[c][0], rel=1e-12)
        assert m.liabilities_share[sel][0] == pytest.approx(dl / totals[c][1], rel=1e-12)
        # rest node = netted category value - the sample banks' netted estimates
        r = np.flatnonzero(sel & ros)[0]
        assert dom_a[r] == pytest.approx(da - dom_a[sel & ~ros].sum(), rel=1e-12)
        assert dom_l[r] == pytest.approx(dl - dom_l[sel & ~ros].sum(), rel=1e-12)
    assert m.total_claims_domestic == pytest.approx(160.0 - 40.0, rel=1e-12)
    assert m.total_liabilities_domestic == pytest.approx(230.0 - 40.0, rel=1e-12)
    _check_split(m)


@pytest.mark.invariant
def test_removed_liabilities_go_to_ext_and_claims_stay_external():
    base = interbank_marginals(TABLE, SH)
    m = interbank_marginals(TABLE, SH, intragroup=POS)
    assert m.intragroup_liabilities is not None
    assert m.ext_liabilities.sum() + m.liabilities.sum() == pytest.approx(TABLE.interbank_liabilities.sum())
    assert m.ext_liabilities.sum() - base.ext_liabilities.sum() > 0
    # network volume falls by the removed domestic claims; the pair leaves the network
    assert m.assets.sum() < base.assets.sum()
    # external assets for clearing: total assets - network claims keeps the removed claims at book
    total_assets = np.array([500.0, 400.0, 300.0, 900.0, 2000.0])
    e = total_assets - m.assets
    assert np.allclose(e, total_assets - m.reported_assets + m.foreign_assets + m.intragroup_assets)


def test_empty_intragroup_is_bit_identical_to_adr0018():
    for method in ("creditor_exact", "debtor_exact"):
        old = interbank_marginals(TABLE, SH, method=method)
        new = interbank_marginals(TABLE, SH, method=method, intragroup=())
        for f in dc_fields(InterbankMarginals):
            a, b = getattr(old, f.name), getattr(new, f.name)
            if isinstance(a, np.ndarray):
                assert np.array_equal(a, b), f.name
            else:
                assert a == b or (isinstance(a, float) and math.isnan(a) and math.isnan(b)), f.name
        assert new.intragroup_assets is None and np.array_equal(new.ext_liabilities, old.ext_liabilities)


def test_negative_intermediate_values_are_errors():
    # bank side: removing more than the reported claims
    with pytest.raises(ValueError, match="negative"):
        interbank_marginals(TABLE, SH, intragroup=[P("B-3", "G15", "G15", 21.0, 0.0, "parent")])
    # mirror side only: the parent's claims in ROS-G15 (80) cannot carry 50 + 30 + 6 of mirrors
    with pytest.raises(ValueError, match=r"negative for \['ROS-G15'\]"):
        interbank_marginals(TABLE, SH, intragroup=[P("B-2", "G15", "G15", 0.0, 50.0, "parent"),
                                                   P("B-3", "G15", "G15", 0.0, 30.0, "parent"),
                                                   P("B-1", "G10", "G15", 0.0, 6.0, "parent")])
    # category domestic value: node values fine, but only 3 of G10's claims are domestic
    sh = _shares({"G10": 3.0, "G15": 100.0}, {"G10": 80.0, "G15": 150.0})
    with pytest.raises(SnbError, match="claims \\(FBA\\) domestic of G10 becomes negative"):
        interbank_marginals(TABLE, sh, intragroup=[P("B-1", "G10", "G10", 4.0, 0.0, "parent")])
    with pytest.raises(SnbError, match="negative or undefined removal"):
        net_intragroup(SH, {"G10": -1.0}, {})


def test_intragroup_input_errors():
    with pytest.raises(ValueError, match="proportional"):
        interbank_marginals(TABLE, method="proportional", intragroup=POS)
    with pytest.raises(ValueError, match="no sample bank"):
        interbank_marginals(TABLE, SH, intragroup=[P("ROS-G10", "G10", "G15", 1.0, 1.0, "parent")])
    with pytest.raises(ValueError, match="exactly one rest node"):
        interbank_marginals(TABLE, SH, intragroup=[P("B-1", "G10", "G20", 1.0, 1.0, "parent")])
    with pytest.raises(ValueError, match="category"):
        interbank_marginals(TABLE, SH, intragroup=[P("B-1", "G15", "G15", 1.0, 1.0, "parent")])
    with pytest.raises(ValueError, match=">= 0"):
        interbank_marginals(TABLE, SH, intragroup=[P("B-1", "G10", "G15", -1.0, 1.0, "parent")])
    with pytest.raises(ValueError, match="node_type"):
        interbank_marginals(TABLE.drop(columns="node_type"), SH, intragroup=POS)
    with pytest.raises(SnbError, match="not an SNB category"):
        net_intragroup(SH, {ALL_BANKS: 1.0}, {})


def test_net_intragroup_keeps_partition_and_records_before():
    out = net_intragroup(SH, {"G15": 10.0}, {"G10": 2.0})
    assert out.claims_domestic["G15"] == 90.0 and out.claims_total["G15"] == 120.0
    assert out.liabilities_domestic["G10"] == 78.0 and out.liabilities_total["G10"] == 98.0
    for d in (out.claims_domestic, out.claims_total, out.liabilities_domestic, out.liabilities_total):
        assert d[ALL_BANKS] == pytest.approx(sum(v for k, v in d.items() if k != ALL_BANKS))
    assert out.netting is not None and out.netting["before"]["claims_domestic"]["G15"] == 100.0
    assert SH.claims_domestic["G15"] == 100.0  # input untouched
    assert json.loads(json.dumps(out.as_dict()))["intragroup_netting"]["claims_removed"] == {"G15": 10.0}


@pytest.mark.invariant
@settings(max_examples=80, deadline=None)
@given(seed=st.integers(0, 100_000), n_pos=st.integers(0, 4),
       method=st.sampled_from(["creditor_exact", "debtor_exact"]))
def test_intragroup_property(seed, n_pos, method):
    """Random systems and positions: either a documented refusal or exact netting with balance sheets kept."""
    rng = np.random.default_rng(seed)
    codes = ["G10", "G15", "G20"]
    rows = []
    for c in codes:
        for k in range(int(rng.integers(0, 3))):
            rows.append((f"B-{c}-{k}", "bank", c))
        rows.append((f"ROS-{c}", "rest_of_system", c))
    n = len(rows)
    table = pd.DataFrame({"label_public": [r[0] for r in rows], "node_type": [r[1] for r in rows],
                          "snb_category": [r[2] for r in rows],
                          "interbank_assets": rng.lognormal(5, 1, n),
                          "interbank_liabilities": rng.lognormal(5.5, 1, n)})
    ct = table.groupby("snb_category").interbank_assets.sum()
    lt = table.groupby("snb_category").interbank_liabilities.sum()
    sh = _shares({c: float(ct[c] * rng.uniform(0.2, 1)) for c in codes},
                 {c: float(lt[c] * rng.uniform(0.2, 1)) for c in codes}, table)
    banks = table[table.node_type == "bank"]
    pos = []
    for _ in range(min(n_pos, len(banks))):
        r = banks.iloc[int(rng.integers(len(banks)))]
        if any(p.label == r.label_public for p in pos):
            continue
        pos.append(P(r.label_public, r.snb_category, str(rng.choice(codes)),
                                      float(r.interbank_assets * rng.uniform(0, 1.2)),
                                      float(r.interbank_liabilities * rng.uniform(0, 1.2)), "parent"))
    # independent expectation of the intermediate values
    ig_a = dict.fromkeys(table.label_public, 0.0)
    ig_l = dict(ig_a)
    for p in pos:
        ig_a[p.label] += p.due_from
        ig_l[p.label] += p.due_to
        ig_a[f"ROS-{p.counterpart_category}"] += p.due_to
        ig_l[f"ROS-{p.counterpart_category}"] += p.due_from
    net_a = table.interbank_assets.to_numpy() - np.array(list(ig_a.values()))
    net_l = table.interbank_liabilities.to_numpy() - np.array(list(ig_l.values()))
    pairs = list(zip(table.label_public, table.snb_category, strict=True))
    cat_a = {c: sum(ig_a[lab] for lab, cc in pairs if cc == c) for c in codes}
    cat_l = {c: sum(ig_l[lab] for lab, cc in pairs if cc == c) for c in codes}
    negative = (np.any(net_a < 0) or np.any(net_l < 0)
                or any(sh.claims_domestic[c] - cat_a[c] < 0 or sh.liabilities_domestic[c] - cat_l[c] < 0
                       for c in codes))
    try:
        m = interbank_marginals(table, sh, method=method, intragroup=pos)
    except ValueError as err:
        msg = str(err)
        assert negative or "exceed" in msg or "infeasible" in msg or "positive" in msg, msg
        if "negative" in msg:
            assert negative
        return
    assert not negative
    _check_split(m, rtol=1e-9)
    t_a = sum(sh.claims_domestic[c] - cat_a[c] for c in codes)
    t_l = sum(sh.liabilities_domestic[c] - cat_l[c] for c in codes)
    assert m.total_claims_domestic == pytest.approx(t_a, rel=1e-9, abs=1e-9)
    assert m.total_liabilities_domestic == pytest.approx(t_l, rel=1e-9, abs=1e-9)
    assert m.assets.sum() == pytest.approx(m.liabilities.sum(), rel=1e-9)
    if not pos:
        assert m.intragroup_assets is None


# ---------- extract schema: optional intragroup fields ----------

def _extract_yaml(tmp_path: Path, extra: dict[str, object]) -> Path:
    from financeos.data.bank_extracts import FIELDS

    fields: dict[str, object] = {n: {"value": None, "reason": "not published"} for n in FIELDS}
    fields.update(extra)
    data = {"bank_id": "tb", "name": "T", "category": "big", "snapshot_date": "2025-12-31",
            "consolidation": "parent",
            "documents": {"ar": {"title": "AR", "url": "https://example.org", "sha256": "0" * 64,
                                 "retrieved": "2026-10-03"}},
            "fields": fields}
    path = tmp_path / "tb.yaml"
    path.write_text(yaml.safe_dump(data).replace("'2025-12-31'", "2025-12-31"), encoding="utf-8")
    return path


def test_schema_intragroup_fields(tmp_path: Path):
    zero = {"value": 0, "reason": "no parent bank in Switzerland"}
    cited = {"value": 1443, "doc": "ar", "page": 35, "label": "of which", "cell": "1,443",
             "cell_unit": "CHF mn"}
    ex = load_extract(_extract_yaml(tmp_path, {"parent_bank_due_from_banks": cited,
                                               "parent_bank_due_to_banks": zero}))
    assert ex.fields["parent_bank_due_from_banks"].value == 1443.0
    z = ex.fields["parent_bank_due_to_banks"]
    assert z.value == 0.0 and z.sources == () and z.reason == "no parent bank in Switzerland"
    assert "subsidiary_due_from_banks" not in ex.fields  # optional: absent = not extracted
    bad = [
        {"parent_bank_due_from_banks": zero},  # pair incomplete
        {"parent_bank_due_from_banks": {"value": 5, "reason": "x"}, "parent_bank_due_to_banks": zero},
        {"parent_bank_due_from_banks": {**cited, "reason": "x"}, "parent_bank_due_to_banks": zero},
        {"parent_bank_due_from_banks": zero, "parent_bank_due_to_banks": zero, "other_due_from_banks": zero},
    ]
    for extra in bad:
        with pytest.raises(ExtractError):
            load_extract(_extract_yaml(tmp_path, extra))
    with pytest.raises(ExtractError, match="only intragroup"):
        load_extract(_extract_yaml(tmp_path, {"total_assets": zero}))


def test_load_verified_structural_zero_needs_its_status(tmp_path: Path):
    from financeos.data.bank_extracts import load_verified

    zero = {"value": 0, "reason": "no parent bank in Switzerland"}
    path = _extract_yaml(tmp_path, {"parent_bank_due_from_banks": zero, "parent_bank_due_to_banks": zero})
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    for status, expected in ((STRUCTURAL_ZERO, 0.0), ("pass", None), ("missing", None)):
        report = {"banks": {"tb": {"yaml_sha256": sha, "fields": {"parent_bank_due_from_banks": status,
                                                                  "parent_bank_due_to_banks": status}}}}
        (tmp_path / "verification.json").write_text(json.dumps(report), encoding="utf-8")
        out = load_verified(tmp_path)["tb"]
        assert out["parent_bank_due_from_banks"] == expected


def test_committed_extracts_differ_from_verified_only_by_adr0022_block():
    """The verified 17 fields are byte-identical; only the marked ADR-0022 block was added (conftest)."""
    from conftest import pending_banks

    pending = pending_banks()
    for path in sorted(COMMITTED_BANKS.glob("*.yaml")):
        ex = load_extract(path)
        assert {"parent_bank_due_from_banks", "parent_bank_due_to_banks"} <= set(ex.fields)
        if path.stem in pending:
            assert not (set(INTRAGROUP_FIELDS) & set(pending[path.stem]["fields"]))  # type: ignore[arg-type]


# ---------- the 2025 bank table ----------

@pytest.fixture(scope="module")
def built(banks_dir: Path) -> B.BankBuild:
    return B.build(banks_dir, SNB, SNB_LIST)


@pytest.mark.calibration
def test_2025_parent_link_from_snb_list(built: B.BankBuild):
    chk = built.intragroup_check.set_index("label")
    ubs = B.label_public("ubs_ch")
    assert chk.loc[ubs, "snb_list"] == "parent" and chk.loc[ubs, "parent_category"] == "G15"
    others = chk.drop(index=ubs)
    assert set(others.snb_list) <= {"none", "no UID"} and (others.snb_list == "no UID").sum() == 1
    assert (others.parent_due_from == 0).all() and (others.parent_due_to == 0).all()
    (p,) = built.intragroup["parent_removed"]
    ex = load_extract(COMMITTED_BANKS / "ubs_ch.yaml")
    assert (p.label, p.category, p.counterpart_category, p.kind) == (ubs, "G15", "G15", "parent")
    assert p.due_from == ex.fields["parent_bank_due_from_banks"].value
    assert p.due_to == ex.fields["parent_bank_due_to_banks"].value
    assert built.intragroup["kept"] == ()


@pytest.mark.calibration
def test_2025_main_netting_totals(built: B.BankBuild):
    """T_A, T_L = SNB A30 domestic values minus the removed pair (both directions, counted once each)."""
    s = domestic_shares(CUBE, 2025)
    (p,) = built.intragroup["parent_removed"]
    pair = p.due_from + p.due_to
    for name in ("creditor_exact", "debtor_exact"):
        m = built.interbank[name]
        assert m.total_claims_domestic == pytest.approx(s.claims_domestic[ALL_BANKS] - pair, rel=1e-12)
        t_l = s.liabilities_domestic[ALL_BANKS] - pair
        assert m.total_liabilities_domestic == pytest.approx(t_l, rel=1e-12)
        _check_split(m, rtol=1e-9)
    m = built.interbank["creditor_exact"]
    # ADR-0022 "Expected effect" (arithmetic from the facts, CHF mn, rounded): 36,588 and 86,809
    assert round(m.total_claims_domestic) == 36_588 and round(m.total_liabilities_domestic) == 86_809
    src = (m.share_source or {})["categories"]["G15"]
    assert round(src["claims_domestic"]) == 4_857 and round(src["liabilities_domestic"]) == 42_135
    # the big-bank rest node no longer holds almost all of the network (G59: 0.987 before)
    assert m.assets.max() / m.assets.sum() < 0.5
    assert built.interbank["proportional"].intragroup == ()  # placeholder: no netting (ADR-0023)


@pytest.mark.calibration
def test_2025_robustness_rows(built: B.BankBuild):
    kept = built.interbank_variants["intragroup_kept"]
    old = interbank_marginals(built.table, domestic_shares(CUBE, 2025))
    for f in ("assets", "liabilities", "ext_liabilities", "foreign_assets", "claims_share"):
        assert np.array_equal(getattr(kept, f), getattr(old, f)), f
    assert kept.factor == old.factor and kept.intragroup_assets is None
    # (b): subsidiary + affiliated positions with counterpart in the bank's own category exceed what is left
    # of the big-bank category's domestic claims -> refused (ADR-0022 point 2), reported, not clipped (G61)
    assert "intragroup_group_removed" not in built.interbank_variants
    err = built.interbank_variant_errors["intragroup_group_removed"]
    assert "G15" in err and "negative" in err
    kinds = sorted(p.kind for p in built.intragroup["group_removed"])
    assert kinds == ["affiliated", "parent", "subsidiary"]
    assert len(built.intragroup_missing["group_removed"]) == 18  # 9 banks x 2 kinds not extracted


def _strip_copy(tmp_path: Path) -> Path:
    """The verified extracts exactly as page-checked (ADR-0022 block removed), committed verification.json."""
    d = tmp_path / "verified_original"
    d.mkdir()
    for path in COMMITTED_BANKS.glob("*.yaml"):
        (d / path.name).write_text(strip_pending_block(path.read_text(encoding="utf-8")), encoding="utf-8")
    shutil.copy(COMMITTED_BANKS / "verification.json", d / "verification.json")
    return d


@pytest.mark.calibration
def test_2025_verified_original_inputs_give_pr9_networks(built: B.BankBuild, tmp_path: Path):
    """Without the ADR-0022 fields the main marginals are not built (reason recorded), and row (a) equals
    the PR #9 result bit for bit on the same (verified) inputs."""
    orig = B.build(_strip_copy(tmp_path), SNB, SNB_LIST)
    assert orig.interbank == {} and orig.interbank_error is not None and "ADR-0022" in orig.interbank_error
    assert B.table_digest(orig.table) == B.table_digest(built.table)  # the new fields change no table value
    a, b = orig.interbank_variants["intragroup_kept"], built.interbank_variants["intragroup_kept"]
    assert np.array_equal(a.assets, b.assets) and np.array_equal(a.liabilities, b.liabilities)
    assert np.array_equal(a.ext_liabilities, b.ext_liabilities)
    assert "Not built" in B.render_report(orig, {"snapshot_date": "2025-12-31", "git_hash": "x",
                                                 "table_digest": "0" * 16, "reconciliation_a30": {}})


def _rewrite(directory: Path, bank: str, mutate) -> None:
    """Change one extract in a test copy and record it as verified there (test inputs only)."""
    path = directory / f"{bank}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    mutate(data["fields"])
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    report = json.loads((directory / "verification.json").read_text(encoding="utf-8"))
    entry = report["banks"][bank]
    entry["yaml_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    for name in INTRAGROUP_FIELDS:
        if name in data["fields"]:
            entry["fields"][name] = STRUCTURAL_ZERO if "reason" in data["fields"][name] else "pass"
    (directory / "verification.json").write_text(json.dumps(report), encoding="utf-8")


@pytest.mark.parametrize("bank,mutation,match", [
    ("bcv", "cite", "no other highest group entity"),
    ("ubs_ch", "zero", "must cite the related-party note"),
])
def test_2025_extract_must_agree_with_snb_list(banks_dir: Path, tmp_path: Path, bank, mutation, match):
    d = tmp_path / "banks"
    shutil.copytree(banks_dir, d)

    def mutate(fields: dict) -> None:
        if mutation == "cite":
            doc = fields["total_assets"]["doc"]
            fields["parent_bank_due_from_banks"] = {"value": 5, "doc": doc, "page": 1, "label": "x",
                                                    "cell": "5", "cell_unit": "CHF mn"}
        else:
            for n in ("parent_bank_due_from_banks", "parent_bank_due_to_banks"):
                fields[n] = {"value": 0, "reason": "no parent bank in Switzerland"}

    _rewrite(d, bank, mutate)
    with pytest.raises(B.BuildError, match=match):
        B.build(d, SNB, SNB_LIST)


@pytest.mark.invariant
def test_2025_no_shock_clears_in_full_main_spec(built: B.BankBuild):
    """Invariant on the main specification: baseline data + no shock -> every node pays in full."""
    m = built.interbank["creditor_exact"]
    t = built.table
    for X in (acvp_sparse(m.assets, m.liabilities, seed=0), maximum_entropy(m.assets, m.liabilities),
              minimum_density(m.assets, m.liabilities)):
        L = X.T
        e = t.total_assets.to_numpy() - m.assets  # incl. removed intragroup claims at book
        p = eisenberg_noe(L, e, external_liabilities=m.ext_liabilities)
        assert np.allclose(p, L.sum(1) + m.ext_liabilities, rtol=1e-12)
