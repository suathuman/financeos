"""`credit.housing` (spec 01 section 5.3.1, ADR-0040): national house-price index, credit growth from lending
capacity, collateral LGD, placement in `engine.run`.

Checks: channel off = the PR #15 outputs (stored before the channel existed); inert channel on = channel off
bit for bit; no shock -> index unchanged; hand formulas and the run's step records; ADR-0007 neutralities with
the channel on (Hypothesis, with the AI-signal channel, fire sales and runs); same seed bit-identical; scale
invariance; monotonicity only where guaranteed (LGD in the index, index over the steps, losses / failures /
L_sys in housing_drop, eta and o without fire sales, runs and AI signal); refusals. Every parameter value is a
TEST VALUE (engine_helpers), not a sourced number (G11, G95, G96); no output here is a result.
"""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pytest
from engine_helpers import TEST_HOUSING, TEST_MORTGAGE, housing_config, lending, random_state, scaled
from golden_pr15 import GOLDEN as GOLDEN15
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.config.schema import ConfigError
from financeos.credit import decisions
from financeos.credit.housing import (
    HOUSING_TYPES,
    CollateralSource,
    HousingConfigError,
    HousingParams,
    collateral_shortfall,
    credit_growth,
    mortgage_lgd,
    node_capacity,
    update_hpi,
)
from financeos.engine.run import DirectLossShock, EngineConfigError, run

invariant = pytest.mark.invariant

# a setting in which the channel acts (test values): combined shock with a large house-price fall, losses
# booked over three steps so the credit-growth feedback reaches later losses
ACTIVE = dict(theta=0.2, alpha=0.6, funding_drop=0.1, size_bp=60.0, housing_drop=0.3, loss_steps=3)
OFF_AMPL = dict(firesale_on=False, run_on=False)  # fire sales and runs off (monotonicity is guaranteed)
LTV, W, C = np.array(TEST_HOUSING["ltv"]), np.array(TEST_HOUSING["ltv_weights"]), TEST_HOUSING["sale_cost"]
LGD_M = TEST_MORTGAGE["lgd"]


def _run(cfg, s, seed=0):
    return run(cfg, s, lending(s), decisions.CreditShock.from_config(cfg), seed)


def _same(r1, r2) -> bool:
    """Bit-identical outcome vector (incl. HPI and dCredit), records of the channels, final balance sheets."""
    if r1.outcomes() != r2.outcomes():
        return False
    pairs = [(r1.net_worth, r2.net_worth), (r1.payments, r2.payments), (r1.price_path, r2.price_path),
             (r1.hpi_path, r2.hpi_path), (r1.lending, r2.lending), (r1.ai_reacted, r2.ai_reacted),
             (r1.public_signal, r2.public_signal)]
    pairs += [(getattr(r1.final_state, f.name), getattr(r2.final_state, f.name))
              for f in dataclasses.fields(r1.final_state) if isinstance(getattr(r1.final_state, f.name),
                                                                         np.ndarray)]
    return all(np.array_equal(a, b, equal_nan=True) for a, b in pairs)


def _same_except_housing_records(r1, r2) -> bool:
    """`_same` and every step record field except the housing ones (NaN off, numbers on)."""
    if not _same(r1, r2) or len(r1.records) != len(r2.records):
        return False
    skip = {"hpi", "mortgage_lgd", "credit_growth"}
    for x, y in zip(r1.records, r2.records, strict=True):
        for f in dataclasses.fields(x):
            if f.name not in skip and not np.array_equal(getattr(x, f.name), getattr(y, f.name),
                                                         equal_nan=True):
                return False
    return True


# --- pure functions -----------------------------------------------------------------------------------------


