"""Liquidity and deposit module (spec 01 section 5.4, ADR-0027).

Units: CHF mn. Outflows are shares of customer deposits (the only published deposit line, G49). The
waterfall pays an outflow (1) from the HQLA buffer at par, (2) from fire-sale proceeds (the remaining need
is the node's fire-sale demand, ADR-0026), and (3) leaves the rest unpaid (deposits stay owed): the unmet
need drives liquidity failure (spec 4.2). Run parameters have no sourced values (G65): no defaults.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from financeos.engine.firesale import FireSaleParams, FireSaleRound, firesale_round
from financeos.engine.state import SystemState


@dataclass(frozen=True)
class RunParams:
    """Deposit run (spec 5.4): sample banks with NW / RWA < capital_threshold (or a public distress signal)
    lose outflow_share x deposits per step. enabled=False: no run outflows (ablation). No defaults (G65)."""

    capital_threshold: float
    outflow_share: float
    enabled: bool

    def __post_init__(self) -> None:
        if not np.isfinite(self.capital_threshold):
            raise ValueError("capital_threshold must be finite")
        if not (0.0 <= self.outflow_share <= 1.0):
            raise ValueError("outflow_share must be in [0, 1]")


def _share(x: float, name: str) -> float:
    if not (0.0 <= x <= 1.0):
        raise ValueError(f"{name} must be in [0, 1]")
    return float(x)


def funding_shock_outflow(state: SystemState, funding_drop: float) -> np.ndarray:
    """Scenario funding shock: funding_drop x customer deposits for every node (ADR-0027 pt 2), CHF mn."""
    return _share(funding_drop, "funding_drop") * state.deposits


def run_outflow(state: SystemState, net_worth: Any, params: RunParams,
                signal: Any = None) -> np.ndarray:
    """Run outflow per node, CHF mn (ADR-0027 pt 3).

    net_worth: NW_i from the latest clearing (`engine.failure.clear`), CHF mn. signal: optional boolean
    mask of the public distress signal (set by the engine). Rest nodes never run (no RWA, G50).
    """
    if not params.enabled:
        return np.zeros(state.n)
    nw = np.asarray(net_worth, dtype=float)
    if nw.shape != (state.n,) or not np.all(np.isfinite(nw)):
        raise ValueError("net_worth must be finite with one value per node")
    bank = state.is_bank
    ratio = np.where(bank, nw / np.where(bank, state.rwa, 1.0), np.inf)
    trigger = bank & (ratio < params.capital_threshold)
    if signal is not None:
        sig = np.asarray(signal, dtype=bool)
        if sig.shape != (state.n,):
            raise ValueError("signal needs one flag per node")
        trigger = trigger | (bank & sig)
    return np.where(trigger, params.outflow_share * state.deposits, 0.0)


def total_outflow(state: SystemState, *outflows: Any) -> np.ndarray:
    """Sum of outflows per node, capped at current deposits (ADR-0027 pt 1)."""
    total = np.zeros(state.n)
    for o in outflows:
        x = np.asarray(o, dtype=float)
        if x.shape != (state.n,) or not np.all(np.isfinite(x)) or np.any(x < 0):
            raise ValueError("outflows must be finite, non-negative, one per node")
        total = total + x
    return np.minimum(total, state.deposits)


def pay_from_buffer(state: SystemState, need: Any) -> tuple[SystemState, np.ndarray, np.ndarray]:
    """Pay deposit outflows from the buffer at par. Returns (state, paid, remaining need), CHF mn."""
    w = np.asarray(need, dtype=float) * np.ones(state.n)
    if not np.all(np.isfinite(w)) or np.any(w < 0):
        raise ValueError("need must be finite and non-negative")
    if np.any(w > state.deposits + state.tolerance):
        raise ValueError("an outflow exceeds the node's deposits")
    paid = np.minimum(np.minimum(w, state.buffer), state.deposits)
    new = state.replace(buffer=state.buffer - paid, deposits=state.deposits - paid)
    return new, paid, np.maximum(w - paid, 0.0)


@dataclass(frozen=True)
class LiquidityStep:
    """Waterfall result (CHF mn): outflow demanded, paid from the buffer, the fire-sale round, paid from
    proceeds, unmet need (stays owed; spec 4.2 liquidity failure if > 1e-9 x outflow)."""

    state: SystemState
    outflow: np.ndarray
    paid_buffer: np.ndarray
    firesale: FireSaleRound
    paid_proceeds: np.ndarray
    unmet: np.ndarray

    @property
    def liquidity_shortfall(self) -> float:
        """LiqShort contribution of this step: total unmet need, CHF mn (spec 7)."""
        return float(self.unmet.sum())


def meet_outflows(state: SystemState, outflow: Any, firesale_params: FireSaleParams,
                  min_fraction: Any = None) -> LiquidityStep:
    """Run the waterfall of ADR-0027 pt 4: buffer -> fire-sale round on the remaining need -> unmet.

    min_fraction: optional AI-signal target sale fraction per node, sold in the same round (ADR-0035 pt 6b);
    its proceeds stay in the buffer after the need is paid. None = the ADR-0027 path unchanged.
    """
    out = np.asarray(outflow, dtype=float) * np.ones(state.n)
    s1, paid_buffer, need = pay_from_buffer(state, out)
    fs = firesale_round(s1, need, firesale_params, min_fraction)
    s2, paid_proceeds, unmet = pay_from_buffer(fs.state, need)
    return LiquidityStep(state=s2, outflow=out, paid_buffer=paid_buffer, firesale=fs,
                         paid_proceeds=paid_proceeds, unmet=unmet)


def lcr_proxy(state: SystemState) -> np.ndarray:
    """Buffer / reported 30-day stressed net outflow (HQLA / LCR); NaN for rest nodes. Diagnostic only."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(state.is_bank, state.buffer / state.lcr_outflow, np.nan)
