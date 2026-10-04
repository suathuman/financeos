"""`engine.aisignal` (spec 01 sections 5.4, 5.5.1, 7; ADR-0035..0037): AI-signal channel, public distress
signal, dCredit.

Checks: channel off = the PR #13 outputs (stored before the channel existed); inert parameters = channel off;
ADR-0007 neutralities with the channel on (Hypothesis, non-trivial); alpha = 0 switches off the shared part;
same seed bit-identical; scale invariance; monotonicity only where guaranteed (reactions in S, direct losses,
dCredit in k_cut); dCredit definition (no-shock run 0, hand case, early stop, lending record); public-signal
run row; refusals; fire-sale floor. Every parameter value is a TEST VALUE (engine_helpers), not a sourced
number (G83, G84, G85); no output here is a result.
"""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pytest
from engine_helpers import (
    TEST_AI,
    ai_config,
    credit_config,
    lending,
    model_config,
    random_state,
    scaled,
)
from golden_pr13 import GOLDEN, RECORD_FIELDS, RESULT_ARRAYS, RESULT_SCALARS, STATE_FIELDS
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.credit.decisions import CreditShock
from financeos.engine.aisignal import (
    SignalParams,
    TechnologyProfile,
    d_credit,
    lending_capacity,
    misreading,
    public_index,
    reactions,
    signal_generator,
    target_fraction,
)
from financeos.engine.firesale import FireSaleParams, clearing_prices, firesale_round
from financeos.engine.run import DirectLossShock, EngineConfigError, run

invariant = pytest.mark.invariant

# a setting in which the channel acts (test values): combined shock, fire sales on, small credit shock
ACTIVE = dict(theta=0.2, alpha=0.6, funding_drop=0.1, size_bp=60.0, housing_drop=0.05)


def _run(cfg, s, seed=0):
    return run(cfg, s, lending(s), CreditShock.from_config(cfg), seed)


def _same(r1, r2) -> bool:
    """Bit-identical outcome vector (incl. dCredit), reaction and lending records, final balance sheets."""
    if r1.outcomes() != r2.outcomes():
        return False
    pairs = [(r1.net_worth, r2.net_worth), (r1.payments, r2.payments), (r1.price_path, r2.price_path),
             (r1.final_state.holdings, r2.final_state.holdings),
             (r1.final_state.buffer, r2.final_state.buffer),
             (r1.final_state.cum_credit_loss, r2.final_state.cum_credit_loss), (r1.lending, r2.lending),
             (r1.ai_reacted, r2.ai_reacted), (r1.public_signal, r2.public_signal)]
    return all(np.array_equal(a, b, equal_nan=True) for a, b in pairs)


def _same_balance_sheets(r1, r2) -> bool:
    """Same path: everything except the lending record (dCredit) and the reaction flags."""
    o1, o2 = r1.outcomes(), r2.outcomes()
    o1.pop("dCredit")
    o2.pop("dCredit")
    return o1 == o2 and all(np.array_equal(getattr(r1.final_state, f), getattr(r2.final_state, f),
                                           equal_nan=True) for f in STATE_FIELDS)


# --- channel off = PR #13 -----------------------------------------------------------------------------------


def _compare(got, want, exact: bool, where: str) -> None:
    if isinstance(want, dict):
        assert set(want) <= set(got), where
        for k in want:
            _compare(got[k], want[k], exact, f"{where}.{k}")
        return
    if isinstance(want, list) and want and isinstance(want[0], dict):
        assert len(got) == len(want), where
        for i, (g, w) in enumerate(zip(got, want, strict=True)):
            _compare(g, w, exact, f"{where}[{i}]")
        return
    g, w = np.asarray(got), np.asarray(want)
    assert g.shape == w.shape, where
    if g.dtype.kind in "biUO" or w.dtype.kind in "biUO":
        assert np.array_equal(g, w), where
    elif exact:
        assert np.array_equal(g, w, equal_nan=True), where
    else:
        scale = max(float(np.nanmax(np.abs(w[np.isfinite(w)]), initial=1.0)), 1.0)
        assert np.allclose(g, w, rtol=1e-12, atol=1e-12 * scale, equal_nan=True), where


