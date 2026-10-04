"""Tests for financeos.theory.two_bank_theta (spec sections 2 + 10, ADR-0017, ADR-0019)."""
import math

import numpy as np
import pytest
from scipy import optimize, stats

from financeos.theory import two_bank_theta as tt
from financeos.theory.one_factor import ToyConfig
from financeos.theory.two_bank import (
    TwoBankConfig,
    aggregate_error_variance,
    expected_default_and_approval,
)
from financeos.theory.two_bank import analyse as tb_analyse
from financeos.theory.two_bank import evaluate_profile as tb_evaluate
from financeos.theory.two_bank_theta import (
    PROFILES,
    ThetaConfig,
    analyse,
    evaluate_profile,
    joint_failure,
    loss_curve,
    rank_cutoff,
    simulate_mc,
    tech_outcome,
)

TB = TwoBankConfig.from_toy(ToyConfig(n_banks=2), macro_sd=0.0, private_failure_cost=0.0)
CFG = ThetaConfig.from_two_bank(TB, theta=0.2, beta_spread=0.1).with_(sigma_A=0.75, rho_A=1.0)
AA, AH, HH = ("A", "A"), ("A", "H"), ("H", "H")


# --- building blocks ----------------------------------------------------------------------------

def test_rank_cutoff_zero_tilt_is_two_bank_closed_form():
    v = math.sqrt(1.0 + 0.8 * 0.8)
    tau = rank_cutoff(np.array([0.0]), 0.8, 0.6)
    assert tau[0] == v * stats.norm.ppf(0.6)


@pytest.mark.parametrize("tilt", [0.01, 0.3, 1.0, 4.0, 9.0])
def test_rank_cutoff_solves_mixture_equation(tilt):
    v = math.sqrt(1.0 + 0.5 ** 2)
    f = lambda t: 0.5 * (stats.norm.cdf((t - tilt) / v) + stats.norm.cdf((t + tilt) / v)) - 0.6  # noqa: E731
    ref = optimize.brentq(f, -30, 30, xtol=1e-14)
    assert rank_cutoff(np.array([tilt, -tilt]), 0.5, 0.6) == pytest.approx([ref, ref], abs=1e-11)


def test_failure_interval_endpoints_are_roots():
    t = tech_outcome(CFG.physics(), CFG.sigma_A)
    assert t.intervals is not None and len(t.intervals) == 2
    ends = [e for iv in t.intervals for e in iv if math.isfinite(e)]
    got = loss_curve(CFG, "A", np.array(ends), CFG.stress_shock)
    assert got == pytest.approx(CFG.capital_ratio, abs=1e-12)
    inside = np.array([t.intervals[0][1] - 0.5, t.intervals[1][0] + 0.5])
    outside = np.array([0.5 * (t.intervals[0][1] + t.intervals[1][0])])
    assert np.all(loss_curve(CFG, "A", inside, CFG.stress_shock) > CFG.capital_ratio)
    assert np.all(loss_curve(CFG, "A", outside, CFG.stress_shock) < CFG.capital_ratio)


def test_mstar_solves_failure_threshold():
    cfg = CFG.with_(macro_sd=0.5)
    t = tech_outcome(cfg.physics(), cfg.sigma_A)
    assert t.mstar is not None
    idx = np.array([10, 100, 192, 300])
    for i in idx:
        got = loss_curve(cfg, "A", np.array([tt._B[i]]), float(t.mstar[i]))
        assert got[0] == pytest.approx(cfg.capital_ratio, abs=1e-12)


@pytest.mark.parametrize("theta", [0.05, 0.5])
def test_hermite_expansion_reproduces_second_moment(theta):
    """Parseval: sum_n c_n^2 = E[L^2] (truncation at N_HERMITE is adequate)."""
    cfg = CFG.with_(theta=theta)
    t = tech_outcome(cfg.physics(), cfg.sigma_H)
    direct = float(tt._WB @ loss_curve(cfg, "H", tt._B, cfg.stress_shock) ** 2)
    assert float(np.sum(t.hermite[0] ** 2)) == pytest.approx(direct, rel=1e-10)
    assert float(t.hermite[0, 0]) == pytest.approx(t.mean_loss, rel=1e-10)


# --- nesting: theta = 0 is the m -> infinity limit of two_bank ----------------------------------

