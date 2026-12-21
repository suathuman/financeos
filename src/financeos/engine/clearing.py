"""Eisenberg-Noe (2001) clearing. Primary contagion mechanism (ADR-0002).

Units: all amounts in CHF millions (docs/01_SCIENCE_SPEC.md). The solver is scale-free: it uses an
exact fictitious-default algorithm (finite number of linear solves) instead of plain Picard iteration,
so convergence does not depend on an absolute tolerance relative to balance-sheet size.

External creditor (ADR-0018): `external_liabilities[i]` is what bank i owes the node EXT (domestic
liabilities above the network volume + foreign liabilities to banks). EXT has no balance sheet, owes
nothing and never defaults; it is a column of the liabilities matrix without a row. So p_bar includes
EXT, Pi[i, j] = L[i, j] / p_bar[i] (rows sum to 1 - EXT share), and EXT receives p_i x ext_i / p_bar_i
(`external_payments`). Same result as clearing the matrix augmented by an EXT node with no obligations
(tested). With no or zero external liabilities everything is bit-identical to the version without EXT.
"""
from __future__ import annotations

import numpy as np


def _validate(
    liabilities: np.ndarray, external_assets: np.ndarray, external_liabilities: np.ndarray | None = None
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    L = np.asarray(liabilities, dtype=float)
    e = np.asarray(external_assets, dtype=float)
    if L.ndim != 2 or L.shape[0] != L.shape[1] or L.shape[0] != e.shape[0]:
        raise ValueError("shape mismatch")
    if not (np.all(np.isfinite(L)) and np.all(np.isfinite(e))):
        raise ValueError("inputs must be finite")
    if np.any(L < 0) or np.any(np.diag(L) != 0):
        raise ValueError("liabilities must be non-negative with zero diagonal")
    ext = None
    if external_liabilities is not None:
        ext = np.asarray(external_liabilities, dtype=float)
        if ext.shape != e.shape:
            raise ValueError("shape mismatch (external_liabilities)")
        if not np.all(np.isfinite(ext)) or np.any(ext < 0):
            raise ValueError("external liabilities must be finite and non-negative")
    return L, e, ext


def relative_liabilities(liabilities: np.ndarray,
                         external_liabilities: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (p_bar, Pi): p_bar[i] = total owed by i (network + EXT), Pi[i, j] = L[i, j] / p_bar[i]."""
    L = np.asarray(liabilities, dtype=float)
    p_bar = L.sum(axis=1)
    if external_liabilities is not None:
        p_bar = p_bar + np.asarray(external_liabilities, dtype=float)
    safe = np.where(p_bar > 0, p_bar, 1.0)
    Pi = np.where(p_bar[:, None] > 0, L / safe[:, None], 0.0)
    return p_bar, Pi


def external_payments(payments: np.ndarray, liabilities: np.ndarray,
                      external_liabilities: np.ndarray) -> np.ndarray:
    """What EXT receives from each bank: p_i x ext_i / p_bar_i (pro rata with the network creditors)."""
    p_bar, _ = relative_liabilities(liabilities, external_liabilities)
    ext = np.asarray(external_liabilities, dtype=float)
    p = np.asarray(payments, dtype=float)
    return np.where(p_bar > 0, p * ext / np.where(p_bar > 0, p_bar, 1.0), 0.0)


def picard_clearing(liabilities: np.ndarray, external_assets: np.ndarray,
                    rtol: float = 1e-12, max_iter: int = 100_000,
                    external_liabilities: np.ndarray | None = None) -> np.ndarray:
    """Reference solver: Picard iteration from p_bar (decreases to the greatest clearing vector).

    Used in tests to cross-check `eisenberg_noe`. Tolerance is relative to max(p_bar).
    """
    L, e, ext = _validate(liabilities, external_assets, external_liabilities)
    p_bar, Pi = relative_liabilities(L, ext)
    scale = max(float(p_bar.max(initial=0.0)), 1.0)
    p = p_bar.copy()
    for _ in range(max_iter):
        new = np.minimum(p_bar, np.maximum(0.0, e + Pi.T @ p))
        if np.max(np.abs(new - p), initial=0.0) <= rtol * scale:
            return new
        p = new
    raise RuntimeError("Picard clearing did not converge")


PICARD_FALLBACK_STEPS = 1_000_000  # G165: a closed cycle of partial payers with a small leak needs many steps


def eisenberg_noe(liabilities: np.ndarray, external_assets: np.ndarray,
                  tol: float = 1e-9, max_iter: int = PICARD_FALLBACK_STEPS,
                  external_liabilities: np.ndarray | None = None) -> np.ndarray:
    """Greatest clearing payment vector.

    liabilities[i, j]: nominal amount bank i owes bank j (zero diagonal), CHF mn.
    external_assets[i]: value of i's non-interbank assets after the shock, CHF mn (may be negative).
    external_liabilities[i] (optional, ADR-0018): amount i owes the external creditor EXT, CHF mn; it
    enters p_bar, and EXT's share of p_i leaves the network (module docstring).
    Returns p with 0 <= p <= p_bar solving p = min(p_bar, max(0, e + Pi^T p)).

    Algorithm: active-set version of the fictitious-default method (Eisenberg & Noe 2001, sec. 3),
    extended with a zero-payment set because e may be negative. Each step fixes the sets
    {full, partial, zero} implied by the current p, solves the linear system for the partial payers,
    clips to [0, p_bar] and repeats until the sets are stable (typically a handful of linear solves).
    The result is accepted only if it satisfies the fixed-point equation within `tol` (relative to
    max p_bar). Otherwise, or if the linear system is singular (closed cycle of defaulters, the only
    case where the clearing vector can be non-unique), it falls back to Picard iteration from p_bar,
    which converges monotonically to the greatest clearing vector. In a closed cycle whose external assets
    sum to a small negative number Picard falls by that amount per round, so the fallback allows up to
    `max_iter` = 1,000,000 steps (about 10 s for a two-bank cycle) and raises beyond. A leak per step below
    Picard's tolerance stops it near p_bar: the result meets the fixed-point equation to that tolerance but
    can be far from the exact greatest vector (G165: an exact step for the singular case is open). Results
    that converged before are unchanged by the cap.
    """
    L, e, ext = _validate(liabilities, external_assets, external_liabilities)
    p_bar, Pi = relative_liabilities(L, ext)
    n = len(e)
    scale = max(float(p_bar.max(initial=0.0)), 1.0)
    p = p_bar.copy()
    partial = np.zeros(n, dtype=bool)
    zero = np.zeros(n, dtype=bool)
    for _ in range(2 * n + 2):
        value = e + Pi.T @ p
        new_zero = value <= 0
        new_partial = (value < p_bar) & ~new_zero
        if np.array_equal(new_partial, partial) and np.array_equal(new_zero, zero):
            break
        partial, zero = new_partial, new_zero
        full = ~(partial | zero)
        fixed = np.where(full, p_bar, 0.0)
        p = fixed.copy()
        if partial.any():
            D = np.flatnonzero(partial)
            A = np.eye(len(D)) - Pi[np.ix_(D, D)].T
            b = e[D] + Pi[:, D].T @ fixed
            try:
                p[D] = np.linalg.solve(A, b)
            except np.linalg.LinAlgError:
                return picard_clearing(L, e, max_iter=max_iter, external_liabilities=ext)
        p = np.clip(p, 0.0, p_bar)
    residual = np.minimum(p_bar, np.maximum(0.0, e + Pi.T @ p)) - p
    if np.max(np.abs(residual), initial=0.0) > tol * scale:
        return picard_clearing(L, e, max_iter=max_iter, external_liabilities=ext)
    return p