@invariant
def test_channel_off_reproduces_the_pr13_outputs_bit_for_bit():
    """ADR-0035 pt 9: with `channels.ai_signal` and the public-signal run link off, every PR #13 output is
    unchanged (stored from the PR #13 code; compared to 1e-12, see the comment below)."""
    from golden_pr13 import cases, snapshot

    data = json.loads(GOLDEN.read_text())
    # The same OS/arch is not the same floating-point environment (cloud vs CI Linux differed in the last bit,
    # 2026-10-04), so the stored reference is compared to 1e-12; bit identity vs the PR #13 code was checked
    # locally on a reference regenerated from commit 85c8566 on the same machine (docs/STATUS.md).
    exact = False
    built = {name: (cfg, s, shock, seed) for name, cfg, s, shock, seed in cases()}
    assert set(built) == set(data["cases"])
    for name, want in data["cases"].items():
        cfg, s, shock, seed = built[name]
        assert not cfg.channels.ai_signal and not cfg.deposit_run.on_public_signal
        r = run(cfg, s, lending(s), shock, seed)
        _compare(snapshot(r), want, exact, name)
        assert not r.ai_reacted.any() and r.ai_misreading is None
    assert {"outcomes", "arrays", "scalars", "state", "records"} <= set(next(iter(data["cases"].values())))
    assert RESULT_ARRAYS and RESULT_SCALARS and RECORD_FIELDS  # the stored fields are the PR #13 ones


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 1000),
       huge=st.booleans())
def test_inert_parameters_equal_channel_off(seed, n, run_seed, huge):
    """k_cut = s_sell = 0 (reactions without effect) or an unreachable threshold: same path as the channel
    off; with an unreachable threshold also the same dCredit and no reaction."""
    s = random_state(seed, n)
    ai = {"reaction_threshold": 1e9} if huge else {"lending_cut": 0.0, "securities_sale": 0.0}
    on = _run(ai_config(s, ai=ai, **ACTIVE), s, run_seed)
    off = _run(ai_config(s, on=False, **ACTIVE), s, run_seed)
    assert _same_balance_sheets(on, off)
    assert on.d_credit == off.d_credit
    if huge:
        assert not on.ai_reacted.any()


# --- ADR-0007 neutralities with the channel on --------------------------------------------------------------

_channels = st.fixed_dictionaries({"clearing": st.booleans(), "run_on": st.booleans(),
                                   "default_costs": st.booleans()})


@invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), theta=st.floats(0.0, 0.9), r1=st.floats(0, 1),
       r2=st.floats(0, 1), assignment=st.sampled_from(["by_size", "random"]), providers=st.integers(1, 3),
       observable=st.sampled_from(["price", "failures"]), ch=_channels, run_seed=st.integers(0, 1000))
def test_alpha_zero_makes_rho_irrelevant_with_the_signal_on(seed, n, theta, r1, r2, assignment, providers,
                                                            observable, ch, run_seed):
    s = random_state(seed, n)
    kw = dict(ACTIVE, theta=theta, alpha=0.0, assignment=assignment, providers=providers,
              observable=observable, **ch)
    assert _same(_run(ai_config(s, rho_A=r1, **kw), s, run_seed),
                 _run(ai_config(s, rho_A=r2, **kw), s, run_seed))


@invariant
@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), theta=st.floats(0.0, 0.9), a1=st.floats(0, 1),
       a2=st.floats(0, 1), as1=st.sampled_from(["by_size", "random"]),
       as2=st.sampled_from(["by_size", "random"]), p1=st.integers(1, 3),
       observable=st.sampled_from(["price", "failures"]), ch=_channels, run_seed=st.integers(0, 1000))
def test_equal_technologies_make_alpha_irrelevant_with_the_signal_on(seed, n, theta, a1, a2, as1, as2, p1,
                                                                     observable, ch, run_seed):
    """sigma_A = sigma_H and rho_A = 0: alpha and the assignment rule do not matter, reactions included."""
    s = random_state(seed, n)
    kw = dict(ACTIVE, theta=theta, accuracy_gain=0.0, rho_A=0.0, providers=p1, observable=observable, **ch)
    kw.pop("alpha")
    assert _same(_run(ai_config(s, alpha=a1, assignment=as1, **kw), s, run_seed),
                 _run(ai_config(s, alpha=a2, assignment=as2, **kw), s, run_seed))