@pytest.mark.invariant
@pytest.mark.parametrize("k", [0.035, 0.04, 0.05])
@pytest.mark.parametrize("sigma_a,rho", [(0.5, 0.0), (0.5, 0.9), (0.75, 1.0)])
def test_theta_zero_nests_two_bank_large_pool_limit(k, sigma_a, rho):
    tb = TB.with_(sigma_A=sigma_a, rho_A=rho, capital_ratio=k, convexity=3.0, failure_cost=2.0,
                  n_borrowers=10 ** 12)
    th = ThetaConfig.from_two_bank(tb, theta=0.0, beta_spread=0.0)
    for p in PROFILES:
        a, b = evaluate_profile(th, p), tb_evaluate(tb, p)
        assert a.mean_loss == pytest.approx(b.mean_loss, rel=1e-12, abs=0)
        assert a.p_fail == pytest.approx(b.p_fail, abs=1e-12)
        assert a.p_both == pytest.approx(b.p_both, abs=1e-12)
        assert a.welfare == pytest.approx(b.welfare, rel=1e-12)
    x, y = analyse(th), tb_analyse(tb)
    assert (x.equilibria, x.alpha_star, x.in_p2, x.in_volatility_region) == (
        y.equilibria, y.alpha_star, y.in_p2, y.in_volatility_region)
    assert x.ext == pytest.approx(y.ext, abs=1e-12)


@pytest.mark.invariant
def test_theta_zero_random_macro_matches_exact_threshold():
    """macro_sd > 0: P(F) = P(M > M*) with M* from two_bank's mean loss (independent root search)."""
    tb = TB.with_(sigma_A=0.5, rho_A=0.6, macro_sd=0.5, n_borrowers=10 ** 12)
    th = ThetaConfig.from_two_bank(tb, theta=0.0, beta_spread=0.0)
    for p in PROFILES:
        assert evaluate_profile(th, p).mean_loss == pytest.approx(tb_evaluate(tb, p).mean_loss, rel=1e-12)

    def m_star(sigma: float) -> float:
        def f(m: float) -> float:
            c = tb.with_(stress_shock=m, macro_sd=0.0)
            return tb.lgd * expected_default_and_approval(c, sigma) / tb.approval_share - tb.capital_ratio
        return optimize.brentq(f, -5.0, 8.0, xtol=1e-13)

    pa = stats.norm.sf((m_star(0.5) - 1.0) / 0.5)
    ph = stats.norm.sf((m_star(0.8) - 1.0) / 0.5)
    aa, ah, hh = (evaluate_profile(th, p) for p in (AA, AH, HH))
    assert aa.p_fail[0] == pytest.approx(pa, abs=1e-9)
    assert hh.p_fail[0] == pytest.approx(ph, abs=1e-9)
    assert aa.p_both == pytest.approx(pa, abs=1e-9)       # Prop. 3b: F_A F_A = 1[M > M_A*]
    assert ah.p_both == pytest.approx(pa, abs=1e-9)       # M_A* > M_H*
    assert hh.p_both == pytest.approx(ph, abs=1e-9)


@pytest.mark.invariant
@pytest.mark.parametrize("spread", [0.0, 0.2])
@pytest.mark.parametrize("macro_sd", [0.0, 0.5])
def test_theta_zero_rho_irrelevant_and_p2_empty(spread, macro_sd):
    """Prop. 4(a): at theta = 0 the large-pool region is empty for every beta spread (Prop. 3 generalised)."""
    base = CFG.with_(theta=0.0, beta_spread=spread, macro_sd=macro_sd)
    ref = evaluate_profile(base.with_(rho_A=0.0), AA)
    for rho in (0.5, 1.0):
        assert evaluate_profile(base.with_(rho_A=rho), AA).p_both == pytest.approx(ref.p_both, abs=1e-9)
    for k in (0.035, 0.05):
        for g in (0.05, 0.3):
            for gamma in (2.0, 3.0):
                out = analyse(base.with_(sigma_A=0.8 - g, capital_ratio=k, convexity=gamma, failure_cost=5.0))
                assert not out.in_p2 and out.ext == 0.0


# --- engine invariants (CLAUDE.md section 6, ADR-0007) at theta > 0 -------------------------------

@pytest.mark.invariant
@pytest.mark.parametrize("macro_sd", [0.0, 0.5])
def test_alpha_zero_makes_rho_irrelevant(macro_sd):
    cfg = CFG.with_(macro_sd=macro_sd, theta=0.3)
    assert evaluate_profile(cfg.with_(rho_A=0.0), HH) == evaluate_profile(cfg.with_(rho_A=1.0), HH)


