"""Interbank network reconstruction from marginals (docs/03_DATA_SPEC.md section 5, ADR-0016).

X[i, j] = lending from bank i to bank j (CHF mn). Row sums = interbank assets, column sums = interbank
liabilities, zero diagonal, non-negative. All three methods keep the marginals exactly (up to `tol`):

maximum_entropy: Upper & Worms (2004) style, RAS/IPF with zero diagonal (dense benchmark, 5.1).
minimum_density: Anand, Craig & von Peter (2015) style sparse benchmark with exact marginals (5.2).
ensemble: K admissible networks whose link counts lie between the two benchmarks (5.3).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

# Remaining volume at or below ZERO_RTOL * total counts as exhausted in the sparse fill (CHF mn rounding
# noise, not data). Far below the 1e-9 total-mismatch tolerance of `check_feasible`.
ZERO_RTOL = 1e-12


@dataclass(frozen=True)
class InterbankMarginals:
    """Reconciled interbank marginals of a bank table (CHF mn), in table row order.

    `factor` is the scale applied to interbank liabilities by `reconcile_totals`; it must be recorded in
    the provenance of every result built on these marginals.
    """

    labels: tuple[str, ...]
    assets: np.ndarray
    liabilities: np.ndarray
    factor: float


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


def interbank_marginals(table: Any, label_column: str = "label_public") -> InterbankMarginals:
    """Marginals from the `financeos.data.build` bank table (columns interbank_assets/_liabilities).

    Every row (sample banks and rest-of-system nodes) is kept, in table order; nodes with zero volume
    stay isolated. A missing value is an error (no node is dropped silently). Liabilities are rescaled to
    total assets with `reconcile_totals` (ADR-0016 point 6); the factor is returned for provenance.
    """
    a = np.asarray(table["interbank_assets"], dtype=float)
    liab = np.asarray(table["interbank_liabilities"], dtype=float)
    labels = tuple(str(x) for x in table[label_column])
    finite = np.isfinite(a) & np.isfinite(liab)
    bad = [lab for lab, ok in zip(labels, finite, strict=True) if not ok]
    if bad:
        raise ValueError(f"interbank marginals missing for {bad}; fill or drop them explicitly")
    liab, factor = reconcile_totals(a, liab)
    check_feasible(a, liab)
    return InterbankMarginals(labels=labels, assets=a, liabilities=liab, factor=factor)


def check_feasible(assets: np.ndarray, liabilities: np.ndarray, rtol: float = 1e-9) -> None:
    """Raise ValueError if no non-negative zero-diagonal matrix has these marginals.

    Necessary conditions: equal totals, non-negative entries, and no bank lends (borrows) more than
    all other banks together borrow (lend): a_i <= T - l_i and l_j <= T - a_j. They are also
    sufficient: `minimum_density` constructs a matrix whenever they hold (ADR-0016 point 3).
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


def n_links(X: np.ndarray) -> int:
    """Number of strictly positive exposures."""
    return int(np.count_nonzero(np.asarray(X) > 0))


def admissible_pairs(assets: np.ndarray, liabilities: np.ndarray) -> np.ndarray:
    """Boolean mask of pairs that may carry an exposure: i != j, a_i > 0, l_j > 0.

    `maximum_entropy` is positive on exactly these pairs (positive prior, positive scaling factors), so
    their count is the link count of the dense benchmark.
    """
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    mask = np.outer(a > 0, liab > 0)
    np.fill_diagonal(mask, False)
    return mask


def density(X: np.ndarray, assets: np.ndarray, liabilities: np.ndarray) -> float:
    """Links / admissible pairs (see `admissible_pairs`)."""
    return n_links(X) / int(admissible_pairs(assets, liabilities).sum())


