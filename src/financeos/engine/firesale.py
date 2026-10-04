"""Fire-sale round over common marketable asset classes (spec 01 section 5.2, ADR-0026).

Units: sale demands, proceeds and losses in CHF mn; holdings in units (1 unit = CHF 1 mn at t = 0);
prices per unit; impact theta_k dimensionless; depth_k in CHF mn (units at price 1).

Price impact: P'_k = P_k exp(-theta_k Q_k / depth_k), so with P_k(0) = 1 the price after cumulative sales
sold_k is exp(-theta_k sold_k / depth_k) (spec 5.2). All sales of a round execute at the round's clearing
price (uniform price); each seller sells the same fraction of every holding (vertical slice); the greatest
fixed point (least sales) is selected. theta_k and depth_k have no sourced values (G64): no defaults.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from financeos.engine.state import SystemState

PRICE_RTOL = 1e-14  # stop rule of the monotone iteration (relative price change)
MAX_ITER = 1_000_000


@dataclass(frozen=True)
class FireSaleParams:
    """impact[k] = theta_k >= 0, depth[k] > 0 (CHF mn), one per asset class; enabled=False = no price impact.

    No defaults: no sourced value exists in the repo (G64). Tests use explicit test values only.
    """

    impact: Any
    depth: Any
    enabled: bool

    def __post_init__(self) -> None:
        impact = np.atleast_1d(np.array(self.impact, dtype=float))
        depth = np.atleast_1d(np.array(self.depth, dtype=float))
        if impact.shape != depth.shape or impact.ndim != 1:
            raise ValueError("impact and depth need one value per asset class")
        if not (np.all(np.isfinite(impact)) and np.all(impact >= 0)):
            raise ValueError("impact theta_k must be finite and >= 0")
        if not (np.all(np.isfinite(depth)) and np.all(depth > 0)):
            raise ValueError("depth_k must be finite and > 0")
        impact.setflags(write=False)
        depth.setflags(write=False)
        object.__setattr__(self, "impact", impact)
        object.__setattr__(self, "depth", depth)

    @property
    def effective_impact(self) -> np.ndarray:
        return self.impact if self.enabled else np.zeros_like(self.impact)


def _fraction(holdings: np.ndarray, prices: np.ndarray, demand: np.ndarray) -> np.ndarray:
    """phi_i = min(1, v_i / value_i) at `prices`; 0 if nothing is demanded, 1 if nothing is held."""
    value = holdings @ prices
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):  # capped at 1 below
        phi = np.where(value > 0, np.minimum(1.0, demand / np.where(value > 0, value, 1.0)), 1.0)
    return np.where(demand > 0, phi, 0.0)


def clearing_prices(holdings: Any, prices: Any, demand: Any, impact: Any, depth: Any,
                    ) -> tuple[np.ndarray, np.ndarray, int]:
    """Greatest uniform clearing prices of one round (ADR-0026 pt 3).

    Solves P' = P exp(-theta Q(P') / depth), Q(P') = phi(P') @ holdings, phi_i(P') = min(1, v_i / h_i . P')
    by monotone iteration from P' = P (the map is increasing in P', Tarski). Returns (P', phi, iterations)
    where phi is evaluated at the final P' and P' is recomputed from those sales, so the price is exactly the
    impact of the quantities sold. Raises RuntimeError if not converged after MAX_ITER iterations.
    """
    h = np.asarray(holdings, dtype=float)
    p = np.asarray(prices, dtype=float)
    v = np.asarray(demand, dtype=float)
    b = np.asarray(impact, dtype=float) / np.asarray(depth, dtype=float)
    x = p.copy()
    it = 0
    if np.any(b > 0) and np.any(v > 0):
        for it in range(1, MAX_ITER + 1):  # noqa: B007
            new = p * np.exp(-b * (_fraction(h, x, v) @ h))
            done = np.all(np.abs(new - x) <= PRICE_RTOL * p)
            x = new
            if done:
                break
        else:
            raise RuntimeError("fire-sale clearing prices did not converge")
    phi = _fraction(h, x, v)
    out = p * np.exp(-b * (phi @ h))
    if np.any(out <= 0):
        raise ValueError("price impact drives a price below the float range; impact/depth out of range")
    return out, phi, it


@dataclass(frozen=True)
class FireSaleRound:
    """Result of one round (CHF mn unless stated): new state, sale fractions, units sold per node and class,
    proceeds, demand not covered (v - proceeds, >= 0), mark-to-market loss per node, prices before/after."""

    state: SystemState
    fraction: np.ndarray
    sold: np.ndarray
    proceeds: np.ndarray
    uncovered: np.ndarray
    mtm_loss: np.ndarray
    prices_before: np.ndarray
    prices_after: np.ndarray
    iterations: int


def firesale_round(state: SystemState, sale_value: Any, params: FireSaleParams) -> FireSaleRound:
    """One fire-sale round: nodes raise `sale_value` (CHF mn, >= 0) by selling marketable holdings.

    Proceeds are added to the buffer (cash); every holder is marked to the new prices (loss recorded in
    `cum_mtm_loss`); `sold` accumulates the quantities. With params.enabled False prices do not move.
    """
    v = np.asarray(sale_value, dtype=float) * np.ones(state.n)
    if not np.all(np.isfinite(v)) or np.any(v < 0):
        raise ValueError("sale demands must be finite and non-negative")
    k = len(state.asset_classes)
    if params.impact.shape != (k,):
        raise ValueError(f"fire-sale parameters must have one value per asset class ({k})")
    p0 = state.prices
    p1, phi, it = clearing_prices(state.holdings, p0, v, params.effective_impact, params.depth)
    q = phi[:, None] * state.holdings
    proceeds = q @ p1
    mtm = state.holdings @ (p0 - p1)
    new = state.replace(holdings=state.holdings - q, prices=p1, sold=state.sold + q.sum(axis=0),
                        buffer=state.buffer + proceeds, cum_mtm_loss=state.cum_mtm_loss + mtm)
    return FireSaleRound(state=new, fraction=phi, sold=q, proceeds=proceeds,
                         uncovered=np.maximum(v - proceeds, 0.0), mtm_loss=mtm, prices_before=p0,
                         prices_after=p1, iterations=it)
