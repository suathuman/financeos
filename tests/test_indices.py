"""`metrics.indices` (spec 01 section 8.2, ADR-0042): PC, DC, MC, ASCM, ABRI.

Hand-computed examples for PC, DC, ASCM and ABRI; MC against its closed form at theta = 0 and its exact
neutralities; engine runs for PC / MC from a realization and ABRI with the AI-signal channel off and on. Every
parameter value is a TEST VALUE (engine_helpers), not a sourced number.
"""
from __future__ import annotations

import math

import numpy as np
import pytest
from engine_helpers import ai_config, credit_config, lending, random_state
from scipy import special

from financeos.credit.decisions import CreditShock, bvn_cdf
from financeos.engine.run import DirectLossShock, run
from financeos.metrics.indices import (
    ApplicantSet,
    abri,
    abri_from_path,
    ascm,
    data_concentration,
    decision_correlation,
    decisions,
    index_metrics,
    mc_from_realization,
    pc_from_realization,
    provider_concentration,
)

invariant = pytest.mark.invariant
ASSETS = np.array([4.0, 3.0, 2.0, 1.0, 100.0])  # last node: rest-of-system (excluded)
IS_BANK = np.array([True, True, True, True, False])


# --- PC, DC, ASCM: hand-computed ---------------------------------------------------------------------------


def test_pc_hand_computed():
    r = provider_concentration(ASSETS, IS_BANK, [0, 0, -1, -1, -1], providers=1)
    assert r.value == pytest.approx(0.7**2 + 0.2**2 + 0.1**2, abs=1e-15)  # 0.54
    assert r.provider_shares == pytest.approx((0.7,)) and r.in_house_share == pytest.approx(0.3)
    assert r.adopter_share == pytest.approx(0.7) and r.n_sources == 3
    two = provider_concentration(ASSETS, IS_BANK, [0, 1, -1, 0, -1], providers=3)
    assert two.value == pytest.approx(0.5**2 + 0.3**2 + 0.2**2, abs=1e-15)
    assert two.provider_shares == pytest.approx((0.5, 0.3, 0.0)) and two.n_sources == 3


def test_pc_limits():
    one = provider_concentration(ASSETS, IS_BANK, [0, 0, 0, 0, -1], providers=1)
    assert one.value == pytest.approx(1.0, abs=1e-15)
    none = provider_concentration(ASSETS, IS_BANK, [-1] * 5, providers=2)
    assert none.value == pytest.approx((16 + 9 + 4 + 1) / 100, abs=1e-15)  # size HHI of the sample
    with pytest.raises(ValueError):
        provider_concentration(ASSETS, IS_BANK, [0, 2, -1, -1, -1], providers=2)


def test_dc_hand_computed_and_validated():
    r = data_concentration([3.0, 1.0], [[1.0, 0.0], [0.5, 0.5]])
    assert r.shares == pytest.approx((0.875, 0.125)) and r.value == pytest.approx(0.78125, abs=1e-15)
    with pytest.raises(ValueError, match="rows summing"):
        data_concentration([3.0, 1.0], [[1.0, 0.1], [0.5, 0.5]])


def test_ascm_carries_components_and_needs_explicit_weights():
    comp = {"PC": 0.5, "MC_mortgage": 0.2, "DC": None}
    r = ascm(comp, {"PC": 0.5, "MC_mortgage": 0.5, "DC": 0.0})
    assert r.value == pytest.approx(0.35, abs=1e-15) and r.components == comp
    assert r.weights == {"PC": 0.5, "MC_mortgage": 0.5, "DC": 0.0}
    with pytest.raises(TypeError):
        float(r)  # type: ignore[arg-type]  # never a bare score
    with pytest.raises(ValueError, match="undefined"):
        ascm(comp, {"PC": 0.5, "MC_mortgage": 0.4, "DC": 0.1})
    with pytest.raises(ValueError, match="no default"):
        ascm(comp, {})
    with pytest.raises(ValueError, match="sum to 1"):
        ascm(comp, {"PC": 0.5, "MC_mortgage": 0.6})
    with pytest.raises(ValueError, match="unknown"):
        ascm(comp, {"XX": 1.0})


# --- ABRI: hand-computed -----------------------------------------------------------------------------------


def _reactions():
    r = np.zeros((5, 4), dtype=bool)
    r[2, 0] = r[3, 0] = True  # bank 0 first reacts at step 3 (the onset)
    r[3, 1] = True  # bank 1 at step 4
    r[4, 2] = True  # bank 2 at step 5
    r[2:, 3] = True  # the rest node is never counted
    signal = np.array([0.0, 0.0, 0.1, 0.2, 0.2])
    return signal, r, np.array([2.0, 1.0, 1.0, 10.0]), np.array([1, 1, 1, 0], bool)


