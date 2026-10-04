"""`engine.run` (spec 01 section 6.1, ADR-0029, ADR-0030): the deterministic loop and every engine invariant
of CLAUDE.md section 6 as a property test on random states.

All parameter values are TEST VALUES (engine_helpers.TEST_*), not calibrated or sourced numbers.
"""
from __future__ import annotations

import dataclasses
import itertools

import numpy as np
import pytest
from engine_helpers import (
    StepParams,
    lending,
    model_config,
    one_step,
    random_state,
    scaled,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.config.schema import ConfigError
from financeos.engine.firesale import FireSaleParams, firesale_round
from financeos.engine.liquidity import RunParams
from financeos.engine.run import (
    SCALAR_OUTCOMES,
    DirectLossShock,
    EngineConfigError,
    EngineParams,
    band_for_config,
    run,
    run_band,
)
from financeos.provenance import digest

invariant = pytest.mark.invariant


def _shock(s, fractions) -> DirectLossShock:
    """Losses as fractions of the t = 0 loan books, one row per step (test values)."""
    f = np.atleast_1d(np.asarray(fractions, dtype=float))
    rows_m = np.array([fi * s.mortgages for fi in f])
    rows_c = np.array([fi * s.corporate_loans for fi in f])
    return DirectLossShock(rows_m, rows_c)


def _tol(s) -> float:
    return 1e-9 * max(float(s.total_assets.sum()), 1.0)


def _arrays_equal(a, b) -> bool:
    if isinstance(a, np.ndarray):
        return a.dtype == b.dtype and np.array_equal(a, b, equal_nan=True)
    if dataclasses.is_dataclass(a) and not isinstance(a, type):
        return all(_arrays_equal(getattr(a, f.name), getattr(b, f.name)) for f in dataclasses.fields(a))
    if isinstance(a, tuple):
        return len(a) == len(b) and all(_arrays_equal(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, float) and isinstance(b, float) and a != a and b != b:  # NaN = "not computed" (ADR-0040)
        return True
    return a == b


fractions_st = st.lists(st.floats(0.0, 0.3), min_size=1, max_size=3)


# --- invariant 1: no shock -> no failure, zero shortfall ---------------------------------------------------


@invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), k=st.integers(1, 3), shock_type=st.sampled_from(
    ["rate", "housing", "liquidity", "combined"]))
def test_no_shock_no_failure_no_shortfall(seed, n, k, shock_type):
    s = random_state(seed, n, k=k)
    cfg = model_config(s, shock_type=shock_type, funding_drop=0.0)
    r = run(cfg, s, lending(s), DirectLossShock.none(n), 0)
    assert not r.failed.any() and r.n_failed == 0 and r.ttf == np.inf
    assert r.clearing_shortfall <= 1e-9 * max(r.p_bar.max(), 1.0)
    assert r.liq_short == 0 and np.array_equal(r.price_path[-1], s.prices)
    assert abs(r.l_sys) <= _tol(s) and r.direct_credit_loss == 0
    assert r.stationary and r.steps == 1  # exact fixed point after the first step


# --- invariant 2: clearing vector bounds and fixed point --------------------------------------------------


@invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), fr=fractions_st, funding=st.floats(0.0, 0.9))
def test_clearing_vector_bounds_and_fixed_point_every_step(seed, n, fr, funding):
    s = random_state(seed, n)
    r = run(model_config(s, funding_drop=funding), s, lending(s), _shock(s, fr), 0)
    fin = r.final_state
    p_bar = fin.p_bar
    Pi = np.where(p_bar[:, None] > 0, fin.network / np.where(p_bar > 0, p_bar, 1)[:, None], 0)
    assert np.all(r.payments >= 0) and np.all(r.payments <= p_bar)
    fixed = np.minimum(p_bar, np.maximum(0.0, fin.external_assets + Pi.T @ r.payments))
    assert np.allclose(fixed, r.payments, rtol=0, atol=1e-9 * max(p_bar.max(), 1.0))
    for rec in r.records:
        assert np.all(rec.payments >= 0) and np.all(rec.payments <= p_bar)