def _ras(a: np.ndarray, liab: np.ndarray, support: np.ndarray, tol: float, max_iter: int) -> np.ndarray:
    """RAS/IPF from the prior a_i l_j / T restricted to `support` (boolean mask, zero diagonal).

    Converges to the entropy-closest matrix with this support whenever a matrix that is strictly positive
    on `support` has the marginals (Sinkhorn; ADR-0016 point 5). `tol` is relative to total exposure.
    """
    total = a.sum()
    X = np.outer(a, liab) / total * support
    for _ in range(max_iter):
        r = X.sum(axis=1)
        X *= np.divide(a, r, out=np.zeros_like(a), where=r > 0)[:, None]
        c = X.sum(axis=0)
        X *= np.divide(liab, c, out=np.zeros_like(liab), where=c > 0)[None, :]
        err = max(np.max(np.abs(X.sum(axis=1) - a)), np.max(np.abs(X.sum(axis=0) - liab)))
        if err < tol * total:
            return X
    raise RuntimeError("RAS did not converge")


def maximum_entropy(assets: np.ndarray, liabilities: np.ndarray,
                    tol: float = 1e-10, max_iter: int = 100_000) -> np.ndarray:
    """X[i, j] = lending from i to j (CHF mn). Row sums = assets, column sums = liabilities.

    Totals must already match (see `reconcile_totals`). `tol` is relative to total exposure. RAS is slow
    when a bank is close to the feasibility bound a_i = T - l_i; `max_iter` was raised from 10,000 to
    100,000 (ADR-0016 point 5), which changes no converged result (same iterations, same stopping rule).
    """
    check_feasible(assets, liabilities)
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    support = ~np.eye(len(a), dtype=bool)
    return _ras(a, liab, support, tol, max_iter)


FillRule = Literal["largest", "value", "random_order"]


def _sparse_fill(a: np.ndarray, liab: np.ndarray, rule: FillRule,
                 rng: np.random.Generator | None = None) -> np.ndarray:
    """Sequential sparse allocation with exact marginals (ADR-0016 points 2-3).

    Each step picks an off-diagonal pair (i, j) with remaining assets of i and remaining liabilities of j
    both positive and books the largest possible exposure min(a_i, l_j), which exhausts row i or column j.
    Pair choice: "largest" = largest possible exposure (ties: lowest row-major index), "value" = at random
    with probability proportional to that exposure, "random_order" = uniformly at random. If only one
    bank k is left owing itself r (the diagonal), r is rerouted through existing links (diagonal repair).
    """
    n = len(a)
    total = a.sum()
    eps = ZERO_RTOL * total
    ar = a.copy()
    lr = liab.copy()
    X = np.zeros((n, n))
    off = ~np.eye(n, dtype=bool)

    def book(i: int, j: int) -> None:
        x = min(ar[i], lr[j])
        X[i, j] += x
        ar[i] -= x
        lr[j] -= x

    if rule == "random_order":
        assert rng is not None
        pairs = np.flatnonzero(off)
        for idx in rng.permutation(pairs):
            i, j = divmod(int(idx), n)
            if ar[i] > eps and lr[j] > eps:
                book(i, j)
    else:
        while True:
            cap = np.minimum.outer(np.where(ar > eps, ar, 0.0), np.where(lr > eps, lr, 0.0)) * off
            if not np.any(cap > 0):
                break
            if rule == "largest":
                idx = int(np.argmax(cap))
            else:
                assert rng is not None
                p = cap.ravel() / cap.sum()
                idx = int(rng.choice(n * n, p=p))
            book(*divmod(idx, n))

    rows = np.flatnonzero(ar > eps)
    cols = np.flatnonzero(lr > eps)
    if len(rows) and len(cols):
        # Stuck: only (k, k) is left. Mass outside row and column k is T - a_k - l_k + r >= r by the
        # feasibility condition a_k + l_k <= T, so the reroute X[i,j] -> X[i,k] + X[k,j] always finishes.
        if not (len(rows) == len(cols) == 1 and rows[0] == cols[0]):  # pragma: no cover - by construction
            raise RuntimeError("sparse fill stopped with off-diagonal volume left")
        k = int(rows[0])
        r = min(ar[k], lr[k])
        while r > eps:
            outside = X.copy()
            outside[k, :] = 0.0
            outside[:, k] = 0.0
            idx = int(np.argmax(outside))
            i, j = divmod(idx, n)
            d = min(outside[i, j], r)
            if d <= 0:  # pragma: no cover - excluded by check_feasible
                raise RuntimeError("diagonal repair failed: marginals infeasible")
            X[i, j] = 0.0 if d == X[i, j] else X[i, j] - d
            X[i, k] += d
            X[k, j] += d
            r -= d
    return X


