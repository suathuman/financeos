"""One-at-a-time ablations as differences of the channel game (spec 8.3 "Ablations", ADR-0099). TEST VALUES on
small random states (engine_helpers); no output here is a result."""

from __future__ import annotations

import numpy as np
import pytest
from engine_helpers import housing_config, lending, random_state

from financeos.counterfactual import shapley as SH

invariant = pytest.mark.invariant
SEEDS = range(60, 66)
FULL = frozenset(SH.PLAYERS)


def _model(theta: float = 0.3, **kw: object):
    s = random_state(11, 6)
    return s, housing_config(s, theta=theta, macro_sd=0.6, alpha=1.0, shock_type="combined", **kw)


def test_ablation_coalitions_are_the_twelve_needed():
    cs = SH.ablation_coalitions(SH.PLAYERS)
    want = {frozenset(), FULL, *(frozenset({p}) for p in SH.PLAYERS), *(FULL - {p} for p in SH.PLAYERS)}
    assert len(cs) == 12 and set(cs) == want


def test_ablations_are_differences_of_the_full_game():
    """The 12-coalition game is the full game restricted (common random numbers), and LOO / ADD are its
    differences, seed by seed."""
    s, cfg = _model()
    full = SH.channel_game(cfg, s, lending(s), SEEDS)
    sub = SH.channel_game(cfg, s, lending(s), SEEDS, only=SH.ablation_coalitions(SH.PLAYERS))
    assert set(sub) == set(SH.ablation_coalitions(SH.PLAYERS))
    for c, v in sub.items():
        for k in SH.COMPONENTS:
            assert np.array_equal(v[k], full[c][k])
    ab = SH.ablations(sub, SH.PLAYERS)
    for o in SH.OUTCOMES:
        for p in SH.PLAYERS:
            assert np.array_equal(ab[o]["loo"][p], full[FULL][o] - full[FULL - {p}][o])
            assert np.array_equal(ab[o]["add"][p], full[frozenset({p})][o] - full[frozenset()][o])


def test_two_player_game_ablations_bracket_shapley():
    """With two players phi is the mean of the two marginals, so it lies between LOO and ADD."""
    players = ("a", "b")
    vals = {frozenset(): 1.0, frozenset({"a"}): 4.0, frozenset({"b"}): 2.0, frozenset({"a", "b"}): 9.0}
    game = {c: {o: np.array([v]) for o in SH.OUTCOMES} for c, v in vals.items()}
    ab = SH.ablations(game, players)
    phi = SH.shapley_values({c: v["L_sys"] for c, v in game.items()}, players)
    for p in players:
        lo, hi = sorted((ab["L_sys"]["loo"][p][0], ab["L_sys"]["add"][p][0]))
        assert lo <= phi[p][0] <= hi
        assert phi[p][0] == pytest.approx((ab["L_sys"]["loo"][p][0] + ab["L_sys"]["add"][p][0]) / 2)


def test_missing_coalition_is_refused():
    game = {frozenset(): {o: np.zeros(1) for o in SH.OUTCOMES}}
    with pytest.raises(ValueError, match="missing"):
        SH.ablations(game, SH.PLAYERS)


@invariant
def test_ai_correlation_ablations_are_null_by_identity_at_theta_zero():
    s, cfg = _model(theta=0.0)
    out = SH.summarize_ablations(cfg, s, lending(s), SEEDS, resamples=99)
    for kind in ("loo", "add"):
        rec = out["ablations"]["ai_correlation"][kind]["L_sys"]
        assert rec["null_identity"] is True and rec["mean"] == 0.0


def test_ablation_summary_holds_aggregates_only_and_is_deterministic():
    s, cfg = _model()
    a = SH.summarize_ablations(cfg, s, lending(s), SEEDS, resamples=99)
    b = SH.summarize_ablations(cfg, s, lending(s), SEEDS, resamples=99)
    assert a == b
    assert set(a) == {"ablations", "coalitions"}
    assert set(a["ablations"]) == set(SH.PLAYERS)
    rec = a["ablations"]["housing"]["loo"]["L_sys"]
    assert set(rec) == {"mean", "ci", "null_identity"}
    assert rec["ci"][0] <= rec["mean"] <= rec["ci"][1]
    assert len(a["coalitions"]) == 12
    assert all(set(c) == {"coalition", *SH.COMPONENTS} for c in a["coalitions"])