# --- invariant 3: networks fed to the run match the marginals ---------------------------------------------


@invariant
@settings(max_examples=15, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(3, 7))
def test_band_networks_match_marginals_and_run(seed, n):
    # complete network: every admissible pair can be positive, so maxent RAS converges (G75: a pair forced to
    # zero by the marginals makes `maximum_entropy` fail; pre-existing, not part of engine.run)
    s = random_state(seed, n, density=1.0)
    cfg = model_config(s, funding_drop=0.0, network={"method": "ensemble", "draws": 3})
    nets = band_for_config(cfg, s, seed=seed)
    assert list(nets)[:3] == ["maxent", "acvp", "greedy"] and len(nets) == 6
    for X in nets.values():
        assert np.all(X >= 0) and np.all(np.diag(X) == 0)
        assert np.allclose(X.sum(axis=1), s.network_claims, rtol=0, atol=1e-9 * s.total_assets.max())
        assert np.allclose(X.sum(axis=0), s.network_liabilities, rtol=0, atol=1e-9 * s.total_assets.max())
    band = run_band(cfg, s, nets, DirectLossShock.none(n), 0)
    assert all(abs(r.l_sys) <= _tol(s) and not r.failed.any() for r in band.results.values())


def test_run_rejects_networks_that_break_the_marginals():
    s = random_state(1, 5, n_rest=1)
    cfg = model_config(s)
    X = lending(s)
    bad_sum = X.copy()
    bad_sum[0, 1] += 1.0
    bad_diag = X.copy()
    bad_diag[0, 0] = 1.0
    bad_neg = X.copy()
    i, j = np.argwhere(X > 1)[0]
    bad_neg[i, j] = -1.0
    for bad in (bad_sum, bad_diag, bad_neg, X[:4, :4]):
        with pytest.raises(ValueError):
            run(cfg, s, bad, DirectLossShock.none(5), 0)


def test_run_uses_the_given_network_not_the_states():
    s = random_state(2, 6)
    cfg = model_config(s, network={"method": "minimum_density", "draws": 1})
    (X,) = band_for_config(cfg, s, seed=0).values()
    r = run(cfg, s, X, _shock(s, [0.4]), 0)
    assert np.array_equal(r.final_state.network, X.T)
    assert r.manifest["inputs"]["network_sha256"] == digest(X)


# --- invariant 4: same config + seed -> bit-identical outputs ---------------------------------------------


@invariant
@settings(max_examples=20, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), k=st.integers(1, 2), fr=fractions_st)
def test_same_config_and_seed_bit_identical(seed, n, k, fr):
    s = random_state(seed, n, k=k)
    cfg = model_config(s, steps=6)
    a = run(cfg, s, lending(s), _shock(s, fr), 7)
    b = run(cfg, s, lending(s), _shock(s, fr), 7)
    for f in dataclasses.fields(a):
        assert _arrays_equal(getattr(a, f.name), getattr(b, f.name)), f.name
    c = run(cfg, s, lending(s), _shock(s, fr), 8)  # M2: nothing random, the seed only enters the manifest
    for f in dataclasses.fields(a):
        if f.name != "manifest":
            assert _arrays_equal(getattr(a, f.name), getattr(c, f.name)), f.name
    assert c.manifest["seed"] == 8 and a.manifest["seed"] == 7


# --- invariant 5: every channel off and no deadweight costs -> L_sys = direct credit losses ----------------


@invariant
@settings(max_examples=80, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), fr=st.lists(st.floats(0.0, 0.5), min_size=1,
       max_size=2), funding=st.floats(0.0, 0.95), steps=st.integers(1, 5))