def test_signal_neutrality_tests_are_not_trivial():
    """The settings above do produce reactions, and outside the neutral cases rho_A and alpha change them: at
    theta = 0 (no rho channel in the credit layer, Prop. 3) the shared misreading alone makes rho_A matter."""
    s = random_state(1, 7, k=1, n_rest=1)
    base = dict(ACTIVE, theta=0.0)
    r = _run(ai_config(s, **base), s, 1)
    assert r.ai_reacted.any() and r.final_state.holdings.sum() < s.holdings.sum()
    off = _run(ai_config(s, on=False, **base), s, 1)
    assert not _same_balance_sheets(r, off)
    lo = [_run(ai_config(s, rho_A=0.0, **base), s, k) for k in range(8)]
    hi = [_run(ai_config(s, rho_A=1.0, **base), s, k) for k in range(8)]
    assert any(not np.array_equal(a.ai_reacted, b.ai_reacted) for a, b in zip(lo, hi, strict=True))
    kw = dict(base, accuracy_gain=0.3)
    kw.pop("alpha")
    a0 = [_run(ai_config(s, alpha=0.0, **kw), s, k) for k in range(8)]
    a1 = [_run(ai_config(s, alpha=1.0, **kw), s, k) for k in range(8)]
    assert any(not np.array_equal(a.ai_reacted, b.ai_reacted) for a, b in zip(a0, a1, strict=True))


def test_alpha_zero_uses_no_shared_draw():
    """alpha = 0 switches off the AI-specific part, not the channel (ADR-0035 pt 8): every reading is
    sigma_H x kappa x U_i from the node stream, independent of rho_A and of the provider count."""
    n = 6
    for providers in (1, 3):
        for rho in (0.0, 0.9):
            prof = TechnologyProfile(sigma=np.full(n, 0.8), rho=np.zeros(n), provider=np.full(n, -1),
                                     providers=providers)
            m = misreading(11, prof, 1.5)
            u = signal_generator(11).standard_normal(n)
            assert np.array_equal(m, (1.5 * prof.sigma) * u), (providers, rho)
    s = random_state(1, 7, k=1, n_rest=1)
    r = _run(ai_config(s, **dict(ACTIVE, alpha=0.0, theta=0.0)), s, 1)
    assert r.ai_reacted.any()  # in-house banks still react to their own reading


def test_adopters_of_one_provider_share_the_misreading():
    prof = TechnologyProfile(sigma=np.array([0.5, 0.5, 0.8, 0.8]), rho=np.array([1.0, 1.0, 0.0, 0.0]),
                             provider=np.array([0, 0, -1, -1]), providers=1)
    m = misreading(3, prof, 2.0)
    assert m[0] == m[1] and m[2] != m[3]


# --- determinism and scale ----------------------------------------------------------------------------------


@invariant
@settings(max_examples=20, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 10_000),
       assignment=st.sampled_from(["by_size", "random"]), public_run=st.booleans())
def test_same_config_and_seed_bit_identical(seed, n, run_seed, assignment, public_run):
    s = random_state(seed, n)
    cfg = ai_config(s, assignment=assignment, providers=2, public_run=public_run, signal_threshold=0.05,
                    **ACTIVE)
    r1, r2 = _run(cfg, s, run_seed), _run(cfg, s, run_seed)
    assert _same(r1, r2) and r1.manifest == r2.manifest
    assert np.array_equal(r1.ai_misreading, r2.ai_misreading)
    for x, y in zip(r1.records, r2.records, strict=True):
        for f in dataclasses.fields(x):
            assert np.array_equal(getattr(x, f.name), getattr(y, f.name), equal_nan=True), f.name


def test_different_seeds_draw_different_misreadings():
    s = random_state(2, 6)
    cfg = ai_config(s, **ACTIVE)
    assert not np.array_equal(_run(cfg, s, 1).ai_misreading, _run(cfg, s, 2).ai_misreading)


def test_credit_realization_does_not_depend_on_the_channel():
    """Own stream for the misreadings (ADR-0035 pt 8): the credit draws and losses are the same on and off."""
    s = random_state(3, 7)
    on, off = ai_config(s, **ACTIVE), ai_config(s, on=False, **ACTIVE)
    so, sf = CreditShock.from_config(on), CreditShock.from_config(off)
    ro, rf = run(on, s, lending(s), so, 5), run(off, s, lending(s), sf, 5)
    assert np.array_equal(so.realization.loss, sf.realization.loss)
    assert np.array_equal(so.realization.model_draw, sf.realization.model_draw, equal_nan=True)
    assert ro.direct_credit_loss == rf.direct_credit_loss


