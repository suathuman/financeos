"""Indices PC, DC, MC, ASCM, ABRI (spec 01 section 8.2, ADR-0042).

Units: every index and share is a dimensionless decimal; asset weights are t = 0 book total assets (CHF mn)
of the sample banks (rest-of-system nodes excluded, ADR-0042 pt 1); ABRI's onset and delays are model steps.

- `provider_concentration` / `pc_from_realization`: PC = HHI over model sources (each provider; each
  in-house bank).
- `data_concentration`: DC = HHI over data sources from an explicit bank x source weight matrix (no engine
  input exists, G101).
- `ApplicantSet`, `decision_correlation`, `mc_from_realization`: MC = mean pairwise phi correlation of
  approve / reject decisions on a common synthetic applicant set, per segment.
- `ascm`: weighted composite with caller-given weights; always carries its components.
- `abri_from_path` / `abri`: asset share reacting within a window to the public signal x reaction speed.
- `index_metrics`: per-run metrics for `metrics.outcomes.run_cell`.

None of these is a risk score or an estimate of rho (ADR-0003, ADR-0009 pt 4). Results carry counts and
shares, never node labels (Hard Rule 6, G52). No value is set here: the applicant count, the applicant seed,
the ABRI window and the ASCM weights are required arguments (G102, G103).
"""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from financeos.credit.decisions import SEGMENTS, TECH_SHARED, CreditParams, CreditRealization, rank_cutoff
from financeos.engine.run import RunResult, ShockInput

ASCM_WEIGHT_TOL = 1e-12  # weights must sum to 1 within this tolerance (numerical)


def _ro(x: Any, dtype: Any = float) -> np.ndarray:
    a = np.array(x, dtype=dtype, copy=True)
    a.setflags(write=False)
    return a


def _bank_weights(total_assets: Any, is_bank: Any) -> tuple[np.ndarray, np.ndarray]:
    a = np.asarray(total_assets, dtype=float)
    b = np.asarray(is_bank, dtype=bool)
    if a.shape != b.shape or a.ndim != 1:
        raise ValueError("total_assets and is_bank need one value per node")
    if not b.any():
        raise ValueError("no sample bank")
    w = a[b]
    if not (np.all(np.isfinite(w)) and np.all(w > 0)):
        raise ValueError("sample-bank total assets must be finite and > 0")
    return w, np.flatnonzero(b)


# --- PC and DC ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PCResult:
    """PC (ADR-0042 pt 2): value = HHI over model sources; provider_shares[g] = asset share of provider g's
    adopters; in_house_share = asset share of in-house banks; adopter_share = 1 - in_house_share; n_sources =
    providers in use + in-house banks."""

    value: float
    provider_shares: tuple[float, ...]
    in_house_share: float
    adopter_share: float
    n_sources: int


def provider_concentration(total_assets: Any, is_bank: Any, provider: Any, providers: int) -> PCResult:
    """PC over the sample banks: provider[i] = provider index of an adopter (0..providers-1), -1 =
    in-house."""
    w, idx = _bank_weights(total_assets, is_bank)
    g = np.asarray(provider, dtype=int)[idx]
    if providers < 1 or np.any(g < -1) or np.any(g >= providers):
        raise ValueError("provider must be -1 (in-house) or in 0..providers-1")
    s = w / w.sum()
    prov = np.array([s[g == k].sum() for k in range(providers)])
    own = s[g == -1]
    value = float(np.sum(prov**2) + np.sum(own**2))
    return PCResult(value=value, provider_shares=tuple(float(x) for x in prov),
                    in_house_share=float(own.sum()),
                    adopter_share=float(prov.sum()), n_sources=int((prov > 0).sum() + own.size))


def pc_from_realization(realization: CreditRealization, total_assets: Any, is_bank: Any,
                        providers: int) -> PCResult:
    """PC of one run's technology assignment (`CreditShock.realization`)."""
    return provider_concentration(total_assets, is_bank, realization.provider, providers)


@dataclass(frozen=True)
class HHIResult:
    value: float
    shares: tuple[float, ...]


