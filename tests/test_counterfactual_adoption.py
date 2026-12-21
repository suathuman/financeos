"""Engine counterfactuals of spec 3 / 3.1 (ADR-0095): explicit profiles, private costs, best responses,
planner, EXT. Small random states with the credit layer's TEST VALUES (engine_helpers), not sourced
numbers."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from engine_helpers import credit_config, lending, random_state
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.config.schema import AdoptionConfig, ConfigError
from financeos.counterfactual import adoption as A
from financeos.credit.decisions import CreditConfigError, CreditShock, adopter_count
from financeos.engine.run import run
from financeos.metrics.inference import halves, select_alpha, single_split

invariant = pytest.mark.invariant
SEEDS = range(40, 48)  # 8 seeds: two halves of 4 (ADR-0043 pt 2)


def _model(n: int = 6, seed: int = 3, **kw: object):
    s = random_state(seed, n)
    base: dict[str, object] = dict(theta=0.3, macro_sd=0.6, alpha=0.5)
    return s, credit_config(s, **{**base, **kw})


def _by_size_profile(state, k: int) -> tuple[bool, ...]:
    banks = np.flatnonzero(state.is_bank)
    order = banks[np.argsort(-state.total_assets[banks], kind="stable")]
    chosen = set(order[:k].tolist())
    return tuple(i in chosen for i in banks)


# --- profiles (ADR-0095 pt 1) -------------------------------------------------------------------------------


@invariant
@settings(max_examples=15, deadline=None)
@given(
    seed=st.integers(0, 5_000),
    n=st.integers(2, 7),
    alpha=st.floats(0, 1),
    providers=st.integers(1, 3),
    run_seed=st.integers(0, 1_000),
)
def test_profile_of_the_largest_banks_is_the_by_size_run(seed, n, alpha, providers, run_seed):
    s = random_state(seed, n)
    cfg = credit_config(s, alpha=alpha, providers=providers, macro_sd=0.5, theta=0.2)
    k = adopter_count(alpha, int(s.is_bank.sum()))
    prof = A.profile_config(cfg, _by_size_profile(s, k))
    r1 = run(cfg, s, lending(s), CreditShock.from_config(cfg), run_seed)
    r2 = run(prof, s, lending(s), CreditShock.from_config(prof), run_seed)
    assert r1.outcomes() == r2.outcomes()
    assert np.array_equal(r1.final_state.cum_credit_loss, r2.final_state.cum_credit_loss)


def test_profile_sets_exactly_the_named_adopters():
    s, cfg = _model(n=7)
    banks = np.flatnonzero(s.is_bank)
    prof = tuple(bool(i % 2) for i in range(len(banks)))
    real = CreditShock.from_config(A.profile_config(cfg, prof)).realize(s, np.random.default_rng(0))
    adopted = {i for i, t in enumerate(real.technology) if t == "A"}
    assert adopted == {int(b) for b, p in zip(banks, prof, strict=True) if p}


def test_profile_must_match_alpha_and_the_sample():
    with pytest.raises(ConfigError):
        AdoptionConfig(alpha=0.5, assignment="profile", profile=None)
    with pytest.raises(ConfigError):
        AdoptionConfig(alpha=0.5, assignment="by_size", profile=(True, False))
    with pytest.raises(ConfigError):  # 1 adopter of 4 is alpha 0.25, not 0.5
        AdoptionConfig(alpha=0.5, assignment="profile", profile=(True, False, False, False))
    s, cfg = _model(n=6)
    bad = dataclasses.replace(
        cfg, adoption=AdoptionConfig(alpha=0.5, assignment="profile", profile=(True, False))
    )
    with pytest.raises(CreditConfigError, match="profile"):
        CreditShock.from_config(bad).realize(s, np.random.default_rng(0))


# --- private costs (pt 2) -----------------------------------------------------------------------------------


def test_private_costs_add_up_to_the_direct_loss_and_failures():
    s, cfg = _model()
    prof = _by_size_profile(s, 3)
    ev0 = A.evaluate(cfg, s, lending(s), prof, SEEDS, ell=0.0)
    ev1 = A.evaluate(cfg, s, lending(s), prof, SEEDS, ell=1.0)
    banks = np.flatnonzero(s.is_bank)
    for j, seed in enumerate(SEEDS):
        r = run(
            A.profile_config(cfg, prof),
            s,
            lending(s),
            CreditShock.from_config(A.profile_config(cfg, prof)),
            seed,
        )
        cl = r.final_state.cum_credit_loss[banks]
        assert np.allclose(ev0.cost[:, j], cl, rtol=0, atol=1e-9)
        eq = np.asarray(s.book_equity)[banks]
        assert np.allclose(ev1.cost[:, j], cl + eq * r.failed[banks], rtol=0, atol=1e-9)
        assert ev0.l_sys[j] == r.l_sys


# --- best responses (pt 3) ----------------------------------------------------------------------------------


def test_equilibrium_has_no_profitable_deviation():
    s, cfg = _model(n=6, seed=11)
    eqs = A.best_response_equilibria(cfg, s, lending(s), SEEDS, ell=1.0)
    assert any(eq.converged for eq in eqs)
    for eq in eqs:
        if not eq.converged:
            continue
        here = A.evaluate(cfg, s, lending(s), eq.profile, SEEDS, ell=1.0).cost.mean(axis=1)
        for i in range(len(eq.profile)):
            dev = list(eq.profile)
            dev[i] = not dev[i]
            there = A.evaluate(cfg, s, lending(s), tuple(dev), SEEDS, ell=1.0).cost.mean(axis=1)
            assert there[i] >= here[i] - A.TIE_RTOL * max(1.0, abs(here[i]))


@invariant
def test_coinciding_technologies_switch_nobody():
    """sigma_A = sigma_H and rho_A = 0: J does not depend on the profile, ties keep the start (ADR-0007)."""
    s, cfg = _model(n=6, accuracy_gain=0.0, rho_A=0.0)
    eqs = A.best_response_equilibria(cfg, s, lending(s), SEEDS, ell=1.0)
    assert {e.start: (e.converged, e.sweeps, e.alpha_priv) for e in eqs} == {
        "all_adopt": (True, 1, 1.0),
        "none_adopt": (True, 1, 0.0),
    }


def test_equilibria_are_deterministic():
    s, cfg = _model(n=5, seed=8)
    a = A.best_response_equilibria(cfg, s, lending(s), SEEDS, ell=0.0)
    b = A.best_response_equilibria(cfg, s, lending(s), SEEDS, ell=0.0)
    assert [(e.profile, e.sweeps, e.converged) for e in a] == [(e.profile, e.sweeps, e.converged) for e in b]


def test_more_accurate_model_is_adopted_without_interaction():
    """P1 on the engine: interaction channels off and ell = 0, so J_i depends only on bank i's technology; a
    smaller error lowers expected credit losses at these test values, so both starts end at full adoption."""
    s, cfg = _model(
        n=6, seed=5, accuracy_gain=0.4, clearing=False, firesale_on=False, run_on=False, default_costs=False
    )
    eqs = A.best_response_equilibria(cfg, s, lending(s), range(100, 140), ell=0.0)
    assert all(e.converged and e.alpha_priv == 1.0 for e in eqs)


def _synthetic(monkeypatch: pytest.MonkeyPatch, cost) -> None:
    """Replace the engine by a cost function of the profile (2 seeds, identical) to test the iteration."""

    def fake(config, state, network, profile, seeds, *, ell):
        c = np.asarray(cost(tuple(profile)), dtype=float)
        return A.ProfileEval(cost=np.column_stack([c, c]), l_sys=np.array([c.sum(), c.sum()]))

    monkeypatch.setattr(A, "evaluate", fake)
    monkeypatch.setattr(A, "_sample_banks", lambda state: np.arange(2))


def test_coordination_game_has_both_equilibria(monkeypatch):
    """Adopting pays only if the other bank adopts too: both starts are equilibria and stay put."""
    _synthetic(
        monkeypatch,
        lambda p: [(0.0 if p[1] else 2.0) if p[0] else 1.0, (0.0 if p[0] else 2.0) if p[1] else 1.0],
    )
    eqs = A.best_response_equilibria(None, None, None, range(2), ell=0.0)  # type: ignore[arg-type]
    assert [(e.start, e.profile, e.converged) for e in eqs] == [
        ("all_adopt", (True, True), True),
        ("none_adopt", (False, False), True),
    ]


def test_cycling_game_reports_no_pure_equilibrium(monkeypatch):
    """Matching pennies: bank 0 wants to match bank 1, bank 1 wants to differ; no pure equilibrium."""
    _synthetic(monkeypatch, lambda p: [0.0 if p[0] == p[1] else 1.0, 0.0 if p[0] != p[1] else 1.0])
    eqs = A.best_response_equilibria(None, None, None, range(2), ell=0.0)  # type: ignore[arg-type]
    assert all(not e.converged and e.sweeps == 2 for e in eqs)


def test_a_tie_never_switches(monkeypatch):
    _synthetic(monkeypatch, lambda p: [1.0 + 1e-14 * p[0], 5.0])
    eqs = A.best_response_equilibria(None, None, None, range(2), ell=0.0)  # type: ignore[arg-type]
    assert [e.profile for e in eqs] == [(True, True), (False, False)]


# --- planner and EXT (pt 5) ---------------------------------------------------------------------------------


def test_ext_at_full_adoption_is_the_p2_statistic():
    s, cfg = _model(n=6, seed=4)
    seeds = range(200, 208)
    plan = A.social_optimum(cfg, s, lending(s), seeds)
    full = A.evaluate(cfg, s, lending(s), (True,) * int(s.is_bank.sum()), seeds, ell=0.0)
    ext = A.externality(full.l_sys, plan, resamples=199, seed=0)
    ss = single_split({a: plan.losses[a] for a in plan.alphas})
    assert ext.alpha_star == ss.alpha_star
    assert ext.ext == pytest.approx(ss.gap, abs=1e-9)
    ia, _ = halves(len(seeds))
    assert ext.alpha_star == select_alpha(plan.alphas, [plan.losses[a][ia].mean() for a in plan.alphas])
    assert ext.ci[0] <= ext.ext <= ext.ci[1]


def test_planner_grid_runs_are_the_by_size_runs():
    s, cfg = _model(n=6, seed=4)
    seeds = range(200, 204)
    plan = A.social_optimum(cfg, s, lending(s), seeds)
    for a in (0.0, 0.5, 1.0):
        c = dataclasses.replace(cfg, adoption=AdoptionConfig(alpha=a, assignment="by_size"))
        ref = [run(c, s, lending(s), CreditShock.from_config(c), x).l_sys for x in seeds]
        assert np.array_equal(plan.losses[a], ref)


# --- outputs (pt 7) -----------------------------------------------------------------------------------------


def test_summary_holds_aggregates_only():
    s, cfg = _model(n=6, seed=9)
    out = A.summarize(cfg, s, lending(s), SEEDS, ell=0.0, resamples=99)
    text = repr(out)
    assert "profile" not in text and "label" not in text
    for eq in out["equilibria"]:
        assert set(eq) == {
            "start",
            "converged",
            "sweeps",
            "alpha_priv",
            "adopters",
            "fragile_deviations",
            "W",
            "dev_gain_min",
            "dev_gain_median",
            "ext_identity",
            "ext",
            "ext_ci",
            "ext_in_sample",
            "ext_pct_equity",
        }
    assert set(out["planner"]) == {"alpha_star", "W_half_a", "W_half_b", "alphas"}
    for eq in out["equilibria"]:
        if eq["converged"]:  # no profitable deviation: the smallest mean gain is not below the tie tolerance
            assert eq["dev_gain_min"] >= -A.TIE_RTOL * max(1.0, abs(eq["W"]))
            assert eq["dev_gain_min"] <= eq["dev_gain_median"]
        if eq["ext_identity"]:
            assert eq["ext"] == 0.0 and eq["ext_ci"] == (0.0, 0.0)
