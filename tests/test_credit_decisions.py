"""`credit.decisions` (spec 01 section 2.1, ADR-0032..0034): the credit layer as the engine's shock input.

Checks: the closed-form large-pool loss law equals the theory's quadrature (`theory.two_bank_theta`), the
ADR-0007 neutralities hold bit for bit on full engine runs (Hypothesis), same seed -> bit-identical, larger
shock -> no lower direct losses, adoption / provider / rest-node rules, timing, lending stop, refusals, scale
invariance, and a smoke run on the 2025 state. Every credit parameter is a TEST VALUE (engine_helpers), not a
sourced number (G76, G77).
"""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest
from engine_helpers import (
    TEST_CORPORATE,
    TEST_MORTGAGE,
    credit_config,
    lending,
    model_config,
    random_state,
    scaled,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.credit.decisions import (
    SEGMENTS,
    CreditConfigError,
    CreditShock,
    SegmentParams,
    adopter_count,
    bvn_cdf,
    expected_loss_rate,
    loss_rate,
    rank_cutoff,
)
from financeos.engine.run import run
from financeos.theory import two_bank, two_bank_theta
from financeos.theory.two_bank_theta import Physics, ThetaConfig, loss_curve, tech_outcome

invariant = pytest.mark.invariant

# experiments/configs/theory/two_bank.yaml base (test values)
THEORY_BASE = dict(sigma_H=0.8, approval_share=0.6, macro_loading=0.3, default_threshold=1.5,
                   stress_shock=1.0, macro_sd=0.0, lgd=0.45, capital_ratio=0.05, failure_cost=0.5,
                   convexity=2.0, private_failure_cost=0.0)


def _segment(**kw) -> SegmentParams:
    return SegmentParams(**{**TEST_MORTGAGE, **kw})


def _run(cfg, s, seed=0):
    return run(cfg, s, lending(s), CreditShock.from_config(cfg), seed)


def _same(r1, r2) -> bool:
    """Bit-identical outcome vector, per-node losses and final balance sheets."""
    if r1.outcomes() != r2.outcomes():
        return False
    pairs = [(r1.net_worth, r2.net_worth), (r1.payments, r2.payments),
             (r1.final_state.cum_credit_loss, r2.final_state.cum_credit_loss),
             (r1.final_state.mortgages, r2.final_state.mortgages),
             (r1.final_state.corporate_loans, r2.final_state.corporate_loans)]
    return all(np.array_equal(a, b, equal_nan=True) for a, b in pairs)


# --- building blocks against the theory ---------------------------------------------------------------------


def test_bvn_cdf_matches_the_theory_implementation():
    pts = np.array([-3.0, -1.2, -0.3, 0.0, 0.4, 1.1, 2.7])
    h, k = np.meshgrid(pts, pts)
    for r in (-0.95, -0.6, -0.1, 0.0, 0.3, 0.8, 0.99):
        got = bvn_cdf(h, k, np.full(h.shape, r))
        want = two_bank.bvn_cdf(h, k, r)
        assert np.allclose(got, want, rtol=0, atol=1e-10), r
    assert bvn_cdf(0.0, 0.0, 0.5) == pytest.approx(0.25 + math.asin(0.5) / (2 * math.pi), abs=1e-15)


def test_rank_cutoff_solves_the_mixture_equation():
    tilt = np.array([0.0, 1e-6, 0.05, 0.4, 1.3, 4.0])
    for noise, a in ((0.7, 0.6), (0.2, 0.3), (1.5, 0.9)):
        tau = rank_cutoff(tilt, noise, a)
        v = math.sqrt(1 + noise * noise)
        res = 0.5 * (two_bank._norm_cdf((tau - tilt) / v) + two_bank._norm_cdf((tau + tilt) / v)) - a
        assert np.max(np.abs(res)) < 1e-13
        assert tau[0] == v * two_bank._norm_ppf(a)
        assert np.allclose(tau, two_bank_theta.rank_cutoff(tilt, noise, a), rtol=0, atol=1e-12)


@pytest.mark.parametrize("theta", [0.0, 0.05, 0.2, 0.5])
@pytest.mark.parametrize("spread", [0.0, 0.1, 0.2])
def test_loss_rate_equals_the_theory_quadrature(theta, spread):
    """Closed form (Owen's T) = equation (4) of the theory note by quadrature over x, to 1e-9 (ADR-0032)."""
    b = np.array([-4.0, -1.7, -0.5, 0.0, 0.3, 1.2, 3.5])
    for gain in (0.05, 0.3):
        cfg = ThetaConfig(sigma_A=0.8 - gain, rho_A=0.7, theta=theta, beta_spread=spread, **THEORY_BASE)
        seg = _segment(macro_loading=0.3, default_threshold=1.5, lgd=0.45, approval_share=0.6)
        for tech, sigma in (("A", cfg.sigma_A), ("H", cfg.sigma_H)):
            for shock in (-0.5, 0.0, 1.0, 2.5):
                got = loss_rate(shock, b, np.full(b.shape, sigma), theta=theta, beta_spread=spread,
                                segment=seg)
                want = loss_curve(cfg, tech, b, shock)
                assert np.allclose(got, want, rtol=1e-9, atol=1e-14), (tech, shock)


def test_expected_loss_rate_equals_the_theory_mean():
    for theta, spread in ((0.0, 0.0), (0.2, 0.1), (0.5, 0.2)):
        cfg = ThetaConfig(sigma_A=0.75, rho_A=1.0, theta=theta, beta_spread=spread, **THEORY_BASE)
        ph: Physics = cfg.physics()
        seg = _segment()
        for sigma in (cfg.sigma_A, cfg.sigma_H):
            got = expected_loss_rate(1.0, sigma, theta=theta, beta_spread=spread, segment=seg)
            assert got == pytest.approx(tech_outcome(ph, sigma).mean_loss, rel=1e-9)


@settings(max_examples=60, deadline=None)
@given(m1=st.floats(-2, 3), dm=st.floats(1e-3, 2), b=st.floats(-4, 4), theta=st.floats(0, 0.9),
       spread=st.floats(0, 0.25), sigma=st.floats(0.05, 1.5))
def test_loss_rate_increases_with_the_factor(m1, dm, b, theta, spread, sigma):
    seg = _segment()
    lo = loss_rate(m1, b, sigma, theta=theta, beta_spread=spread, segment=seg)
    hi = loss_rate(m1 + dm, b, sigma, theta=theta, beta_spread=spread, segment=seg)
    assert np.all(hi >= lo - 1e-15)
    assert np.all((lo >= 0) & (hi <= seg.lgd + 1e-15))


# --- refusals and config ------------------------------------------------------------------------------------


def test_base_yaml_credit_layer_is_refused_naming_the_gaps():
    cfg = model_config(random_state(0, 4), shock_type="rate")  # base.yaml segment keys are null
    with pytest.raises(CreditConfigError, match="G76"):
        CreditShock.from_config(cfg)
    cfg = credit_config(random_state(0, 4), mortgage={"macro_per_bp": None})
    with pytest.raises(CreditConfigError, match="G77"):
        CreditShock.from_config(cfg)


def test_null_loadings_of_an_unused_shock_dimension_are_still_refused():
    """No silent zero: a null loading is refused even if this shock type does not use it (ADR-0032 pt 6)."""
    cfg = credit_config(random_state(0, 4), shock_type="rate", corporate={"macro_per_housing_drop": None})
    with pytest.raises(CreditConfigError, match="macro_per_housing_drop"):
        CreditShock.from_config(cfg)


def test_shock_built_for_another_config_is_refused():
    s = random_state(1, 5)
    shock = CreditShock.from_config(credit_config(s, rho_A=0.8))
    with pytest.raises(ValueError, match="credit"):
        run(credit_config(s, rho_A=0.5), s, lending(s), shock, 0)
    with pytest.raises(ValueError, match="shock"):
        run(credit_config(s, size_bp=100.0), s, lending(s), shock, 0)
    with pytest.raises(ValueError, match="adoption"):
        run(credit_config(s, alpha=1.0), s, lending(s), shock, 0)


def test_realization_must_start_at_step_one_with_the_run_generator():
    s = random_state(2, 4)
    shock = CreditShock.from_config(credit_config(s, loss_steps=2))
    rng = np.random.default_rng(0)
    with pytest.raises(ValueError, match="t = 1"):
        shock.credit_losses(2, s, rng)
    shock.credit_losses(1, s, rng)
    shock.credit_losses(2, s, rng)
    with pytest.raises(ValueError, match="generator"):
        shock.credit_losses(2, s, np.random.default_rng(0))


# --- ADR-0007 neutralities on full engine runs (CLAUDE.md section 6) ----------------------------------------

_channels = st.fixed_dictionaries({"clearing": st.booleans(), "firesale_on": st.booleans(),
                                   "run_on": st.booleans(), "default_costs": st.booleans()})


@invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), theta=st.floats(0.0, 0.9), r1=st.floats(0, 1),
       r2=st.floats(0, 1), assignment=st.sampled_from(["by_size", "random"]), providers=st.integers(1, 3),
       macro_sd=st.sampled_from([0.0, 0.5]), ch=_channels, run_seed=st.integers(0, 1000))
