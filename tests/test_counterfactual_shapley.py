"""Exact Shapley attribution over five channels (spec 8.3, ADR-0096): the Shapley axioms on synthetic games,
coalition configs, efficiency and identities on small engine states with TEST VALUES (engine_helpers)."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest
from engine_helpers import housing_config, lending, random_state
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.counterfactual import shapley as SH
from financeos.credit.decisions import CreditShock
from financeos.engine.run import run

invariant = pytest.mark.invariant
P3 = ("a", "b", "c")
SEEDS = range(60, 66)


def _game(players, f):
    """Per-seed values (one seed) of the characteristic function f(frozenset)."""
    return {frozenset(S): np.array([float(f(frozenset(S)))]) for S in SH.coalitions(players)}


def _by_permutations(players, f) -> dict[str, float]:
    """Shapley value by brute force: mean marginal contribution over all n! orders."""
    out = dict.fromkeys(players, 0.0)
    perms = list(itertools.permutations(players))
    for order in perms:
        s: frozenset[str] = frozenset()
        for p in order:
            out[p] += f(s | {p}) - f(s)
            s = s | {p}
    return {p: v / len(perms) for p, v in out.items()}


# --- the Shapley value (pure) -------------------------------------------------------------------------------


def test_coalitions_are_all_subsets_once():
    cs = SH.coalitions(SH.PLAYERS)
    assert len(cs) == 32 and len(set(cs)) == 32 and cs[0] == frozenset() and cs[-1] == frozenset(SH.PLAYERS)


def test_additive_game_gives_each_player_its_own_contribution():
    w = {"a": 3.0, "b": -1.5, "c": 7.0}
    phi = SH.shapley_values(_game(P3, lambda s: 10 + sum(w[p] for p in s)), P3)
    assert {p: float(v[0]) for p, v in phi.items()} == pytest.approx(w, abs=1e-12)


def test_pure_two_way_interaction_splits_equally_and_dummy_is_zero():
    phi = SH.shapley_values(_game(P3, lambda s: 8.0 * ({"a", "b"} <= s)), P3)
    assert float(phi["a"][0]) == pytest.approx(4.0) and float(phi["b"][0]) == pytest.approx(4.0)
    assert float(phi["c"][0]) == 0.0


@invariant
@settings(max_examples=30, deadline=None)
@given(vals=st.lists(st.floats(-1e6, 1e6), min_size=32, max_size=32))
def test_weights_match_permutation_enumeration_and_efficiency_holds(vals):
    table = dict(zip(SH.coalitions(SH.PLAYERS), vals, strict=True))
    phi = SH.shapley_values({k: np.array([v]) for k, v in table.items()}, SH.PLAYERS)
    brute = _by_permutations(SH.PLAYERS, lambda s: table[frozenset(s)])
    scale = max(1.0, max(abs(v) for v in vals))
    for p in SH.PLAYERS:
        assert float(phi[p][0]) == pytest.approx(brute[p], abs=1e-9 * scale)
    full, empty = frozenset(SH.PLAYERS), frozenset()
    assert sum(float(v[0]) for v in phi.values()) == pytest.approx(
        table[full] - table[empty], abs=1e-9 * scale
    )


def test_symmetric_players_get_equal_values():
    phi = SH.shapley_values(_game(P3, lambda s: len(s & {"a", "b"}) ** 2 + 3 * ("c" in s)), P3)
    assert float(phi["a"][0]) == pytest.approx(float(phi["b"][0]))


def test_weights_sum_to_one_per_player():
    n = 5
    assert sum(math.comb(n - 1, k) * SH.weight(k, n) for k in range(n)) == pytest.approx(1.0)


def test_efficiency_violation_raises(monkeypatch):
    game = _game(P3, lambda s: float(len(s)))
    monkeypatch.setattr(SH, "weight", lambda k, n: 0.5)  # wrong weights break efficiency
    with pytest.raises(ValueError, match="efficiency"):
        SH.shapley_values(game, P3)


def test_missing_coalition_is_refused():
    game = _game(P3, lambda s: 1.0)
    del game[frozenset({"a"})]
    with pytest.raises(ValueError, match="coalition"):
        SH.shapley_values(game, P3)


# --- coalitions of the engine (ADR-0096 pts 1-2) ------------------------------------------------------------


def _model(theta: float = 0.3, **kw: object):
    s = random_state(11, 6)
    return s, housing_config(s, theta=theta, macro_sd=0.6, alpha=1.0, shock_type="combined", **kw)


def test_coalition_config_switches_only_the_players():
    _, cfg = _model()
    c = SH.coalition_config(cfg, frozenset({"housing", "run"}))
    ch = c.channels
    assert (ch.clearing, ch.firesale, ch.housing, ch.run) == (False, False, True, True)
    assert c.credit.rho_A == 0.0 and c.credit.sigma_A_resolved == cfg.credit.sigma_A_resolved
    assert (ch.ai_signal, ch.default_costs, ch.pd_bias) == (
        cfg.channels.ai_signal,
        cfg.channels.default_costs,
        cfg.channels.pd_bias,
    )
    assert c.adoption == cfg.adoption and c.failure == cfg.failure
    assert SH.coalition_config(cfg, frozenset(SH.PLAYERS)) == cfg


def test_player_switched_on_needs_the_config_to_have_it_on():
    _, cfg = _model(clearing=False)
    with pytest.raises(ValueError, match="clearing"):
        SH.coalition_config(cfg, frozenset({"clearing"}))


def test_game_values_are_the_engine_runs():
    s, cfg = _model()
    game = SH.channel_game(cfg, s, lending(s), SEEDS)
    S = frozenset({"ai_correlation", "firesale"})
    c = SH.coalition_config(cfg, S)
    ref = [run(c, s, lending(s), CreditShock.from_config(c), x).outcomes() for x in SEEDS]
    for k in SH.COMPONENTS:
        assert np.array_equal(game[S][k], [o[k] for o in ref])


@invariant
def test_empty_coalition_without_deadweight_is_the_direct_credit_loss():
    s, cfg = _model(default_costs=False)
    game = SH.channel_game(cfg, s, lending(s), SEEDS)
    v0 = game[frozenset()]
    assert np.allclose(v0["L_sys"], v0["direct_credit_loss"], rtol=1e-12, atol=1e-9)


@invariant
def test_ai_correlation_is_null_by_identity_at_theta_zero():
    s, cfg = _model(theta=0.0)
    res = SH.channel_shapley(cfg, s, lending(s), SEEDS)
    assert np.all(res.phi["L_sys"]["ai_correlation"] == 0.0)
    out = SH.summarize(cfg, s, lending(s), SEEDS, resamples=99)
    assert out["players"]["ai_correlation"]["L_sys"]["null_identity"] is True


def test_efficiency_on_the_engine_and_determinism():
    s, cfg = _model()
    a = SH.channel_shapley(cfg, s, lending(s), SEEDS)
    b = SH.channel_shapley(cfg, s, lending(s), SEEDS)
    for o in SH.OUTCOMES:
        tot = sum(a.phi[o][p] for p in SH.PLAYERS)
        assert np.allclose(tot, a.total[o], rtol=1e-9, atol=1e-9)
        for p in SH.PLAYERS:
            assert np.array_equal(a.phi[o][p], b.phi[o][p])


def test_summary_holds_aggregates_only():
    s, cfg = _model()
    out = SH.summarize(cfg, s, lending(s), SEEDS, resamples=99)
    assert set(out) == {"players", "total", "coalitions", "efficiency_max_error"}
    assert set(out["total"]["L_sys"]) == {"mean", "ci", "share"}
    assert set(out["players"]) == set(SH.PLAYERS)
    rec = out["players"]["housing"]["L_sys"]
    assert set(rec) == {"phi", "ci", "share", "null_identity"}
    assert rec["ci"][0] <= rec["phi"] <= rec["ci"][1]
    assert len(out["coalitions"]) == 32
    assert all(set(c) == {"coalition", *SH.COMPONENTS} for c in out["coalitions"])
    assert out["efficiency_max_error"] <= 1e-9


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_non_finite_values_are_refused(bad):
    game = _game(P3, lambda s: float(len(s)))
    game[frozenset(P3)] = np.array([bad])
    with pytest.raises(ValueError, match="non-finite"):
        SH.shapley_values(game, P3)


def test_channels_outside_the_players_keep_the_config_value():
    _, cfg = _model()
    c = SH.coalition_config(cfg, frozenset({"run"}), players=("run", "housing"))
    assert (c.channels.clearing, c.channels.firesale, c.channels.housing, c.channels.run) == (
        True,
        True,
        False,
        True,
    )
    assert c.credit.rho_A == cfg.credit.rho_A
    with pytest.raises(ValueError, match="outside"):
        SH.coalition_config(cfg, frozenset({"clearing"}), players=("run",))


def test_total_share_is_undefined_below_epsilon():
    s, cfg = _model(theta=0.0)
    out = SH.summarize(cfg, s, lending(s), SEEDS, resamples=99)
    for o in SH.OUTCOMES:
        t = out["total"][o]
        assert (
            t["share"] is None if abs(t["mean"]) <= 1e-9 * float(s.total_assets.sum()) else t["share"] == 1.0
        )