def test_shortfall_and_lgd_hand_values():
    """Two buckets LTV 0.5 / 1.0 (shares 1/2), sale cost 0.2: S(0.8) = 0.5 (1 - 0.64) = 0.18, S(1) = 0.1,
    LGD(0.8) = 0.3 + 0.08 = 0.38 at LGD_m = 0.3; LGD(1) = LGD_m exactly; the cap at 1 binds at h = 0."""
    ltv, w = np.array([0.5, 1.0]), np.array([0.5, 0.5])
    assert collateral_shortfall(0.8, ltv, w, 0.2) == pytest.approx(0.18, abs=1e-15)
    assert collateral_shortfall(1.0, ltv, w, 0.2) == pytest.approx(0.1, abs=1e-15)
    assert mortgage_lgd(0.8, 0.3, ltv, w, 0.2) == pytest.approx(0.38, abs=1e-15)
    assert mortgage_lgd(1.0, 0.3, ltv, w, 0.2) == 0.3
    assert mortgage_lgd(0.0, 0.95, ltv, w, 0.2) == 1.0


_ltv = st.lists(st.floats(0.05, 3.0), min_size=1, max_size=6)


@settings(max_examples=200, deadline=None)
@given(ltv=_ltv, c=st.floats(0, 0.99), h1=st.floats(0, 1), dh=st.floats(0, 1), lgd0=st.floats(0, 1),
       seed=st.integers(0, 1000))
def test_lgd_is_non_increasing_in_the_index(ltv, c, h1, dh, lgd0, seed):
    """ADR-0040 pt 4: a lower index never lowers the shortfall or the LGD; LGD in [LGD_m, 1] for h <= 1."""
    w = np.random.default_rng(seed).dirichlet(np.ones(len(ltv)))
    h2 = min(1.0, h1 + dh)
    s_lo, s_hi = collateral_shortfall(h1, ltv, w, c), collateral_shortfall(h2, ltv, w, c)
    assert 0.0 <= s_hi <= s_lo + 1e-15 and s_lo <= 1.0 + 1e-12
    g_lo, g_hi = mortgage_lgd(h1, lgd0, ltv, w, c), mortgage_lgd(h2, lgd0, ltv, w, c)
    assert g_hi <= g_lo
    assert lgd0 <= g_hi <= 1.0 and lgd0 <= g_lo <= 1.0
    assert mortgage_lgd(1.0, lgd0, ltv, w, c) == lgd0


def test_index_update_and_credit_growth_hand_values():
    assert update_hpi(1.0, 2.0, 0.0, 0.15) == 0.85
    assert update_hpi(0.85, 2.0, -0.01, 0.0) == pytest.approx(0.85 * 0.98, abs=1e-15)
    assert update_hpi(0.7, 2.0, 0.0, 0.0) == 0.7  # nothing moves: unchanged bit for bit
    books = np.array([100.0, 300.0, 600.0])
    is_bank = np.array([True, True, False])
    cap = node_capacity(is_bank, np.array([True, False, True]), np.array([True, False, False]), 0.5)
    assert np.array_equal(cap, [0.5, 0.0, 1.0])  # rest node: 1 (no lending decision)
    assert credit_growth(books, cap, 0.05) == pytest.approx(-0.05 * (100 * 0.5 + 300 * 1.0) / 1000, abs=1e-15)
    assert credit_growth(books, np.ones(3), 0.05) == 0.0  # no cut, no failure: no deviation
    assert credit_growth(np.zeros(3), cap, 0.05) == 0.0  # no mortgage book: no credit growth to deviate
    assert credit_growth(np.array([-2e-10, 50.0, 0.0]), np.array([0.0, 1.0, 1.0]), 0.1) == 0.0  # residual


def test_housing_types_match_the_credit_layer():
    assert decisions.HOUSING_TYPES == HOUSING_TYPES == ("housing", "combined")


# --- parameters and config ----------------------------------------------------------------------------------


def test_null_parameters_are_refused_with_their_gap():
    s = random_state(1, 5)
    for key, gap in (("credit_elasticity", "G11"), ("origination_rate", "G95"), ("ltv", "G96"),
                     ("ltv_weights", "G96"), ("sale_cost", "G96")):
        cfg = housing_config(s, housing={key: None})
        with pytest.raises(HousingConfigError, match=gap):
            HousingParams.from_config(cfg)
        with pytest.raises(EngineConfigError, match=gap):
            _run(cfg, s)


