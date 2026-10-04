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


# --- M2: minimum density (Anand, Craig & von Peter 2015 style) and ensemble (spec 03 section 5) ---

from financeos.network.reconstruct import (  # noqa: E402
    admissible_pairs,
    density,
    ensemble,
    interbank_marginals,
    minimum_density,
    n_links,
)


def _feasible_marginals(seed: int, n: int, zero_share: float = 0.0) -> tuple[np.ndarray, np.ndarray] | None:
    """Random reconciled marginals (CHF-mn-like scale), or None if infeasible with zero diagonal."""
    rng = np.random.default_rng(seed)
    a = rng.lognormal(6.0, 1.5, n)
    liab = rng.lognormal(6.0, 1.5, n)
    if zero_share > 0:
        a[rng.uniform(size=n) < zero_share] = 0.0
        liab[rng.uniform(size=n) < zero_share] = 0.0
    if a.sum() <= 0 or liab.sum() <= 0:
        return None
    liab, _ = reconcile_totals(a, liab)
    try:
        check_feasible(a, liab)
    except ValueError:
        return None
    return a, liab


def _assert_admissible(X: np.ndarray, a: np.ndarray, liab: np.ndarray) -> None:
    total = a.sum()
    assert np.all(np.isfinite(X))
    assert np.all(X >= 0)
    assert np.all(np.diag(X) == 0)
    assert np.allclose(X.sum(1), a, rtol=1e-8, atol=1e-9 * total)
    assert np.allclose(X.sum(0), liab, rtol=1e-8, atol=1e-9 * total)


A4 = np.array([10.0, 20.0, 5.0, 15.0])
L4 = np.array([12.0, 8.0, 20.0, 10.0])


@pytest.mark.invariant
def test_min_density_matches_marginals_zero_diagonal():
    X = minimum_density(A4, L4)
    _assert_admissible(X, A4, L4)


def test_min_density_sparser_than_maxent_small_example():
    X_md = minimum_density(A4, L4)
    X_me = maximum_entropy(A4, L4)
    assert n_links(X_me) == 12  # every off-diagonal pair
    assert n_links(X_md) <= 2 * len(A4) - 1
    assert density(X_md, A4, L4) < density(X_me, A4, L4) == 1.0


def test_min_density_largest_link_first():
    # largest feasible exposure is 1 -> 2 (min(20, 20)): allocated in one link, then 2 -> 0
    a = np.array([0.0, 20.0, 5.0])
    liab = np.array([5.0, 0.0, 20.0])
    X = minimum_density(a, liab)
    assert X[1, 2] == 20.0 and X[2, 0] == 5.0 and n_links(X) == 2


def test_min_density_diagonal_repair():
    # greedy (largest first) lends 2 -> 0 (50) and 0 -> 1 (40) and then is stuck with bank 2 owing
    # itself 10 (assets and liabilities both left on bank 2); the repair reroutes through 0 -> 1.
    a = np.array([40.0, 0.0, 60.0])
    liab = np.array([50.0, 40.0, 10.0])
    check_feasible(a, liab)
    X = minimum_density(a, liab)
    _assert_admissible(X, a, liab)
    assert X[0, 2] > 0 and X[2, 1] > 0


def test_min_density_exact_coincidence_needs_fewer_links():
    # two separate pairs with equal volumes: 2 links suffice (2N - 1 = 7 is only the upper bound)
    a = np.array([10.0, 0.0, 7.0, 0.0])
    liab = np.array([0.0, 10.0, 0.0, 7.0])
    X = minimum_density(a, liab)
    assert n_links(X) == 2


def test_min_density_restarts_never_denser_and_deterministic():
    feas = _feasible_marginals(4, 12)
    assert feas is not None
    a, liab = feas
    base = minimum_density(a, liab)
    X1 = minimum_density(a, liab, n_restarts=25, seed=7)
    X2 = minimum_density(a, liab, n_restarts=25, seed=7)
    _assert_admissible(X1, a, liab)
    assert n_links(X1) <= n_links(base)
    assert np.array_equal(X1, X2)


@pytest.mark.parametrize("fn", ["minimum_density", "ensemble"])
def test_feasibility_errors(fn):
    def call(a, liab):
        if fn == "minimum_density":
            return minimum_density(np.array(a), np.array(liab))
        return ensemble(np.array(a), np.array(liab), n_draws=2, seed=0)

    with pytest.raises(ValueError, match="infeasible"):
        call([90.0, 5.0, 5.0], [90.0, 5.0, 5.0])
    with pytest.raises(ValueError, match="reconcile_totals"):
        call([10.0, 10.0, 10.0], [5.0, 5.0, 5.0])
    with pytest.raises(ValueError, match="non-negative"):
        call([10.0, -1.0, 11.0], [10.0, 5.0, 5.0])
    with pytest.raises(ValueError, match="non-negative"):
        call([10.0, np.nan, 10.0], [10.0, 5.0, 5.0])
    with pytest.raises(ValueError, match="1-D"):
        call([10.0, 10.0], [10.0, 5.0, 5.0])


