"""Clearing of a system state, failure rules and L_sys loss accounting (spec 01 sections 4.2 and 7, ADR-0028).

Units: CHF mn. Clearing is `engine.clearing.eisenberg_noe` with the external creditor EXT as a column
(ADR-0018, ADR-0021). Net worth NW_i = e_i + sum_j Pi_ji p_j - p_bar_i (claims at clearing value,
liabilities at nominal). Solvency failure NW_i <= f_E x RWA_i; liquidity failure unmet need > 1e-9 x need.
Only sample banks fail; rest-of-system nodes clear like every node and are reported as `ros_insolvent`.
L_sys counts every loss once, at whoever bears it (shareholders, EXT, senior creditors), plus deadweight
default costs, relative to the no-shock initial state.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from financeos.engine.clearing import eisenberg_noe, relative_liabilities
from financeos.engine.state import SystemState

LIQUIDITY_RTOL = 1e-9  # unmet need above this share of the step's need = liquidity failure (spec 4.2)


@dataclass(frozen=True)
class ClearingOutcome:
    """Clearing of one state (CHF mn): payments p, obligations p_bar (network + EXT), external assets e
    (non-network assets net of senior liabilities), network inflows, net worth, total assets at clearing
    value, the EXT obligations, and whether the clearing channel was on."""

    payments: np.ndarray
    p_bar: np.ndarray
    external_assets: np.ndarray
    inflow: np.ndarray
    net_worth: np.ndarray
    assets: np.ndarray
    ext_liabilities: np.ndarray
    enabled: bool

    @property
    def shortfall(self) -> np.ndarray:
        """Unpaid junior obligations p_bar - p (zero when the clearing channel is off)."""
        return self.p_bar - self.payments


def clear(state: SystemState, *, enabled: bool = True) -> ClearingOutcome:
    """Eisenberg-Noe greatest clearing vector with EXT (enabled) or full payment p = p_bar (ablation)."""
    L, ext, e = state.network, state.ext_liabilities, state.external_assets
    p_bar, Pi = relative_liabilities(L, ext)
    p = eisenberg_noe(L, e, external_liabilities=ext) if enabled else p_bar.copy()
    inflow = Pi.T @ p
    return ClearingOutcome(payments=p, p_bar=p_bar, external_assets=e, inflow=inflow,
                           net_worth=e + inflow - p_bar, assets=state.non_network_assets + inflow,
                           ext_liabilities=ext.copy(), enabled=enabled)


# Minimum total capital, 8% of risk-weighted assets: Capital Adequacy Ordinance (SR 952.03) Art. 42(1)(b),
# status 24 Jan 2025 (ADR-0038 pt 8). NW is total equity, so the total-capital ratio is the matching measure.
REGULATORY_MINIMUM_TOTAL_CAPITAL = 0.08


def resolve_solvency_threshold(value: float | str) -> float:
    """f_E as a number >= 0 (spec 4.2); `regulatory_minimum` = 0.08 of RWA (ADR-0038 pt 8)."""
    if isinstance(value, str):
        if value == "regulatory_minimum":
            return REGULATORY_MINIMUM_TOTAL_CAPITAL
        raise ValueError(f"unknown solvency threshold {value!r}")
    f = float(value)
    if not (np.isfinite(f) and f >= 0):
        raise ValueError("solvency threshold f_E must be a finite number >= 0")
    return f


@dataclass(frozen=True)
class FailureCheck:
    """Failure flags of one check (one entry per node). `solvency` / `liquidity` include earlier failures
    (absorbing); `newly_failed` = banks failing for the first time in this check; `ros_insolvent` = rest
    nodes with NW <= 0 (reported, never a failure)."""

    solvency: np.ndarray
    liquidity: np.ndarray
    newly_failed: np.ndarray
    ros_insolvent: np.ndarray

    @property
    def failed(self) -> np.ndarray:
        return self.solvency | self.liquidity


def check_failures(state: SystemState, clearing: ClearingOutcome, unmet: Any, need: Any,
                   solvency_threshold: float | str) -> FailureCheck:
    """Apply the two triggers of spec 4.2 to sample banks; carry earlier flags (absorbing)."""
    f_e = resolve_solvency_threshold(solvency_threshold)
    u = np.asarray(unmet, dtype=float) * np.ones(state.n)
    w = np.asarray(need, dtype=float) * np.ones(state.n)
    if np.any(u < 0) or np.any(w < 0) or not (np.all(np.isfinite(u)) and np.all(np.isfinite(w))):
        raise ValueError("unmet and need must be finite and non-negative")
    bank = state.is_bank
    nw = clearing.net_worth
    solv_now = bank & (nw <= f_e * np.where(bank, state.rwa, 0.0))
    liq_now = bank & (u > LIQUIDITY_RTOL * w)
    solvency = state.failed_solvency | solv_now
    liquidity = state.failed_liquidity | liq_now
    return FailureCheck(solvency=solvency, liquidity=liquidity,
                        newly_failed=(solvency | liquidity) & ~state.failed,
                        ros_insolvent=state.is_rest & (nw <= 0))


def apply_failures(state: SystemState, check: FailureCheck) -> SystemState:
    """New state with the (absorbing) failure flags of `check`."""
    return state.replace(failed_solvency=check.solvency, failed_liquidity=check.liquidity)


def deadweight_costs(initial_total_assets: Any, newly_failed: Any, rate: float, *,
                     enabled: bool) -> np.ndarray:
    """Deadweight default costs per node, CHF mn: rate x book total assets at t = 0 for banks failing for
    the first time (ADR-0028 pt 5). Zero when the channel `default_costs` is off. Not propagated through
    clearing. Using t = 0 assets makes the costs monotone in the set of failed banks."""
    if not (np.isfinite(rate) and 0.0 <= rate <= 1.0):
        raise ValueError("deadweight cost rate must be in [0, 1]")
    nf = np.asarray(newly_failed, dtype=bool)
    a0 = np.asarray(initial_total_assets, dtype=float)
    if a0.shape != nf.shape or not np.all(np.isfinite(a0)):
        raise ValueError("initial total assets must be finite with one value per node")
    if not enabled:
        return np.zeros(len(nf))
    return np.where(nf, rate * np.maximum(a0, 0.0), 0.0)


def claimant_losses(clearing: ClearingOutcome) -> dict[str, np.ndarray]:
    """Per node: shareholder value max(NW, 0), loss of EXT, loss of senior creditors (CHF mn)."""
    s = clearing.shortfall
    with np.errstate(invalid="ignore", divide="ignore"):
        ext_loss = np.where(clearing.p_bar > 0, s * clearing.ext_liabilities
                            / np.where(clearing.p_bar > 0, clearing.p_bar, 1.0), 0.0)
    return {"shareholder_value": np.maximum(clearing.net_worth, 0.0), "ext_loss": ext_loss,
            "senior_loss": np.maximum(-clearing.net_worth, 0.0) - s}


@dataclass(frozen=True)
class LossBreakdown:
    """L_sys components (CHF mn, relative to the initial state; spec 7, ADR-0028 pt 6)."""

    shareholders_banks: float
    shareholders_rest: float
    ext: float
    senior: float
    deadweight: float

    @property
    def total(self) -> float:
        return self.shareholders_banks + self.shareholders_rest + self.ext + self.senior + self.deadweight


def systemic_loss(initial: ClearingOutcome, final: ClearingOutcome, is_bank: Any,
                  deadweight: float = 0.0) -> LossBreakdown:
    """L_sys = shareholder losses + EXT losses + senior-creditor losses (final minus initial) + deadweight.

    `initial` must be the clearing of the no-shock initial state in the same clearing mode as `final`.
    """
    if initial.enabled != final.enabled:
        raise ValueError("initial and final clearing must use the same clearing mode")
    if not (np.isfinite(deadweight) and deadweight >= 0):
        raise ValueError("deadweight costs must be finite and non-negative")
    a, b = claimant_losses(initial), claimant_losses(final)
    bank = np.asarray(is_bank, dtype=bool)
    sh = a["shareholder_value"] - b["shareholder_value"]
    return LossBreakdown(shareholders_banks=float(sh[bank].sum()), shareholders_rest=float(sh[~bank].sum()),
                         ext=float((b["ext_loss"] - a["ext_loss"]).sum()),
                         senior=float((b["senior_loss"] - a["senior_loss"]).sum()),
                         deadweight=float(deadweight))