@pytest.mark.parametrize(("override", "match"), [
    ({"credit_elasticity": -0.1}, "credit_elasticity"),
    ({"origination_rate": 1.5}, "origination_rate"),
    ({"sale_cost": 1.0}, "sale_cost"),
    ({"ltv": [0.5, 0.0]}, "ltv"),
    ({"ltv": [0.5]}, "ltv_weights"),
    ({"ltv_weights": [0.5, 0.5, 0.5, -0.5]}, "ltv_weights"),
    ({"ltv_weights": [0.3, 0.3, 0.3, 0.3]}, "sum"),
    ({"credit_elasticity": 25.0, "origination_rate": 0.04}, "eta"),
    ({"ltv": []}, "ltv"),
])
def test_config_domains(override, match):
    with pytest.raises(ConfigError, match=match):
        housing_config(random_state(1, 5), housing=override)


def test_engine_refusals():
    s = random_state(2, 5)
    cfg = housing_config(s, **ACTIVE)
    with pytest.raises(EngineConfigError, match="mortgage LGD"):
        run(cfg, s, lending(s), DirectLossShock.none(s.n), 0)
    # S(1) = 1 - 0.9 / 2 = 0.55 > LGD_m 0.45: the observed LGD cannot be below the collateral shortfall
    bad = housing_config(s, housing={"ltv": [2.0], "ltv_weights": [1.0]}, **ACTIVE)
    with pytest.raises(EngineConfigError, match="S\\(1\\)"):
        _run(bad, s)
    assert isinstance(decisions.CreditShock.from_config(cfg), CollateralSource)
    assert not isinstance(DirectLossShock.none(3), CollateralSource)
    assert decisions.CreditShock.from_config(cfg).mortgage_lgd == LGD_M


def test_scenario_drop_only_for_housing_types():
    s = random_state(1, 5)
    for stype in ("rate", "housing", "liquidity", "combined"):
        p = HousingParams.from_config(housing_config(s, shock_type=stype, housing_drop=0.2))
        assert p.scenario_drop == (0.2 if stype in HOUSING_TYPES else 0.0)


# --- channel off = PR #15; inert channel = off --------------------------------------------------------------


def _compare(got, want, where: str) -> None:
    if isinstance(want, dict):
        assert set(want) <= set(got), where
        for k in want:
            _compare(got[k], want[k], f"{where}.{k}")
        return
    if isinstance(want, list) and want and isinstance(want[0], dict):
        assert len(got) == len(want), where
        for i, (g, w) in enumerate(zip(got, want, strict=True)):
            _compare(g, w, f"{where}[{i}]")
        return
    if want is None:
        assert got is None, where
        return
    g, w = np.asarray(got), np.asarray(want)
    assert g.shape == w.shape, where
    if g.dtype.kind in "biUO" or w.dtype.kind in "biUO":
        assert np.array_equal(g, w), where
    else:
        scale = max(float(np.nanmax(np.abs(w[np.isfinite(w)]), initial=1.0)), 1.0)
        assert np.allclose(g, w, rtol=1e-12, atol=1e-12 * scale, equal_nan=True), where


@invariant
def test_channel_off_reproduces_the_pr15_outputs():
    """ADR-0040 pt 10: with `channels.housing` off every PR #15 output is unchanged (stored from the PR #15
    code in a separate commit; compared to 1e-12, cross-platform bit identity is not expected)."""
    from golden_pr15 import cases, snapshot

    data = json.loads(GOLDEN15.read_text())
    built = {name: (cfg, s, shock, seed) for name, cfg, s, shock, seed in cases()}
    assert set(built) == set(data["cases"])
    assert any(cfg.channels.ai_signal for cfg, *_ in built.values())
    for name, want in data["cases"].items():
        cfg, s, shock, seed = built[name]
        assert not cfg.channels.housing
        r = run(cfg, s, lending(s), shock, seed)
        _compare(snapshot(r), want, name)
        assert np.all(r.hpi_path == 1.0) and r.outcomes()["HPI"] == 1.0
        assert all(np.isnan(x.mortgage_lgd) and np.isnan(x.credit_growth) for x in r.records)