@pytest.mark.parametrize(("window", "value", "share", "n"), [
    (1, 2.0 / 4, 2.0 / 4, 1),
    (2, (2.0 + 0.5) / 4, 3.0 / 4, 2),
    (3, (2.0 + 0.5 + 1.0 / 3) / 4, 1.0, 3),
    (10, (2.0 + 0.5 + 1.0 / 3) / 4, 1.0, 3),  # truncated at the horizon
])
def test_abri_hand_computed(window, value, share, n):
    s, r, a, b = _reactions()
    res = abri_from_path(s, r, a, b, window)
    assert res.value == pytest.approx(value, abs=1e-15) and res.asset_share == pytest.approx(share, abs=1e-15)
    assert res.onset == 3 and res.n_reacting == n and res.speed == pytest.approx(value / share, abs=1e-15)


def test_abri_without_signal_is_zero_and_window_is_required():
    s, r, a, b = _reactions()
    res = abri_from_path(np.zeros(5), np.zeros_like(r), a, b, 2)
    assert res.value == 0.0 and res.onset is None and math.isnan(res.speed)
    with pytest.raises(ValueError, match="window"):
        abri_from_path(s, r, a, b, 0)


# --- MC ----------------------------------------------------------------------------------------------------


def _phi(a: float, r: float) -> float:
    z = float(special.ndtri(a))
    return (float(bvn_cdf(z, z, r)) - a * a) / (a * (1.0 - a))


def test_mc_matches_the_closed_form_at_theta_zero():
    """Two adopters of one provider (sigma_A, rho_A) and one in-house bank (sigma_H): with theta = 0 the
    estimates are bivariate normal, so the phi coefficient is (Phi2(z_a, z_a; r) - a^2) / (a (1 - a)). Test
    values."""
    sa, sh, rho, a = 0.5, 0.8, 0.6, 0.6
    app = ApplicantSet.draw(400_000, 3, 1, seed=5)
    res = decision_correlation(app, [True] * 3, sigma=[sa, sa, sh], rho=[rho, rho, 0.0], provider=[0, 0, -1],
                               b=[0.7, -1.2, 0.3], theta=0.0, approval_share=a)
    r_aa = (1 + sa**2 * rho) / (1 + sa**2)
    r_ah = 1 / math.sqrt((1 + sa**2) * (1 + sh**2))
    expected = (_phi(a, r_aa) + 2 * _phi(a, r_ah)) / 3
    assert res.value == pytest.approx(expected, abs=0.005) and res.n_pairs == 3
    assert res.maximum == pytest.approx(_phi(a, r_aa), abs=0.005)


def test_mc_approval_share_follows_the_rank_rule():
    app = ApplicantSet.draw(200_000, 2, 1, seed=6)
    d = decisions(app, [True, True], sigma=[0.6, 0.9], rho=[0.5, 0.0], provider=[0, -1], b=[1.1, -0.4],
                  theta=0.3, approval_share=0.7)
    assert np.allclose(d.mean(axis=1), 0.7, atol=0.005)


def test_mc_is_one_for_identical_models():
    app = ApplicantSet.draw(5000, 3, 1, seed=7)
    res = decision_correlation(app, [True, True, False], sigma=[0.5, 0.5, 0.8], rho=[1.0, 1.0, 0.0],
                               provider=[0, 0, -1], b=[0.4, 0.4, np.nan], theta=0.2, approval_share=0.5)
    assert res.value == 1.0 and res.n_pairs == 1


def test_mc_refuses_inconsistent_inputs():
    app = ApplicantSet.draw(100, 2, 1, seed=8)
    with pytest.raises(ValueError, match="rho 0"):
        decisions(app, [True, True], sigma=[0.5, 0.5], rho=[0.3, 0.0], provider=[-1, -1], b=[0, 0], theta=0.0,
                  approval_share=0.5)
    with pytest.raises(ValueError, match="too few"):
        decisions(app, [True, True], sigma=[0.5, 0.5], rho=[0.3, 0.3], provider=[1, 1], b=[0, 0], theta=0.0,
                  approval_share=0.5)
    with pytest.raises(ValueError, match="two sample banks"):
        decision_correlation(app, [True, False], sigma=[0.5, 0.5], rho=[0.0, 0.0], provider=[-1, -1],
                             b=[0, 0],
                             theta=0.0, approval_share=0.5)