@invariant
@pytest.mark.parametrize("c", [1e-3, 1e6])
def test_units_scale_invariance_with_the_signal_on(c):
    """CHF x c (fire-sale depth x c): amounts x c; S, reactions, failures and dCredit unchanged."""
    s = random_state(1, 7, k=1, n_rest=1)
    cfg = ai_config(s, **ACTIVE)
    cfg_c = ai_config(s, depth=150.0 * c, **ACTIVE)
    r, rb = _run(cfg, s, 1), _run(cfg_c, scaled(s, c), 1)
    assert r.ai_reacted.any()
    assert rb.l_sys == pytest.approx(c * r.l_sys, rel=1e-9)
    assert np.allclose(rb.public_signal, r.public_signal, rtol=1e-9, atol=1e-12)
    assert np.array_equal(rb.ai_reacted, r.ai_reacted) and np.array_equal(rb.failed, r.failed)
    assert rb.d_credit == pytest.approx(r.d_credit, rel=1e-12, abs=1e-15)


# --- monotonicity where it is guaranteed (ADR-0035 pt 11; the rest is G87) ----------------------------------


@settings(max_examples=100, deadline=None)
@given(s1=st.floats(0, 1), ds=st.floats(0, 1), tau=st.floats(1e-4, 2), m=st.lists(st.floats(-5, 5),
       min_size=1, max_size=8))
def test_reactions_are_monotone_in_the_signal(s1, ds, tau, m):
    readers = np.ones(len(m), bool)
    lo, hi = reactions(s1, m, tau, readers), reactions(s1 + ds, m, tau, readers)
    assert np.all(hi >= lo)
    assert not reactions(0.0, m, tau, readers).any()  # no stress, no reaction


@invariant
@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), run_seed=st.integers(0, 1000))
def test_direct_losses_do_not_depend_on_the_channel(seed, n, run_seed):
    """The channel acts after the credit losses; the losses booked are the shock input's, so the direct-loss
    monotonicity of the credit layer carries over unchanged."""
    s = random_state(seed, n)
    on, off = _run(ai_config(s, **ACTIVE), s, run_seed), _run(ai_config(s, on=False, **ACTIVE), s, run_seed)
    assert np.array_equal(on.final_state.cum_credit_loss, off.final_state.cum_credit_loss)


@invariant
@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), k1=st.floats(0, 1), dk=st.floats(0, 1),
       run_seed=st.integers(0, 1000))
def test_dcredit_is_non_increasing_in_the_lending_cut(seed, n, k1, dk, run_seed):
    """k_cut has no balance-sheet effect, so the path is the same and dCredit can only fall with k_cut."""
    s = random_state(seed, n)
    k2 = min(1.0, k1 + dk)
    lo = _run(ai_config(s, ai={"lending_cut": k1}, **ACTIVE), s, run_seed)
    hi = _run(ai_config(s, ai={"lending_cut": k2}, **ACTIVE), s, run_seed)
    assert _same_balance_sheets(lo, hi)
    assert hi.d_credit <= lo.d_credit + 1e-15
    assert -1.0 <= hi.d_credit <= 0.0


# --- loss accounting with the channel on --------------------------------------------------------------------


@invariant
@settings(max_examples=30, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 8), clearing=st.booleans(), run_seed=st.integers(0, 99))
def test_conservation_with_the_signal_on(seed, n, clearing, run_seed):
    """L_sys = direct + mark-to-market (+ deadweight), whoever sells (ADR-0028)."""
    s = random_state(seed, n)
    r = _run(ai_config(s, clearing=clearing, default_costs=False, **ACTIVE), s, run_seed)
    scale = max(float(np.abs(s.total_assets).max()), 1.0)
    assert r.l_sys == pytest.approx(r.direct_credit_loss + r.mtm_loss, abs=1e-9 * scale)


