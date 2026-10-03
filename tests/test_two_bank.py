"""Tests for financeos.theory.two_bank (spec section 10, ADR-0012, docs/outputs/theory_note.md)."""
import numpy as np
import pytest
from scipy import integrate, stats

from financeos.theory.one_factor import ToyConfig, simulate
from financeos.theory.two_bank import (
    TwoBankConfig,
    aggregate_error_variance,
    analyse,
    bvn_cdf,
    evaluate_profile,
    expected_default_and_approval,
    private_cost,
)

TOY = ToyConfig(n_banks=2, n_borrowers=1000)
CFG = TwoBankConfig.from_toy(TOY, macro_sd=0.0, private_failure_cost=0.0)


def _bvn_reference(h: float, k: float, r: float) -> float:
    """P(Z1 <= h, Z2 <= k) by adaptive quadrature over Z1 (independent code path)."""
    s = np.sqrt(1.0 - r * r)
    val, _ = integrate.quad(lambda x: stats.norm.pdf(x) * stats.norm.cdf((k - r * x) / s), -np.inf, h,
                            epsabs=1e-13, epsrel=1e-12, limit=200)
    return float(val)


# --- numerical building blocks ------------------------------------------------------------------

@pytest.mark.parametrize("h,k,r", [
    (0.3, -0.4, 0.5), (-2.0, -2.5, 0.9), (1.0, 1.0, 0.999), (-3.0, -3.0, 0.95), (0.0, 0.0, 0.3),
    (-1.2, 0.7, -0.6), (2.0, -1.0, 0.99), (-1.0, -1.01, 0.999999), (4.0, -4.0, 0.2), (-6.0, -6.0, 0.8),
])
def test_bvn_cdf_matches_quadrature(h, k, r):
    assert bvn_cdf(h, k, r) == pytest.approx(_bvn_reference(h, k, r), abs=1e-9)


def test_bvn_cdf_special_cases():
    h = np.array([-1.0, 0.0, 0.5, 2.0])
    k = np.array([0.3, -0.2, 0.5, -1.0])
    nd = stats.norm.cdf
    assert np.array_equal(bvn_cdf(h, k, 0.0), nd(h) * nd(k))
    assert np.allclose(bvn_cdf(h, k, 1.0), nd(np.minimum(h, k)), atol=0, rtol=0)
    assert np.allclose(bvn_cdf(h, k, -1.0), np.maximum(nd(h) + nd(k) - 1.0, 0.0), atol=1e-15)
    with pytest.raises(ValueError):
        bvn_cdf(0.0, 0.0, 1.5)


@pytest.mark.parametrize("sigma", [0.05, 0.3, 0.8, 2.0])
@pytest.mark.parametrize("shock", [0.0, 1.0, 2.5])
def test_expected_default_and_approval_matches_closed_form(sigma, shock):
    """E[D * A] on the x-grid equals the bivariate-normal closed form a - Phi2(c/sY, z_a; r)."""
    cfg = CFG.with_(stress_shock=shock)
    got = expected_default_and_approval(cfg, sigma)
    beta, a = cfg.macro_loading, cfg.approval_share
    c = cfg.default_threshold - np.sqrt(beta) * shock
    s_y = np.sqrt(2.0 - beta)
    r = 1.0 / (s_y * np.sqrt(1.0 + sigma ** 2))
    closed = a - _bvn_reference(c / s_y, stats.norm.ppf(a), r)
    assert got == pytest.approx(closed, abs=1e-9)


# --- cross-check against the Monte Carlo toy (theory.one_factor) --------------------------------

def _mc(toy: ToyConfig, alpha: float, seed: int) -> dict[str, np.ndarray | float]:
    out = simulate(toy, alpha, seed=seed)
    loss, failed = out["loss"], out["failed"]
    return {
        "mean": loss.mean(axis=0), "sd": loss.std(axis=0, ddof=1),
        "corr": float(np.corrcoef(loss.T)[0, 1]), "p_fail": failed.mean(axis=0),
        "p_both": float(failed.all(axis=1).mean()), "W": float(out["system_loss"].mean()),
        "W_se": float(out["system_loss"].std(ddof=1) / np.sqrt(len(loss))),
    }