@pytest.mark.invariant
@pytest.mark.parametrize("macro_sd", [0.0, 0.5])
def test_equal_sigma_and_zero_rho_make_alpha_irrelevant(macro_sd):
    cfg = CFG.with_(sigma_A=0.8, rho_A=0.0, theta=0.3, macro_sd=macro_sd)
    w = {p: evaluate_profile(cfg, p) for p in (HH, AH, AA)}
    assert w[HH].welfare == w[AH].welfare == w[AA].welfare
    assert w[HH].p_both == w[AH].p_both == w[AA].p_both
    out = analyse(cfg)
    assert out.alpha_star == 1.0 and not out.in_p2 and out.ext == 0.0


@pytest.mark.invariant
def test_rho_zero_alone_does_not_make_alpha_irrelevant():
    cfg = CFG.with_(sigma_A=0.5, rho_A=0.0)
    assert evaluate_profile(cfg, AA).welfare != evaluate_profile(cfg, HH).welfare


@pytest.mark.invariant
@pytest.mark.parametrize("theta", [0.0, 0.3])
def test_larger_shock_never_lowers_expected_losses(theta):
    for bank in (0, 1):                                   # bank 0 uses A, bank 1 uses H
        means = [evaluate_profile(CFG.with_(theta=theta, stress_shock=m), AH).mean_loss[bank]
                 for m in (0.0, 0.5, 1.0, 1.5, 2.5)]
        assert all(b > a for a, b in zip(means, means[1:], strict=False))
    b = np.linspace(-4, 4, 9)
    curves = [loss_curve(CFG.with_(theta=theta), "A", b, m) for m in (0.0, 1.0, 2.0)]
    assert np.all(curves[1] > curves[0]) and np.all(curves[2] > curves[1])


@pytest.mark.invariant
def test_deterministic():
    cfg = CFG.with_(macro_sd=0.5, rho_A=0.7)
    tt.tech_outcome.cache_clear()
    a = analyse(cfg)
    tt.tech_outcome.cache_clear()
    b = analyse(cfg)
    assert a.welfare == b.welfare and a.equilibria == b.equilibria and a.ext == b.ext


# --- theory note Prop. 4 -------------------------------------------------------------------------

def test_private_cost_ignores_other_banks_technology():
    """Lemma 2 carries over: the law of L_i depends only on bank i's technology."""
    for macro_sd in (0.0, 0.5):
        cfg = CFG.with_(macro_sd=macro_sd, rho_A=0.6)
        aa, ah, ha = (evaluate_profile(cfg, p) for p in (AA, AH, ("H", "A")))
        assert aa.mean_loss[0] == ah.mean_loss[0] == ha.mean_loss[1]
        assert aa.p_fail[0] == ah.p_fail[0] == ha.p_fail[1]


@pytest.mark.parametrize("macro_sd", [0.0, 0.5])
def test_joint_failure_nondecreasing_in_rho(macro_sd):
    """Prop. 4(b): P(F_1 F_2) under AA is nondecreasing in rho_A in [0, 1] (Mehler expansion)."""
    cfg = CFG.with_(macro_sd=macro_sd, theta=0.3)
    vals = [evaluate_profile(cfg.with_(rho_A=r), AA).p_both for r in np.linspace(0, 1, 11)]
    assert all(b >= a - 1e-12 for a, b in zip(vals, vals[1:], strict=False))
    assert vals[-1] > vals[0] + 1e-3


def test_gamma_one_makes_rho_irrelevant_for_welfare():
    cfg = CFG.with_(convexity=1.0)
    w = [evaluate_profile(cfg.with_(rho_A=r), AA).welfare for r in (0.0, 0.5, 1.0)]
    assert w[0] == pytest.approx(w[1], abs=1e-15) and w[0] == pytest.approx(w[2], abs=1e-15)