@invariant
@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 1000),
       stype=st.sampled_from(["rate", "housing", "combined", "liquidity"]), ai_on=st.booleans(),
       zero=st.sampled_from(["credit_elasticity", "origination_rate"]))
def test_inert_channel_equals_channel_off(seed, n, run_seed, stype, ai_on, zero):
    """eta o = 0 and no house-price fall: the index stays 1, LGD(1) / LGD_m = 1.0 exactly, so the run equals
    the channel-off run bit for bit (balance sheets, outcomes, every non-housing record)."""
    s = random_state(seed, n)
    kw = dict(ACTIVE, shock_type=stype, housing_drop=0.0, ai_on=ai_on)
    on = _run(housing_config(s, housing={zero: 0.0}, **kw), s, run_seed)
    off = _run(housing_config(s, on=False, **kw), s, run_seed)
    assert np.all(on.hpi_path == 1.0)
    assert _same_except_housing_records(on, off)


@invariant
@settings(max_examples=20, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 1000), ai_on=st.booleans())
def test_no_shock_leaves_the_index_unchanged(seed, n, run_seed, ai_on):
    """No credit loss (type liquidity) and no funding outflow: no failure, no reaction, so g = 0 and the
    index stays 1 at every step (CLAUDE.md section 6 no-shock invariant with the channel on)."""
    s = random_state(seed, n)
    cfg = housing_config(s, **dict(ACTIVE, shock_type="liquidity", funding_drop=0.0, ai_on=ai_on))
    r = _run(cfg, s, run_seed)
    assert np.all(r.hpi_path == 1.0) and r.outcomes()["HPI"] == 1.0
    assert r.n_failed == 0 and r.clearing_shortfall == pytest.approx(0.0, abs=1e-9)
    assert all(x.credit_growth == 0.0 and x.mortgage_lgd == LGD_M for x in r.records)


def test_no_shock_on_the_2025_state():
    """The no-shock invariant with the channel on, on the 2025 state (test parameter values)."""
    from conftest import COMMITTED_BANKS

    from financeos.data import build as B
    from financeos.engine.state import build_state
    from financeos.network.reconstruct import maximum_entropy

    bb = B.build(COMMITTED_BANKS, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)
    mg = bb.interbank["creditor_exact"]
    s = build_state(bb.table, mg, maximum_entropy(mg.assets, mg.liabilities))
    cfg = housing_config(s, depth=20_000.0, **dict(ACTIVE, shock_type="liquidity", funding_drop=0.0))
    r = _run(cfg, s, 0)
    assert np.all(r.hpi_path == 1.0) and r.n_failed == 0


# --- the formulas inside a run ------------------------------------------------------------------------------


def test_run_records_follow_the_formulas():
    """Per step: HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t), g_t from the step's lending set and reactions,
    LGD_t = min(1, LGD_m + S(HPI_t) - S(1)); booked losses = scheduled mortgage loss x LGD_t / LGD_m +
    corporate loss. Checked on a run in which failures, reactions and the scenario fall all move the index."""
    s = random_state(1, 7, k=1, n_rest=1)
    cfg = housing_config(s, ai_on=True, **ACTIVE)
    shock = decisions.CreditShock.from_config(cfg)
    r = run(cfg, s, lending(s), shock, 1)
    eta, o = TEST_HOUSING["credit_elasticity"], TEST_HOUSING["origination_rate"]
    books = np.maximum(s.mortgages, 0.0)
    h, g = 1.0, 0.0
    sched = shock.realization.schedule
    expected = np.zeros(s.n)
    assert r.ai_reacted.any() and r.n_failed > 0
    for t, rec in enumerate(r.records, start=1):
        h = h * (1.0 + eta * g - (0.3 if t == 1 else 0.0))
        assert rec.hpi == pytest.approx(h, rel=1e-14) and r.hpi_path[t] == rec.hpi
        lgd = min(1.0, LGD_M + collateral_shortfall(h, LTV, W, C) - collateral_shortfall(1.0, LTV, W, C))
        assert rec.mortgage_lgd == pytest.approx(lgd, rel=1e-14)
        cap = np.where(s.is_bank, r.lending[t - 1] * np.where(r.ai_reacted[t - 1], 0.5, 1.0), 1.0)
        g = -o * float((books * (1.0 - cap)).sum() / books.sum())
        assert rec.credit_growth == pytest.approx(g, rel=1e-13, abs=1e-17)
        m, c = sched.credit_losses(t, s, np.random.default_rng(0))
        expected += m * (lgd / LGD_M) + c
    assert np.allclose(r.final_state.cum_credit_loss, expected, rtol=1e-12, atol=1e-9)
    assert np.all(np.diff(r.hpi_path) <= 0.0) and r.hpi_path[-1] < 0.7


