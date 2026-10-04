"""Nesting test: `engine.run` with every amplification channel off reproduces the theory toy (spec 10,
ADR-0031).

Mapping: two isolated sample banks (no network, no EXT, no marketable holdings) with loan book Lb (mortgages),
book equity k x Lb (k = the toy's capital_ratio), f_E = 0, T = 1, the toy's per-draw loss rates L_i as direct
credit losses L_i x Lb, deadweight costs on at rate c. Then per draw
    engine failure_i = 1[L_i >= k] = toy failure 1[L_i > k] (no ties: k n / lgd is not an integer, G48)
    L_sys / (2 Lb) = mean_i L_i + phi x failed share, phi = c x A0 / Lb  = toy system loss at gamma = 1.
So W_engine(alpha) = toy W(alpha) at gamma = 1, and the engine reproduces Prop. 1 (no wedge without
convexity).

All balance-sheet numbers and c below are TEST VALUES (no calibration); the toy parameters are the
`theory.one_factor.ToyConfig` defaults, as in experiments/configs/theory/two_bank.yaml.
"""
from __future__ import annotations

import numpy as np
import pytest
from engine_helpers import model_config

from financeos.engine.run import DirectLossShock, run
from financeos.engine.state import NODE_BANK, SystemState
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