def test_ai_sales_without_price_impact_create_no_loss():
    """Fire-sale channel off: target sales execute at the current price, so with every other channel and
    default costs off L_sys is still the sum of direct losses (CLAUDE.md section 6 invariant)."""
    s = random_state(1, 7, k=1, n_rest=1)
    off = dict(clearing=False, firesale_on=False, run_on=False, default_costs=False)
    cfg = ai_config(s, observable="failures", ai={"reaction_threshold": 1e-6}, **off,
                    **dict(ACTIVE, size_bp=300.0, housing_drop=0.3))
    r = _run(cfg, s, 0)
    assert r.l_sys == pytest.approx(r.direct_credit_loss, rel=1e-12)
    assert r.mtm_loss == 0.0


# --- who reacts, when, how much -----------------------------------------------------------------------------


def test_no_reaction_at_step_one_and_none_by_rest_nodes_or_failed_banks():
    for seed in range(4):
        s = random_state(seed, 7, k=1, n_rest=2)
        r = _run(ai_config(s, **ACTIVE), s, 1)
        assert not r.ai_reacted[0].any()  # S_0 = 0
        assert not r.ai_reacted[:, s.is_rest].any()
        assert not (r.ai_reacted & ~r.lending).any()  # readers = lending set (not failed at step start)


@invariant
@settings(max_examples=30, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), run_seed=st.integers(0, 100))
def test_no_shock_no_reaction_no_failure_with_the_signal_on(seed, n, run_seed):
    """No credit loss (type `liquidity`) and no funding shock: S stays 0, nobody reacts, nothing fails,
    dCredit = 0 (CLAUDE.md section 6, first invariant, with the channel on)."""
    s = random_state(seed, n)
    cfg = ai_config(s, shock_type="liquidity", funding_drop=0.0, ai={"reaction_threshold": 1e-9})
    r = _run(cfg, s, run_seed)
    assert r.direct_credit_loss == 0.0 and not r.ai_reacted.any() and r.n_failed == 0
    assert r.clearing_shortfall == pytest.approx(0.0, abs=1e-9) and r.l_sys == pytest.approx(0.0, abs=1e-9)
    assert r.d_credit == 0.0 and np.all(r.public_signal == 0.0)


def test_target_sale_holds_at_most_the_target_share_and_never_sells_more():
    """Without a liquidity need a reacting bank ends exactly at (1 - s_sell) of its t = 0 units, and further
    reactions sell nothing more (target relative to t = 0, ADR-0035 pt 6b)."""
    s = random_state(4, 6, k=1, n_rest=1)
    rich = np.where(s.is_bank, 1e6, 0.0)  # no liquidity need: buffer covers every outflow
    s = s.replace(buffer=s.buffer + rich, other_liabilities=s.other_liabilities + rich)
    cfg = ai_config(s, observable="failures", ai={"reaction_threshold": 1e-6, "securities_sale": 0.4},
                    **dict(ACTIVE, size_bp=300.0, housing_drop=0.3, funding_drop=0.0), steps=6)
    r = _run(cfg, s, 0)
    h0 = s.holdings.sum(axis=1)
    ever = r.ai_reacted.any(axis=0)
    assert ever.any()
    units = r.final_state.holdings.sum(axis=1)
    assert np.allclose(units[ever], 0.6 * h0[ever], rtol=1e-12)
    assert np.array_equal(units[~ever], h0[~ever])
    for rec in r.records:
        assert np.all(rec.ai_target[~rec.ai_reacted] == 0.0)


def test_public_index_definitions():
    s = random_state(5, 6, k=2, n_rest=1)
    h0, p0 = s.holdings.sum(axis=0), s.prices.copy()
    a0 = s.total_assets
    assert public_index(s, h0, p0, a0, "price") == 0.0
    moved = s.replace(prices=np.array([0.9, 0.5]))
    want = 1 - (0.9 * h0[0] + 0.5 * h0[1]) / h0.sum()
    assert public_index(moved, h0, p0, a0, "price") == pytest.approx(want)
    failed = s.replace(failed_solvency=np.array([True, False, False, False, False, False]))
    bank = s.is_bank
    assert public_index(failed, h0, p0, a0, "failures") == pytest.approx(a0[0] / a0[bank].sum())
    with pytest.raises(ValueError, match="observable"):
        public_index(s, h0, p0, a0, "spreads")