def test_alpha_zero_makes_rho_irrelevant(seed, n, theta, r1, r2, assignment, providers, macro_sd, ch,
                                         run_seed):
    s = random_state(seed, n)
    kw = dict(theta=theta, alpha=0.0, assignment=assignment, providers=providers, macro_sd=macro_sd, **ch)
    assert _same(_run(credit_config(s, rho_A=r1, **kw), s, run_seed),
                 _run(credit_config(s, rho_A=r2, **kw), s, run_seed))


@invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), theta=st.floats(0.0, 0.9), a1=st.floats(0, 1),
       a2=st.floats(0, 1), as1=st.sampled_from(["by_size", "random"]),
       as2=st.sampled_from(["by_size", "random"]), p1=st.integers(1, 3), macro_sd=st.sampled_from([0.0, 0.5]),
       ch=_channels, run_seed=st.integers(0, 1000))
def test_equal_technologies_make_alpha_irrelevant(seed, n, theta, a1, a2, as1, as2, p1, macro_sd, ch,
                                                  run_seed):
    """sigma_A = sigma_H and rho_A = 0: alpha, the assignment rule and the provider split do not matter."""
    s = random_state(seed, n)
    kw = dict(theta=theta, accuracy_gain=0.0, rho_A=0.0, providers=p1, macro_sd=macro_sd, **ch)
    assert _same(_run(credit_config(s, alpha=a1, assignment=as1, **kw), s, run_seed),
                 _run(credit_config(s, alpha=a2, assignment=as2, **kw), s, run_seed))