def test_ensemble_argument_errors():
    with pytest.raises(ValueError, match="n_draws"):
        ensemble(A4, L4, n_draws=0, seed=0)
    with pytest.raises(ValueError, match="seed"):
        ensemble(A4, L4, n_draws=2, seed=-1)


@pytest.mark.invariant
def test_ensemble_draws_admissible_between_benchmarks():
    feas = _feasible_marginals(11, 15)
    assert feas is not None
    a, liab = feas
    lo = n_links(minimum_density(a, liab))
    hi = n_links(maximum_entropy(a, liab))
    draws = ensemble(a, liab, n_draws=12, seed=42)
    assert len(draws) == 12
    links = []
    for X in draws:
        _assert_admissible(X, a, liab)
        links.append(n_links(X))
        assert lo <= links[-1] <= hi
    # stratified targets spread the draws across the density range
    assert min(links) < lo + 0.25 * (hi - lo) and max(links) > lo + 0.75 * (hi - lo)


@pytest.mark.invariant
def test_ensemble_deterministic_given_seed():
    a, liab = A4 * 1e3, L4 * 1e3
    d1 = ensemble(a, liab, n_draws=5, seed=123)
    d2 = ensemble(a, liab, n_draws=5, seed=123)
    assert all(np.array_equal(x, y) for x, y in zip(d1, d2, strict=True))
    d3 = ensemble(a, liab, n_draws=5, seed=124)
    assert not all(np.array_equal(x, y) for x, y in zip(d1, d3, strict=True))


def test_zero_marginal_nodes_stay_isolated():
    a = np.array([10.0, 0.0, 5.0, 15.0])
    liab = np.array([12.0, 8.0, 0.0, 10.0])
    for X in [minimum_density(a, liab), *ensemble(a, liab, n_draws=4, seed=1)]:
        _assert_admissible(X, a, liab)
        assert np.all(X[1, :] == 0) and np.all(X[:, 2] == 0)


@pytest.mark.invariant
@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 25), zero_share=st.sampled_from([0.0, 0.2]))
def test_min_density_property(seed, n, zero_share):
    feas = _feasible_marginals(seed, n, zero_share)
    if feas is None:
        return
    a, liab = feas
    X_md = minimum_density(a, liab)
    _assert_admissible(X_md, a, liab)
    X_me = maximum_entropy(a, liab)
    assert n_links(X_md) <= n_links(X_me)
    n_active = int(np.sum(a > 0) + np.sum(liab > 0))
    # Bound (ADR-0016 point 3): each booking exhausts a row or a column, so <= n_active - 1 links without
    # a repair; when stuck, <= n_active - 2 links L0 and the repair adds at most L0 + 2, so <= 2 n_active - 2.
    assert n_links(X_md) <= max(n_active - 1, 2 * n_active - 2)
    if n >= 5 and zero_share == 0.0:  # 4n - 2 < n(n - 1): strictly sparser than the dense maxent
        assert n_links(X_md) < n_links(X_me)


@pytest.mark.invariant
@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 15), draw_seed=st.integers(0, 2**32 - 1))
def test_ensemble_property(seed, n, draw_seed):
    feas = _feasible_marginals(seed, n, 0.1)
    if feas is None:
        return
    a, liab = feas
    lo = n_links(minimum_density(a, liab))
    hi = n_links(maximum_entropy(a, liab))
    draws = ensemble(a, liab, n_draws=3, seed=draw_seed)
    for X in draws:
        _assert_admissible(X, a, liab)
        assert lo <= n_links(X) <= hi
    again = ensemble(a, liab, n_draws=3, seed=draw_seed)
    assert all(np.array_equal(x, y) for x, y in zip(draws, again, strict=True))


def test_density_counts_admissible_pairs_only():
    a = np.array([10.0, 0.0, 5.0])
    liab = np.array([5.0, 10.0, 0.0])
    X = np.array([[0.0, 10.0, 0.0], [0.0, 0.0, 0.0], [5.0, 0.0, 0.0]])
    # admissible pairs: lenders {0, 2} x borrowers {0, 1}, minus the diagonal (0, 0) -> 3
    assert n_links(X) == 2 and density(X, a, liab) == pytest.approx(2 / 3)