def data_concentration(bank_assets: Any, weights: Any) -> HHIResult:
    """DC (ADR-0042 pt 3) = sum_d s_d^2, s_d = sum_i a_i w_id / sum_i a_i. bank_assets: t = 0 total assets
    of the sample banks (CHF mn); weights[i, d] >= 0, rows summing to 1 (an explicit RQ1 / Passport
    assignment; the engine has none, G101)."""
    a = np.asarray(bank_assets, dtype=float)
    w = np.asarray(weights, dtype=float)
    if a.ndim != 1 or w.ndim != 2 or w.shape[0] != a.size or a.size < 1:
        raise ValueError("weights must be (banks, sources) with one row per bank")
    if not (np.all(np.isfinite(a)) and np.all(a > 0)):
        raise ValueError("bank assets must be finite and > 0")
    rows_ok = np.allclose(w.sum(axis=1), 1.0, rtol=0, atol=1e-12)
    if not (np.all(np.isfinite(w)) and np.all(w >= 0) and rows_ok):
        raise ValueError("weights must be >= 0 with rows summing to 1")
    s = a @ w / a.sum()
    return HHIResult(value=float(np.sum(s**2)), shares=tuple(float(x) for x in s))


# --- MC ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ApplicantSet:
    """Common synthetic applicant set (ADR-0042 pt 4). x[j] ~ N(0, 1) true riskiness; z[j] = +/-1 cyclical
    type; idio[i, j] = U_ij for every node i; common[g, j] = C_gj for every provider g. Drawn once from
    `seed` in the order x, z, U, C."""

    x: np.ndarray
    z: np.ndarray
    idio: np.ndarray
    common: np.ndarray
    seed: int

    @classmethod
    def draw(cls, m: int, n_nodes: int, providers: int, seed: int) -> ApplicantSet:
        if m < 2 or n_nodes < 1 or providers < 1:
            raise ValueError("need m >= 2 applicants, >= 1 node and >= 1 provider")
        if isinstance(seed, bool) or seed < 0:
            raise ValueError("seed must be a non-negative integer")
        rng = np.random.default_rng(seed)
        x = rng.standard_normal(m)
        z = np.where(rng.random(m) < 0.5, 1.0, -1.0)
        idio = rng.standard_normal((n_nodes, m))
        common = rng.standard_normal((providers, m))
        return cls(x=_ro(x), z=_ro(z), idio=_ro(idio), common=_ro(common), seed=int(seed))

    @property
    def m(self) -> int:
        return int(self.x.size)


def decisions(applicants: ApplicantSet, members: Any, *, sigma: Any, rho: Any, provider: Any, b: Any,
              theta: float, approval_share: float) -> np.ndarray:
    """Approve (True) / reject decisions of the member nodes (rows, in node order) on the applicant set.

    Per node i (arrays over all nodes; only members are read): xhat_j = x_j + sigma_i (sqrt(theta) b_i z_j +
    sqrt(1 - theta) (sqrt(rho_i) C_{g(i)j} + sqrt(1 - rho_i) U_ij)), approve xhat_j <= tau_i with tau_i the
    large-pool rank cut-off of spec 2.1 (`credit.decisions.rank_cutoff`). provider -1 (in-house) uses no C
    (rho 0).
    """
    idx = np.flatnonzero(np.asarray(members, dtype=bool))
    sig = np.asarray(sigma, dtype=float)[idx]
    r = np.asarray(rho, dtype=float)[idx]
    g = np.asarray(provider, dtype=int)[idx]
    bb = np.asarray(b, dtype=float)[idx]
    if not (0.0 <= theta < 1.0 and 0.0 < approval_share < 1.0):
        raise ValueError("theta must be in [0, 1) and the approval share in (0, 1)")
    if np.any(g >= applicants.common.shape[0]) or idx.max(initial=-1) >= applicants.idio.shape[0]:
        raise ValueError("the applicant set has too few providers or nodes for this run")
    if np.any((g < 0) & (r != 0.0)):
        raise ValueError("an in-house node (provider -1) must have rho 0")
    if not np.all(np.isfinite(bb)):
        raise ValueError("members need a finite model draw b")
    tilt = sig * math.sqrt(theta) * bb
    w = sig * math.sqrt(1.0 - theta)
    tau = rank_cutoff(tilt, w, approval_share)
    err = (np.sqrt(r)[:, None] * applicants.common[np.maximum(g, 0)]
           + np.sqrt(1.0 - r)[:, None] * applicants.idio[idx])
    xhat = applicants.x[None, :] + tilt[:, None] * applicants.z[None, :] + w[:, None] * err
    return np.asarray(xhat <= tau[:, None])