def test_signal_path_follows_the_observable():
    s = random_state(1, 7, k=1, n_rest=1)
    r = _run(ai_config(s, **ACTIVE), s, 1)
    assert np.allclose(r.public_signal, 1.0 - r.price_path[:, 0], rtol=0, atol=1e-15)
    rf = _run(ai_config(s, observable="failures", **ACTIVE), s, 1)
    a0 = rf.initial_total_assets
    for t, rec in enumerate(rf.records, start=1):
        failed = np.zeros(s.n, bool) if t == len(rf.records) else rf.records[t].lending == 0
        if t < len(rf.records):
            share = a0[s.is_bank & failed].sum() / a0[s.is_bank].sum()
            assert rf.public_signal[t] == pytest.approx(share, abs=1e-15)
        assert rec.signal_read == rf.public_signal[t - 1]


# --- dCredit (ADR-0037) -------------------------------------------------------------------------------------


@invariant
@settings(max_examples=30, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 9), steps=st.integers(1, 6))
def test_dcredit_is_zero_in_the_no_shock_run(seed, n, steps):
    s = random_state(seed, n)
    r = run(model_config(s, steps=steps, funding_drop=0.0), s, lending(s), DirectLossShock.none(s.n), 0)
    assert r.n_failed == 0 and r.d_credit == 0.0 and r.outcomes()["dCredit"] == 0.0


def test_dcredit_hand_case_lending_stop():
    """Bank 0 fails at step 1 (whole book lost), T = 4: dCredit = -3 w_0 / (4 W) (steps 2-4 without it)."""
    s = random_state(2, 4, n_rest=1)
    shock = DirectLossShock(np.where(np.arange(4) == 0, s.mortgages, 0.0),
                            np.where(np.arange(4) == 0, s.corporate_loans, 0.0))
    cfg = model_config(s, steps=4, funding_drop=0.0, clearing=False, firesale_on=False, run_on=False,
                       default_costs=False)
    r = run(cfg, s, lending(s), shock, 0)
    assert r.failure_step[0] == 1 and r.n_failed == 1
    w = np.where(s.is_bank, s.mortgages + s.corporate_loans, 0.0)
    assert r.d_credit == pytest.approx(-3 * w[0] / (4 * w.sum()), rel=1e-12)
    assert r.records[0].lending_capacity == 1.0 and r.records[-1].lending_capacity < 1.0


def test_dcredit_extends_the_last_step_after_an_early_stop():
    s = random_state(3, 5, n_rest=1)
    shock = DirectLossShock(np.where(np.arange(5) == 1, s.mortgages, 0.0), np.zeros(5))
    cfg = model_config(s, steps=8, funding_drop=0.0, run_on=False)
    short = run(cfg, s, lending(s), shock, 0)
    padded_shock = DirectLossShock(np.vstack([shock.mortgage_loss, np.zeros((7, 5))]), np.zeros((8, 5)))
    padded = run(cfg, s, lending(s), padded_shock, 0)
    assert short.stationary and short.steps < 8 and padded.steps == 8
    assert short.d_credit == pytest.approx(padded.d_credit, rel=0, abs=1e-15)


def test_dcredit_with_the_lending_cut_and_the_credit_layer_lending_record():
    s = random_state(1, 7, k=1, n_rest=1)
    cfg = ai_config(s, **ACTIVE)
    shock = CreditShock.from_config(cfg)
    r = run(cfg, s, lending(s), shock, 1)
    assert np.array_equal(np.array(shock.lending), r.lending)
    w = np.where(s.is_bank, s.mortgages + s.corporate_loans, 0.0)
    keep = 1 - TEST_AI["lending_cut"]
    caps = [float((w * rec.lending * np.where(rec.ai_reacted, keep, 1.0)).sum() / w.sum())
            for rec in r.records]
    assert [rec.lending_capacity for rec in r.records] == pytest.approx(caps, rel=1e-15)
    assert r.d_credit == pytest.approx(d_credit(caps, cfg.time.steps), rel=1e-15)
    assert r.d_credit < _run(ai_config(s, ai={"lending_cut": 0.0}, **ACTIVE), s, 1).d_credit