def test_all_channels_off_loss_equals_direct_losses(seed, n, fr, funding, steps):
    s = random_state(seed, n)
    cfg = model_config(s, steps=steps, funding_drop=funding, clearing=False, firesale_on=False, run_on=False,
                       default_costs=False, deadweight_rate=None)
    r = run(cfg, s, lending(s), _shock(s, fr), 0)
    expected = sum(float(np.sum(fi * (s.mortgages + s.corporate_loans))) for fi in fr[:steps])
    assert r.direct_credit_loss == pytest.approx(expected, rel=1e-12, abs=_tol(s))
    assert r.l_sys == pytest.approx(r.direct_credit_loss, abs=_tol(s))
    assert r.mtm_loss == 0 and r.loss.deadweight == 0


@invariant
@settings(max_examples=80, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), k=st.integers(1, 3), fr=fractions_st,
       funding=st.floats(0.0, 0.9), clearing=st.booleans(), steps=st.integers(1, 6))
def test_conservation_with_channels_on(seed, n, k, fr, funding, clearing, steps):
    """No deadweight costs: clearing moves losses between claimants, L_sys = direct + mark-to-market."""
    s = random_state(seed, n, k=k)
    cfg = model_config(s, steps=steps, funding_drop=funding, clearing=clearing, default_costs=False)
    r = run(cfg, s, lending(s), _shock(s, fr), 0)
    assert r.l_sys == pytest.approx(r.direct_credit_loss + r.mtm_loss, abs=_tol(s))


@settings(max_examples=50, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), fr=fractions_st, rate=st.floats(0.0, 1.0))
def test_deadweight_component(seed, n, fr, rate):
    s = random_state(seed, n)
    r = run(model_config(s, deadweight_rate=rate), s, lending(s), _shock(s, fr), 0)
    assert r.loss.deadweight == pytest.approx(rate * r.initial_total_assets[r.failed].sum())
    assert r.l_sys == pytest.approx(r.direct_credit_loss + r.mtm_loss + r.loss.deadweight, abs=_tol(s))


# --- invariants 6 and 7: neutrality (ADR-0007) --------------------------------------------------------------
# With DirectLossShock the losses are given, so outcomes cannot depend on rho_A or alpha; these pin the
# invariants on the run interface. The non-trivial versions (credit.decisions on full runs, Hypothesis) are in
# tests/test_credit_decisions.py.


@invariant
@pytest.mark.parametrize("rho_a", [0.0, 0.3, 1.0])
def test_alpha_zero_makes_rho_irrelevant(rho_a):
    s = random_state(3, 6)
    ref = run(model_config(s, adoption={"alpha": 0.0}), s, lending(s), _shock(s, [0.3]), 0)
    cfg = model_config(s, adoption={"alpha": 0.0}, credit={"rho_A": rho_a})
    r = run(cfg, s, lending(s), _shock(s, [0.3]), 0)
    assert r.outcomes() == ref.outcomes()


@invariant
@pytest.mark.parametrize("alpha", [0.0, 0.5, 1.0])
def test_equal_technologies_make_alpha_irrelevant(alpha):
    s = random_state(4, 6)
    same = {"credit": {"sigma_H": 0.8, "accuracy_gain": 0.0, "rho_A": 0.0}}
    ref = run(model_config(s, adoption={"alpha": 0.0}, **same), s, lending(s), _shock(s, [0.3]), 0)
    r = run(model_config(s, adoption={"alpha": alpha}, **same), s, lending(s), _shock(s, [0.3]), 0)
    assert r.outcomes() == ref.outcomes()


# --- invariant 8: monotonic sanity --------------------------------------------------------------------------


@invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), x=st.floats(0.0, 0.45), y=st.floats(0.0, 0.45),
       z=st.floats(0.0, 0.45))