def test_applicant_draw_order_does_not_depend_on_the_provider_count():
    a1, a3 = ApplicantSet.draw(50, 4, 1, seed=9), ApplicantSet.draw(50, 4, 3, seed=9)
    assert np.array_equal(a1.x, a3.x) and np.array_equal(a1.z, a3.z) and np.array_equal(a1.idio, a3.idio)
    assert np.array_equal(a1.common[0], a3.common[0]) and set(np.unique(a1.z)) == {-1.0, 1.0}


def _realize(**kw):
    s = random_state(21, 6)
    cfg = credit_config(s, **kw)
    sh = CreditShock.from_config(cfg)
    return s, sh, sh.realize(s, np.random.default_rng(3))


@invariant
@pytest.mark.parametrize("theta", [0.0, 0.3])
def test_mc_neutralities_are_exact(theta):
    app = ApplicantSet.draw(3000, 6, 2, seed=10)
    s, sh1, z1 = _realize(alpha=0.0, rho_A=0.1, theta=theta, providers=2)
    _, sh2, z2 = _realize(alpha=0.0, rho_A=0.9, theta=theta, providers=2)
    assert (mc_from_realization(z1, sh1.params, app, s.is_bank)
            == mc_from_realization(z2, sh2.params, app, s.is_bank))
    _, sh3, z3 = _realize(alpha=0.3, rho_A=0.0, accuracy_gain=0.0, theta=theta, providers=2)
    _, sh4, z4 = _realize(alpha=1.0, rho_A=0.0, accuracy_gain=0.0, theta=theta, providers=2)
    assert (mc_from_realization(z3, sh3.params, app, s.is_bank)
            == mc_from_realization(z4, sh4.params, app, s.is_bank))
    # PC is structural and is not neutral (ADR-0042 pt 2)
    a0 = s.total_assets
    assert pc_from_realization(z3, a0, s.is_bank, 2).value != pc_from_realization(z4, a0, s.is_bank, 2).value


def test_mc_rises_with_rho_among_adopters_of_one_provider():
    app = ApplicantSet.draw(20_000, 6, 1, seed=11)
    vals = []
    for rho in (0.0, 0.5, 0.95):
        s, sh, z = _realize(alpha=1.0, rho_A=rho, theta=0.0, providers=1)
        vals.append(mc_from_realization(z, sh.params, app, s.is_bank)["mortgage"].value)
    assert vals[0] < vals[1] < vals[2]


# --- engine runs -------------------------------------------------------------------------------------------


def test_pc_and_mc_from_a_run_and_refusal_without_the_credit_layer():
    s = random_state(22, 6)
    cfg = credit_config(s, alpha=0.5, providers=2)
    sh = CreditShock.from_config(cfg)
    r = run(cfg, s, lending(s), sh, 4)
    m = index_metrics(applicants=ApplicantSet.draw(1000, s.n, 2, seed=1), abri_window=3)
    assert set(m) == {"PC", "MC_mortgage", "MC_corporate", "ABRI"}
    z = sh.realization
    assert z is not None
    expected = pc_from_realization(z, r.initial_total_assets, r.is_bank, 2).value
    assert m["PC"](r, sh) == expected and 0 < expected <= 1
    assert -1 <= m["MC_mortgage"](r, sh) <= 1
    d = DirectLossShock.none(s.n)
    with pytest.raises(ValueError, match="credit layer"):
        m["PC"](r, d)


def test_abri_of_runs_with_the_ai_channel_off_and_on():
    s = random_state(31, 6)  # state and threshold chosen so that a bank reacts (test values)
    kw = dict(alpha=1.0, steps=6, size_bp=400.0, ai={"reaction_threshold": 0.05})
    off = ai_config(s, on=False, **kw)
    r_off = run(off, s, lending(s), CreditShock.from_config(off), 2)
    assert abri(r_off, 3).value == 0.0 and r_off.public_signal.max() > 0  # signal, but no AI reaction
    on = ai_config(s, **kw)
    r_on = run(on, s, lending(s), CreditShock.from_config(on), 2)
    res = abri(r_on, 3)
    direct = abri_from_path(r_on.public_signal[:-1], r_on.ai_reacted, r_on.initial_total_assets, r_on.is_bank,
                            3)
    assert res == direct and res.n_reacting >= 1 and 0.0 < res.value <= 1.0
    assert res.onset == 1 + int(np.flatnonzero(r_on.public_signal[:-1] > 0)[0])
