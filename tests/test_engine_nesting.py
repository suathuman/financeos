"""Nesting test: `engine.run` with every amplification channel off reproduces the theory toy (spec 10,
ADR-0031).

Mapping: two isolated sample banks (no network, no EXT, no marketable holdings) with loan book Lb (mortgages),
book equity k x Lb (k = the toy's capital_ratio), f_E = 0, T = 1, the toy's per-draw loss rates L_i as direct
credit losses L_i x Lb, deadweight costs on at rate c. Then per draw
    engine failure_i = 1[L_i >= k] = toy failure 1[L_i > k] (no ties: k n / lgd is not an integer, G48)
    L_sys / (2 Lb) = mean_i L_i + phi x failed share, phi = c x A0 / Lb  = toy system loss at gamma = 1.
So W_engine(alpha) = toy W(alpha) at gamma = 1, and the engine reproduces Prop. 1 (no wedge without
convexity).

Second path (ADR-0031 consequences, ADR-0032): the same toy cell through the credit layer
(`credit.decisions.CreditShock`, large-pool limit) instead of the toy's loss rates, compared with
`theory.two_bank_theta` (the toy's m -> infinity limit with the model-level error theta): draw by draw
(loss law and failures), in moments (means, failure and joint failure probabilities, W at gamma = 1 within
4 SE), Prop. 1, and Prop. 4(b) (rho_A acts only through joint failures).

All balance-sheet numbers and c below are TEST VALUES (no calibration); the toy parameters are the
`theory.one_factor.ToyConfig` defaults, as in experiments/configs/theory/two_bank.yaml.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from engine_helpers import TEST_CORPORATE, credit_config, model_config

from financeos.credit.decisions import CreditShock
from financeos.engine.run import DirectLossShock, run
from financeos.engine.state import NODE_BANK, SystemState
from financeos.theory import two_bank_theta as tbt
from financeos.theory.one_factor import ToyConfig, simulate
from financeos.theory.two_bank import PROFILE_OF_ALPHA, TwoBankConfig, evaluate_profile

pytestmark = pytest.mark.invariant

LOAN_BOOK = 1000.0  # test value, CHF mn
BUFFER = 10.0  # test value, CHF mn
DEPOSITS = 900.0  # test value, CHF mn
DEADWEIGHT_RATE = 0.02  # test value
N_DRAWS = 400
SEED = 20261004
ALPHAS = (0.0, 0.5, 1.0)


def _toy(phi: float) -> ToyConfig:
    return ToyConfig(n_banks=2, n_draws=N_DRAWS, firesale_scale=phi, firesale_convexity=1.0)


def _two_bank_state(k: float) -> SystemState:
    equity = k * LOAN_BOOK
    total = BUFFER + LOAN_BOOK
    z = np.zeros(2)
    return SystemState(
        labels=("B0", "B1"), node_type=(NODE_BANK, NODE_BANK), asset_classes=("securities",),
        buffer=np.full(2, BUFFER), holdings=np.zeros((2, 1)), prices=np.ones(1),
        mortgages=np.full(2, LOAN_BOOK), corporate_loans=z, other_assets=z, ext_interbank_assets=z,
        network=np.zeros((2, 2)), ext_liabilities=z,
        deposits=np.full(2, DEPOSITS), other_liabilities=np.full(2, total - equity - DEPOSITS),
        rwa=np.full(2, LOAN_BOOK), lcr_outflow=np.full(2, BUFFER), sold=np.zeros(1), cum_credit_loss=z,
        cum_mtm_loss=z, failed_solvency=np.zeros(2, bool), failed_liquidity=np.zeros(2, bool))


@pytest.fixture(scope="module")
def nesting():
    k = ToyConfig().capital_ratio
    state = _two_bank_state(k)
    a0 = float(state.total_assets[0])
    phi = DEADWEIGHT_RATE * a0 / LOAN_BOOK
    toy = _toy(phi)
    assert (k * int(toy.approval_share * toy.n_borrowers) / toy.lgd) % 1 != 0  # no exact ties (G48)
    cfg = model_config(state, steps=1, shock_type="rate", clearing=False, firesale_on=False, run_on=False,
                       default_costs=True, deadweight_rate=DEADWEIGHT_RATE)
    out = {}
    for alpha in ALPHAS:
        sim = simulate(toy, alpha, seed=SEED)
        runs = [run(cfg, state, np.zeros((2, 2)), DirectLossShock(loss * LOAN_BOOK, np.zeros(2)), 0)
                for loss in sim["loss"]]
        out[alpha] = (sim, runs)
    return toy, phi, out


def test_engine_reproduces_the_toy_draw_by_draw(nesting):
    _, phi, out = nesting
    for alpha, (sim, runs) in out.items():
        failed = np.array([r.failed for r in runs])
        assert np.array_equal(failed, sim["failed"]), alpha
        assert all(not r.failed_liquidity.any() for r in runs)
        w_engine = np.array([r.l_sys for r in runs]) / (2 * LOAN_BOOK)
        assert np.allclose(w_engine, sim["system_loss"], rtol=1e-12, atol=1e-15), alpha
        direct = np.array([r.direct_credit_loss for r in runs]) / (2 * LOAN_BOOK)
        assert np.allclose(direct, sim["loss"].mean(axis=1), rtol=1e-12), alpha
        dw = np.array([r.loss.deadweight for r in runs]) / (2 * LOAN_BOOK)
        assert np.allclose(dw, phi * sim["failed"].mean(axis=1), rtol=1e-12), alpha


def test_engine_welfare_matches_the_semi_analytic_two_bank_model(nesting):
    """Engine W(alpha), failure probabilities and mean losses agree with `two_bank.evaluate_profile`
    (gamma = 1, same phi) within 4 Monte Carlo standard errors."""
    toy, phi, out = nesting
    tb = TwoBankConfig.from_toy(toy, macro_sd=0.0, private_failure_cost=0.0)
    for alpha, (_, runs) in out.items():
        pr = evaluate_profile(tb, PROFILE_OF_ALPHA[alpha])
        w = np.array([r.l_sys for r in runs]) / (2 * LOAN_BOOK)
        assert abs(w.mean() - pr.welfare) <= 4 * w.std(ddof=1) / np.sqrt(N_DRAWS), alpha
        failed = np.array([r.failed for r in runs], dtype=float)
        for i in (0, 1):
            p = pr.p_fail[i]
            se = max(np.sqrt(p * (1 - p) / N_DRAWS), 1.0 / N_DRAWS)
            assert abs(failed[:, i].mean() - p) <= 4 * se, (alpha, i)


def test_engine_reproduces_prop1_no_wedge_without_convexity(nesting):
    """With channels off the engine's failure cost is linear (gamma = 1): all-adopt minimises W whenever
    adopters fail no more often than in-house banks (theory note Prop. 1), so no P2 cell."""
    _, _, out = nesting
    w = {a: np.mean([r.l_sys for r in runs]) for a, (_, runs) in out.items()}
    p_fail = {a: np.mean([r.failed for r in runs], axis=0) for a, (_, runs) in out.items()}
    assert p_fail[1.0].mean() <= p_fail[0.0].mean()  # P_A <= P_H in this cell
    alpha_star = max(a for a in ALPHAS if w[a] <= min(w.values()) + 1e-9)
    assert alpha_star == 1.0
    assert w[1.0] < w[0.5] < w[0.0]


# --- second path: the toy cell through credit.decisions (ADR-0031 consequences, ADR-0032) -------------------

N_SEEDS = 1000
SIZE_BP = 200.0  # test value; macro_per_bp = stress_shock / SIZE_BP maps it to the toy's M


def _theta_cell(theta: float, rho_a: float) -> tbt.ThetaConfig:
    """The toy cell (ToyConfig defaults; sigma_A = 0.75: accuracy gain 0.05) with theta, beta_spread 0.1."""
    toy = ToyConfig()
    tb = TwoBankConfig.from_toy(toy.with_(sigma_shared=0.75, rho_shared=rho_a), macro_sd=0.0,
                                private_failure_cost=0.0)
    return tbt.ThetaConfig.from_two_bank(tb, theta=theta, beta_spread=0.1)


def _credit_cfg(state: SystemState, cell: tbt.ThetaConfig, alpha: float):
    mortgage = {"approval_share": cell.approval_share, "macro_loading": cell.macro_loading,
                "default_threshold": cell.default_threshold, "lgd": cell.lgd,
                "macro_per_bp": cell.stress_shock / SIZE_BP, "macro_per_housing_drop": 0.0}
    return credit_config(state, theta=cell.theta, beta_spread=cell.beta_spread, rho_A=cell.rho_A,
                         sigma_H=cell.sigma_H, accuracy_gain=cell.sigma_H - cell.sigma_A, alpha=alpha,
                         assignment="by_size", size_bp=SIZE_BP, mortgage=mortgage, corporate=TEST_CORPORATE,
                         steps=1, clearing=False, firesale_on=False, run_on=False, default_costs=True,
                         deadweight_rate=DEADWEIGHT_RATE)


def _credit_runs(cell: tbt.ThetaConfig, alpha: float, seeds: range):
    """Engine runs of the cell at adoption share alpha (two equal banks, by_size: B0 adopts first, so
    alpha 1/2 is the toy's profile AH). Returns per-seed loss rates (from the realization) and runs."""
    state = _two_bank_state(cell.capital_ratio)
    cfg = _credit_cfg(state, cell, alpha)
    shock = CreditShock.from_config(cfg)
    rates, runs, techs = [], [], None
    for seed in seeds:
        r = run(cfg, state, np.zeros((2, 2)), shock, seed)
        z = shock.realization
        assert z is not None
        rates.append(z.loss_rate[:, 0].copy())
        runs.append(r)
        techs = z.technology
    return np.array(rates), runs, techs


@pytest.fixture(scope="module")
def credit_path():
    cell = _theta_cell(theta=0.2, rho_a=1.0)
    out = {alpha: _credit_runs(cell, alpha, range(N_SEEDS)) for alpha in ALPHAS}
    return cell, out


def test_credit_path_profiles_are_the_toys(credit_path):
    _, out = credit_path
    assert [out[a][2] for a in ALPHAS] == [("H", "H"), ("A", "H"), ("A", "A")]


def test_credit_path_draw_by_draw(credit_path):
    """Per draw: the engine's loss rate is the theory's l(M, b) at the realized b, engine failure =
    1[l >= k], and L_sys / (2 Lb) = mean loss + phi x failed share (gamma = 1)."""
    cell, out = credit_path
    a0 = float(_two_bank_state(cell.capital_ratio).total_assets[0])
    phi = DEADWEIGHT_RATE * a0 / LOAN_BOOK
    for alpha, (rates, runs, techs) in out.items():
        state = _two_bank_state(cell.capital_ratio)
        shock = CreditShock.from_config(_credit_cfg(state, cell, alpha))
        for seed in range(0, N_SEEDS, 97):  # theory oracle on a subset (quadrature is slow)
            z = shock.realize(state, np.random.default_rng(seed))
            for i in (0, 1):
                want = tbt.loss_curve(cell, techs[i], np.array([z.model_draw[i, 0]]), cell.stress_shock)[0]
                assert rates[seed, i] == pytest.approx(want, rel=1e-9), (alpha, seed, i)
        failed = np.array([r.failed for r in runs])
        assert np.array_equal(failed, rates >= cell.capital_ratio), alpha
        w = np.array([r.l_sys for r in runs]) / (2 * LOAN_BOOK)
        assert np.allclose(w, rates.mean(axis=1) + phi * failed.mean(axis=1), rtol=1e-12), alpha


def test_credit_path_moments_match_two_bank_theta(credit_path):
    """Mean losses, failure and joint failure probabilities and W (gamma = 1) agree with the semi-analytic
    large-pool model within 4 Monte Carlo SE."""
    cell, out = credit_path
    a0 = float(_two_bank_state(cell.capital_ratio).total_assets[0])
    phi = DEADWEIGHT_RATE * a0 / LOAN_BOOK
    for alpha, (rates, runs, techs) in out.items():
        mom = tbt.profile_moments(cell, (techs[0], techs[1]))
        failed = np.array([r.failed for r in runs], dtype=float)
        for i in (0, 1):
            se = rates[:, i].std(ddof=1) / np.sqrt(N_SEEDS)
            assert abs(rates[:, i].mean() - mom.mean_loss[i]) <= 4 * se + 1e-12, (alpha, i)
            p = mom.p_fail[i]
            assert abs(failed[:, i].mean() - p) <= 4 * max(np.sqrt(p * (1 - p) / N_SEEDS), 1 / N_SEEDS)
        both = failed.prod(axis=1).mean()
        se_both = max(np.sqrt(mom.p_both * (1 - mom.p_both) / N_SEEDS), 1 / N_SEEDS)
        assert abs(both - mom.p_both) <= 4 * se_both
        w = np.array([r.l_sys for r in runs]) / (2 * LOAN_BOOK)
        want = tbt.profile_result(mom, phi, 1.0).welfare
        assert abs(w.mean() - want) <= 4 * w.std(ddof=1) / np.sqrt(N_SEEDS), alpha


def test_credit_path_reproduces_prop1(credit_path):
    """Channels off = linear failure cost: with P_A <= P_H all-adopt minimises W (Prop. 1), so no P2 cell."""
    _, out = credit_path
    w = {a: np.mean([r.l_sys for r in runs]) for a, (_, runs, _) in out.items()}
    p = {a: np.mean([r.failed for r in runs], axis=0) for a, (_, runs, _) in out.items()}
    assert p[1.0].mean() <= p[0.0].mean()
    assert w[1.0] < w[0.5] < w[0.0]


def test_credit_path_rho_acts_only_through_joint_failure(credit_path):
    """Prop. 4(b) in the engine: at alpha = 1, rho_A = 1 vs 0 leaves each bank's failure probability and W
    (gamma = 1) unchanged within MC error but raises the joint failure probability: the shared model draw
    survives the large pool (unlike the borrower-level error, Prop. 3)."""
    cell, out = credit_path
    _, runs1, _ = out[1.0]
    _, runs0, _ = _credit_runs(dataclasses.replace(cell, rho_A=0.0), 1.0, range(N_SEEDS))
    f1 = np.array([r.failed for r in runs1], dtype=float)
    f0 = np.array([r.failed for r in runs0], dtype=float)
    se = np.sqrt(0.25 / N_SEEDS)
    assert np.all(np.abs(f1.mean(axis=0) - f0.mean(axis=0)) <= 4 * 2 * se)
    assert f1.prod(axis=1).mean() > f0.prod(axis=1).mean() + 4 * se
    mom1 = tbt.profile_moments(cell, ("A", "A"))
    mom0 = tbt.profile_moments(dataclasses.replace(cell, rho_A=0.0), ("A", "A"))
    assert mom1.p_both > mom0.p_both and mom1.p_fail == pytest.approx(mom0.p_fail, rel=1e-12)


def test_credit_path_theta_zero_is_deterministic_and_exact():
    """theta = 0: the large-pool loss is deterministic (no b), equal to `two_bank_theta` (and so to the m ->
    infinity limit of `two_bank`), failure probabilities are 0 or 1 exactly, and rho_A is irrelevant
    (Prop. 3, Prop. 4(a))."""
    for rho_a in (0.0, 1.0):
        cell = _theta_cell(theta=0.0, rho_a=rho_a)
        for alpha in ALPHAS:
            rates, runs, techs = _credit_runs(cell, alpha, range(3))
            mom = tbt.profile_moments(cell, (techs[0], techs[1]))
            assert np.all(rates == rates[0])
            assert np.allclose(rates[0], mom.mean_loss, rtol=1e-9)
            assert np.array_equal(np.array([r.failed for r in runs], dtype=float),
                                  np.tile(mom.p_fail, (3, 1)))