def test_index_is_continued_to_the_horizon_after_an_early_stop():
    """After the fixed point g repeats, so HPI_T = HPI_steps (1 + eta g_steps)^(T - steps) (ADR-0040 pt 5)."""
    s = random_state(1, 7, k=1, n_rest=1)
    r = _run(housing_config(s, steps=40, run_on=False, **ACTIVE), s, 1)
    assert r.stationary and r.steps < 40
    g = r.records[-1].credit_growth
    assert g < 0  # failed banks keep the index falling after the stop
    want = r.hpi_path[-1]
    for _ in range(40 - r.steps):
        want = want * (1.0 + TEST_HOUSING["credit_elasticity"] * g - 0.0)
    assert r.outcomes()["HPI"] == want


def test_the_channel_changes_losses_and_the_feedback_needs_later_losses():
    s = random_state(1, 7, k=1, n_rest=1)
    off = _run(housing_config(s, on=False, **ACTIVE), s, 1)
    on = _run(housing_config(s, **ACTIVE), s, 1)
    assert on.direct_credit_loss > off.direct_credit_loss
    # loss_steps = 1: only the scenario fall reaches losses; the credit-growth feedback (eta) changes nothing
    one = dict(ACTIVE, loss_steps=1)
    a = _run(housing_config(s, **one), s, 1)
    b = _run(housing_config(s, housing={"credit_elasticity": 9.0}, **one), s, 1)
    assert a.direct_credit_loss == b.direct_credit_loss and a.hpi_path[-1] > b.hpi_path[-1]


# --- ADR-0007 neutralities with the channel on --------------------------------------------------------------

_channels = st.fixed_dictionaries({"clearing": st.booleans(), "run_on": st.booleans(),
                                   "default_costs": st.booleans(), "ai_on": st.booleans()})


@invariant
@settings(max_examples=30, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), theta=st.floats(0.0, 0.9), r1=st.floats(0, 1),
       r2=st.floats(0, 1), assignment=st.sampled_from(["by_size", "random"]), providers=st.integers(1, 3),
       ch=_channels, run_seed=st.integers(0, 1000))
def test_alpha_zero_makes_rho_irrelevant_with_housing_on(seed, n, theta, r1, r2, assignment, providers, ch,
                                                         run_seed):
    s = random_state(seed, n)
    kw = dict(ACTIVE, theta=theta, alpha=0.0, assignment=assignment, providers=providers, **ch)
    assert _same(_run(housing_config(s, rho_A=r1, **kw), s, run_seed),
                 _run(housing_config(s, rho_A=r2, **kw), s, run_seed))


@invariant
@settings(max_examples=30, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), theta=st.floats(0.0, 0.9), a1=st.floats(0, 1),
       a2=st.floats(0, 1), as1=st.sampled_from(["by_size", "random"]),
       as2=st.sampled_from(["by_size", "random"]), p1=st.integers(1, 3), ch=_channels,
       run_seed=st.integers(0, 1000))
