import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.engine.clearing import eisenberg_noe, picard_clearing, relative_liabilities


def _random_system(seed: int, n: int, scale: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    L = rng.uniform(0, 10, (n, n)) * (rng.uniform(size=(n, n)) < 0.6)
    np.fill_diagonal(L, 0)
    e = rng.uniform(-5, 5, n)
    return L * scale, e * scale


def test_solvent_system_pays_in_full():
    L = np.array([[0, 10, 0], [0, 0, 10], [10, 0, 0]], float)
    p = eisenberg_noe(L, np.array([5.0, 5.0, 5.0]))
    assert np.allclose(p, L.sum(1))


@pytest.mark.invariant
def test_payments_bounded_and_fixed_point():
    L, e = _random_system(0, 6)
    p = eisenberg_noe(L, e)
    pbar, Pi = relative_liabilities(L)
    assert np.all(p >= 0) and np.all(p <= pbar)
    assert np.allclose(p, np.minimum(pbar, np.maximum(0, e + Pi.T @ p)))


@pytest.mark.invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 12))
def test_matches_picard_reference(seed, n):
    L, e = _random_system(seed, n)
    assert np.allclose(eisenberg_noe(L, e), picard_clearing(L, e), rtol=1e-9, atol=1e-9)


@pytest.mark.invariant
def test_scale_invariance_chf_millions():
    """Bug regression: absolute tolerance used to break at realistic balance-sheet sizes."""
    L, e = _random_system(3, 10)
    p1 = eisenberg_noe(L, e)
    p2 = eisenberg_noe(L * 1e6, e * 1e6)
    assert np.allclose(p2 / 1e6, p1, rtol=1e-9)


def test_slow_cycle_converges_exactly():
    """Defaulting ring that keeps almost all value inside: Picard is slow, the solver is exact."""
    n = 5
    L = np.zeros((n, n))
    for i in range(n):
        L[i, (i + 1) % n] = 100.0
    L[:, 0] += np.where(np.arange(n) != 0, 1e-6, 0.0)
    e = np.full(n, 1.0)
    p = eisenberg_noe(L, e)
    pbar, Pi = relative_liabilities(L)
    assert np.allclose(p, np.minimum(pbar, np.maximum(0, e + Pi.T @ p)), atol=1e-9)


@pytest.mark.invariant
def test_no_shock_no_shortfall():
    L, _ = _random_system(5, 8)
    e = np.full(8, 1_000.0)
    assert np.allclose(eisenberg_noe(L, e), L.sum(1))


def test_rejects_self_loans():
    with pytest.raises(ValueError):
        eisenberg_noe(np.eye(2), np.ones(2))


def test_rejects_non_finite():
    with pytest.raises(ValueError):
        eisenberg_noe(np.zeros((2, 2)), np.array([np.nan, 1.0]))
