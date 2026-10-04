"""`engine.firesale` (spec 01 section 5.2, ADR-0026). Parameter values are test values, not calibrated."""
from __future__ import annotations

import math

import numpy as np
import pytest
from engine_helpers import random_state, scaled
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.special import lambertw

from financeos.engine.firesale import FireSaleParams, clearing_prices, firesale_round


def lambert_reference(h: np.ndarray, v: np.ndarray, price: float, theta: float, depth: float) -> float:
    """Independent K = 1 reference: least fixed point of Q = sum_i min(h_i, v_i e^{bQ} / P), b = theta/depth,
    solved piece by piece between the breakpoints where sellers become capped (Lambert W, principal
    branch). Returns the greatest clearing price P e^{-bQ*}."""
    b = theta / depth
    act = v > 0
    h, v = h[act], v[act]
    if b == 0 or len(v) == 0:
        return price
    with np.errstate(divide="ignore", over="ignore"):
        brk = np.where(h > 0, np.log(np.where(h > 0, h, 1.0) * price / v) / b, -np.inf)
    capped0 = brk <= 0
    edges = sorted({0.0, *[x for x in brk if x > 0]})
    edges.append(math.inf)
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        capped = capped0 | (brk <= lo)
        c_sum = float(h[capped].sum())
        a_sum = float(v[~capped].sum()) / price
        if a_sum == 0:
            q = c_sum
            if lo <= q <= hi:
                return price * math.exp(-b * q)
            continue
        z = -a_sum * b * math.exp(b * c_sum)
        if z < -1 / math.e:
            continue
        q = c_sum - float(lambertw(z, 0).real) / b
        if lo - 1e-12 * max(1, lo) <= q <= hi:
            return price * math.exp(-b * q)
    raise AssertionError("no fixed point found")


def test_params_validation():
    with pytest.raises(ValueError):
        FireSaleParams([-1.0], [10.0], True)
    with pytest.raises(ValueError):
        FireSaleParams([1.0], [0.0], True)
    with pytest.raises(ValueError):
        FireSaleParams([1.0, 2.0], [10.0], True)
    with pytest.raises(ValueError):
        firesale_round(random_state(0, 3, k=2), np.ones(3), FireSaleParams([1.0], [10.0], True))
    with pytest.raises(ValueError):
        firesale_round(random_state(0, 3), -np.ones(3), FireSaleParams([1.0], [10.0], True))


def test_no_demand_no_change():
    s = random_state(1, 5, k=2)
    r = firesale_round(s, np.zeros(5), FireSaleParams([2.0, 1.0], [50.0, 80.0], True))
    assert np.array_equal(r.prices_after, s.prices) and np.all(r.sold == 0) and np.all(r.mtm_loss == 0)


def test_hand_case_seller_capped():
    """One seller with demand above its holdings sells everything: P' = exp(-theta h / depth)."""
    s = random_state(2, 3)
    h = s.holdings.copy()
    h[:, 0] = [10.0, 0.0, 5.0]
    s = s.replace(holdings=h)
    r = firesale_round(s, np.array([1e6, 0.0, 0.0]), FireSaleParams([1.0], [20.0], True))
    assert r.prices_after[0] == pytest.approx(math.exp(-10.0 / 20.0), rel=1e-15)
    assert r.fraction[0] == 1.0 and r.proceeds[0] == pytest.approx(10.0 * math.exp(-0.5), rel=1e-14)
    assert r.uncovered[0] == pytest.approx(1e6 - r.proceeds[0])
    # the non-selling holder is marked to market too
    assert r.mtm_loss[2] == pytest.approx(5.0 * (1 - math.exp(-0.5)), rel=1e-14)


def test_disabled_channel_sells_at_current_price():
    s = random_state(3, 6)
    v = 0.5 * s.securities_value
    r = firesale_round(s, v, FireSaleParams([3.0], [10.0], enabled=False))
    assert np.array_equal(r.prices_after, s.prices)
    assert np.allclose(r.proceeds, v) and np.all(r.mtm_loss == 0)
    assert np.allclose(r.state.book_equity, s.book_equity, rtol=0, atol=1e-12 * s.total_assets.max())


@settings(max_examples=150, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(1, 10), theta=st.floats(0.0, 3.0),
       depth=st.floats(10.0, 1e4), frac=st.floats(0.0, 2.0))
