"""Excess comovement within a group of banks (ADR-0088): statistic, permutation test, synthetic power check.

Panel y[b, t] (NaN = no report), membership m[b] (shares the rating model), category c[b] (permutation
stratum). Residuals remove year effects (cross-bank mean per year) and bank levels (time mean per bank),
alternating until stable, so neither a common shock nor a bank's average loss rate creates correlation. Delta
= mean pairwise correlation of residuals within the group minus mean correlation between group and non-group
banks; pairs need at least `min_overlap` common years. Inference: membership permuted within categories
(counts per category kept)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

MIN_OVERLAP = 5


def residuals(y: np.ndarray, iters: int = 50, tol: float = 1e-12) -> np.ndarray:
    """y minus bank and year effects (two-way demeaning on the observed cells, iterated for gaps)."""
    r = np.array(y, dtype=float, copy=True)
    obs = np.isfinite(r)
    for _ in range(iters):
        before = r.copy()
        r -= np.where(obs, np.nanmean(np.where(obs, r, np.nan), axis=1, keepdims=True), 0.0)
        col = np.nanmean(np.where(obs, r, np.nan), axis=0, keepdims=True)
        r -= np.where(obs, np.nan_to_num(col), 0.0)
        if np.nanmax(np.abs(r - before)) < tol:
            break
    return np.where(obs, r, np.nan)


def pair_correlations(r: np.ndarray, min_overlap: int = MIN_OVERLAP) -> np.ndarray:
    """Pairwise correlations over common observed years (NaN if overlap < min_overlap or no variance)."""
    n = r.shape[0]
    c = np.full((n, n), np.nan)
    for i in range(n):
        for j in range(i + 1, n):
            both = np.isfinite(r[i]) & np.isfinite(r[j])
            if both.sum() < min_overlap:
                continue
            a, b = r[i, both], r[j, both]
            if a.std() == 0 or b.std() == 0:
                continue
            c[i, j] = c[j, i] = float(np.corrcoef(a, b)[0, 1])
    return c


def delta(corr: np.ndarray, m: np.ndarray) -> float:
    """Mean correlation within the group minus mean correlation between group and non-group banks."""
    m = np.asarray(m, bool)
    iu = np.triu_indices(len(m), 1)
    vals, wi, cross = corr[iu], (m[iu[0]] & m[iu[1]]), (m[iu[0]] != m[iu[1]])
    w, x = vals[wi & np.isfinite(vals)], vals[cross & np.isfinite(vals)]
    if w.size == 0 or x.size == 0:
        return float("nan")
    return float(w.mean() - x.mean())


@dataclass(frozen=True)
class PermutationResult:
    delta: float
    p_value: float  # one-sided, H1: delta > 0
    null: np.ndarray  # permutation distribution
    n_within_pairs: int
    n_cross_pairs: int


def permutation_test(
    y: np.ndarray,
    m: np.ndarray,
    category: np.ndarray,
    *,
    draws: int = 9999,
    seed: int,
    min_overlap: int = MIN_OVERLAP,
) -> PermutationResult:
    """Delta and its one-sided permutation p-value, membership permuted within categories."""
    m = np.asarray(m, bool)
    cat = np.asarray(category)
    corr = pair_correlations(residuals(y), min_overlap)
    d = delta(corr, m)
    rng = np.random.default_rng(seed)
    null = np.empty(draws)
    for k in range(draws):
        mp = m.copy()
        for c in np.unique(cat):
            idx = np.flatnonzero(cat == c)
            mp[idx] = m[idx][rng.permutation(idx.size)]
        null[k] = delta(corr, mp)
    ok = np.isfinite(null)
    p = (1 + int(np.sum(null[ok] >= d))) / (1 + int(ok.sum()))
    iu = np.triu_indices(len(m), 1)
    fin = np.isfinite(corr[iu])
    return PermutationResult(
        d, p, null, int((m[iu[0]] & m[iu[1]] & fin).sum()), int(((m[iu[0]] != m[iu[1]]) & fin).sum())
    )


def synthetic_panel(
    n_in: int,
    n_out: int,
    years: int,
    rho_extra: float,
    *,
    seed: int,
    rho_common: float = 0.3,
    missing: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Loss-rate panel with a year shock for all banks (share rho_common of the variance), an extra group
    factor for the n_in members (share rho_extra) and idiosyncratic noise; bank levels drawn; optional
    missing cells. The within-group residual correlation exceeds the cross-group one by about rho_extra."""
    rng = np.random.default_rng(seed)
    n = n_in + n_out
    m = np.zeros(n, bool)
    m[:n_in] = True
    year = rng.standard_normal(years)
    grp = rng.standard_normal(years)
    eps = rng.standard_normal((n, years))
    idio = max(0.0, 1.0 - rho_common - rho_extra)
    y = (
        np.sqrt(rho_common) * year[None, :]
        + np.where(m[:, None], np.sqrt(rho_extra) * grp[None, :], 0.0)
        + np.sqrt(idio + np.where(m, 0.0, rho_extra))[:, None] * eps
        + rng.normal(0, 1, (n, 1))
    )
    if missing > 0:
        y[rng.random((n, years)) < missing] = np.nan
    return y, m


def power(
    n_in: int,
    n_out: int,
    years: int,
    rho_extra: float,
    *,
    reps: int,
    draws: int,
    seed: int,
    alpha: float = 0.05,
    missing: float = 0.0,
) -> float:
    """Share of synthetic panels in which the permutation test rejects at alpha (one category)."""
    ss = np.random.SeedSequence(seed)
    hits = 0
    for child in ss.spawn(reps):
        s1, s2 = child.generate_state(2)
        y, m = synthetic_panel(n_in, n_out, years, rho_extra, seed=int(s1), missing=missing)
        res = permutation_test(y, m, np.zeros(len(m), int), draws=draws, seed=int(s2))
        hits += int(res.p_value <= alpha)
    return hits / reps
