import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.network.reconstruct import check_feasible, maximum_entropy, reconcile_totals


@pytest.mark.invariant
def test_maxent_matches_marginals_zero_diagonal():
    a = np.array([10.0, 20.0, 5.0, 15.0])
    liab = np.array([12.0, 8.0, 20.0, 10.0])
    X = maximum_entropy(a, liab)
    assert np.allclose(X.sum(1), a)
    assert np.allclose(X.sum(0), liab)
    assert np.allclose(np.diag(X), 0)
    assert np.all(X >= 0)


@pytest.mark.invariant
@settings(max_examples=50, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(3, 15))
def test_maxent_property_marginals(seed, n):
    rng = np.random.default_rng(seed)
    a = rng.uniform(1, 100, n)
    liab = rng.uniform(1, 100, n)
    liab, _ = reconcile_totals(a, liab)
    try:
        check_feasible(a, liab)
    except ValueError:
        return
    X = maximum_entropy(a * 1e3, liab * 1e3)
    assert np.allclose(X.sum(1), a * 1e3, rtol=1e-8)
    assert np.allclose(X.sum(0), liab * 1e3, rtol=1e-8)
    assert np.all(np.diag(X) == 0) and np.all(X >= 0)


def test_totals_mismatch_is_never_rescaled_silently():
    with pytest.raises(ValueError, match="reconcile_totals"):
        maximum_entropy(np.array([10.0, 10.0, 10.0]), np.array([5.0, 5.0, 5.0]))


def test_reconcile_reports_factor():
    scaled, factor = reconcile_totals(np.array([10.0, 10.0]), np.array([5.0, 15.0]))
    assert factor == 1.0 and np.allclose(scaled, [5.0, 15.0])
    _, factor = reconcile_totals(np.array([10.0, 10.0]), np.array([5.0, 5.0]))
    assert factor == 2.0


def test_infeasible_dominant_bank_rejected():
    # bank 0 lends 90 but others can only borrow 10 in total
    with pytest.raises(ValueError, match="infeasible"):
        maximum_entropy(np.array([90.0, 5.0, 5.0]), np.array([90.0, 5.0, 5.0]))


def test_zero_totals_rejected():
    with pytest.raises(ValueError):
        reconcile_totals(np.zeros(3), np.ones(3))