def test_k1_matches_lambert_reference(seed, n, theta, depth, frac):
    rng = np.random.default_rng(seed)
    h = rng.uniform(0, 100, n) * (rng.uniform(size=n) < 0.8)
    v = frac * h * rng.uniform(0, 1, n) * (rng.uniform(size=n) < 0.7)
    price = float(rng.uniform(0.3, 1.0))
    p1, phi, _ = clearing_prices(h[:, None], np.array([price]), v, [theta], [depth])
    assert p1[0] == pytest.approx(lambert_reference(h, v, price, theta, depth), rel=1e-10)


@settings(max_examples=120, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(1, 8), k=st.integers(1, 3), frac=st.floats(0.0, 1.5))
def test_round_properties(seed, n, k, frac):
    s = random_state(seed, n, k=k)
    rng = np.random.default_rng(seed + 1)
    params = FireSaleParams(rng.uniform(0, 3, k), rng.uniform(10, 500, k), True)
    v = frac * s.securities_value * rng.uniform(0, 1, n)
    r = firesale_round(s, v, params)
    b = params.impact / params.depth
    # spec 5.2: price = P(0) exp(-theta * cumulative sold / depth), P(0) = 1
    assert np.allclose(r.prices_after, np.exp(-b * r.state.sold), rtol=1e-12)
    assert np.all(r.prices_after <= s.prices) and np.all((r.fraction >= 0) & (r.fraction <= 1))
    # uncapped sellers raise exactly their demand; a seller short of cash sold everything
    short = r.uncovered > 1e-9 * np.maximum(v, 1.0)
    assert np.all(r.fraction[short] == 1.0)
    assert np.allclose(r.proceeds[~short], v[~short], rtol=1e-9, atol=1e-12)
    # accounting: each node's equity changes by minus its mark-to-market loss (proceeds are cash)
    assert np.allclose(s.book_equity - r.state.book_equity, r.mtm_loss, rtol=0,
                       atol=1e-9 * s.total_assets.max())
    assert np.allclose(r.mtm_loss, s.holdings @ (s.prices - r.prices_after))
    assert np.all(r.state.holdings >= 0)


@settings(max_examples=80, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(1, 8), lam=st.floats(1.0, 3.0))
def test_more_demand_lower_prices(seed, n, lam):
    s = random_state(seed, n, k=2)
    params = FireSaleParams([1.5, 0.5], [100.0, 300.0], True)
    v = 0.3 * s.securities_value
    a, b = firesale_round(s, v, params), firesale_round(s, lam * v, params)
    assert np.all(b.prices_after <= a.prices_after * (1 + 1e-12))
    assert b.mtm_loss.sum() >= a.mtm_loss.sum() * (1 - 1e-12)


def test_two_rounds_equal_cumulative_formula():
    s = random_state(5, 6)
    params = FireSaleParams([2.0], [200.0], True)
    r1 = firesale_round(s, 0.2 * s.securities_value, params)
    r2 = firesale_round(r1.state, 0.2 * r1.state.securities_value, params)
    assert r2.prices_after[0] == pytest.approx(math.exp(-2.0 * r2.state.sold[0] / 200.0), rel=1e-12)
    assert np.allclose(r2.state.cum_mtm_loss, r1.mtm_loss + r2.mtm_loss)


@pytest.mark.parametrize("c", [1e-3, 1e6])
def test_scale_invariance(c):
    """CHF x c with depth x c: same prices and fractions, money outcomes x c."""
    s = random_state(6, 7, k=2)
    v = 0.4 * s.securities_value
    a = firesale_round(s, v, FireSaleParams([1.0, 2.0], [80.0, 150.0], True))
    b = firesale_round(scaled(s, c), c * v, FireSaleParams([1.0, 2.0], [80.0 * c, 150.0 * c], True))
    assert np.allclose(a.prices_after, b.prices_after, rtol=1e-12)
    assert np.allclose(a.fraction, b.fraction, rtol=1e-12)
    assert np.allclose(c * a.proceeds, b.proceeds, rtol=1e-11)
    assert np.allclose(c * a.mtm_loss, b.mtm_loss, rtol=1e-11)


def test_deterministic():
    s = random_state(7, 6, k=2)
    p = FireSaleParams([1.0, 2.0], [80.0, 150.0], True)
    a, b = firesale_round(s, 0.5 * s.securities_value, p), firesale_round(s, 0.5 * s.securities_value, p)
    assert np.array_equal(a.prices_after, b.prices_after) and np.array_equal(a.sold, b.sold)