def test_larger_shock_never_lowers_direct_losses(seed, n, x, y, z):
    s = random_state(seed, n)
    cfg = model_config(s, steps=4)
    lo = run(cfg, s, lending(s), _shock(s, [min(x, y), z]), 0)
    hi = run(cfg, s, lending(s), _shock(s, [max(x, y), z]), 0)
    assert hi.direct_credit_loss >= lo.direct_credit_loss - _tol(s)


@invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), x=st.floats(0.0, 1.0), y=st.floats(0.0, 1.0),
       f=st.floats(0.0, 0.5), dw=st.booleans())
def test_one_step_larger_shock_never_lowers_loss(seed, n, x, y, f, dw):
    """T = 1: L_sys, failures and prices are monotone in the credit shock (all channels on)."""
    s = random_state(seed, n)
    cfg = model_config(s, steps=1, funding_drop=f, default_costs=dw, deadweight_rate=0.2)
    lo = run(cfg, s, lending(s), _shock(s, [min(x, y)]), 0)
    hi = run(cfg, s, lending(s), _shock(s, [max(x, y)]), 0)
    assert hi.l_sys >= lo.l_sys - _tol(s)
    assert np.all(hi.failed[lo.failed])
    assert np.all(hi.price_path[-1] <= lo.price_path[-1] * (1 + 1e-12))


@invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), x=st.floats(0.0, 0.45), y=st.floats(0.0, 0.45),
       z=st.floats(0.0, 0.45))
def test_multi_step_monotone_without_fire_sales_and_runs(seed, n, x, y, z):
    """Clearing and deadweight costs only, several steps: L_sys and the failed set are monotone."""
    s = random_state(seed, n)
    cfg = model_config(s, steps=4, firesale_on=False, run_on=False)
    lo = run(cfg, s, lending(s), _shock(s, [min(x, y), z]), 0)
    hi = run(cfg, s, lending(s), _shock(s, [max(x, y), z]), 0)
    assert hi.l_sys >= lo.l_sys - _tol(s)
    assert np.all(hi.failed[lo.failed])


def test_mark_to_market_is_path_dependent():
    """Why multi-step L_sys need not be monotone (ADR-0029 pt 8, G74): selling Q in two rounds of Q/2 books
    less mark-to-market loss than one sale of Q (the units sold first escape the second price fall)."""
    s = random_state(5, 3, n_rest=0).replace(holdings=np.array([[100.0], [0.0], [0.0]]))
    p = FireSaleParams([1.0], [100.0], enabled=True)  # test values
    once = firesale_round(s, [40.0, 0.0, 0.0], p)
    idle = firesale_round(s, [0.0, 0.0, 0.0], p)
    q = once.sold[0, 0]
    # sell the same units in two rounds of q/2 each (demand in value at the round's price)
    r1 = firesale_round(s, [q / 2 * np.exp(-q / 2 / 100.0), 0, 0], p)
    r2 = firesale_round(r1.state, [q / 2 * np.exp(-q / 100.0), 0, 0], p)
    assert r2.state.sold[0] == pytest.approx(q, rel=1e-9)
    assert r2.state.prices[0] == pytest.approx(once.state.prices[0], rel=1e-9)
    assert r2.state.cum_mtm_loss[0] < once.state.cum_mtm_loss[0] - 1.0
    assert idle.mtm_loss.sum() == 0


# --- scale invariance (CHF x c) -----------------------------------------------------------------------------


