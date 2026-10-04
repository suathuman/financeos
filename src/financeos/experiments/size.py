"""Size and power of the P2 test on engine nulls (G99, ADR-0047).

Units: L_sys CHF mn; rates are decimals. Null: the ADR-0007 neutral technology (accuracy_gain 0, rho_A 0),
where alpha has no effect run by run, so the alpha label of a seed is exchangeable. A pool of L_sys values
(one per registered seed and network) is run once; each replication gives every alpha its own seeds, drawn
without replacement from the pool, and applies `metrics.inference.p2_test` (and the full decision rule over
the draws).
"""

from __future__ import annotations

import multiprocessing as mp
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from financeos.config.schema import ModelConfig
from financeos.credit.decisions import CreditShock
from financeos.engine.run import run
from financeos.engine.state import SystemState
from financeos.metrics.inference import (
    DRAW_PREFIX,
    FWER,
    SUPPORT_SHARE,
    TIE_RTOL,
    cross_fit,
    halves,
    holm,
    p2_test,
)


class SizeCheckError(ValueError):
    """The null is not exact (alpha changed a run) or the settings are inconsistent."""


# --- the pool ----------------------------------------------------------------------------------------------

_POOL_CTX: list[Any] = []


def _pool_init(state: SystemState, networks: Mapping[str, np.ndarray], config: ModelConfig) -> None:
    _POOL_CTX[:] = [(state, networks, config)]


def _pool_chunk(seeds: Sequence[int]) -> np.ndarray:
    state, networks, config = _POOL_CTX[0]
    out = np.empty((len(seeds), len(networks)))
    for i, s in enumerate(seeds):
        shock = CreditShock.from_config(config)
        for k, x in enumerate(networks.values()):
            out[i, k] = run(config, state, x, shock, int(s)).l_sys
    return out


def check_neutral(
    config: ModelConfig,
    state: SystemState,
    network: np.ndarray,
    seeds: Sequence[int],
    alphas: Sequence[float],
) -> None:
    """Raise SizeCheckError unless every alpha gives bit-identical outcome vectors on these seeds
    (ADR-0007)."""
    import dataclasses

    if config.credit.gain != 0.0 or config.credit.rho_A != 0.0:
        raise SizeCheckError("the null needs accuracy_gain 0 and rho_A 0 (ADR-0007 neutral technology)")
    for s in seeds:
        ref = None
        for a in alphas:
            cfg = dataclasses.replace(config, adoption=dataclasses.replace(config.adoption, alpha=float(a)))
            o = run(cfg, state, network, CreditShock.from_config(cfg), int(s)).outcomes()
            if ref is None:
                ref = o
            elif o != ref:
                raise SizeCheckError(f"alpha {a} changed the run of seed {s}: the null is not exact")


def build_pool(
    config: ModelConfig,
    state: SystemState,
    networks: Mapping[str, np.ndarray],
    seeds: Sequence[int],
    *,
    workers: int,
) -> np.ndarray:
    """L_sys per (seed, network) at the config's alpha; shape (len(seeds), len(networks))."""
    chunks = [list(seeds[i::workers]) for i in range(workers)]
    if workers == 1:
        _pool_init(state, networks, config)
        parts = [_pool_chunk(c) for c in chunks]
    else:
        method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
        with ProcessPoolExecutor(
            workers,
            mp_context=mp.get_context(method),
            initializer=_pool_init,
            initargs=(state, networks, config),
        ) as ex:
            parts = list(ex.map(_pool_chunk, chunks))
    out = np.empty((len(seeds), len(networks)))
    for i in range(workers):
        out[i::workers] = parts[i]
    return out


# --- replications ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Setting:
    name: str
    n_seeds: int
    alphas: tuple[float, ...]
    replications: int
    planted: float = 0.0  # gap W(1) - W(planted_alpha) planted by lowering that alpha's losses (CHF mn)
    planted_alpha: float = 0.5
    networks: tuple[str, ...] | None = None  # None = every network of the pool
    method: str = "fixed"  # "fixed" = pre-registered p2_test; "reselect" / "single_split" = G99 proposals