def minimum_density(assets: np.ndarray, liabilities: np.ndarray, *, n_restarts: int = 0,
                    seed: int | None = None) -> np.ndarray:
    """Sparse benchmark (Anand, Craig & von Peter 2015 style; spec 03 section 5.2, ADR-0016).

    Deterministic core: book the largest possible exposure first until all marginals are exhausted, with
    a diagonal repair if the last bank would owe itself. At most (number of non-zero marginals - 1) links
    before a repair. Optional `n_restarts` stochastic fills (pair chosen with probability proportional to
    its possible exposure, ACvP's value-function idea [VERIFY]) with `seed`; the fill with the fewest links
    wins, ties keep the deterministic fill. Marginals are exact (no penalty trade-off, ADR-0016 point 1).
    Finding the true minimum is NP-hard in general, so the result is a sparse upper bound on it.
    """
    check_feasible(assets, liabilities)
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    if n_restarts < 0:
        raise ValueError("n_restarts must be >= 0")
    best = _sparse_fill(a, liab, "largest")
    if n_restarts:
        if seed is None or seed < 0:
            raise ValueError("n_restarts > 0 needs an explicit non-negative seed")
        rng = np.random.default_rng(seed)
        for _ in range(n_restarts):
            X = _sparse_fill(a, liab, "value", rng)
            if n_links(X) < n_links(best):
                best = X
    return best


def ensemble(assets: np.ndarray, liabilities: np.ndarray, n_draws: int, seed: int, *,
             tol: float = 1e-10, max_iter: int = 100_000, max_patterns: int = 10_000) -> list[np.ndarray]:
    """K admissible networks between the two benchmarks (spec 03 section 5.3, ADR-0016 points 4-5).

    Draw k: target link count L_k = ceil(L_md + u_k (L_me - L_md)) with stratified u_k = (k + U_k) / K
    (L_md = links of `minimum_density`, L_me = admissible pairs = links of `maximum_entropy`).
    Support = union of random-order sparse fills (each one an exact admissible network) until it has
    >= L_k links (or `max_patterns` fills; only binding at the bound a_i = T - l_i, where some pairs
    must be zero).
    Weights = RAS on that support from the maxent prior a_i l_j, i.e. the maximum-entropy network given the
    sampled sparse pattern. Every draw keeps the marginals, has a zero diagonal, no negative entry, and
    L_md <= links <= L_me. Same (marginals, n_draws, seed) -> bit-identical draws. The benchmarks are not
    part of the list; they are the band edges and are computed separately.
    """
    check_feasible(assets, liabilities)
    if n_draws < 1:
        raise ValueError("n_draws must be >= 1")
    if seed < 0:
        raise ValueError("seed must be a non-negative integer")
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    lo = n_links(minimum_density(a, liab))
    hi = int(admissible_pairs(a, liab).sum())  # = n_links(maximum_entropy(a, liab)), without running RAS
    rng = np.random.default_rng(seed)
    u = (np.arange(n_draws) + rng.uniform(size=n_draws)) / n_draws
    draws = []
    for k in range(n_draws):
        target = min(hi, math.ceil(lo + u[k] * (hi - lo)))
        support = np.zeros((len(a), len(a)), dtype=bool)
        for _ in range(max_patterns):
            support |= _sparse_fill(a, liab, "random_order", rng) > 0
            if int(support.sum()) >= target:
                break
        draws.append(_ras(a, liab, support, tol, max_iter))
    return draws