@invariant
@pytest.mark.parametrize("c", [1e-3, 1e6])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_units_scale_invariance(c, seed):
    """CHF x c (fire-sale depth x c): same failures, steps and prices; every money outcome x c."""
    s = random_state(seed, 8, k=2)
    fr = [0.25, 0.15]
    a = run(model_config(s, steps=5), s, lending(s), _shock(s, fr), 0)
    sc = scaled(s, c)
    b = run(model_config(sc, steps=5, depth=150.0 * c), sc, lending(sc), _shock(sc, fr), 0)
    assert np.array_equal(a.failed_solvency, b.failed_solvency)
    assert np.array_equal(a.failed_liquidity, b.failed_liquidity)
    assert np.array_equal(a.failure_step, b.failure_step) and a.steps == b.steps
    assert np.allclose(a.price_path, b.price_path, rtol=1e-11)
    oa, ob = a.outcomes(), b.outcomes()
    money = ("L_sys", "L_shareholders_banks", "L_shareholders_rest", "L_ext", "L_senior", "L_deadweight",
             "direct_credit_loss", "mtm_loss", "LiqShort", "clearing_shortfall")
    for key in money:
        assert ob[key] == pytest.approx(c * oa[key], rel=1e-9, abs=1e-9 * c * s.total_assets.sum()), key
    for key in ("F_n", "F_a", "F_solvency", "F_liquidity", "TTF", "steps"):
        assert ob[key] == oa[key], key


# --- order of a step, stop rule, failed banks ---------------------------------------------------------------


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), x=st.floats(0.0, 1.0), f=st.floats(0.0, 0.9),
       clearing=st.booleans(), firesale=st.booleans(), run_on=st.booleans(), dw=st.booleans())
def test_one_step_equals_the_reviewed_one_step_chain(seed, n, x, f, clearing, firesale, run_on, dw):
    """T = 1 reproduces engine_helpers.one_step (the order reviewed in PR #11) exactly (ADR-0029 pt 3)."""
    s = random_state(seed, n)
    cfg = model_config(s, steps=1, funding_drop=f, clearing=clearing, firesale_on=firesale, run_on=run_on,
                       default_costs=dw, deadweight_rate=0.1)
    r = run(cfg, s, lending(s), _shock(s, [x]), 0)
    ref = one_step(s, StepParams(mortgage_loss=x, corporate_loss=x, funding_drop=f,
                                 run=RunParams(0.03, 0.15, enabled=run_on),
                                 firesale=FireSaleParams([1.0], [150.0], enabled=firesale), clearing=clearing,
                                 solvency_threshold=0.0, deadweight_rate=0.1, default_costs=dw))
    assert r.loss == ref.loss
    assert np.array_equal(r.failed, ref.check.failed)
    assert np.array_equal(r.final_state.prices, ref.state.prices)
    assert np.array_equal(r.unmet[0], ref.liquidity.unmet)


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), x=st.floats(0.0, 0.6), f=st.floats(0.0, 0.5))
def test_early_stop_is_an_exact_fixed_point(seed, n, x, f):
    """A run that stopped early (tolerance 0) has the outcomes of the same run forced to the horizon."""
    s = random_state(seed, n)
    cfg = model_config(s, steps=8, funding_drop=f)
    short = run(cfg, s, lending(s), _shock(s, [x]), 0)
    padded = run(cfg, s, lending(s), _shock(s, [x] + [0.0] * 7), 0)  # last_step = 8: no early stop
    assert padded.steps == 8
    if short.stationary:
        assert short.steps <= 8
        assert short.outcomes() | {"steps": 0.0} == padded.outcomes() | {"steps": 0.0}
        assert np.array_equal(short.price_path[-1], padded.price_path[-1])
    else:
        assert short.steps == 8 and _arrays_equal(short.records, padded.records)


def test_positive_tolerance_stops_earlier_or_equal():
    s = random_state(6, 8)
    shock = _shock(s, [0.5])
    exact = run(model_config(s, steps=12), s, lending(s), shock, 0)
    loose = run(model_config(s, steps=12, tol=1e-2), s, lending(s), shock, 0)
    assert loose.steps <= exact.steps