@pytest.mark.parametrize("toy", [
    ToyConfig(n_banks=2, n_borrowers=1000, n_draws=4000),
    ToyConfig(n_banks=2, n_borrowers=1000, n_draws=4000, sigma_shared=0.7, rho_shared=0.5,
              capital_ratio=0.055, firesale_convexity=3.0, firesale_scale=2.0),
])
@pytest.mark.parametrize("alpha,techs", [(0.0, ("H", "H")), (0.5, ("A", "H")), (1.0, ("A", "A"))])
def test_semi_analytic_matches_one_factor_monte_carlo(toy, alpha, techs):
    cfg = TwoBankConfig.from_toy(toy, macro_sd=0.0, private_failure_cost=0.0)
    res = evaluate_profile(cfg, techs)
    mc = _mc(toy, alpha, seed=2026)
    n = toy.n_draws
    for i in range(2):
        se = res.loss_sd[i] / np.sqrt(n)
        assert res.mean_loss[i] == pytest.approx(mc["mean"][i], abs=4 * se + 1e-4)
        assert res.loss_sd[i] == pytest.approx(mc["sd"][i], rel=0.06)
        p = res.p_fail[i]
        assert p == pytest.approx(mc["p_fail"][i], abs=4 * np.sqrt(p * (1 - p) / n) + 0.01)
    assert res.loss_corr == pytest.approx(mc["corr"], abs=0.05)
    pb = res.p_both
    assert pb == pytest.approx(mc["p_both"], abs=4 * np.sqrt(pb * (1 - pb) / n) + 0.01)
    assert res.welfare == pytest.approx(mc["W"], abs=4 * mc["W_se"] + 0.005)


# --- engine invariants (CLAUDE.md section 6, ADR-0007) ------------------------------------------

@pytest.mark.invariant
def test_alpha_zero_makes_rho_irrelevant():
    a = evaluate_profile(CFG.with_(rho_A=0.0), ("H", "H"))
    b = evaluate_profile(CFG.with_(rho_A=1.0), ("H", "H"))
    assert a == b


@pytest.mark.invariant
def test_equal_sigma_and_zero_rho_make_alpha_irrelevant():
    cfg = CFG.with_(sigma_A=0.8, sigma_H=0.8, rho_A=0.0)
    hh = evaluate_profile(cfg, ("H", "H"))
    ah = evaluate_profile(cfg, ("A", "H"))
    aa = evaluate_profile(cfg, ("A", "A"))
    assert hh.welfare == ah.welfare == aa.welfare
    assert hh.p_both == ah.p_both == aa.p_both
    out = analyse(cfg)
    assert out.alpha_star == 1.0 and not out.in_p2 and out.ext == 0.0


@pytest.mark.invariant
def test_rho_zero_alone_does_not_make_alpha_irrelevant():
    cfg = CFG.with_(rho_A=0.0)
    assert evaluate_profile(cfg, ("A", "A")).welfare < evaluate_profile(cfg, ("H", "H")).welfare


@pytest.mark.invariant
def test_larger_shock_never_lowers_expected_losses():
    shocks = np.linspace(-1.0, 3.0, 9)
    m = np.array([evaluate_profile(CFG.with_(stress_shock=float(s)), ("A", "H")).mean_loss for s in shocks])
    assert np.all(np.diff(m, axis=0) > 0)


@pytest.mark.invariant
def test_deterministic():
    assert analyse(CFG) == analyse(CFG)


# --- lemmas and propositions of the theory note -------------------------------------------------

def test_lemma1_mean_loss_strictly_increasing_in_sigma():
    sig = np.linspace(0.05, 2.0, 15)
    for macro_sd in (0.0, 0.5):
        cfg = CFG.with_(macro_sd=macro_sd)
        e = [expected_default_and_approval(cfg, float(s)) for s in sig]
        assert np.all(np.diff(e) > 0)


