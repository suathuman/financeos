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
    # Picard stops on the step size; with a contraction factor near 1 its error is step / (1 - factor), so
    # the default stop left 1e-8 at seed 1407, n 10 (EN fixed-point residual 9e-16 there): tighter reference
    ref = picard_clearing(L, e, rtol=1e-15, max_iter=10_000_000)
    assert np.allclose(eisenberg_noe(L, e), ref, rtol=1e-9, atol=1e-9)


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
def test_closed_cycle_with_small_negative_leak_clears():
    """G165 regression (Hypothesis, seed 5363): a closed two-bank cycle whose external assets sum to a small
    negative number. The partial-payer system is singular and Picard falls about 0.0045 per two steps from
    p_bar, so it needs about 22,000 steps; with the old cap of 10,000 the run raised. The greatest clearing
    vector is (e_0, 0): bank 1 can pay nothing, bank 0 pays its own external assets."""
    L = np.array([[0.0, 46.15516092], [49.43454875, 0.0]])
    e = np.array([5.14428643, -5.14878669])
    p = eisenberg_noe(L, e)
    assert np.allclose(p, [5.14428643, 0.0], rtol=0, atol=1e-9)
    p_bar, Pi = relative_liabilities(L)
    assert np.allclose(p, np.minimum(p_bar, np.maximum(0.0, e + Pi.T @ p)), atol=1e-9)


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


# --- External creditor node EXT (ADR-0018) ---

from financeos.engine.clearing import external_payments  # noqa: E402


def _augmented(L: np.ndarray, e: np.ndarray, ext: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Explicit EXT node: last column = ext, last row = 0 (owes nothing), external assets 0."""
    n = len(e)
    La = np.zeros((n + 1, n + 1))
    La[:n, :n] = L
    La[:n, n] = ext
    return La, np.append(e, 0.0)


@pytest.mark.invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 12), ext_share=st.sampled_from([0.0, 0.3, 1.0]))
def test_ext_clearing_equals_augmented_matrix(seed, n, ext_share):
    L, e = _random_system(seed, n)
    rng = np.random.default_rng(seed + 1)
    ext = rng.uniform(0, 10, n) * (rng.uniform(size=n) < ext_share)
    p = eisenberg_noe(L, e, external_liabilities=ext)
    La, ea = _augmented(L, e, ext)
    pa = eisenberg_noe(La, ea)
    assert pa[n] == 0.0  # EXT owes nothing, so it never defaults
    assert np.allclose(p, pa[:n], rtol=1e-9, atol=1e-9)
    assert np.allclose(p, picard_clearing(L, e, external_liabilities=ext), rtol=1e-9, atol=1e-9)
    # EXT receives exactly the augmented column payments
    pbar_a, Pi_a = relative_liabilities(La)
    assert np.allclose(external_payments(p, L, ext), Pi_a[:n, n] * pa[:n], rtol=1e-9, atol=1e-9)


@pytest.mark.invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 12))
def test_ext_bounds_and_fixed_point(seed, n):
    L, e = _random_system(seed, n)
    ext = np.random.default_rng(seed + 7).uniform(0, 20, n)
    p = eisenberg_noe(L, e, external_liabilities=ext)
    pbar, Pi = relative_liabilities(L, ext)
    assert np.allclose(pbar, L.sum(1) + ext)
    assert np.all(p >= 0) and np.all(p <= pbar)
    assert np.allclose(p, np.minimum(pbar, np.maximum(0, e + Pi.T @ p)), atol=1e-9)
    # money is conserved: every payment goes to a network creditor or to EXT
    received = Pi.T @ p
    assert received.sum() + external_payments(p, L, ext).sum() == pytest.approx(p.sum(), rel=1e-12)


@pytest.mark.invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 12))
def test_zero_ext_is_bit_identical_to_old_clearing(seed, n):
    L, e = _random_system(seed, n)
    old = eisenberg_noe(L, e)
    assert np.array_equal(eisenberg_noe(L, e, external_liabilities=np.zeros(n)), old)
    assert np.array_equal(picard_clearing(L, e, external_liabilities=np.zeros(n)), picard_clearing(L, e))


def test_ext_obligation_makes_debtor_default_and_lowers_network_receipts():
    # bank 0 owes bank 1 10 and EXT 30, holds 20: pays 20 pro rata -> 5 to bank 1, 15 to EXT
    L = np.array([[0.0, 10.0], [0.0, 0.0]])
    e = np.array([20.0, 1.0])
    ext = np.array([30.0, 0.0])
    p = eisenberg_noe(L, e, external_liabilities=ext)
    assert np.allclose(p, [20.0, 0.0])
    assert np.allclose(external_payments(p, L, ext), [15.0, 0.0])
    assert np.allclose(eisenberg_noe(L, e), [10.0, 0.0])  # without EXT bank 0 pays in full


@pytest.mark.invariant
def test_ext_no_shock_no_shortfall():
    L, _ = _random_system(5, 8)
    ext = np.full(8, 50.0)
    p = eisenberg_noe(L, np.full(8, 1_000.0), external_liabilities=ext)
    assert np.allclose(p, L.sum(1) + ext)


def test_ext_rejects_bad_input():
    L = np.zeros((2, 2))
    with pytest.raises(ValueError, match="external liabilities"):
        eisenberg_noe(L, np.ones(2), external_liabilities=np.array([-1.0, 0.0]))
    with pytest.raises(ValueError, match="shape"):
        eisenberg_noe(L, np.ones(2), external_liabilities=np.ones(3))