def test_rho_one_welfare_difference_formula():
    """Prop. 4(c), fixed M, rho_A = 1:
    W(1) - W(1/2) = dmu/2 + phi 2^-g (P_A - P_H) + phi (1 - 2^(1-g)) P_A (1 - P_H)."""
    cfg = CFG.with_(convexity=3.0, failure_cost=2.0)
    out = analyse(cfg)
    aa, hh = out.profiles[AA], out.profiles[HH]
    pa, ph = aa.p_fail[0], hh.p_fail[0]
    phi, g = cfg.failure_cost, cfg.convexity
    rhs = (0.5 * (aa.mean_loss[0] - hh.mean_loss[0]) + phi * 2 ** -g * (pa - ph)
           + phi * (1 - 2 ** (1 - g)) * pa * (1 - ph))
    assert out.welfare[1.0] - out.welfare[0.5] == pytest.approx(rhs, abs=1e-12)
    assert out.profiles[AH].p_both == pytest.approx(pa * ph, abs=1e-12)
    assert aa.p_both == pytest.approx(pa, abs=1e-12)


def test_theta_creates_p2_at_small_gain_and_rho_one():
    """Prop. 4(d) example: theta = 0.2, accuracy gain 0.05, rho_A = 1, gamma = 2, phi = 0.5 is in P2."""
    out = analyse(CFG)
    assert 0.0 < out.profiles[HH].p_fail[0] < 1.0
    assert out.in_p2 and out.alpha_star == 0.5 and out.equilibria == (1.0,)
    assert not analyse(CFG.with_(theta=0.0)).in_p2


def test_volatility_benchmark_does_not_depend_on_theta():
    for theta in (0.0, 0.5):
        cfg = CFG.with_(theta=theta, rho_A=0.4)
        out = analyse(cfg)
        vol = {a: aggregate_error_variance(cfg, a) for a in (0.0, 0.5, 1.0)}
        assert out.alpha_star_volatility == min(vol, key=lambda a: (vol[a], -a))


# --- Monte Carlo cross-check with explicit borrowers ----------------------------------------------

@pytest.mark.parametrize("kw", [
    {"theta": 0.3, "beta_spread": 0.2, "rho_A": 0.5, "sigma_A": 0.6},
    {"theta": 0.3, "rho_A": 0.8, "macro_sd": 0.5, "capital_ratio": 0.065, "sigma_A": 0.5},
])
def test_semi_analytic_matches_explicit_borrower_monte_carlo(kw):
    cfg = CFG.with_(**kw)
    n = 1000
    mc = simulate_mc(cfg, n_borrowers=10_000, n_draws=n, seed=7)
    for p in (HH, AH, AA):
        res, d = evaluate_profile(cfg, p), mc[p]
        for i in range(2):
            se = d["loss"][:, i].std(ddof=1) / np.sqrt(n)
            assert res.mean_loss[i] == pytest.approx(d["loss"][:, i].mean(), abs=4 * se + 2e-4)
            q = res.p_fail[i]
            assert q == pytest.approx(d["failed"][:, i].mean(), abs=4 * np.sqrt(q * (1 - q) / n) + 0.02)
        pb = res.p_both
        assert pb == pytest.approx(d["failed"].all(axis=1).mean(), abs=4 * np.sqrt(pb * (1 - pb) / n) + 0.02)
        sl = d["system_loss"]
        assert res.welfare == pytest.approx(sl.mean(), abs=4 * sl.std(ddof=1) / np.sqrt(n) + 0.005)


# --- configuration ---------------------------------------------------------------------------------

def test_from_two_bank_maps_fields():
    th = ThetaConfig.from_two_bank(TB, theta=0.1, beta_spread=0.2)
    assert th.theta == 0.1 and th.beta_spread == 0.2 and th.sigma_H == TB.sigma_H
    assert th.capital_ratio == TB.capital_ratio and th.accuracy_gain == pytest.approx(TB.accuracy_gain)


@pytest.mark.parametrize("bad", [
    {"theta": 1.0}, {"theta": -0.1}, {"beta_spread": -0.1}, {"beta_spread": 0.31}, {"beta_spread": 0.7},
    {"sigma_A": 0.9}, {"rho_A": 1.1}, {"macro_sd": float("nan")}, {"convexity": 0.0},
])
def test_invalid_config_rejected(bad):
    with pytest.raises(ValueError):
        CFG.with_(**bad)


def test_joint_failure_rho_one_same_tech_equals_marginal():
    for macro_sd in (0.0, 0.5):
        cfg = CFG.with_(macro_sd=macro_sd)
        t = tech_outcome(cfg.physics(), cfg.sigma_A)
        assert joint_failure(cfg.physics(), t, t, 1.0) == pytest.approx(t.p_fail, abs=1e-14)