def test_interbank_marginals_from_bank_table():
    import pandas as pd

    table = pd.DataFrame({
        "label_public": ["B-1", "B-2", "ROS-G10", "ROS-G25"],
        "interbank_assets": [30.0, 30.0, 40.0, 0.0],
        "interbank_liabilities": [80.0, 40.0, 80.0, 0.0],
    })
    m = interbank_marginals(table, method="proportional")  # old placeholder, ADR-0018 point 4b
    assert m.labels == ("B-1", "B-2", "ROS-G10", "ROS-G25")
    assert m.method == "proportional" and np.all(m.ext_liabilities == 0)
    assert m.factor == pytest.approx(0.5)
    assert np.allclose(m.assets, [30.0, 30.0, 40.0, 0.0])
    assert np.allclose(m.liabilities, [40.0, 20.0, 40.0, 0.0])
    X = minimum_density(m.assets, m.liabilities)
    _assert_admissible(X, m.assets, m.liabilities)


def test_interbank_marginals_rejects_missing_values():
    import pandas as pd

    table = pd.DataFrame({"label_public": ["B-1", "B-2"], "interbank_assets": [10.0, np.nan],
                          "interbank_liabilities": [5.0, 5.0]})
    for method in ("proportional", "creditor_exact"):
        with pytest.raises(ValueError, match="missing"):
            interbank_marginals(table, method=method)  # type: ignore[arg-type]


def test_weakly_feasible_boundary():
    # a_0 = T - l_0: bank 0 lends to every other bank all it borrows, so (1, 2) and (2, 1) must be zero.
    # The ensemble cannot reach the admissible-pair count; it stops after max_patterns fills.
    a = np.array([60.0, 20.0, 20.0])
    liab = np.array([40.0, 30.0, 30.0])
    for X in [minimum_density(a, liab), *ensemble(a, liab, n_draws=3, seed=0, max_patterns=50)]:
        _assert_admissible(X, a, liab)
        assert X[1, 2] == 0 and X[2, 1] == 0


def test_admissible_pairs_equal_maxent_links():
    a = np.array([10.0, 0.0, 5.0, 15.0])
    liab = np.array([12.0, 8.0, 0.0, 10.0])
    # lenders {0, 2, 3} x borrowers {0, 1, 3} minus (0, 0) and (3, 3)
    assert int(admissible_pairs(a, liab).sum()) == n_links(maximum_entropy(a, liab)) == 7


# --- ACvP-prior sparse benchmark (ADR-0020; spec 03 section 5.2a) ---

import math  # noqa: E402
from dataclasses import replace  # noqa: E402

from financeos.network.reconstruct import (  # noqa: E402
    ACVP_BASE,
    ACvPParams,
    acvp_sparse,
    acvp_sparse_details,
    band_networks,
)

# A general parameter set that exercises every ACvP component (link cost, finite temperature, deletions,
# partial loading). Test values only: not used for results (ADR-0020 point 4, G58).
ACVP_TEST = ACvPParams(link_cost=1e-4, alpha=1.0, delta=2.0, theta=50.0, delete_prob=0.05, loading=0.9,
                       stop_share=0.999, trials=3)


def test_acvp_base_parameters_are_the_adr_values():
    assert ACVP_BASE == ACvPParams(link_cost=0.0, alpha=1.0, delta=1.0, theta=math.inf, delete_prob=0.0,
                                   loading=1.0, stop_share=0.999, trials=100)


@pytest.mark.invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 20), zero_share=st.sampled_from([0.0, 0.2]),
       general=st.booleans())
def test_acvp_property_marginals_and_reproducibility(seed, n, zero_share, general):
    feas = _feasible_marginals(seed, n, zero_share)
    if feas is None:
        return
    a, liab = feas
    params = ACVP_TEST if general else replace(ACVP_BASE, trials=5)
    r = acvp_sparse_details(a, liab, seed=seed, params=params)
    _assert_admissible(r.network, a, liab)  # exact marginals after the completion stage
    assert n_links(r.network) == r.links <= n_links(maximum_entropy(a, liab))
    assert 0 <= r.completed_share <= 1 and 0 <= r.trial < params.trials
    again = acvp_sparse_details(a, liab, seed=seed, params=params)
    assert np.array_equal(r.network, again.network)
    if not general:  # lambda = 1: every booking exhausts a side, so the greedy bound holds as well
        n_active = int(np.sum(a > 0) + np.sum(liab > 0))
        assert r.links <= max(n_active - 1, 2 * n_active - 2)


