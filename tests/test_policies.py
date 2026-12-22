"""Policy layer (spec 2.3, ADR-0097): adoption cap and fallback book split in the credit layer.

Checks: `policy: none` and every policy at its neutral level are bit-identical to the engine without a
policy; the cap equals the `profile` assignment of the banks it selects (oracle); the split at s = 1 equals
alpha = 0; override = split alias; refusals (reference portfolio, add-on, non-zero disagreement threshold);
the draw order is unchanged. Every parameter is a TEST VALUE (engine_helpers), not a sourced number (G164).
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from engine_helpers import credit_config, lending, random_state

from financeos.credit.decisions import CreditConfigError, CreditShock, cap_adopters
from financeos.engine.run import run

invariant = pytest.mark.invariant


def _run(cfg, s, seed=0):
    return run(cfg, s, lending(s), CreditShock.from_config(cfg), seed)


def _same(r1, r2) -> bool:
    if r1.outcomes() != r2.outcomes():
        return False
    pairs = [(r1.net_worth, r2.net_worth), (r1.payments, r2.payments),
             (r1.final_state.cum_credit_loss, r2.final_state.cum_credit_loss)]
    return all(np.array_equal(a, b, equal_nan=True) for a, b in pairs)


STATE = random_state(11, 8, k=1)


@invariant
@pytest.mark.parametrize("policy", [
    {"name": "adoption_cap", "max_provider_share": 1.0},
    {"name": "fallback_model", "crosscheck_share": 0.0, "disagreement_threshold": 0.0},
    {"name": "human_override", "share": 0.0},
])
def test_neutral_level_equals_no_policy(policy: dict) -> None:
    for seed in (0, 1, 2):
        base = _run(credit_config(STATE, alpha=0.75), STATE, seed)
        pol = _run(credit_config(STATE, alpha=0.75, policy=policy), STATE, seed)
        assert _same(base, pol)


def test_policy_none_keeps_the_fingerprint() -> None:
    a = CreditShock.from_config(credit_config(STATE)).fingerprint()
    b = CreditShock.from_config(credit_config(STATE, policy="none")).fingerprint()
    assert a == b


def test_cap_is_the_longest_prefix_within_the_cap() -> None:
    assets = np.array([50.0, 20.0, 15.0, 10.0, 5.0])
    total = assets.sum()
    # one provider, by-size order: 0.5, 0.7, then 0.85 > 0.75 stops adoption
    assert cap_adopters(np.arange(5), assets, total, providers=1, cap=0.75).tolist() == [0, 1]
    # the largest bank alone breaches 0.4: nobody adopts (later banks are not filled in)
    assert cap_adopters(np.arange(5), assets, total, providers=1, cap=0.4).tolist() == []
    # two providers round robin, shares per provider: 1->p0 .2, 2->p1 .15, 3->p0 .3, 4->p1 .2, 0->p0 .8 stops
    order = np.array([1, 2, 3, 4, 0])
    assert cap_adopters(order, assets, total, providers=2, cap=0.3).tolist() == [1, 2, 3, 4]
    assert cap_adopters(np.arange(5), assets, total, providers=1, cap=1.0).tolist() == [0, 1, 2, 3, 4]
    # nested: a lower cap keeps a prefix of a higher cap's adopters
    sets = [cap_adopters(np.arange(5), assets, total, providers=1, cap=c).tolist() for c in (0.5, 0.75, 0.9)]
    assert all(a == b[: len(a)] for a, b in zip(sets, sets[1:], strict=False))


@invariant
def test_cap_equals_profile_of_the_selected_banks() -> None:
    cfg = credit_config(STATE, alpha=1.0, policy={"name": "adoption_cap", "max_provider_share": 0.6})
    shock = CreditShock.from_config(cfg)
    r = run(cfg, STATE, lending(STATE), shock, 4)
    z = shock.realization
    assert z is not None and 0 < len(z.adopters) < int(STATE.is_bank.sum())
    banks = [lab for lab, b in zip(STATE.labels, STATE.is_bank, strict=True) if b]
    profile = tuple(lab in z.adopters for lab in banks)
    base = credit_config(STATE, alpha=len(z.adopters) / len(banks))
    oracle = dataclasses.replace(base, adoption=dataclasses.replace(
        base.adoption, assignment="profile", profile=profile))
    assert _same(r, _run(oracle, STATE, 4))
    share = STATE.total_assets[[STATE.labels.index(a) for a in z.adopters]].sum() / STATE.total_assets[
        STATE.is_bank].sum()
    assert share <= 0.6 + 1e-12


@invariant
def test_full_split_equals_no_adoption() -> None:
    for seed in (0, 3):
        zero = _run(credit_config(STATE, alpha=0.0), STATE, seed)
        full = {"name": "fallback_model", "crosscheck_share": 1.0, "disagreement_threshold": 0.0}
        split = _run(credit_config(STATE, alpha=1.0, policy=full), STATE, seed)
        assert zero.outcomes()["L_sys"] == split.outcomes()["L_sys"]
        assert np.array_equal(zero.final_state.cum_credit_loss, split.final_state.cum_credit_loss)


def test_split_is_the_weighted_mix_of_the_two_loss_rates() -> None:
    s = 0.3
    cfg_a = credit_config(STATE, alpha=1.0)
    cfg_h = credit_config(STATE, alpha=0.0)
    cfg_s = credit_config(STATE, alpha=1.0, policy={"name": "fallback_model", "crosscheck_share": s,
                                                    "disagreement_threshold": 0.0})
    rates = []
    for cfg in (cfg_a, cfg_h, cfg_s):
        sh = CreditShock.from_config(cfg)
        z = sh.realize(STATE, np.random.default_rng(9))
        rates.append(np.asarray(z.loss_rate))
    banks = np.asarray(STATE.is_bank)
    np.testing.assert_allclose(rates[2][banks], (1 - s) * rates[0][banks] + s * rates[1][banks], rtol=1e-12)


@invariant
def test_override_is_the_split_alias() -> None:
    a = _run(credit_config(STATE, alpha=1.0, policy={"name": "human_override", "share": 0.4}), STATE, 2)
    b = _run(credit_config(STATE, alpha=1.0, policy={"name": "fallback_model", "crosscheck_share": 0.4,
                                                     "disagreement_threshold": 0.0}), STATE, 2)
    assert _same(a, b)


def test_policies_do_not_change_the_draws() -> None:
    draws = []
    for policy in ("none", {"name": "adoption_cap", "max_provider_share": 0.3},
                   {"name": "fallback_model", "crosscheck_share": 0.5, "disagreement_threshold": 0.0}):
        sh = CreditShock.from_config(credit_config(STATE, alpha=1.0, policy=policy))
        rng = np.random.default_rng(5)
        z = sh.realize(STATE, rng)
        draws.append((z.epsilon, rng.standard_normal()))  # the generator is left in the same state
    assert draws[0] == draws[1] == draws[2]


@pytest.mark.parametrize("policy, gap", [
    ({"name": "reference_portfolio", "detection_lag_steps": 2}, "G163"),
    ({"name": "fallback_model", "crosscheck_share": 0.2, "disagreement_threshold": 0.5}, "G161"),
])
def test_unimplemented_policies_are_refused(policy: dict, gap: str) -> None:
    cfg = credit_config(STATE, policy=policy)
    with pytest.raises(CreditConfigError, match=gap):
        _run(cfg, STATE)


def test_addon_without_the_pd_bias_channel_is_refused() -> None:
    """The add-on lives in the PD-bias capital views (ADR-0098 pt 6): refused with the channel off."""
    from financeos.engine.run import EngineConfigError

    cfg = credit_config(STATE, policy={"name": "concentration_addon", "cet1_addon_per_hhi": 0.02})
    with pytest.raises(EngineConfigError, match="ADR-0098"):
        _run(cfg, STATE)


def test_realization_reports_the_realised_share() -> None:
    cfg = credit_config(STATE, alpha=1.0, policy={"name": "adoption_cap", "max_provider_share": 0.6})
    sh = CreditShock.from_config(cfg)
    z = sh.realize(STATE, np.random.default_rng(0))
    assert z.adoption_share == len(z.adopters) / int(STATE.is_bank.sum()) < 1.0


# --- paired contrasts (counterfactual.policy, ADR-0097 pt 7) ----------------------------------------------


def test_contrast_of_identical_runs_is_zero() -> None:
    from financeos.counterfactual import policy as P

    cfg = credit_config(STATE, alpha=1.0)
    neutral = credit_config(STATE, alpha=1.0, policy={"name": "adoption_cap", "max_provider_share": 1.0})
    out = P.summarize(cfg, {"cap 1": neutral}, STATE, lending(STATE), range(4), resamples=99)
    for o in (*P.OUTCOMES, P.TAIL_KEY):
        assert out["cap 1"][o]["mean"] == 0.0 and out["cap 1"][o]["ci"] == (0.0, 0.0)
    assert out["none"]["adoption"]["count_share"] == 1.0


def test_contrast_matches_direct_differences() -> None:
    from financeos.counterfactual import policy as P

    cfg = credit_config(STATE, alpha=1.0)
    split = credit_config(STATE, alpha=1.0, policy={"name": "fallback_model", "crosscheck_share": 0.5,
                                                    "disagreement_threshold": 0.0})
    seeds = range(5)
    out = P.summarize(cfg, {"s 0.5": split}, STATE, lending(STATE), seeds, resamples=199)["s 0.5"]
    a = [_run(cfg, STATE, s).outcomes()["L_sys"] for s in seeds]
    b = [_run(split, STATE, s).outcomes()["L_sys"] for s in seeds]
    assert out["L_sys"]["mean"] == pytest.approx(np.mean(b) - np.mean(a), rel=1e-12, abs=1e-9)
    lo, hi = out["L_sys"]["ci"]
    assert lo <= out["L_sys"]["mean"] <= hi
    with pytest.raises(ValueError, match="policy: none"):
        P.summarize(split, {}, STATE, lending(STATE), seeds)
