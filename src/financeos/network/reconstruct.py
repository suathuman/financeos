"""Interbank network reconstruction from marginals (docs/03_DATA_SPEC.md section 5).

maximum_entropy: Upper & Worms (2004) style, RAS/IPF with zero diagonal.
minimum_density: Anand, Craig & von Peter (2015) - TODO (Milestone M2).
ensemble: TODO - draws of admissible networks between the two benchmarks.
"""
from __future__ import annotations

import numpy as np


def reconcile_totals(assets: np.ndarray, liabilities: np.ndarray) -> tuple[np.ndarray, float]:
    """Rescale interbank liabilities so their total equals total interbank assets.

    Returns (scaled liabilities, factor). Reported totals rarely match exactly (reporting dates,
    counterparties outside the sample); the data pipeline must call this explicitly and record
    `factor` in provenance. `maximum_entropy` never rescales silently.
    """
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    if liab.sum() <= 0 or a.sum() <= 0:
        raise ValueError("total interbank assets and liabilities must be positive")
    factor = float(a.sum() / liab.sum())
    return liab * factor, factor


def check_feasible(assets: np.ndarray, liabilities: np.ndarray, rtol: float = 1e-9) -> None:
    """Raise ValueError if no non-negative zero-diagonal matrix has these marginals.

    Necessary conditions: equal totals, non-negative entries, and no bank lends (borrows) more than
    all other banks together borrow (lend): a_i <= T - l_i and l_j <= T - a_j.
    """
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    if a.shape != liab.shape or a.ndim != 1:
        raise ValueError("assets and liabilities must be 1-D arrays of equal length")
    if np.any(a < 0) or np.any(liab < 0) or not (np.all(np.isfinite(a)) and np.all(np.isfinite(liab))):
        raise ValueError("marginals must be finite and non-negative")
    total = a.sum()
    if total <= 0:
        raise ValueError("total interbank assets must be positive")
    if abs(total - liab.sum()) > rtol * total:
        raise ValueError(f"totals differ (assets {total:.6g} vs liabilities {liab.sum():.6g}); "
                         "call reconcile_totals first and record the factor")
    slack = rtol * total
    if np.any(a > total - liab + slack) or np.any(liab > total - a + slack):
        raise ValueError("marginals infeasible with zero diagonal (one bank dominates the market)")


def maximum_entropy(assets: np.ndarray, liabilities: np.ndarray,
                    tol: float = 1e-10, max_iter: int = 10_000) -> np.ndarray:
    """X[i, j] = lending from i to j (CHF mn). Row sums = assets, column sums = liabilities.

    Totals must already match (see `reconcile_totals`). `tol` is relative to total exposure.
    """
    check_feasible(assets, liabilities)
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    total = a.sum()
    X = np.outer(a, liab) / total
    np.fill_diagonal(X, 0.0)
    for _ in range(max_iter):
        r = X.sum(axis=1)
        X *= np.divide(a, r, out=np.zeros_like(a), where=r > 0)[:, None]
        c = X.sum(axis=0)
        X *= np.divide(liab, c, out=np.zeros_like(liab), where=c > 0)[None, :]
        err = max(np.max(np.abs(X.sum(axis=1) - a)), np.max(np.abs(X.sum(axis=0) - liab)))
        if err < tol * total:
            return X
    raise RuntimeError("RAS did not converge")


def minimum_density(assets: np.ndarray, liabilities: np.ndarray, **kw: object) -> np.ndarray:
    raise NotImplementedError("M2: implement Anand, Craig & von Peter (2015); see docs/03_DATA_SPEC.md")


def ensemble(assets: np.ndarray, liabilities: np.ndarray, n_draws: int, seed: int) -> list[np.ndarray]:
    raise NotImplementedError("M2: admissible-network ensemble; see docs/03_DATA_SPEC.md section 5.3")
