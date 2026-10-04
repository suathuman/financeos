"""`engine.failure` (spec 01 sections 4.2 and 7, ADR-0028): clearing of a state, failure rules, L_sys."""
from __future__ import annotations

import numpy as np
import pytest
from engine_helpers import random_state
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.engine.clearing import eisenberg_noe
from financeos.engine.failure import (
    apply_failures,
    check_failures,
    claimant_losses,
    clear,
    deadweight_costs,
    resolve_solvency_threshold,
    systemic_loss,
)
from financeos.engine.state import apply_credit_losses


def _shocked(seed, n, frac=0.5, n_rest=1):
    s = random_state(seed, n, n_rest=n_rest)
    return s, apply_credit_losses(s, frac * s.mortgages, frac * s.corporate_loans)


@pytest.mark.invariant
@settings(max_examples=100, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 10), frac=st.floats(0.0, 1.0))
def test_clearing_bounds_and_fixed_point(seed, n, frac):
    _, s = _shocked(seed, n, frac)
    c = clear(s)
    assert np.all(c.payments >= 0) and np.all(c.payments <= c.p_bar)
    Pi = np.where(c.p_bar[:, None] > 0, s.network / np.where(c.p_bar > 0, c.p_bar, 1)[:, None], 0)
    fixed = np.minimum(c.p_bar, np.maximum(0.0, c.external_assets + Pi.T @ c.payments))
    assert np.allclose(fixed, c.payments, rtol=0, atol=1e-9 * max(c.p_bar.max(), 1))
    # same as calling engine.clearing directly with the EXT column (ADR-0021)
    assert np.array_equal(c.payments, eisenberg_noe(s.network, s.external_assets,
                                                    external_liabilities=s.ext_liabilities))


def test_clearing_off_pays_in_full_and_nw_is_book_equity():
    _, s = _shocked(1, 6, 0.9)
    c = clear(s, enabled=False)
    assert np.array_equal(c.payments, c.p_bar) and np.all(c.shortfall == 0)
    assert np.allclose(c.net_worth, s.book_equity, rtol=0, atol=1e-9 * s.total_assets.max())


def test_solvency_threshold_rules():
    assert resolve_solvency_threshold(0.0) == 0.0
    assert resolve_solvency_threshold(0.05) == 0.05
    assert resolve_solvency_threshold("regulatory_minimum") == 0.08  # CAO Art. 42(1)(b), ADR-0038 pt 8
    with pytest.raises(ValueError, match="unknown"):
        resolve_solvency_threshold("other")
    with pytest.raises(ValueError):
        resolve_solvency_threshold(-0.01)


def test_solvency_failure_uses_rwa_threshold():
    s = random_state(2, 4, n_rest=1)
    c = clear(s)
    f = 0.9 * float(np.min(c.net_worth[:3] / s.rwa[:3]))
    assert not check_failures(s, c, 0, 0, f).failed.any()
    i = int(np.argmin(c.net_worth[:3] / s.rwa[:3]))
    f_high = float(c.net_worth[i] / s.rwa[i])  # NW <= f_E RWA with equality fails
    chk = check_failures(s, c, 0, 0, f_high)
    assert chk.solvency[i] and chk.newly_failed[i] and not chk.solvency[3]


def test_liquidity_failure_tolerance_and_absorbing():
    s = random_state(3, 4, n_rest=1)
    c = clear(s)
    need = np.full(4, 100.0)
    unmet = np.array([1e-8, 1e-6, 0.0, 50.0])  # 1e-8 <= 1e-9 x 100: not a failure
    chk = check_failures(s, c, unmet, need, 0.0)
    assert list(chk.liquidity) == [False, True, False, False]  # rest node never fails (ADR-0028 pt 4)
    s2 = apply_failures(s, chk)
    chk2 = check_failures(s2, clear(s2), 0, 0, 0.0)
    assert chk2.liquidity[1] and not chk2.newly_failed.any()  # absorbing


def test_rest_nodes_reported_not_failed():
    s, s1 = _shocked(4, 5, 1.0, n_rest=2)
    c = clear(s1)
    chk = check_failures(s1, c, 0, 0, 0.0)
    assert not chk.failed[s1.is_rest].any()
    assert np.array_equal(chk.ros_insolvent, s1.is_rest & (c.net_worth <= 0))


def test_deadweight_costs():
    s = random_state(5, 4)
    nf = np.array([True, False, True, False])
    dw = deadweight_costs(s.total_assets, nf, 0.1, enabled=True)
    assert np.allclose(dw, np.where(nf, 0.1 * s.total_assets, 0))
    assert np.all(deadweight_costs(s.total_assets, nf, 0.1, enabled=False) == 0)
    with pytest.raises(ValueError):
        deadweight_costs(s.total_assets, nf, 1.5, enabled=True)


def test_claimant_losses_by_case():
    """Hand case: node 0 owes node 1 10 and EXT 10; e_0 = -5 (pays 0, senior loses 5)."""
    s = random_state(6, 2, n_rest=0)
    L = np.array([[0.0, 10.0], [0.0, 0.0]])
    s = s.replace(network=L, ext_liabilities=np.array([10.0, 0.0]))
    na = s.non_network_assets
    s = s.replace(other_liabilities=np.array([na[0] - s.deposits[0] + 5.0, s.other_liabilities[1]]))
    c = clear(s)
    assert c.payments[0] == 0
    cl = claimant_losses(c)
    assert cl["ext_loss"][0] == pytest.approx(10.0) and cl["senior_loss"][0] == pytest.approx(5.0)
    assert cl["shareholder_value"][0] == 0


def test_systemic_loss_needs_same_mode():
    s = random_state(7, 3)
    with pytest.raises(ValueError):
        systemic_loss(clear(s), clear(s, enabled=False), s.is_bank)
