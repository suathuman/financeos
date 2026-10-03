"""Stylized one-factor model of shared-AI credit decisions (theory note, P1-P2).

Purpose: a small, transparent model that the full engine must nest. It shows the
mechanism of docs/01_SCIENCE_SPEC.md section 2: a shared model lowers each bank's
scoring error (sigma) but makes errors common across adopters (rho), so adopters
lend to the same mis-scored borrowers and fail together.

Nothing here is calibrated. Outputs are mechanism illustrations, never results
about real banks.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np


@dataclass(frozen=True)
class ToyConfig:
    n_banks: int = 20
    n_borrowers: int = 2000
    approval_share: float = 0.6        # share of applicants each bank lends to
    sigma_shared: float = 0.5          # scoring error scale of the shared model A
    sigma_inhouse: float = 0.8         # scoring error scale of in-house models H
    rho_shared: float = 0.9            # error correlation among adopters of A
    macro_loading: float = 0.3         # beta: weight of the macro shock in defaults
    default_threshold: float = 1.5     # latent default barrier d
    stress_shock: float = 1.0          # macro shock M in the stress scenario (adverse > 0)
    lgd: float = 0.45                  # loss given default
    capital_ratio: float = 0.05        # bank fails if lgd * default rate > capital_ratio
    firesale_scale: float = 0.5        # system cost of simultaneous failures
    firesale_convexity: float = 2.0    # exponent > 1 = convex amplification
    n_draws: int = 200                 # Monte Carlo draws of the borrower pool

    def with_(self, **kw: Any) -> ToyConfig:
        return replace(self, **kw)


def scoring_errors(cfg: ToyConfig, adopters: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Return errors e[i, j] for bank i scoring borrower j.

    Adopters share a common borrower-level factor C_j:
        e_ij = sigma_A * (sqrt(rho) * C_j + sqrt(1 - rho) * U_ij)
    Non-adopters have independent errors: e_ij = sigma_H * U_ij.
    """
    n, m = cfg.n_banks, cfg.n_borrowers
    common = rng.standard_normal(m)
    idio = rng.standard_normal((n, m))
    shared = cfg.sigma_shared * (np.sqrt(cfg.rho_shared) * common + np.sqrt(1.0 - cfg.rho_shared) * idio)
    inhouse = cfg.sigma_inhouse * idio
    return np.where(adopters[:, None], shared, inhouse)


def simulate(cfg: ToyConfig, alpha: float, seed: int = 0) -> dict[str, np.ndarray]:
    """Simulate n_draws borrower pools under the stress shock.

    alpha: share of banks that adopt the shared model (first round(alpha*n) banks).
    Returns per-draw arrays: bank loss rates (draws x banks), failures, system loss.
    """
    rng = np.random.default_rng(seed)
    n = cfg.n_banks
    k = int(round(alpha * n))
    adopters = np.zeros(n, dtype=bool)
    adopters[:k] = True
    n_approve = int(cfg.approval_share * cfg.n_borrowers)
    beta = cfg.macro_loading

    loss = np.empty((cfg.n_draws, n))
    for d in range(cfg.n_draws):
        x = rng.standard_normal(cfg.n_borrowers)  # true riskiness (higher = riskier)
        eta = rng.standard_normal(cfg.n_borrowers)
        default = (x + np.sqrt(beta) * cfg.stress_shock + np.sqrt(1 - beta) * eta) > cfg.default_threshold
        est = x[None, :] + scoring_errors(cfg, adopters, rng)
        approved = np.argpartition(est, n_approve - 1, axis=1)[:, :n_approve]
        loss[d] = cfg.lgd * default[approved].mean(axis=1)

    failed = loss > cfg.capital_ratio
    failed_share = failed.mean(axis=1)
    system_loss = loss.mean(axis=1) + cfg.firesale_scale * failed_share ** cfg.firesale_convexity
    return {"adopters": adopters, "loss": loss, "failed": failed, "system_loss": system_loss}


def adoption_sweep(cfg: ToyConfig, alphas: np.ndarray, seed: int = 0) -> dict[str, np.ndarray]:
    """Expected and tail system loss for each adoption share (common random numbers)."""
    mean, p99 = [], []
    for a in alphas:
        out = simulate(cfg, float(a), seed=seed)
        mean.append(out["system_loss"].mean())
        p99.append(np.quantile(out["system_loss"], 0.99))
    return {"alpha": np.asarray(alphas), "mean_system_loss": np.array(mean), "p99_system_loss": np.array(p99)}


def private_loss(cfg: ToyConfig, alpha: float, seed: int = 0) -> tuple[float, float]:
    """Mean loss of adopters and of non-adopters at adoption share alpha (P1)."""
    out = simulate(cfg, alpha, seed=seed)
    a = out["adopters"]
    la = out["loss"][:, a].mean() if a.any() else np.nan
    lh = out["loss"][:, ~a].mean() if (~a).any() else np.nan
    return float(la), float(lh)


def mean_pairwise_corr(loss: np.ndarray, idx: np.ndarray) -> float:
    """Average pairwise correlation of bank loss rates across draws for banks idx."""
    sub = loss[:, idx]
    if sub.shape[1] < 2:
        return float("nan")
    c = np.corrcoef(sub, rowvar=False)
    iu = np.triu_indices_from(c, k=1)
    return float(np.nanmean(c[iu]))