def test_private_cost_ignores_other_banks_technology():
    """No interaction channel in the two-bank model -> dominant strategies (theory note Lemma 2)."""
    cfg = CFG.with_(private_failure_cost=0.3)
    for own in ("A", "H"):
        j_vs_h = private_cost(cfg, evaluate_profile(cfg, (own, "H")), bank=0)
        j_vs_a = private_cost(cfg, evaluate_profile(cfg, (own, "A")), bank=0)
        assert j_vs_h == pytest.approx(j_vs_a, abs=1e-15)


@pytest.mark.parametrize("gain", [0.05, 0.3, 0.6])
def test_P1_adoption_is_dominant_without_private_failure_cost(gain):
    out = analyse(CFG.with_(sigma_A=CFG.sigma_H - gain, private_failure_cost=0.0))
    assert out.equilibria == (1.0,)


def test_gamma_one_makes_rho_irrelevant_for_welfare():
    """With gamma = 1 welfare depends on marginals only, so rho_A cannot matter (Prop. 1)."""
    ws = [evaluate_profile(CFG.with_(convexity=1.0, rho_A=r), ("A", "A")).welfare for r in (0, 0.5, 1)]
    assert max(ws) - min(ws) < 1e-15
    assert not analyse(CFG.with_(convexity=1.0, rho_A=1.0)).in_p2


def test_rho_one_gives_identical_adopter_losses():
    res = evaluate_profile(CFG.with_(rho_A=1.0), ("A", "A"))
    assert res.loss_corr == pytest.approx(1.0, abs=1e-12)
    assert res.p_both == pytest.approx(res.p_fail[0], abs=1e-12)


def test_joint_failure_rises_with_rho():
    pb = [evaluate_profile(CFG.with_(sigma_A=0.7, rho_A=r), ("A", "A")).p_both for r in (0, 0.3, 0.6, 0.9)]
    assert np.all(np.diff(pb) > 0)


def test_large_pool_limit_removes_the_rho_channel():
    """Prop. 3: borrower-level common errors diversify away as the pool grows."""
    def rho_effect(m: int, k: float) -> float:
        c = CFG.with_(n_borrowers=m, capital_ratio=k, sigma_A=0.7)
        return (evaluate_profile(c.with_(rho_A=0.9), ("A", "A")).welfare
                - evaluate_profile(c.with_(rho_A=0.0), ("A", "A")).welfare)
    for k in (0.03, 0.05, 0.06):           # adopters' mean loss rate is ~0.043 at sigma_A = 0.7
        small, large = rho_effect(1000, k), rho_effect(1_000_000, k)
        assert abs(large) < 1e-6
        assert abs(large) <= abs(small)


def test_decomposition_adds_up():
    out = analyse(CFG.with_(sigma_A=0.7))
    for alt, d in out.decomposition.items():
        total = out.welfare[1.0] - out.welfare[alt]
        assert d["credit"] + d["marginal_failure"] + d["joint_failure"] == pytest.approx(total, abs=1e-14)


def test_p2_flag_consistent_with_welfare():
    for gamma in (1.0, 2.0, 3.0):
        for phi in (0.5, 5.0):
            out = analyse(CFG.with_(sigma_A=0.7, rho_A=0.9, convexity=gamma, failure_cost=phi))
            wmin = min(out.welfare.values())
            assert out.ext >= 0.0
            assert out.in_p2 == (1.0 in out.equilibria and out.welfare[1.0] > wmin + 1e-9)
            if out.in_p2:
                assert out.alpha_star < 1.0
                assert out.ext == pytest.approx(out.welfare[1.0] - out.welfare[out.alpha_star], abs=0)


def test_some_strongly_convex_cell_is_in_p2():
    """Existence check for the region: high failure cost, convex, near the failure threshold."""
    out = analyse(CFG.with_(sigma_A=0.75, rho_A=1.0, convexity=3.0, failure_cost=5.0, capital_ratio=0.0444))
    assert out.in_p2


# --- volatility benchmark (Sahoo & Sahoo 2026 analogue, ADR-0009) --------------------------------