def _largest_argmin(w: np.ndarray) -> np.ndarray:
    """Per column of w (alphas ascending x resamples): index of the largest alpha within the relative tie
    tolerance of the minimum (same rule as `metrics.inference.select_alpha`)."""
    tol = TIE_RTOL * np.maximum(1.0, np.max(np.abs(w), axis=0))
    mask = (w - np.min(w, axis=0)) <= tol
    return np.asarray(w.shape[0] - 1 - np.argmax(mask[::-1], axis=0))


def p2_test_single_split(losses: Mapping[float, Any], *, resamples: int, rng: np.random.Generator) -> float:
    """G99 PROPOSAL 2, not the pre-registered rule: alpha*_A chosen on half A only, T = W(1) - W(alpha*_A)
    on half B only (no cross-fitting average, so no dependence between two selected terms); one-sided paired
    bootstrap of the seed indices of B with the selection fixed (conditionally valid: half B is independent of
    the choice); p = (1 + #{T* - T >= T}) / (B + 1); alpha*_A = 1 gives T = 0 and p = 1."""
    alphas = tuple(sorted(float(a) for a in losses))
    arr = np.array([np.asarray(losses[a], dtype=float) for a in alphas])
    ia, ib = halves(arr.shape[1])
    one = alphas.index(1.0)
    sel = int(_largest_argmin(arr[:, ia].mean(axis=-1)[:, None])[0])
    if sel == one:
        return 1.0
    d = arr[one, ib] - arr[sel, ib]
    t = float(d.mean())
    t_star = d[rng.integers(0, ib.size, size=(resamples, ib.size))].mean(axis=-1)
    return (1.0 + float(np.sum(t_star - t >= t))) / (resamples + 1.0)


def p2_test_reselect(losses: Mapping[float, Any], *, resamples: int, rng: np.random.Generator) -> float:
    """G99 PROPOSAL, not the pre-registered rule: the ADR-0043 cross-fitted statistic T with a paired
    bootstrap that repeats both selections inside every resample (kappa 0); p = (1 + #{T* - T >= T}) /
    (B + 1)."""
    alphas = tuple(sorted(float(a) for a in losses))
    arr = np.array([np.asarray(losses[a], dtype=float) for a in alphas])
    t = cross_fit(losses).gap
    ia, ib = halves(arr.shape[1])
    h = ia.size
    ra = ia[rng.integers(0, h, size=(resamples, h))]
    rb = ib[rng.integers(0, h, size=(resamples, h))]
    wa = arr[:, ra].mean(axis=-1)  # (alphas, resamples)
    wb = arr[:, rb].mean(axis=-1)
    one = alphas.index(1.0)
    cols = np.arange(resamples)
    gap_b = wb[one] - wb[_largest_argmin(wa), cols]
    gap_a = wa[one] - wa[_largest_argmin(wb), cols]
    t_star = 0.5 * (gap_a + gap_b)
    return (1.0 + float(np.sum(t_star - t >= t))) / (resamples + 1.0)


_REP_CTX: list[Any] = []


def _rep_init(pools: Mapping[str, np.ndarray], names: tuple[str, ...]) -> None:
    _REP_CTX[:] = [(pools, names)]


def _replication(args: tuple[Setting, int, int, int]) -> dict[str, Any]:
    setting, rep, seed, resamples = args
    pools, names = _REP_CTX[0]
    nets = setting.networks or names
    cols = [names.index(k) for k in nets]
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(rep,)))
    first = next(iter(pools.values()))
    m = len(setting.alphas) * setting.n_seeds
    idx = rng.choice(first.shape[0], size=m, replace=False).reshape(len(setting.alphas), setting.n_seeds)
    pvals: dict[str, dict[str, float]] = {}
    for ci, (cell, pool) in enumerate(pools.items()):
        pvals[cell] = {}
        for k, col in zip(nets, cols, strict=True):
            losses = {a: pool[idx[i], col].copy() for i, a in enumerate(setting.alphas)}
            if setting.planted:
                losses[setting.planted_alpha] = losses[setting.planted_alpha] - setting.planted
            brng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(rep, ci, col, 1)))
            if setting.method == "reselect":
                pvals[cell][k] = p2_test_reselect(losses, resamples=resamples, rng=brng)
            elif setting.method == "single_split":
                pvals[cell][k] = p2_test_single_split(losses, resamples=resamples, rng=brng)
            else:
                pvals[cell][k] = p2_test(losses, kappa=0.0, resamples=resamples, rng=brng).p_value
    return {"rep": rep, "p": pvals}