def test_neutrality_tests_are_not_trivial():
    """With theta > 0 and adopters, rho_A changes the losses; with a positive gain, alpha changes them."""
    s = random_state(5, 6)
    off = dict(clearing=False, firesale_on=False, run_on=False, default_costs=False)
    a = _run(credit_config(s, theta=0.3, alpha=1.0, rho_A=0.0, **off), s, 3)
    b = _run(credit_config(s, theta=0.3, alpha=1.0, rho_A=1.0, **off), s, 3)
    assert a.direct_credit_loss != b.direct_credit_loss
    c = _run(credit_config(s, theta=0.3, alpha=0.0, **off), s, 3)
    d = _run(credit_config(s, theta=0.3, alpha=1.0, **off), s, 3)
    assert c.direct_credit_loss != d.direct_credit_loss


@invariant
@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), r1=st.floats(0, 1), r2=st.floats(0, 1),
       alpha=st.floats(0, 1), s1=st.integers(0, 100), s2=st.integers(0, 100))
def test_theta_zero_fixed_scenario_rho_and_seed_irrelevant(seed, n, r1, r2, alpha, s1, s2):
    """Prop. 3 in the engine: theta = 0 and macro_sd = 0 make losses deterministic, so rho_A (and the seed,
    under `by_size`) cannot matter at any alpha."""
    s = random_state(seed, n)
    assert _same(_run(credit_config(s, theta=0.0, alpha=alpha, rho_A=r1), s, s1),
                 _run(credit_config(s, theta=0.0, alpha=alpha, rho_A=r2), s, s2))


