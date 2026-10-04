"""Domestic interbank marginals and the external creditor node EXT (ADR-0018; spec 03 section 5.0)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.data.snb import SNB_CATEGORIES, DomesticShares, SnbError, domestic_shares, load_cube
from financeos.engine.clearing import eisenberg_noe, external_payments
from financeos.network.reconstruct import (
    acvp_sparse,
    interbank_marginals,
    maximum_entropy,
    minimum_density,
)

ROOT = Path(__file__).resolve().parents[1]
CUBE = ROOT / "data" / "external" / "snb" / "2026-10-03" / "babilpobgua.csv"
CODES = [c for c, _, _ in SNB_CATEGORIES]


def _shares(claims: dict[str, tuple[float, float]], liabs: dict[str, tuple[float, float]]) -> DomesticShares:
    """Synthetic shares: code -> (domestic, total)."""
    return DomesticShares(year="2099", source="synthetic",
                          claims_domestic={k: v[0] for k, v in claims.items()},
                          claims_total={k: v[1] for k, v in claims.items()},
                          liabilities_domestic={k: v[0] for k, v in liabs.items()},
                          liabilities_total={k: v[1] for k, v in liabs.items()})


SH = _shares({"G10": (50.0, 100.0), "G15": (60.0, 80.0)}, {"G10": (30.0, 60.0), "G15": (90.0, 100.0)})
TABLE = pd.DataFrame({
    "label_public": ["B-1", "B-2", "ROS-G10", "ROS-G15"],
    "snb_category": ["G10", "G10", "G15", "G15"],
    "interbank_assets": [40.0, 20.0, 50.0, 30.0],
    "interbank_liabilities": [30.0, 50.0, 60.0, 40.0],
})


def _check_split(m, rtol: float = 1e-12) -> None:
    """No reported balance-sheet number changes (ADR-0018 points 2-3, 4a)."""
    assert m.reported_assets is not None and m.reported_liabilities is not None
    assets_back = m.assets - m.asset_reclass + m.foreign_assets
    if m.intragroup_assets is not None:  # ADR-0022: removed intragroup claims stay external assets
        assets_back = assets_back + m.intragroup_assets
    assert np.allclose(assets_back, m.reported_assets, rtol=rtol, atol=1e-9 * m.reported_assets.sum())
    liab_back = m.liabilities + m.ext_liabilities
    assert np.allclose(liab_back, m.reported_liabilities, rtol=rtol, atol=1e-9 * m.reported_liabilities.sum())
    for x in (m.assets, m.liabilities, m.foreign_assets, m.foreign_liabilities, m.ext_domestic,
              m.asset_reclass, m.ext_liabilities, *(y for y in (m.intragroup_assets, m.intragroup_liabilities)
                                                    if y is not None)):
        assert np.all(x >= -1e-9 * m.reported_assets.sum())


# ---------- SNB shares read from the committed cube ----------

def test_domestic_shares_read_from_cube():
    s = domestic_shares(CUBE, 2025)
    cube = load_cube(CUBE)
    for item, dom, tot in (("FBA", s.claims_domestic, s.claims_total),
                           ("VBA", s.liabilities_domestic, s.liabilities_total)):
        for c in [*CODES, "A30"]:
            assert dom[c] == cube[("2025", item, "I", c)]
            assert tot[c] == cube[("2025", item, "T", c)]
        assert sum(dom[c] for c in CODES) == pytest.approx(dom["A30"], rel=1e-9)
    # ADR-0018 facts: domestic liabilities exceed domestic claims for all banks
    assert s.liabilities_domestic["A30"] > s.claims_domestic["A30"]
    assert 0 < s.claims_share("G15") < 1 and 0 < s.liabilities_share("G10") < 1
    rec = json.loads(json.dumps(s.as_dict()))
    assert rec["categories"]["A30"]["claims_share"] == pytest.approx(s.claims_share("A30"))


def test_domestic_shares_errors(tmp_path: Path):
    with pytest.raises(SnbError, match="not published"):
        domestic_shares(CUBE, 1900)
    with pytest.raises(SnbError, match="category"):
        domestic_shares(CUBE, 2025).claims_share("G99")
    # break one value: domestic + foreign no longer equals the total
    lines = CUBE.read_text(encoding="utf-8-sig").splitlines()
    bad = [ln.replace('"2025";"FBA";"I";"G10";"', '"2025";"FBA";"I";"G10";"1') for ln in lines]
    f = tmp_path / "babilpobgua.csv"
    f.write_text("\n".join(bad) + "\n", encoding="utf-8")
    with pytest.raises(SnbError, match="inconsistent"):
        domestic_shares(f, 2025)


# ---------- marginals (ADR-0018 point 3 main, 4a/4b robustness) ----------

@pytest.mark.invariant
def test_creditor_exact_totals_and_split():
    m = interbank_marginals(TABLE, SH)
    dom_a = np.array([20.0, 10.0, 37.5, 22.5])  # x 0.5, 0.5, 0.75, 0.75
    dom_l = np.array([15.0, 25.0, 54.0, 36.0])  # x 0.5, 0.5, 0.9, 0.9
    t_a, t_l = dom_a.sum(), dom_l.sum()
    assert m.method == "creditor_exact"
    assert m.total_claims_domestic == pytest.approx(t_a)
    assert m.total_liabilities_domestic == pytest.approx(t_l)
    assert np.allclose(m.assets, dom_a)  # creditors' reported domestic claims are the network
    assert m.factor == pytest.approx(t_a / t_l)
    assert np.allclose(m.liabilities, dom_l * t_a / t_l)
    assert m.liabilities.sum() == pytest.approx(t_a)
    assert np.allclose(m.ext_domestic, dom_l * (1 - t_a / t_l))
    assert np.allclose(m.foreign_liabilities, TABLE.interbank_liabilities - dom_l)
    assert m.ext_liabilities.sum() == pytest.approx(TABLE.interbank_liabilities.sum() - t_a)
    assert np.all(m.asset_reclass == 0)
    _check_split(m)


@pytest.mark.invariant
def test_debtor_exact_totals_and_split():
    m = interbank_marginals(TABLE, SH, method="debtor_exact")
    t_a, t_l = m.total_claims_domestic, m.total_liabilities_domestic
    assert m.liabilities.sum() == pytest.approx(t_l) == m.assets.sum()
    assert m.factor == pytest.approx(t_l / t_a)
    assert np.all(m.ext_domestic == 0)
    assert np.allclose(m.ext_liabilities, m.foreign_liabilities)
    assert m.asset_reclass.sum() == pytest.approx(t_l - t_a)
    _check_split(m)


def test_proportional_is_the_old_placeholder():
    m = interbank_marginals(TABLE, method="proportional")
    assert m.factor == pytest.approx(140.0 / 180.0)
    assert np.allclose(m.assets, TABLE.interbank_assets)
    assert np.allclose(m.liabilities, TABLE.interbank_liabilities * 140.0 / 180.0)
    assert np.all(m.ext_liabilities == 0)


def test_no_ext_case_equals_old_result():
    """Everything domestic and totals equal -> EXT = 0, same marginals, networks and clearing as before."""
    sh = _shares({"G10": (1.0, 1.0)}, {"G10": (1.0, 1.0)})
    table = TABLE.assign(snb_category="G10", interbank_liabilities=[40.0, 20.0, 40.0, 40.0])
    new = interbank_marginals(table, sh)
    old = interbank_marginals(table, method="proportional")
    assert np.all(new.ext_liabilities == 0) and new.factor == old.factor == 1.0
    assert np.array_equal(new.assets, old.assets) and np.array_equal(new.liabilities, old.liabilities)
    X_new, X_old = minimum_density(new.assets, new.liabilities), minimum_density(old.assets, old.liabilities)
    assert np.array_equal(X_new, X_old)
    L = X_new.T  # L[i, j] = i owes j = X[j, i]
    e = np.array([5.0, -30.0, 2.0, 1.0])
    assert np.array_equal(eisenberg_noe(L, e, external_liabilities=new.ext_liabilities), eisenberg_noe(L, e))


def test_marginals_errors():
    with pytest.raises(ValueError, match="method"):
        interbank_marginals(TABLE, SH, method="other")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="domestic shares"):
        interbank_marginals(TABLE)
    with pytest.raises(ValueError, match="exceed domestic liabilities"):
        interbank_marginals(TABLE.assign(interbank_liabilities=[1.0, 1.0, 1.0, 1.0]), SH)
    with pytest.raises(ValueError, match="non-negative"):
        interbank_marginals(TABLE.assign(interbank_assets=[-1.0, 20.0, 50.0, 30.0]), SH)


def test_provenance_record_is_json_and_complete():
    m = interbank_marginals(TABLE, SH)
    rec = json.loads(json.dumps(m.provenance()))
    assert rec["method"] == "creditor_exact" and rec["adr"] == "ADR-0018"
    assert rec["total_claims_domestic_T_A"] == pytest.approx(m.total_claims_domestic)
    assert rec["total_liabilities_domestic_T_L"] == pytest.approx(m.total_liabilities_domestic)
    assert rec["ext_total"] == pytest.approx(m.ext_liabilities.sum())
    assert rec["category_shares"]["categories"]["G15"]["claims_share"] == pytest.approx(0.75)
    assert set(rec["nodes"]["ext_liabilities"]) == set(m.labels)


@pytest.mark.invariant
@settings(max_examples=80, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 20),
       method=st.sampled_from(["creditor_exact", "debtor_exact"]))
def test_marginals_property(seed, n, method):
    rng = np.random.default_rng(seed)
    codes = ["G10", "G15", "G20"]
    claims = {c: (float(d), float(t)) for c, d, t in
              zip(codes, rng.uniform(0, 1, 3) * 100, np.full(3, 100.0), strict=True)}
    liabs = {c: (float(d), float(t)) for c, d, t in
             zip(codes, rng.uniform(0, 1, 3) * 100, np.full(3, 100.0), strict=True)}
    sh = _shares(claims, liabs)
    table = pd.DataFrame({
        "label_public": [f"N-{i}" for i in range(n)],
        "snb_category": rng.choice(codes, n),
        "interbank_assets": rng.lognormal(6, 1.5, n) * (rng.uniform(size=n) > 0.1),
        "interbank_liabilities": rng.lognormal(6.5, 1.5, n),
    })
    try:
        m = interbank_marginals(table, sh, method=method)
    except ValueError as err:  # T_A > T_L or one node dominates: refused, never patched silently
        assert "exceed" in str(err) or "infeasible" in str(err) or "positive" in str(err)
        return
    _check_split(m, rtol=1e-9)
    assert m.assets.sum() == pytest.approx(m.liabilities.sum(), rel=1e-9)
    total_rep = table.interbank_liabilities.sum()
    assert m.liabilities.sum() + m.ext_liabilities.sum() == pytest.approx(total_rep, rel=1e-9)
    assert m.total_liabilities_domestic >= m.total_claims_domestic * (1 - 1e-12)


# ---------- the 2025 bank table end to end ----------

@pytest.fixture(scope="module")
def table_2025(banks_dir: Path) -> pd.DataFrame:
    from financeos.data.build import DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, build

    return build(banks_dir, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST).table  # banks_dir: conftest (ADR-0023)


@pytest.mark.calibration
def test_2025_categories_reconcile_to_snb_domestic_values(table_2025):
    s = domestic_shares(CUBE, 2025)
    m = interbank_marginals(table_2025, s)
    dom_a = m.reported_assets * m.claims_share
    dom_l = m.reported_liabilities * m.liabilities_share
    cats = table_2025.snb_category.to_numpy()
    ros = table_2025.node_type.to_numpy() == "rest_of_system"
    for c in CODES:
        sel = cats == c
        assert dom_a[sel].sum() == pytest.approx(s.claims_domestic[c], rel=1e-9, abs=1e-6)
        assert dom_l[sel].sum() == pytest.approx(s.liabilities_domestic[c], rel=1e-9, abs=1e-6)
        # rest node = category domestic value minus the sample banks' domestic estimates
        r = np.flatnonzero(sel & ros)
        assert len(r) == 1
        assert dom_a[r[0]] == pytest.approx(s.claims_domestic[c] - dom_a[sel & ~ros].sum(), abs=1e-6)
    _check_split(m, rtol=1e-9)
    assert m.ext_liabilities.sum() == pytest.approx(
        s.liabilities_total["A30"] - s.claims_domestic["A30"], rel=1e-9)


@pytest.mark.invariant
def test_2025_no_shock_clears_in_full_with_ext(table_2025):
    """Invariant: baseline data + no shock -> no failures, zero shortfall, EXT paid in full."""
    m = interbank_marginals(table_2025, domestic_shares(CUBE, 2025))
    for X in (acvp_sparse(m.assets, m.liabilities, seed=0), maximum_entropy(m.assets, m.liabilities)):
        L = X.T  # L[i, j]: i owes j
        e = table_2025.total_assets.to_numpy() - m.assets  # all non-network assets at book value
        p = eisenberg_noe(L, e, external_liabilities=m.ext_liabilities)
        assert np.allclose(p, L.sum(1) + m.ext_liabilities, rtol=1e-12)
        assert np.allclose(external_payments(p, L, m.ext_liabilities), m.ext_liabilities, rtol=1e-12)