def test_persistent_run_reaches_the_horizon():
    """A bank below tau_run keeps losing omega x deposits every step: no exact fixed point before T."""
    s = random_state(7, 4, n_rest=1)
    i = 0
    extra = np.where(np.arange(4) == i, 1e6, 0.0)  # never short of liquidity, same equity
    s = s.replace(buffer=s.buffer + extra, other_liabilities=s.other_liabilities + extra)
    shock = DirectLossShock(np.where(np.arange(4) == i, s.mortgages, 0.0), np.zeros(4))
    r = run(model_config(s, steps=6, funding_drop=0.0), s, lending(s), shock, 0)
    assert r.steps == 6 and not r.stationary
    assert all(rec.run_triggered[i] for rec in r.records)


def test_failed_bank_stays_subject_to_runs():
    """No resolution regime (ADR-0029 pt 5): a failed bank keeps clearing and keeps facing runs."""
    s = random_state(8, 4, n_rest=1)
    shock = DirectLossShock(np.where(np.arange(4) == 0, s.mortgages, 0.0),
                            np.where(np.arange(4) == 0, s.corporate_loans, 0.0))
    r = run(model_config(s, steps=3, funding_drop=0.0), s, lending(s), shock, 0)
    assert r.failed[0] and r.failure_step[0] == 1
    assert r.records[1].run_triggered[0] and r.records[1].outflow[0] > 0


def test_funding_shock_only_for_liquidity_and_combined():
    s = random_state(9, 5)
    cases = (("rate", False), ("housing", False), ("liquidity", True), ("combined", True))
    for shock_type, expected in cases:
        cfg = model_config(s, shock_type=shock_type, run_on=False)
        r = run(cfg, s, lending(s), DirectLossShock.none(5), 0)
        assert bool(r.records[0].funding_outflow.sum() > 0) == expected, shock_type
        assert np.allclose(r.records[0].funding_outflow, 0.2 * s.deposits if expected else 0.0)


def test_liquidity_shock_refuses_credit_losses():
    s = random_state(10, 5)
    with pytest.raises(ValueError, match="liquidity shock"):
        run(model_config(s, shock_type="liquidity"), s, lending(s), _shock(s, [0.1]), 0)


def test_rest_nodes_never_fail_and_are_reported():
    s = random_state(11, 6, n_rest=2)
    shock = DirectLossShock(s.mortgages, s.corporate_loans)  # every loan book lost (test case)
    r = run(model_config(s), s, lending(s), shock, 0)
    assert not r.failed[s.is_rest].any()
    expected = {lab for lab, rest, nw in zip(s.labels, s.is_rest, r.net_worth, strict=True)
                if rest and nw <= 0}
    assert set(r.ros_insolvent) == expected


def test_outcome_definitions_on_a_hand_case():
    s = random_state(12, 5, n_rest=1)
    first = np.arange(5) == 0
    shock = DirectLossShock(np.where(first, s.mortgages, 0.0), np.where(first, s.corporate_loans, 0.0))
    r = run(model_config(s, steps=3, funding_drop=0.0, run_on=False), s, lending(s), shock, 0)
    assert r.failed_solvency[0] and r.n_failed >= 1 and r.ttf == 1.0
    a0 = s.total_assets
    assert r.failed_asset_share == pytest.approx(a0[r.failed].sum() / a0[s.is_bank].sum())
    assert r.price_path.shape == (r.steps + 1, 1) and r.unmet.shape == (r.steps, 5)
    assert set(r.outcomes()) == set(SCALAR_OUTCOMES) | {"price_class0"}


# --- config: refusals, channels, manifest -------------------------------------------------------------------


@pytest.mark.parametrize(("override", "match"), [
    ({"channels": {"housing": True}, "housing": {"credit_elasticity": None}}, "G11"),
    ({"channels": {"ai_signal": True}}, "G83"),
    ({"contagion": "debtrank"}, "debtrank"),
    ({"firesale": {"price_impact_form": "linear"}}, "linear"),
    ({"firesale": {"impact": None}}, "G64"),
    ({"firesale": {"depth": None}}, "G64"),
    ({"deposit_run": {"capital_threshold": None}}, "G65"),
    ({"deposit_run": {"outflow_share": None}}, "G65"),
    ({"failure": {"deadweight_cost_rate": None}}, "G67"),
    ({"n_banks": 99}, "G73"),
    ({"include_rest_of_system": False}, "rest-of-system"),
])
def test_engine_refuses_what_it_cannot_run(override, match):
    s = random_state(13, 5, n_rest=1)
    with pytest.raises(EngineConfigError, match=match):
        run(model_config(s, **override), s, lending(s), DirectLossShock.none(5), 0)