# --- determinism, monotonicity, scale -----------------------------------------------------------------------


@invariant
@settings(max_examples=20, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 10_000),
       assignment=st.sampled_from(["by_size", "random"]))
def test_same_config_and_seed_bit_identical(seed, n, run_seed, assignment):
    s = random_state(seed, n)
    cfg = credit_config(s, macro_sd=0.5, loss_steps=2, assignment=assignment)
    r1, r2 = _run(cfg, s, run_seed), _run(cfg, s, run_seed)
    assert _same(r1, r2)
    assert r1.manifest == r2.manifest
    for x, y in zip(r1.records, r2.records, strict=True):
        assert all(np.array_equal(getattr(x, f.name), getattr(y, f.name))
                   for f in dataclasses.fields(x) if isinstance(getattr(x, f.name), np.ndarray))


def test_different_seeds_draw_different_model_errors():
    s = random_state(6, 6)
    cfg = credit_config(s, theta=0.3, alpha=0.5)
    assert _run(cfg, s, 1).direct_credit_loss != _run(cfg, s, 2).direct_credit_loss


@invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), bp=st.floats(0, 300), dbp=st.floats(0, 200),
       hd=st.floats(0, 0.4), dhd=st.floats(0, 0.4),
       shock_type=st.sampled_from(["rate", "housing", "combined"]), theta=st.floats(0, 0.9),
       run_seed=st.integers(0, 100))
def test_larger_shock_never_lowers_direct_losses(seed, n, bp, dbp, hd, dhd, shock_type, theta, run_seed):
    """Same draws (CRN), larger shock magnitudes -> no node has lower direct credit losses (invariant 8)."""
    s = random_state(seed, n)
    off = dict(clearing=False, firesale_on=False, run_on=False, default_costs=False)
    hd2 = min(hd + dhd, 0.99)
    lo = _run(credit_config(s, shock_type=shock_type, size_bp=bp, housing_drop=hd, theta=theta, **off), s,
              run_seed)
    hi = _run(credit_config(s, shock_type=shock_type, size_bp=bp + dbp, housing_drop=hd2, theta=theta, **off),
              s, run_seed)
    assert np.all(hi.final_state.cum_credit_loss >= lo.final_state.cum_credit_loss - 1e-12)


@invariant
@pytest.mark.parametrize("c", [1e-3, 1e6])
def test_units_scale_invariance(c):
    """CHF x c: losses x c, same failures (fire sales off: their depth is an absolute amount)."""
    s = random_state(7, 6)
    cfg = credit_config(s, theta=0.2, macro_sd=0.5, firesale_on=False)
    big = scaled(s, c)
    r, rb = _run(cfg, s, 4), _run(cfg, big, 4)
    assert np.allclose(rb.final_state.cum_credit_loss, c * r.final_state.cum_credit_loss, rtol=1e-12)
    assert rb.l_sys == pytest.approx(c * r.l_sys, rel=1e-9)
    assert np.array_equal(rb.failed, r.failed)


# --- shock types, timing, lending stop ----------------------------------------------------------------------


def test_liquidity_shock_books_no_credit_loss():
    s = random_state(8, 5)
    r = _run(credit_config(s, shock_type="liquidity"), s, 0)
    assert r.direct_credit_loss == 0.0


def test_shock_types_use_their_magnitudes():
    s = random_state(9, 5)
    shock = CreditShock.from_config(credit_config(s, shock_type="rate", size_bp=200, housing_drop=0.2))
    m = shock.realize(s, np.random.default_rng(0)).factor
    assert m == pytest.approx((200 * TEST_MORTGAGE["macro_per_bp"], 200 * TEST_CORPORATE["macro_per_bp"]))
    shock = CreditShock.from_config(credit_config(s, shock_type="housing", size_bp=200, housing_drop=0.2))
    m = shock.realize(s, np.random.default_rng(0)).factor
    assert m == pytest.approx((0.2 * TEST_MORTGAGE["macro_per_housing_drop"],
                               0.2 * TEST_CORPORATE["macro_per_housing_drop"]))
    shock = CreditShock.from_config(credit_config(s, shock_type="combined", size_bp=200, housing_drop=0.2))
    m = shock.realize(s, np.random.default_rng(0)).factor
    assert m[0] == pytest.approx(200 * TEST_MORTGAGE["macro_per_bp"]
                                 + 0.2 * TEST_MORTGAGE["macro_per_housing_drop"])


