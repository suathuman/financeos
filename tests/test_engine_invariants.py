"""CLAUDE.md section 6 invariants for the engine core pieces (ADR-0025..0028), on random states.

The pieces are chained for one step by `engine_helpers.one_step` (test-only; the loop is `engine.run`).
Parameter values are test values, not calibrated numbers.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from engine_helpers import StepParams, all_off, one_step, random_state, scaled
from hypothesis import example, given, settings
from hypothesis import strategies as st

from financeos.engine.firesale import FireSaleParams
from financeos.engine.liquidity import RunParams

pytestmark = pytest.mark.invariant


def _on(mort=0.0, corp=0.0, funding=0.0, dw_rate=0.0, default_costs=False, k=1, clearing=True,
        firesale=True, run=True, depth=150.0) -> StepParams:
    return StepParams(mortgage_loss=mort, corporate_loss=corp, funding_drop=funding,
                      run=RunParams(capital_threshold=0.03, outflow_share=0.15, enabled=run),
                      firesale=FireSaleParams(np.full(k, 1.0), np.full(k, depth), firesale),
                      clearing=clearing, solvency_threshold=0.0, deadweight_rate=dw_rate,
                      default_costs=default_costs)


def _rel(x: float, scale: float) -> float:
    return 1e-9 * max(abs(scale), 1.0)


@settings(max_examples=80, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 10), k=st.integers(1, 3))
def test_no_shock_no_failure_no_loss(seed, n, k):
    s = random_state(seed, n, k=k)
    r = one_step(s, _on(k=k, dw_rate=0.1, default_costs=True))
    assert not r.check.failed.any()
    assert np.max(r.clearing.shortfall) <= 1e-9 * max(r.clearing.p_bar.max(), 1.0)
    assert np.all(r.liquidity.outflow == 0) and np.all(r.liquidity.unmet == 0)
    assert np.array_equal(r.state.prices, s.prices)
    assert abs(r.loss.total) <= 1e-9 * s.total_assets.sum()


@settings(max_examples=120, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 10), mort=st.floats(0.0, 1.0),
       corp=st.floats(0.0, 1.0), funding=st.floats(0.0, 1.0))
def test_all_channels_off_loss_equals_direct_losses(seed, n, mort, corp, funding):
    """Every amplification channel and default costs off -> L_sys = sum of direct credit losses (spec 7)."""
    s = random_state(seed, n)
    p = StepParams(mortgage_loss=mort, corporate_loss=corp, funding_drop=funding, **all_off())
    r = one_step(s, p)
    assert r.loss.total == pytest.approx(r.direct, abs=_rel(0, s.total_assets.sum()))
    assert np.all(r.state.cum_mtm_loss == 0)


@settings(max_examples=120, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 10), k=st.integers(1, 3), mort=st.floats(0.0, 1.0),
       corp=st.floats(0.0, 1.0), funding=st.floats(0.0, 1.0), clearing=st.booleans())
def test_loss_conservation_with_channels_on(seed, n, k, mort, corp, funding, clearing):
    """No deadweight costs: clearing only moves losses between claimants, L_sys = direct + mark-to-market."""
    s = random_state(seed, n, k=k)
    r = one_step(s, _on(mort, corp, funding, k=k, clearing=clearing))
    expected = r.direct + float(r.state.cum_mtm_loss.sum())
    assert r.loss.total == pytest.approx(expected, abs=_rel(0, s.total_assets.sum()))


@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 10), mort=st.floats(0.0, 1.0), rate=st.floats(0.0, 1.0))
def test_deadweight_component_adds(seed, n, mort, rate):
    s = random_state(seed, n)
    r = one_step(s, _on(mort, mort, 0.2, dw_rate=rate, default_costs=True))
    dw = rate * s.total_assets[r.check.newly_failed].sum()
    assert r.loss.deadweight == pytest.approx(dw)
    assert r.loss.total == pytest.approx(r.direct + r.state.cum_mtm_loss.sum() + dw,
                                         abs=_rel(0, s.total_assets.sum()))


@settings(max_examples=80, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 10), x=st.floats(0.0, 1.0), y=st.floats(0.0, 1.0),
       f=st.floats(0.0, 0.5), dw=st.booleans())
def test_larger_shock_never_lowers_loss(seed, n, x, y, f, dw):
    """Monotonic sanity: a larger adverse credit shock never lowers L_sys, never removes a failure and never
    raises a price (one step, all channels on, deadweight costs on or off)."""
    lo, hi = min(x, y), max(x, y)
    s = random_state(seed, n)
    a = one_step(s, _on(lo, lo, f, dw_rate=0.2, default_costs=dw))
    b = one_step(s, _on(hi, hi, f, dw_rate=0.2, default_costs=dw))
    tol = _rel(0, s.total_assets.sum())
    assert b.direct >= a.direct - tol
    assert b.loss.total >= a.loss.total - tol
    assert np.all(b.check.solvency[a.check.solvency])
    assert np.all(b.state.prices <= a.state.prices * (1 + 1e-12))


@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 10), f1=st.floats(0.0, 1.0), f2=st.floats(0.0, 1.0))
@example(seed=5363, n=2, f1=0.0, f2=0.0027920745940013263)  # G165: closed cycle, slow Picard fallback
def test_larger_funding_shock_never_raises_prices_or_lowers_loss(seed, n, f1, f2):
    lo, hi = min(f1, f2), max(f1, f2)
    s = random_state(seed, n)
    a, b = one_step(s, _on(0.1, 0.1, lo)), one_step(s, _on(0.1, 0.1, hi))
    assert np.all(b.state.prices <= a.state.prices * (1 + 1e-12))
    assert b.loss.total >= a.loss.total - _rel(0, s.total_assets.sum())
    assert b.liquidity.unmet.sum() >= a.liquidity.unmet.sum() - _rel(0, s.deposits.sum())


@pytest.mark.parametrize("c", [1e-3, 1e6])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_units_scale_invariance(c, seed):
    """CHF x c (and fire-sale depth x c): same failures and prices, every money outcome x c."""
    s = random_state(seed, 8, k=2)
    a = one_step(s, _on(0.4, 0.6, 0.3, k=2, dw_rate=0.1, default_costs=True))
    b = one_step(scaled(s, c), _on(0.4, 0.6, 0.3, k=2, dw_rate=0.1, default_costs=True, depth=150.0 * c))
    assert np.array_equal(a.check.failed, b.check.failed)
    assert np.allclose(a.state.prices, b.state.prices, rtol=1e-11)
    for f in dataclasses.fields(a.loss):
        assert getattr(b.loss, f.name) == pytest.approx(c * getattr(a.loss, f.name), rel=1e-9,
                                                         abs=1e-9 * c * s.total_assets.sum())
    assert np.allclose(b.liquidity.unmet, c * a.liquidity.unmet, rtol=1e-9, atol=1e-9 * c * s.deposits.max())


def test_same_inputs_bit_identical():
    s = random_state(11, 9, k=2)
    p = _on(0.5, 0.5, 0.3, k=2, dw_rate=0.1, default_costs=True)
    a, b = one_step(s, p), one_step(s, p)
    for f in dataclasses.fields(a.state):
        x, y = getattr(a.state, f.name), getattr(b.state, f.name)
        assert (x == y) if isinstance(x, tuple) else np.array_equal(x, y, equal_nan=True)
    assert a.loss == b.loss


def test_firesale_channel_off_means_no_price_effect():
    s = random_state(12, 8)
    r = one_step(s, _on(0.3, 0.3, 0.6, firesale=False))
    assert np.array_equal(r.state.prices, s.prices) and np.all(r.state.cum_mtm_loss == 0)