def test_equal_technologies_make_alpha_irrelevant_with_housing_on(seed, n, theta, a1, a2, as1, as2, p1, ch,
                                                                  run_seed):
    s = random_state(seed, n)
    kw = dict(ACTIVE, theta=theta, accuracy_gain=0.0, rho_A=0.0, providers=p1, **ch)
    kw.pop("alpha")
    assert _same(_run(housing_config(s, alpha=a1, assignment=as1, **kw), s, run_seed),
                 _run(housing_config(s, alpha=a2, assignment=as2, **kw), s, run_seed))


def test_housing_neutrality_tests_are_not_trivial():
    """In the settings above the index moves, and outside the neutral cases rho_A and alpha change it."""
    s = random_state(1, 7, k=1, n_rest=1)
    base = dict(ACTIVE, ai_on=True)
    lo = [_run(housing_config(s, rho_A=0.0, **base), s, k) for k in range(6)]
    hi = [_run(housing_config(s, rho_A=1.0, **base), s, k) for k in range(6)]
    assert all(r.hpi_path[-1] < 1.0 for r in lo)
    assert any(a.hpi_path[-1] != b.hpi_path[-1] for a, b in zip(lo, hi, strict=True))


# --- determinism and scale ----------------------------------------------------------------------------------


@invariant
@settings(max_examples=15, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 10_000),
       ai_on=st.booleans())
def test_same_config_and_seed_bit_identical_with_housing_on(seed, n, run_seed, ai_on):
    s = random_state(seed, n)
    cfg = housing_config(s, ai_on=ai_on, providers=2, **ACTIVE)
    r1, r2 = _run(cfg, s, run_seed), _run(cfg, s, run_seed)
    assert _same(r1, r2) and r1.manifest == r2.manifest
    for x, y in zip(r1.records, r2.records, strict=True):
        for f in dataclasses.fields(x):
            assert np.array_equal(getattr(x, f.name), getattr(y, f.name), equal_nan=True), f.name


@invariant
@pytest.mark.parametrize("c", [1e-3, 1e6])
def test_units_scale_invariance_with_housing_on(c):
    """CHF x c (fire-sale depth x c): amounts x c; index, LGD, credit growth, failures unchanged."""
    s = random_state(1, 7, k=1, n_rest=1)
    r = _run(housing_config(s, ai_on=True, **ACTIVE), s, 1)
    rb = _run(housing_config(s, ai_on=True, depth=150.0 * c, **ACTIVE), scaled(s, c), 1)
    assert r.hpi_path[-1] < 0.7 and r.n_failed > 0
    assert rb.l_sys == pytest.approx(c * r.l_sys, rel=1e-9)
    assert rb.direct_credit_loss == pytest.approx(c * r.direct_credit_loss, rel=1e-9)
    assert np.allclose(rb.hpi_path, r.hpi_path, rtol=1e-12, atol=0.0)
    assert np.array_equal(rb.failed, r.failed) and np.array_equal(rb.ai_reacted, r.ai_reacted)
    assert np.allclose([x.mortgage_lgd for x in rb.records], [x.mortgage_lgd for x in r.records], rtol=1e-12)


# --- monotonicity where it is guaranteed (ADR-0040 pt 11; the rest is G98) ----------------------------------


@settings(max_examples=30, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 1000),
       ai_on=st.booleans(), firesale=st.booleans())
def test_index_never_rises(seed, n, run_seed, ai_on, firesale):
    s = random_state(seed, n)
    r = _run(housing_config(s, ai_on=ai_on, firesale_on=firesale, **ACTIVE), s, run_seed)
    assert np.all(np.diff(r.hpi_path) <= 0.0) and np.all(r.hpi_path > 0.0) and r.hpi_path[0] == 1.0
    assert all(LGD_M <= x.mortgage_lgd <= 1.0 and -TEST_HOUSING["origination_rate"] <= x.credit_growth <= 0.0
               for x in r.records)