@pytest.mark.parametrize("steps", [2, 4])
def test_loss_is_booked_in_equal_parts(steps):
    s = random_state(10, 6)
    off = dict(clearing=False, firesale_on=False, run_on=False, default_costs=False)
    one = _run(credit_config(s, loss_steps=1, steps=4, **off), s, 3)
    many = _run(credit_config(s, loss_steps=steps, steps=4, **off), s, 3)
    per_step = np.array([rec.credit_loss for rec in many.records[:steps]])
    assert np.allclose(per_step, per_step[0], rtol=1e-12)
    assert many.steps >= steps
    assert np.allclose(many.final_state.cum_credit_loss, one.final_state.cum_credit_loss, rtol=1e-12)
    # every channel off: timing changes no outcome (ADR-0032 pt 5)
    assert many.l_sys == pytest.approx(one.l_sys, rel=1e-12)
    assert np.array_equal(many.failed, one.failed)


def test_lending_stop_failed_bank_lends_no_more_but_keeps_taking_losses():
    s = random_state(11, 5, n_rest=1)
    # node 0 fails in step 1: its equity is wiped by the first instalment (test construction)
    s = s.replace(other_liabilities=s.other_liabilities + s.book_equity * np.eye(1, s.n, 0)[0] * 0.999,
                  other_assets=s.other_assets)
    cfg = credit_config(s, loss_steps=3, steps=4, clearing=False, firesale_on=False, run_on=False,
                        default_costs=False)
    shock = CreditShock.from_config(cfg)
    r = run(cfg, s, lending(s), shock, 0)
    assert r.failure_step[0] == 1
    lend = shock.lending
    assert lend[0][0] and not lend[1][0] and not lend[2][0]  # lends at step 1, not after failing
    assert not lend[0][-1]  # rest nodes are not sample banks
    assert r.records[1].credit_loss[0] > 0 and r.records[2].credit_loss[0] > 0  # book keeps defaulting


# --- adoption, providers, rest nodes ------------------------------------------------------------------------


@pytest.mark.parametrize(("alpha", "n", "k"), [(0.0, 10, 0), (0.25, 10, 3), (0.24, 10, 2), (0.5, 2, 1),
                                               (0.7, 10, 7), (1.0, 7, 7), (0.05, 10, 1)])
def test_adopter_count_rounds_half_up(alpha, n, k):
    assert adopter_count(alpha, n) == k


def test_by_size_adopts_largest_first_and_rest_nodes_never_adopt():
    s = random_state(12, 8, n_rest=2)
    shock = CreditShock.from_config(credit_config(s, alpha=0.5, providers=2))
    z = shock.realize(s, np.random.default_rng(0))
    bank = np.flatnonzero(s.is_bank)
    order = bank[np.argsort(-s.total_assets[bank], kind="stable")]
    assert z.adopters == tuple(s.labels[i] for i in order[:3])
    assert [z.provider[i] for i in order[:3]] == [0, 1, 0]  # round robin in adoption order
    assert all(z.technology[i] == "R" for i in np.flatnonzero(s.is_rest))
    assert np.all(np.isnan(z.model_draw[s.is_rest]))
    assert z.adoption_share == pytest.approx(3 / 6)


def test_adopter_sets_are_nested_in_alpha():
    s = random_state(13, 9, n_rest=1)
    for assignment in ("by_size", "random"):
        prev: set[str] = set()
        for alpha in np.linspace(0, 1, 9):
            z = CreditShock.from_config(credit_config(s, alpha=float(alpha), assignment=assignment)).realize(
                s, np.random.default_rng(5))
            assert prev <= set(z.adopters)
            prev = set(z.adopters)