@dataclass(frozen=True)
class MCResult:
    """MC of one segment: value = mean pairwise phi correlation; minimum / maximum over pairs; n_pairs."""

    value: float
    minimum: float
    maximum: float
    n_pairs: int
    approval_share: float
    m: int


def decision_correlation(applicants: ApplicantSet, members: Any, *, sigma: Any, rho: Any, provider: Any,
                         b: Any,
                         theta: float, approval_share: float) -> MCResult:
    """MC (ADR-0042 pt 4): mean over pairs of member nodes of the Pearson correlation of their 0/1
    decisions."""
    d = decisions(applicants, members, sigma=sigma, rho=rho, provider=provider, b=b, theta=theta,
                  approval_share=approval_share).astype(float)
    if d.shape[0] < 2:
        raise ValueError("MC needs at least two sample banks")
    if np.any(d.std(axis=1) == 0):
        raise ValueError("a bank approves all or no applicants on this set: increase m")
    c = np.corrcoef(d)
    iu = np.triu_indices(d.shape[0], k=1)
    pairs = c[iu]
    return MCResult(value=float(pairs.mean()), minimum=float(pairs.min()), maximum=float(pairs.max()),
                    n_pairs=int(pairs.size), approval_share=float(approval_share), m=applicants.m)


def technology_arrays(realization: CreditRealization, params: CreditParams) -> tuple[np.ndarray, np.ndarray]:
    """(sigma_i, rho_i) per node of a realization: A = (sigma_A, rho_A), H and rest nodes = (sigma_H, 0)."""
    shared = np.array([t == TECH_SHARED for t in realization.technology])
    return np.where(shared, params.sigma_A, params.sigma_H), np.where(shared, params.rho_A, 0.0)


def mc_from_realization(realization: CreditRealization, params: CreditParams, applicants: ApplicantSet,
                        is_bank: Any) -> dict[str, MCResult]:
    """MC per segment (mortgage, corporate; never combined) for one run's technologies and model draws."""
    sigma, rho = technology_arrays(realization, params)
    return {seg: decision_correlation(applicants, is_bank, sigma=sigma, rho=rho,
                                      provider=realization.provider,
                                      b=realization.model_draw[:, j], theta=params.theta,
                                      approval_share=params.segment(seg).approval_share)
            for j, seg in enumerate(SEGMENTS)}


# --- ASCM --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ASCMResult:
    """ASCM (ADR-0042 pt 5): value = sum_c w_c component_c; components and weights always carried.
    Deliberately no float conversion: the composite is never shown as a bare score."""

    value: float
    components: Mapping[str, float | None]
    weights: Mapping[str, float]


def ascm(components: Mapping[str, float | None], weights: Mapping[str, float]) -> ASCMResult:
    """Weighted composite with caller-given weights (>= 0, sum 1; no default). Every weighted component must
    be defined; an undefined component (None, e.g. DC for engine cells, G101) is allowed only with weight
    0."""
    if not weights:
        raise ValueError("ASCM needs explicit weights (a sensitivity dimension; no default)")
    unknown = set(weights) - set(components)
    if unknown:
        raise ValueError(f"weights for unknown components {sorted(unknown)}")
    w = {k: float(v) for k, v in weights.items()}
    if any(not math.isfinite(v) or v < 0 for v in w.values()) or abs(sum(w.values()) - 1.0) > ASCM_WEIGHT_TOL:
        raise ValueError("ASCM weights must be >= 0 and sum to 1")
    value = 0.0
    for k, wk in w.items():
        c = components[k]
        if wk > 0:
            if c is None or not math.isfinite(c):
                raise ValueError(f"component {k!r} is undefined but has weight {wk}")
            value += wk * float(c)
    return ASCMResult(value=value, components=dict(components), weights=w)