def test_aggregate_error_variance_formulas():
    c = CFG.with_(sigma_A=0.5, sigma_H=0.8, rho_A=0.6)
    assert aggregate_error_variance(c, 0.0) == pytest.approx(2 * 0.8 ** 2)
    assert aggregate_error_variance(c, 0.5) == pytest.approx(0.5 ** 2 + 0.8 ** 2)
    assert aggregate_error_variance(c, 1.0) == pytest.approx(2 * 0.5 ** 2 * 1.6)


def test_volatility_benchmark_flags():
    no_corr = analyse(CFG.with_(sigma_A=0.5, rho_A=0.0))
    assert not no_corr.in_volatility_region and not no_corr.sahoo_large_n
    high = analyse(CFG.with_(sigma_A=0.7, rho_A=0.9))       # 0.49 * 1.9 > 0.64
    assert high.in_volatility_region and high.sahoo_large_n
    assert analyse(CFG.with_(sigma_A=0.5, rho_A=0.1)).sahoo_large_n   # any rho_A > 0 when rho_H = 0


# --- configuration -----------------------------------------------------------------------------

def test_from_toy_maps_fields():
    t = ToyConfig()
    c = TwoBankConfig.from_toy(t, macro_sd=0.2, private_failure_cost=0.1)
    assert (c.sigma_A, c.sigma_H, c.rho_A) == (t.sigma_shared, t.sigma_inhouse, t.rho_shared)
    assert (c.failure_cost, c.convexity, c.n_borrowers) == (t.firesale_scale, t.firesale_convexity,
                                                              t.n_borrowers)
    assert c.accuracy_gain == pytest.approx(t.sigma_inhouse - t.sigma_shared)


@pytest.mark.parametrize("bad", [
    {"sigma_A": 0.0}, {"sigma_H": -0.1}, {"rho_A": 1.1}, {"rho_A": -0.1}, {"approval_share": 0.0},
    {"approval_share": 1.0}, {"macro_loading": 1.0}, {"macro_sd": -0.1}, {"lgd": 0.0}, {"lgd": 1.2},
    {"n_borrowers": 1}, {"failure_cost": -1.0}, {"convexity": 0.0}, {"private_failure_cost": -0.5},
    {"capital_ratio": -0.01}, {"sigma_A": 0.9},
])
def test_invalid_config_rejected(bad):
    with pytest.raises(ValueError):
        CFG.with_(**bad)


def test_prop2_necessary_condition_holds_on_every_p2_cell():
    """Theory note Prop. 2: P2 with P_A <= P_H and gamma > 1 needs
    phi (1 - 2^(1-gamma)) P_A > (mu_H - mu_A) / 2."""
    found = 0
    for gain in (0.05, 0.15, 0.3):
        for rho in (0.5, 0.9, 1.0):
            for k in (0.04, 0.0444, 0.05):
                for gamma, phi in ((2.0, 5.0), (3.0, 2.0), (3.0, 5.0)):
                    cfg = CFG.with_(sigma_A=CFG.sigma_H - gain, rho_A=rho, capital_ratio=k,
                                    convexity=gamma, failure_cost=phi)
                    out = analyse(cfg)
                    aa, hh = out.profiles[("A", "A")], out.profiles[("H", "H")]
                    if not out.in_p2 or aa.p_fail[0] > hh.p_fail[0]:
                        continue
                    found += 1
                    lhs = phi * (1 - 2 ** (1 - gamma)) * aa.p_fail[0]
                    assert lhs > (hh.mean_loss[0] - aa.mean_loss[0]) / 2
    assert found > 0


def test_prop3_large_pool_region_empty_with_random_macro_shock():
    for k in (0.03, 0.045, 0.06):
        out = analyse(CFG.with_(n_borrowers=2_000_000, macro_sd=0.5, capital_ratio=k, sigma_A=0.75,
                                rho_A=1.0, convexity=3.0, failure_cost=5.0))
        assert not out.in_p2 and out.alpha_star == 1.0