def _monotone(lo, hi, scale) -> None:
    assert np.all(hi.hpi_path[: min(len(hi.hpi_path), len(lo.hpi_path))]
                  <= lo.hpi_path[: min(len(hi.hpi_path), len(lo.hpi_path))] + 1e-15)
    assert hi.outcomes()["HPI"] <= lo.outcomes()["HPI"] + 1e-15
    assert hi.direct_credit_loss >= lo.direct_credit_loss - 1e-12 * scale
    assert np.all(hi.final_state.cum_credit_loss >= lo.final_state.cum_credit_loss - 1e-12 * scale)
    assert hi.n_failed >= lo.n_failed and np.all(hi.failed >= lo.failed)
    assert hi.l_sys >= lo.l_sys - 1e-9 * scale


@invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 1000),
       d1=st.floats(0, 0.6), dd=st.floats(0, 0.39), clearing=st.booleans(), default_costs=st.booleans(),
       stype=st.sampled_from(["housing", "combined"]))
def test_losses_are_monotone_in_the_house_price_fall(seed, n, run_seed, d1, dd, clearing, default_costs,
                                                     stype):
    """Fire sales, runs and AI signal off: a larger fall lowers the index path and never lowers direct losses,
    failures or L_sys (ADR-0040 pt 11)."""
    s = random_state(seed, n)
    kw = dict(ACTIVE, shock_type=stype, clearing=clearing, default_costs=default_costs, **OFF_AMPL)
    kw.pop("housing_drop")
    lo = _run(housing_config(s, housing_drop=d1, **kw), s, run_seed)
    hi = _run(housing_config(s, housing_drop=d1 + dd, **kw), s, run_seed)
    _monotone(lo, hi, max(float(np.abs(s.total_assets).max()), 1.0))


@invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 1000),
       e1=st.floats(0, 5), de=st.floats(0, 4.5), o1=st.floats(0, 0.05), do=st.floats(0, 0.05),  # eta o < 1
       clearing=st.booleans())
def test_losses_are_monotone_in_the_feedback_strength(seed, n, run_seed, e1, de, o1, do, clearing):
    """Fire sales, runs and AI signal off: a larger eta or o never raises the index or lowers losses."""
    s = random_state(seed, n)
    kw = dict(ACTIVE, clearing=clearing, **OFF_AMPL)
    lo = _run(housing_config(s, housing={"credit_elasticity": e1, "origination_rate": o1}, **kw), s, run_seed)
    hi = _run(housing_config(s, housing={"credit_elasticity": e1 + de, "origination_rate": o1 + do}, **kw), s,
              run_seed)
    _monotone(lo, hi, max(float(np.abs(s.total_assets).max()), 1.0))


@invariant
@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), clearing=st.booleans(), run_seed=st.integers(0, 99),
       ai_on=st.booleans())
def test_conservation_with_housing_on(seed, n, clearing, run_seed, ai_on):
    """L_sys = direct + mark-to-market (default costs off): the channel changes the direct losses, it
    creates none elsewhere (ADR-0028)."""
    s = random_state(seed, n)
    r = _run(housing_config(s, ai_on=ai_on, clearing=clearing, default_costs=False, **ACTIVE), s, run_seed)
    scale = max(float(np.abs(s.total_assets).max()), 1.0)
    assert r.l_sys == pytest.approx(r.direct_credit_loss + r.mtm_loss, abs=1e-9 * scale)


def test_all_channels_off_except_housing_l_sys_is_direct_losses():
    """CLAUDE.md section 6: every amplification channel and default costs off -> L_sys = direct losses. The
    housing channel only changes what the direct losses are (it is a credit-loss channel)."""
    s = random_state(1, 7, k=1, n_rest=1)
    off = dict(clearing=False, firesale_on=False, run_on=False, default_costs=False)
    r = _run(housing_config(s, **dict(ACTIVE, **off)), s, 0)
    scale = max(float(np.abs(s.total_assets).max()), 1.0)
    assert r.hpi_path[-1] < 1.0
    assert r.l_sys == pytest.approx(r.direct_credit_loss, abs=1e-9 * scale)
