"""Linear (differential) DebtRank. Diagnostic and alternative spec only (ADR-0002).

Battiston et al. (2012); linear propagation form as in Bardoscia et al. (2015) -
verify the citation before use in the paper.
"""
from __future__ import annotations

import numpy as np


def impact_matrix(exposures: np.ndarray, equity: np.ndarray) -> np.ndarray:
    """Lambda[i, j] = exposure of i to j divided by equity of i (capped at 1 per link)."""
    A = np.asarray(exposures, dtype=float)
    E = np.asarray(equity, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        lam = np.where(E[:, None] > 0, A / E[:, None], 1.0)
    return np.clip(lam, 0.0, 1.0)


def debtrank(exposures: np.ndarray, equity: np.ndarray, initial_distress: np.ndarray,
             weights: np.ndarray | None = None, max_iter: int = 1000) -> dict:
    """Propagate relative equity losses h in [0, 1].

    h(t+1) = min(1, h(t) + Lambda @ (h(t) - h(t-1))).
    Returns final distress and the DebtRank R = sum v_i h_i(T) - sum v_i h_i(1).
    """
    lam = impact_matrix(exposures, equity)
    h_prev = np.zeros_like(initial_distress, dtype=float)
    h = np.clip(np.asarray(initial_distress, dtype=float), 0, 1)
    h1 = h.copy()
    for _ in range(max_iter):
        new = np.minimum(1.0, h + lam @ (h - h_prev))
        if np.allclose(new, h):
            break
        h_prev, h = h, new
    v = np.ones_like(h) / len(h) if weights is None else np.asarray(weights) / np.sum(weights)
    return {"h": h, "debtrank": float(v @ h - v @ h1)}