def test_base_yaml_is_refused_as_is():
    """base.yaml has the channels on and their parameters null (no sourced values): explicit refusal."""
    from pathlib import Path

    from financeos.config import load_config

    cfg = load_config(Path(__file__).resolve().parents[1] / "experiments/configs/base.yaml").model
    with pytest.raises(EngineConfigError):
        EngineParams.from_config(cfg)


def test_null_parameters_are_fine_when_their_channel_is_off():
    s = random_state(14, 5)
    cfg = model_config(s, firesale_on=False, run_on=False, default_costs=False, deadweight_rate=None,
                       deposit_run={"capital_threshold": None, "outflow_share": None},
                       firesale={"impact": None, "depth": None})
    assert cfg.firesale.impact is None and cfg.deposit_run.outflow_share is None
    r = run(cfg, s, lending(s), _shock(s, [0.3]), 0)
    assert r.mtm_loss == 0 and r.loss.deadweight == 0


@pytest.mark.parametrize("combo", list(itertools.product([False, True], repeat=4)))
def test_every_channel_combination_runs(combo):
    """Ablation: every on/off combination of clearing, fire sale, run, default costs (ADR-0030 pt 5)."""
    clearing, firesale, run_on, dw = combo
    s = random_state(15, 7, k=2)
    cfg = model_config(s, clearing=clearing, firesale_on=firesale, run_on=run_on, default_costs=dw)
    r = run(cfg, s, lending(s), _shock(s, [0.35, 0.1]), 0)
    if not firesale:
        assert r.mtm_loss == 0 and np.all(r.price_path == 1.0)
    if not run_on:
        assert all(not rec.run_triggered.any() for rec in r.records)
    if not dw:
        assert r.loss.deadweight == 0
    if not clearing:
        assert r.clearing_shortfall == 0
    assert r.manifest["parameters"]["clearing"] is clearing


def test_manifest_records_provenance():
    s = random_state(16, 5)
    cfg = model_config(s)
    shock = _shock(s, [0.2])
    r = run(cfg, s, lending(s), shock, 3, data_hashes={"bank_table": "abc123"})
    m = r.manifest
    assert m["seed"] == 3 and m["data"] == {"bank_table": "abc123"}
    assert m["config"] == dataclasses.asdict(cfg)
    assert m["inputs"]["shock_sha256"] == shock.fingerprint()
    assert m["inputs"]["network_sha256"] == digest(lending(s))
    assert isinstance(m["git"], str) and m["git"]
    assert m["parameters"]["firesale_impact"] == 1.0 and m["parameters"]["steps"] == 4


def test_run_band_reports_ranges_with_their_networks():
    s = random_state(17, 6)
    cfg = model_config(s, network={"method": "ensemble", "draws": 4})
    nets = band_for_config(cfg, s, seed=0)
    band = run_band(cfg, s, nets, _shock(s, [0.4]), 0)
    assert band.networks == tuple(nets)
    for key, rng in band.ranges.items():
        vals = [r.outcomes()[key] for r in band.results.values()]
        assert rng.minimum == min(vals) and rng.maximum == max(vals)
        assert band.results[rng.argmin].outcomes()[key] == rng.minimum
        assert band.results[rng.argmax].outcomes()[key] == rng.maximum
    assert set(band.manifest["networks"]) == set(nets)


@pytest.mark.parametrize(("method", "names"), [("maximum_entropy", ["maxent"]), ("acvp", ["acvp"]),
                                                ("minimum_density", ["greedy"])])