def test_rest_nodes_use_the_in_house_mean_loss():
    s = random_state(14, 5, n_rest=2)
    cfg = credit_config(s, theta=0.3)
    z = CreditShock.from_config(cfg).realize(s, np.random.default_rng(0))
    for j, name in enumerate(SEGMENTS):
        seg = SegmentParams(**(TEST_MORTGAGE if name == "mortgage" else TEST_CORPORATE))
        want = expected_loss_rate(z.factor[j], 0.8, theta=0.3, beta_spread=0.1, segment=seg)
        assert np.all(z.loss_rate[s.is_rest, j] == want)


def test_realization_is_the_runs_and_matches_the_theory_law():
    """`realize(state, default_rng(seed))` is exactly what `run(seed)` books, and each sample bank's loss rate
    equals `two_bank_theta.loss_curve` at its realized model draw (large-pool law, ADR-0032 pt 2)."""
    s = random_state(15, 7, n_rest=1)
    cfg = credit_config(s, theta=0.2, beta_spread=0.1, alpha=0.5, rho_A=0.6, accuracy_gain=0.1)
    shock = CreditShock.from_config(cfg)
    r = run(cfg, s, lending(s), shock, 9)
    z = shock.realize(s, np.random.default_rng(9))
    assert np.array_equal(r.records[0].credit_loss, z.loss.sum(axis=1))
    th = ThetaConfig(sigma_A=0.7, rho_A=0.6, theta=0.2, beta_spread=0.1, **THEORY_BASE)
    for i in np.flatnonzero(s.is_bank):
        want = loss_curve(th, z.technology[i], np.array([z.model_draw[i, 0]]), z.factor[0])[0]
        assert z.loss_rate[i, 0] == pytest.approx(want, rel=1e-9)
    assert np.allclose(z.loss[:, 0], z.loss_rate[:, 0] * s.mortgages, rtol=1e-15)


def test_adopters_of_one_provider_share_the_model_draw():
    s = random_state(16, 7, n_rest=1)
    z = CreditShock.from_config(credit_config(s, alpha=1.0, rho_A=1.0, providers=2)).realize(
        s, np.random.default_rng(1))
    for p in (0, 1):
        idx = np.flatnonzero(z.provider == p)
        assert len(idx) >= 2 and np.all(z.model_draw[idx] == z.model_draw[idx[0]])
    assert not np.array_equal(z.model_draw[z.provider == 0][0], z.model_draw[z.provider == 1][0])


def test_fingerprint_tracks_the_parameters():
    s = random_state(17, 4)
    f1 = CreditShock.from_config(credit_config(s, rho_A=0.5)).fingerprint()
    assert f1 == CreditShock.from_config(credit_config(s, rho_A=0.5)).fingerprint()
    assert f1 != CreditShock.from_config(credit_config(s, rho_A=0.6)).fingerprint()


# --- data smoke ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def state_2025(banks_dir):
    from financeos.data import build as B
    from financeos.engine.state import build_state
    from financeos.network.reconstruct import maximum_entropy

    bb = B.build(banks_dir, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)
    m = bb.interbank["creditor_exact"]
    return build_state(bb.table, m, maximum_entropy(m.assets, m.liabilities))


def test_2025_state_runs_with_the_credit_layer(state_2025):
    """Smoke on the data with TEST VALUES and every channel off: losses = loss rate x book, L_sys = direct
    losses, labels anonymous. Not a result (Hard Rules 1, 2, 6)."""
    s = state_2025
    cfg = credit_config(s, theta=0.2, alpha=0.5, clearing=False, firesale_on=False, run_on=False,
                        default_costs=False)
    shock = CreditShock.from_config(cfg)
    r = run(cfg, s, lending(s), shock, 0)
    z = shock.realize(s, np.random.default_rng(0))
    assert r.direct_credit_loss == pytest.approx(float(z.loss.sum()), rel=1e-12)
    assert r.l_sys == pytest.approx(r.direct_credit_loss, rel=1e-9)
    assert len(z.adopters) == 5 and all(lab.startswith("B-") for lab in z.adopters)  # anonymous labels
    assert np.all(np.isfinite(z.loss)) and np.all(z.loss >= 0)