# --- ABRI --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ABRIResult:
    """ABRI (ADR-0042 pt 6): value = asset_share x speed; asset_share = asset share of sample banks with a
    first reaction within the window; speed = their asset-weighted mean of 1 / (1 + delay) (NaN if none);
    onset = first step with a positive signal read (None if none); n_reacting = banks reacting within the
    window."""

    value: float
    asset_share: float
    speed: float
    onset: int | None
    n_reacting: int
    window: int


def abri_from_path(signal_read: Any, reacted: Any, total_assets: Any, is_bank: Any,
                   window: int) -> ABRIResult:
    """ABRI from the signal each step's readers saw (S_{t-1}, steps t = 1..T) and the reactions (T, nodes)."""
    if isinstance(window, bool) or not isinstance(window, int | np.integer) or window < 1:
        raise ValueError("window must be an integer >= 1 (steps; no source, G102)")
    sig = np.asarray(signal_read, dtype=float)
    r = np.asarray(reacted, dtype=bool)
    w, idx = _bank_weights(total_assets, is_bank)
    if sig.ndim != 1 or r.shape != (sig.size, np.asarray(is_bank).size):
        raise ValueError("reacted must be (steps, nodes) with one signal per step")
    pos = np.flatnonzero(sig > 0)
    if pos.size == 0:
        return ABRIResult(0.0, 0.0, float("nan"), None, 0, int(window))
    onset = int(pos[0])  # 0-based step index
    end = min(onset + int(window), sig.size)
    rb = r[onset:end][:, idx]
    hit = rb.any(axis=0)
    delay = np.argmax(rb, axis=0)
    total = w.sum()
    share = float(w[hit].sum() / total)
    value = float(np.sum(w[hit] / (1.0 + delay[hit])) / total)
    speed = value / share if share > 0 else float("nan")
    return ABRIResult(value=value, asset_share=share, speed=speed, onset=onset + 1, n_reacting=int(hit.sum()),
                      window=int(window))


def abri(result: RunResult, window: int) -> ABRIResult:
    """ABRI of one run: readings S_{t-1} = public_signal[t - 1], reactions `ai_reacted` (channel off: 0)."""
    return abri_from_path(result.public_signal[:-1], result.ai_reacted, result.initial_total_assets,
                          result.is_bank, window)


# --- per-run metrics for metrics.outcomes.run_cell ---------------------------------------------------------


def _credit(shock: ShockInput) -> tuple[CreditRealization, CreditParams]:
    z = getattr(shock, "realization", None)
    p = getattr(shock, "params", None)
    if not isinstance(z, CreditRealization) or not isinstance(p, CreditParams):
        raise ValueError("PC and MC need the credit layer's realization (credit.decisions.CreditShock)")
    return z, p


def index_metrics(*, applicants: ApplicantSet | None,
                  abri_window: int | None) -> dict[str, Callable[[RunResult, ShockInput], float]]:
    """Run metrics PC, MC_<segment> (if `applicants`) and ABRI (if `abri_window`) for
    `run_cell(extra=...)`."""

    def pc(r: RunResult, sh: ShockInput) -> float:
        z, p = _credit(sh)
        return pc_from_realization(z, r.initial_total_assets, r.is_bank, p.providers).value

    out: dict[str, Callable[[RunResult, ShockInput], float]] = {"PC": pc}
    if applicants is not None:
        def mc(seg: str) -> Callable[[RunResult, ShockInput], float]:
            def f(r: RunResult, sh: ShockInput) -> float:
                z, p = _credit(sh)
                return mc_from_realization(z, p, applicants, r.is_bank)[seg].value
            return f
        for seg in SEGMENTS:
            out[f"MC_{seg}"] = mc(seg)
    if abri_window is not None:
        out["ABRI"] = lambda r, sh: abri(r, abri_window).value
    return out