def test_acvp_stage_one_stop_rule():
    """Stage 1 stops at 99.9% of the volume (ACvP rule) unless only a self-loop is left; then stage 2
    (largest-first completion + diagonal repair) places the rest. Both cases occur and are reported."""
    from financeos.network.reconstruct import _acvp_run

    reasons = set()
    for seed in range(30):
        feas = _feasible_marginals(seed, 8)
        if feas is None:
            continue
        a, liab = feas
        X, _, _, completed, reason = _acvp_run(a, liab, ACVP_TEST, np.random.default_rng(seed), 1_000_000)
        _assert_admissible(X, a, liab)
        reasons.add(reason)
        if reason == "volume":
            assert completed <= 1 - ACVP_TEST.stop_share + 1e-12  # residual within the 0.1% tolerance
        else:
            assert reason == "diagonal" and completed > 0
    assert reasons == {"volume", "diagonal"}


def test_acvp_seed_changes_draw_and_trials_never_add_links():
    feas = _feasible_marginals(8, 14)
    assert feas is not None
    a, liab = feas
    one = [acvp_sparse_details(a, liab, seed=s, params=replace(ACVP_BASE, trials=1)) for s in range(6)]
    assert len({r.network.tobytes() for r in one}) > 1  # stochastic
    best = acvp_sparse_details(a, liab, seed=0, params=replace(ACVP_BASE, trials=6))
    assert best.links <= one[0].links


def test_acvp_prior_prefers_pairs_of_different_size():
    """ACvP's prior favours large-small pairs; the greedy books the largest (large-large) pair first."""
    a = np.array([100.0, 100.0, 1.0, 1.0])
    liab = np.array([100.0, 100.0, 1.0, 1.0])
    G = minimum_density(a, liab)
    assert G[0, 1] == 100.0  # largest possible exposure first
    first_pairs = []
    for s in range(50):
        r = acvp_sparse_details(a, liab, seed=s, params=replace(ACVP_BASE, trials=1))
        _assert_admissible(r.network, a, liab)
        first_pairs.append(bool(r.network[2:, :2].sum() + r.network[:2, 2:].sum() > 0))
    assert all(first_pairs)  # every draw links a small bank to a large one


def test_acvp_density_differs_from_greedy_and_is_reported():
    """Link counts are reported side by side; on these marginals the ACvP prior is sparser."""
    rows = []
    for seed in range(40):
        feas = _feasible_marginals(seed, 10)
        if feas is None:
            continue
        a, liab = feas
        acvp, greedy = acvp_sparse(a, liab, seed=0), minimum_density(a, liab)
        rows.append((density(acvp, a, liab), density(greedy, a, liab)))
    assert rows and any(x != y for x, y in rows)
    # seed 0 of _feasible_marginals: fixed regression values (both are reported by the example script)
    a, liab = _feasible_marginals(0, 13)  # type: ignore[misc]
    assert (n_links(acvp_sparse(a, liab, seed=0)), n_links(minimum_density(a, liab))) == (25, 26)


def test_acvp_argument_errors():
    with pytest.raises(ValueError, match="seed"):
        acvp_sparse(A4, L4, seed=-1)
    with pytest.raises(ValueError, match="infeasible"):
        acvp_sparse(np.array([90.0, 5.0, 5.0]), np.array([90.0, 5.0, 5.0]), seed=0)
    for bad in (dict(link_cost=-1.0), dict(alpha=0.0), dict(theta=0.0), dict(delete_prob=1.0),
                dict(loading=0.0), dict(loading=1.5), dict(stop_share=0.0), dict(trials=0)):
        with pytest.raises(ValueError):
            replace(ACVP_BASE, **bad)
    stalled = replace(ACVP_BASE, link_cost=10.0, trials=1)  # theta = inf: every proposal lowers V
    with pytest.raises(RuntimeError, match="stall"):
        acvp_sparse(A4, L4, seed=0, params=stalled, max_steps=200)


def test_band_networks_order_and_contract():
    feas = _feasible_marginals(5, 9)
    assert feas is not None
    a, liab = feas
    nets = band_networks(a, liab, n_draws=3, seed=1)
    assert list(nets) == ["maxent", "acvp", "greedy", "draw_000", "draw_001", "draw_002"]
    for X in nets.values():
        _assert_admissible(X, a, liab)
    assert np.array_equal(nets["acvp"], acvp_sparse(a, liab, seed=1))
    again = band_networks(a, liab, n_draws=3, seed=1)
    assert all(np.array_equal(nets[k], again[k]) for k in nets)