def run_setting(
    setting: Setting,
    pools: Mapping[str, np.ndarray],
    names: tuple[str, ...],
    *,
    seed: int,
    resamples: int,
    workers: int,
) -> pd.DataFrame:
    """One row per replication x cell x network: p-value. Pools: cell name -> (pool seeds, networks)."""
    args = [(setting, r, seed, resamples) for r in range(setting.replications)]
    if workers == 1:
        _rep_init(pools, names)
        res = [_replication(a) for a in args]
    else:
        method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
        with ProcessPoolExecutor(
            workers, mp_context=mp.get_context(method), initializer=_rep_init, initargs=(pools, names)
        ) as ex:
            res = list(ex.map(_replication, args, chunksize=max(1, len(args) // (8 * workers))))
    return pd.DataFrame(
        [
            {"setting": setting.name, "rep": r["rep"], "cell": c, "network": k, "p_value": p}
            for r in res
            for c, d in r["p"].items()
            for k, p in d.items()
        ]
    )


def rates(p: pd.DataFrame) -> pd.DataFrame:
    """Per setting and cell: per-network rejection rate at FWER (pooled over networks and per network
    extremes),
    decision-level rate of the one-cell rule (>= 80% of the draws) and of the joint Holm family over all
    cells."""
    rows = []
    for (setting, cell), d in p.groupby(["setting", "cell"], sort=False):
        rej = d["p_value"] <= FWER
        by_net = rej.groupby(d["network"]).mean()
        draws = d[d["network"].str.startswith(DRAW_PREFIX)]
        n_reps = d["rep"].nunique()
        dec = draws.assign(r=draws["p_value"] <= FWER).groupby("rep")["r"].mean() >= SUPPORT_SHARE
        rate = float(rej.mean())
        rows.append(
            {
                "setting": setting,
                "cell": cell,
                "replications": n_reps,
                "tests": int(rej.size),
                "rejection_rate_per_network": rate,
                "mc_se_if_independent": float(np.sqrt(rate * (1 - rate) / n_reps)),
                "min_network_rate": float(by_net.min()),
                "argmin": str(by_net.idxmin()),
                "max_network_rate": float(by_net.max()),
                "argmax": str(by_net.idxmax()),
                "decision_rate_one_cell": float(dec.mean()) if len(dec) else float("nan"),
            }
        )
    for setting, d in p.groupby("setting", sort=False):
        cells = d["cell"].unique()
        if len(cells) < 2:
            continue
        draws = d[d["network"].str.startswith(DRAW_PREFIX)]
        supp = []
        for _, g in draws.groupby("rep"):
            share = {c: 0 for c in cells}
            nets = g["network"].unique()
            for _, h in g.groupby("network"):
                rej = holm(dict(zip(h["cell"], h["p_value"], strict=True)))
                for c, r in rej.items():
                    share[c] += int(r)
            supp.append(any(share[c] / len(nets) >= SUPPORT_SHARE for c in cells))
        rows.append(
            {
                "setting": setting,
                "cell": "+".join(cells),
                "replications": d["rep"].nunique(),
                "decision_rate_holm_family": float(np.mean(supp)),
            }
        )
    return pd.DataFrame(rows)


def timed(fn: Any, *a: Any, **k: Any) -> tuple[Any, float]:
    t0 = time.perf_counter()
    out = fn(*a, **k)
    return out, time.perf_counter() - t0