def test_band_for_single_method(method, names):
    s = random_state(18, 5)
    assert list(band_for_config(model_config(s, network={"method": method, "draws": 1}), s, 0)) == names


def test_state_must_be_initial_and_seed_valid():
    s = random_state(19, 5)
    cfg = model_config(s)
    used = s.replace(cum_credit_loss=np.ones(5))
    with pytest.raises(ValueError, match="t = 0"):
        run(cfg, used, lending(s), DirectLossShock.none(5), 0)
    for bad in (-1, 1.5, True):
        with pytest.raises(ValueError, match="seed"):
            run(cfg, s, lending(s), DirectLossShock.none(5), bad)


def test_direct_loss_shock_checks():
    with pytest.raises(ValueError):
        DirectLossShock(np.ones(3), np.ones(4))
    with pytest.raises(ValueError):
        DirectLossShock(-np.ones(3), np.ones(3))
    shock = DirectLossShock(np.ones((2, 3)), np.zeros((2, 3)))
    assert shock.last_step == 2
    s = random_state(20, 3)
    rng = np.random.default_rng(0)
    assert np.array_equal(shock.credit_losses(3, s, rng)[0], np.zeros(3))
    with pytest.raises(ValueError, match="nodes"):
        DirectLossShock.none(4).credit_losses(1, s, rng)


def test_config_keys_are_required_and_nullable():
    """ADR-0030: the new keys may be null but never omitted."""
    from pathlib import Path

    import yaml

    from financeos.config.schema import ModelConfig, build

    base = yaml.safe_load((Path(__file__).resolve().parents[1] / "experiments/configs/base.yaml").read_text())
    d = yaml.safe_load(yaml.safe_dump(base))
    d["firesale"]["impact"] = None
    assert build(ModelConfig, d).firesale.impact is None
    for section, key in (("firesale", "impact"), ("firesale", "depth"), ("deposit_run", "capital_threshold"),
                         ("deposit_run", "outflow_share"), ("failure", "deadweight_cost_rate"),
                         ("time", "convergence_tol")):
        d = yaml.safe_load(yaml.safe_dump(base))
        del d[section][key]
        with pytest.raises(ConfigError, match=key):
            build(ModelConfig, d)


# --- the 2025 data: no shock on the reporting band ----------------------------------------------------------


@pytest.fixture(scope="module")
def state_2025(banks_dir):
    from financeos.data import build as B
    from financeos.engine.state import build_state
    from financeos.network.reconstruct import maximum_entropy

    bb = B.build(banks_dir, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)
    m = bb.interbank["creditor_exact"]
    return build_state(bb.table, m, maximum_entropy(m.assets, m.liabilities)), B.table_digest(bb.table)


@invariant
def test_2025_no_shock_band_no_failure_no_loss(state_2025):
    """Invariant 1 on the data (main marginals), over maxent, ACvP, greedy and 3 ensemble draws, every
    implemented channel on with TEST VALUES: no failure, no shortfall, no loss, no outflow. Output names no
    bank (Hard Rule 6)."""
    s, table_digest = state_2025
    cfg = model_config(s, shock_type="rate", network={"method": "ensemble", "draws": 3})
    band = run_band(cfg, s, band_for_config(cfg, s, seed=0), DirectLossShock.none(s.n), 0,
                    data_hashes={"bank_table": table_digest})
    assert len(band.results) == 6
    for r in band.results.values():
        assert r.n_failed == 0 and r.liq_short == 0 and r.stationary and r.steps == 1
        assert abs(r.l_sys) <= 1e-9 * s.total_assets.sum()
        assert r.clearing_shortfall <= 1e-9 * r.p_bar.max()
        assert r.manifest["data"]["bank_table"] == table_digest
    assert band.ranges["L_sys"].maximum <= 1e-9 * s.total_assets.sum()