def test_lending_capacity_and_dcredit_helpers():
    w = np.array([2.0, 1.0, 0.0])
    assert lending_capacity(w, [True, True, False], [False, False, False], 0.5) == 1.0
    assert lending_capacity(w, [True, False, False], [True, False, False], 0.5) == pytest.approx(1 / 3)
    assert lending_capacity(np.zeros(3), [True] * 3, [True] * 3, 1.0) == 1.0
    assert d_credit([1.0, 0.5], 4) == pytest.approx((1.0 + 0.5 * 3) / 4 - 1)
    with pytest.raises(ValueError):
        d_credit([1.0] * 5, 4)


# --- public distress signal (ADR-0036) ----------------------------------------------------------------------


def test_public_signal_run_row_flags_every_sample_bank():
    """Robustness row: S_{t-1} > s_run -> every sample bank has a run in step t (rest nodes never)."""
    s = random_state(1, 7, k=1, n_rest=1)
    r = _run(ai_config(s, on=False, public_run=True, signal_threshold=0.05, **ACTIVE), s, 1)
    for t, rec in enumerate(r.records, start=1):
        if r.public_signal[t - 1] > 0.05:
            assert np.array_equal(rec.run_triggered, s.is_bank & (s.deposits > 0))
        assert not rec.run_triggered[s.is_rest].any()
    assert any(r.public_signal[:-1] > 0.05)


def test_public_signal_run_row_works_without_the_credit_layer_and_unreachable_equals_main():
    s = random_state(2, 6, n_rest=1)
    shock = DirectLossShock(0.02 * s.mortgages, 0.03 * s.corporate_loans)
    main = run(model_config(s, steps=5, funding_drop=0.1), s, lending(s), shock, 0)
    row = run(model_config(s, steps=5, funding_drop=0.1,
                           deposit_run={"on_public_signal": True, "signal_threshold": 2.0}),
              s, lending(s), shock, 0)
    assert _same_balance_sheets(main, row) and main.d_credit == row.d_credit


def test_public_signal_link_is_ignored_with_runs_off():
    s = random_state(2, 6, n_rest=1)
    cfg = model_config(s, run_on=False, deposit_run={"on_public_signal": True, "signal_threshold": None})
    run(cfg, s, lending(s), DirectLossShock.none(s.n), 0)  # no refusal: no run outflows at all


# --- refusals -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("ai", "match"), [
    ({"reaction_threshold": None}, "G83"), ({"noise_scale": None}, "G83"),
    ({"lending_cut": None}, "G84"), ({"securities_sale": None}, "G84")])
def test_null_signal_parameters_are_refused_naming_the_gap(ai, match):
    s = random_state(0, 5)
    cfg = ai_config(s, ai=ai, **ACTIVE)
    with pytest.raises(EngineConfigError, match=match):
        _run(cfg, s)


def test_base_yaml_signal_section_is_refused():
    s = random_state(0, 5)
    cfg = credit_config(s, channels={"ai_signal": True})  # base.yaml: reaction_threshold null (ADR-0039 pt 9)
    with pytest.raises(EngineConfigError, match=r"G83"):
        _run(cfg, s)


def test_signal_channel_needs_the_credit_layer():
    s = random_state(0, 5)
    cfg = model_config(s, channels={"ai_signal": True}, ai_signal=dict(TEST_AI))
    with pytest.raises(EngineConfigError, match="technology"):
        run(cfg, s, lending(s), DirectLossShock.none(s.n), 0)


def test_public_signal_run_without_threshold_is_refused():
    s = random_state(0, 5)
    cfg = model_config(s, deposit_run={"on_public_signal": True, "signal_threshold": None})
    with pytest.raises(EngineConfigError, match="G85"):
        run(cfg, s, lending(s), DirectLossShock.none(s.n), 0)


def test_signal_params_and_profile_validation():
    with pytest.raises(ValueError):
        SignalParams(reaction_threshold=0.0, noise_scale=1.0, lending_cut=0.1, securities_sale=0.1)
    with pytest.raises(ValueError):
        SignalParams(reaction_threshold=0.1, noise_scale=1.0, lending_cut=1.1, securities_sale=0.1)
    with pytest.raises(ValueError, match="provider"):
        TechnologyProfile(sigma=np.ones(2), rho=np.array([0.5, 0.0]), provider=np.array([-1, -1]),
                          providers=1)
    with pytest.raises(ValueError, match="technology_profile"):
        CreditShock.from_config(credit_config(random_state(0, 4))).technology_profile()


# --- fire-sale floor (ADR-0035 pt 6b) -----------------------------------------------------------------------


@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(1, 6), k=st.integers(1, 3), impact=st.floats(0.0, 3.0))
def test_floor_sells_the_larger_of_target_and_need_at_the_greatest_fixed_point(seed, n, k, impact):
    rng = np.random.default_rng(seed)
    h = rng.uniform(0, 50, (n, k))
    p = np.ones(k)
    v = rng.uniform(0, 30, n) * (rng.uniform(size=n) < 0.5)
    f = rng.uniform(0, 1, n) * (rng.uniform(size=n) < 0.5)
    imp, depth = np.full(k, impact), np.full(k, 100.0)
    p1, phi, _ = clearing_prices(h, p, v, imp, depth, f)
    value = h @ p1
    need = np.where(value > 0, np.minimum(1.0, v / np.where(value > 0, value, 1.0)),
                    np.where(v > 0, 1.0, 0.0))
    assert np.allclose(phi, np.minimum(1.0, np.maximum(f, need)), rtol=1e-12, atol=1e-14)
    assert np.allclose(p1, p * np.exp(-(imp / depth) * (phi @ h)), rtol=1e-13)  # fixed point
    p0_, phi0, _ = clearing_prices(h, p, v, imp, depth)
    assert np.all(p1 <= p0_ * (1 + 1e-12)) and np.all(phi >= phi0 - 1e-12)  # a floor only adds sales
    pz, phiz, _ = clearing_prices(h, p, v, imp, depth, np.zeros(n))
    assert np.array_equal(pz, p0_) and np.array_equal(phiz, phi0)


def test_floor_proceeds_stay_in_the_buffer():
    s = random_state(0, 4, k=1)
    params = FireSaleParams([1.0], [100.0], enabled=True)
    f = np.array([0.5, 0.0, 0.0, 0.0])
    r = firesale_round(s, np.zeros(4), params, f)
    assert r.fraction[0] == 0.5 and np.all(r.fraction[1:] == 0)
    assert r.state.buffer[0] == pytest.approx(s.buffer[0] + r.proceeds[0])
    assert r.state.holdings[0, 0] == pytest.approx(0.5 * s.holdings[0, 0])


def test_target_fraction_helper():
    h0 = np.array([10.0, 10.0, 0.0, 10.0])
    cur = np.array([[10.0], [5.0], [0.0], [10.0]])
    phi = target_fraction(cur, h0, 0.3, np.array([True, True, True, False]))
    assert phi == pytest.approx([0.3, 0.0, 0.0, 0.0])
    phi = target_fraction(np.array([[8.0]]), np.array([10.0]), 0.3, np.array([True]))
    assert phi[0] == pytest.approx(1 - 0.7 / 0.8)
    at_target = np.array([[7.0 * (1 + 1e-15)]])  # rounding residue of a reached target: no sale
    assert target_fraction(at_target, np.array([10.0]), 0.3, np.array([True]))[0] == 0.0


# --- data smoke ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def state_2025(banks_dir):
    from financeos.data import build as B
    from financeos.engine.state import build_state
    from financeos.network.reconstruct import maximum_entropy

    bb = B.build(banks_dir, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)
    m = bb.interbank["creditor_exact"]
    return build_state(bb.table, m, maximum_entropy(m.assets, m.liabilities))


def test_2025_state_runs_with_the_signal_channel(state_2025):
    """Smoke on the data with TEST VALUES: runs, conserves losses, only sample banks react, labels anonymous.
    Not a result (Hard Rules 1, 2, 6)."""
    s = state_2025
    cfg = ai_config(s, theta=0.2, alpha=0.5, funding_drop=0.03, size_bp=50.0, housing_drop=0.05,
                    depth=20_000.0, steps=4)
    r = _run(cfg, s, 3)
    scale = float(np.abs(s.total_assets).max())
    assert r.l_sys == pytest.approx(r.direct_credit_loss + r.mtm_loss + r.loss.deadweight, abs=1e-9 * scale)
    assert not r.ai_reacted[:, s.is_rest].any()
    assert -1.0 <= r.d_credit <= 0.0
    assert all(lab.startswith(("B-", "ROS-")) for lab in r.labels)
