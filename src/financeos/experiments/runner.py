"""Run the cells of an experiment config and write results/<run_id>/ (ADR-0045 pts 3-6).

Units: as the outcomes (CHF mn for losses, decimals for shares and dCredit, steps for TTF); runtimes in
seconds.

`execute(cfg, state, networks, ...)` runs every cell with `metrics.outcomes.run_cell` over the same seeds and
the same band (one band per network seed: every pair of cells is paired by construction, ADR-0041 pt 5), in
worker processes or inline; results do not depend on the worker count (each run is deterministic given config,
state, network and seed). Per cell it computes the summary rows (ADR-0041 statistics, band extremes with the
networks at the ends) right after the runs. `write_run` writes the tables, `runs.npz` and `manifest.json`. No
output carries a node label (G52, Hard Rule 6).
"""

from __future__ import annotations

import dataclasses
import functools
import json
import math
import os
import platform
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import multiprocessing as mp
import numpy as np
import pandas as pd

from financeos.config.experiment import ExperimentConfig, GridCell, RunSettings, expand_cells
from financeos.config.schema import ModelConfig, NetworkConfig
from financeos.credit.decisions import SEGMENTS
from financeos.engine.run import RunResult, ShockInput, band_for_config
from financeos.engine.state import SystemState
from financeos.metrics.indices import ApplicantSet, abri, mc_from_realization, pc_from_realization
from financeos.metrics.outcomes import (
    ANY_FAILURE,
    MEAN,
    BandEstimate,
    CellRuns,
    contrast,
    estimate,
    summarize_cell,
)
from financeos.provenance import REPO_ROOT, digest, git_hash

RESULTS_DIR = REPO_ROOT / "results"
EXTRA_MEANS = (
    "direct_credit_loss",
    "mtm_loss",
    "L_deadweight",
    "L_ext",
    "L_senior",
    "HPI",
    "PC",
    *(f"MC_{s}" for s in SEGMENTS),
)
PER_NETWORK = (
    ("L_sys", "mean"),
    ("L_sys", "VaR_0.99"),
    ("F_n", "mean"),
    (ANY_FAILURE, "mean"),
    ("dCredit", "mean"),
    ("HPI", "mean"),
)
BAND_FIELDS = (
    "min",
    "argmin",
    "max",
    "argmax",
    "ci_low",
    "ci_low_network",
    "ci_high",
    "ci_high_network",
    "undefined",
)
RunMetric = Callable[[RunResult, ShockInput], float]
# G52 / Hard Rule 6: with 1 or 2 failed sample banks, F_a is the failed banks' asset share and the deadweight
# cost is c_dw x their total assets (recoverable as L_sys - direct - mtm), so they would re-identify a
# bank from the public table. In a cell where any run has 0 < F_n < MIN_FAILED they are suppressed in every
# committed table (ADR-0045 pt 10); the raw runs.npz is not committed.
MIN_FAILED = 3
SUPPRESSED = ("F_a", "L_deadweight", "mtm_loss", "direct_credit_loss")
SUPPRESSED_NOTE = "suppressed (G52: fewer than 3 failed banks in some run)"
# ADR-0048 pt 5 / ADR-0050 pt 8: a cell whose shock contains the funding shock with a funding_drop that is not
# one of the sourced values of ADR-0044 (base and rows) carries this text in its `caveats` column (and in
# figure titles and report headers). Before ADR-0044 every such cell had the unsourced 0.20.
G114_LABEL = "funding_drop unsourced (G114)"
FUNDING_SHOCKS = ("liquidity", "combined")
SOURCED_FUNDING_DROPS = (0.06251448845, 0.07503162047, 0.2310682865)  # ADR-0044 pts 1, 3


def caveats_for(config: ModelConfig) -> str:
    """Caveat text of a cell (';'-joined): G114 when the funding shock acts with an unsourced funding_drop."""
    if config.shock.type not in FUNDING_SHOCKS:
        return ""
    sourced = any(math.isclose(config.shock.funding_drop, v, rel_tol=1e-9) for v in SOURCED_FUNDING_DROPS)
    return "" if sourced else G114_LABEL


class ExperimentError(ValueError):
    """The config cannot be run by the experiment CLI (missing experiment section, mixed bands, ...)."""


# --- inputs ------------------------------------------------------------------------------------------------


def marginals_key(network: NetworkConfig) -> tuple[str, str]:
    """(dict, key) of `data.build.BankBuild` holding the marginals of a network config
    (ADR-0018/0022/0023)."""
    m, ig = network.marginals, network.intragroup
    if ig == "parent_removed" and m in ("creditor_exact", "debtor_exact"):
        return "interbank", m
    if ig == "kept" and m == "creditor_exact":
        return "interbank_variants", "intragroup_kept"
    if ig == "kept" and m == "proportional":
        return "interbank", "proportional"
    if ig == "group_removed" and m == "creditor_exact":
        return "interbank_variants", "intragroup_group_removed"
    raise ExperimentError(f"no marginals for {m!r} with intragroup {ig!r}")


def load_state(model: ModelConfig) -> tuple[SystemState, dict[str, str]]:
    """t = 0 state of the committed 2025 bank table for the config's marginals, and the data
    hashes (bank-table
    digest and every input file's sha256) for the manifest."""
    from financeos.data.build import (
        DEFAULT_BANKS_DIR,
        DEFAULT_SNB_DIR,
        DEFAULT_SNB_LIST,
        build,
        table_digest,
    )
    from financeos.engine.state import build_state
    from financeos.network.reconstruct import maximum_entropy

    bb = build(DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, sample=model.bank_sample)
    where, key = marginals_key(model.network)
    source = getattr(bb, where)
    if key not in source:
        raise ExperimentError(f"marginals {key!r} could not be built from the 2025 data")
    m = source[key]
    state = build_state(bb.table, m, maximum_entropy(m.assets, m.liabilities))
    hashes = {"bank_table": table_digest(bb.table), **{f"input:{k}": v for k, v in sorted(bb.inputs.items())}}
    return state, hashes


def run_metrics(applicants: ApplicantSet, steps: int) -> dict[str, RunMetric]:
    """Per-run index metrics (ADR-0042): PC, MC per segment (on `applicants`; network-independent, so computed
    once per seed and reused for every network of the band), ABRI for every window w = 1..steps (G102)."""
    cache: dict[int, tuple[ShockInput, dict[str, float]]] = {}

    def _mc(sh: ShockInput, r: RunResult) -> dict[str, float]:
        hit = cache.get(id(sh))
        if hit is None or hit[0] is not sh:
            z, p = getattr(sh, "realization"), getattr(sh, "params")  # noqa: B009  (CreditShock)
            vals = {seg: res.value for seg, res in mc_from_realization(z, p, applicants, r.is_bank).items()}
            cache.clear()  # one shock (seed) at a time in run_cell
            cache[id(sh)] = (sh, vals)
            return vals
        return hit[1]

    def pc(r: RunResult, sh: ShockInput) -> float:
        z, p = getattr(sh, "realization"), getattr(sh, "params")  # noqa: B009
        return pc_from_realization(z, r.initial_total_assets, r.is_bank, p.providers).value

    out: dict[str, RunMetric] = {"PC": pc}
    for seg in SEGMENTS:
        out[f"MC_{seg}"] = (lambda s: lambda r, sh: _mc(sh, r)[s])(seg)
    for w in range(1, steps + 1):
        out[f"ABRI_w{w}"] = (lambda win: lambda r, sh: abri(r, win).value)(w)
    return out


# --- summaries ---------------------------------------------------------------------------------------------


def band_row(b: BandEstimate) -> dict[str, Any]:
    return {
        "min": b.minimum,
        "argmin": b.argmin,
        "max": b.maximum,
        "argmax": b.argmax,
        "ci_low": b.ci_low,
        "ci_low_network": b.ci_low_network,
        "ci_high": b.ci_high,
        "ci_high_network": b.ci_high_network,
        "undefined": ";".join(b.undefined),
    }


def few_failures(runs: CellRuns) -> bool:
    """True if some run of the cell has 0 < F_n < MIN_FAILED (G52 suppression rule)."""
    f = np.asarray(runs.values["F_n"])
    return bool(np.any((f > 0) & (f < MIN_FAILED)))


def summarize(
    runs: CellRuns, *, resamples: int, seed: int, steps: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Summary rows (outcome, statistic, band) and per-network rows of one cell (ADR-0041)."""
    s = summarize_cell(runs, resamples=resamples, seed=seed)
    bands: dict[tuple[str, str], BandEstimate] = {(o, "mean"): b for o, b in s.means.items()}
    bands |= {("L_sys", name): b for name, b in s.tails.items()}
    bands[(ANY_FAILURE, "mean")] = s.ttf.failure_share
    bands[("TTF", "mean_given_failure")] = s.ttf.ttf_given_failure
    extra = [*EXTRA_MEANS, *(f"ABRI_w{w}" for w in range(1, steps + 1))]
    for o in extra:
        if o in runs.values:
            bands[(o, "mean")] = estimate(runs, o, MEAN, resamples=resamples, seed=seed)
    rows = [
        {"outcome": o, "statistic": st, "n_seeds": runs.n_seeds, **band_row(b)}
        for (o, st), b in bands.items()
    ]
    if few_failures(runs):
        for r in rows:
            if r["outcome"] in SUPPRESSED:
                r |= {k: (float("nan") if k in ("min", "max", "ci_low", "ci_high") else "")
                      for k in BAND_FIELDS}
                r["undefined"] = SUPPRESSED_NOTE
    per_net = []
    for k in runs.networks:
        row: dict[str, Any] = {"network": k}
        for o, st in PER_NETWORK:
            e = bands[(o, st)].per_network[k]
            row[f"{o}|{st}"] = e.value
            if (o, st) == ("L_sys", "mean"):
                row |= {"L_sys|se": e.se, "L_sys|ci_low": e.ci_low, "L_sys|ci_high": e.ci_high}
        per_net.append(row)
    return rows, per_net


# --- execution ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CellOutput:
    index: int
    params: dict[str, Any]
    runs: CellRuns
    rows: list[dict[str, Any]]
    per_network: list[dict[str, Any]]
    run_seconds: float
    summary_seconds: float
    caveats: str = ""


def caveats_of(c: CellOutput) -> str:
    return c.caveats


@functools.cache
def load_coverage(sample: str = "2025_v1") -> Any:
    """IRB coverage and provision basis of the committed 2025 bank table (`credit.pdbias.IRBCoverage`), for
    runs with the PD-bias channel on (ADR-0054 pt 10). Same table as `load_state`."""
    from financeos.credit.pdbias import IRBCoverage
    from financeos.data.build import DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, build

    return IRBCoverage.from_table(build(DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST,
                                        sample=sample).table)


def coverage_for(config: ModelConfig) -> Any:
    """The coverage a run of `config` needs: None with the PD-bias channel off."""
    return load_coverage(config.bank_sample) if config.channels.pd_bias else None


@dataclass(frozen=True)
class _Context:
    state: SystemState
    networks: Mapping[str, np.ndarray]
    seeds: tuple[int, ...]
    applicants: ApplicantSet
    data_hashes: Mapping[str, str]
    resamples: int
    boot_seed: int


_CTX: list[_Context] = []


def _init(ctx: _Context) -> None:
    _CTX[:] = [ctx]


def _run_one(index: int, params: dict[str, Any], config: ModelConfig) -> CellOutput:
    from financeos.metrics.outcomes import run_cell

    ctx = _CTX[0]
    t0 = time.perf_counter()
    runs = run_cell(
        config,
        ctx.state,
        ctx.networks,
        ctx.seeds,
        extra=run_metrics(ctx.applicants, config.time.steps),
        data_hashes=ctx.data_hashes,
        irb=coverage_for(config),
    )
    t1 = time.perf_counter()
    rows, per_net = summarize(runs, resamples=ctx.resamples, seed=ctx.boot_seed, steps=config.time.steps)
    t2 = time.perf_counter()
    return CellOutput(
        index=index,
        params=dict(params),
        runs=runs,
        rows=rows,
        per_network=per_net,
        run_seconds=t1 - t0,
        summary_seconds=t2 - t1,
        caveats=caveats_for(config),
    )


def settings_of(cfg: ExperimentConfig) -> RunSettings:
    if cfg.settings is None:
        raise ExperimentError(
            "the config has no `experiment:` section (run_id, role, seeds, bootstrap, ...); ADR-0045 pt 3"
        )
    return cfg.settings


def check_one_band(cells: Sequence[GridCell]) -> None:
    """Every cell must use the same network section and the same seed count (one shared band, paired
    cells)."""
    nets = {c.config.network for c in cells}
    if len(nets) != 1:
        raise ExperimentError("cells differ in the network section: one band per run (ADR-0041 consequences)")
    if len({c.config.seeds for c in cells}) != 1:
        raise ExperimentError("cells differ in the seed count")


@dataclass(frozen=True)
class RunOutput:
    cells: tuple[CellOutput, ...]
    networks: Mapping[str, np.ndarray]
    seeds: tuple[int, ...]
    wall_seconds: float
    workers: int


def execute(
    cfg: ExperimentConfig,
    state: SystemState,
    *,
    data_hashes: Mapping[str, str],
    workers: int,
    cells: Sequence[GridCell] | None = None,
) -> RunOutput:
    """Run `cells` (default: the grid, crossed with the stress rows if any) of `cfg` on `state`; band from
    `experiment.network_seed`."""
    st = settings_of(cfg)
    cells = list(expand_cells(cfg) if cells is None else cells)
    if not cells:
        raise ExperimentError("no cells to run")
    check_one_band(cells)
    if workers < 1:
        raise ExperimentError("workers must be >= 1")
    model = cells[0].config
    if any(c.config.channels.pd_bias for c in cells):
        load_coverage(model.bank_sample)  # built once before the workers fork
    networks = band_for_config(model, state, st.network_seed)
    seeds = st.seeds(model.seeds)
    providers = max(c.config.credit.providers for c in cells)
    applicants = ApplicantSet.draw(st.mc_applicants.m, state.n, providers, seed=st.mc_applicants.seed)
    ctx = _Context(
        state=state,
        networks=networks,
        seeds=seeds,
        applicants=applicants,
        data_hashes=dict(data_hashes),
        resamples=st.bootstrap.resamples,
        boot_seed=st.bootstrap.seed,
    )
    t0 = time.perf_counter()
    if workers == 1:
        _init(ctx)
        outs = [_run_one(c.index, c.params, c.config) for c in cells]
    else:
        method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
        with ProcessPoolExecutor(
            max_workers=workers, mp_context=mp.get_context(method), initializer=_init, initargs=(ctx,)
        ) as pool:
            futs = [pool.submit(_run_one, c.index, c.params, c.config) for c in cells]
            outs = [f.result() for f in futs]
    wall = time.perf_counter() - t0
    return RunOutput(
        cells=tuple(sorted(outs, key=lambda o: o.index)),
        networks=networks,
        seeds=seeds,
        wall_seconds=wall,
        workers=workers,
    )


# --- tables ------------------------------------------------------------------------------------------------


def _label_cols(st: RunSettings, c: CellOutput) -> dict[str, str]:
    return {"label": st.label, "unsourced": ";".join(st.unsourced), "caveats": c.caveats}


def cells_table(out: RunOutput, st: RunSettings) -> pd.DataFrame:
    rows = []
    for c in out.cells:
        n = c.runs.n_seeds * len(c.runs.networks)
        rows.append(
            {
                "cell_index": c.index,
                **c.params,
                **_label_cols(st, c),
                "runs": n,
                "run_seconds": c.run_seconds,
                "summary_seconds": c.summary_seconds,
                "seconds_per_run": c.run_seconds / n,
            }
        )
    return pd.DataFrame(rows)


def summary_table(out: RunOutput, st: RunSettings) -> pd.DataFrame:
    return pd.DataFrame(
        [{"cell_index": c.index, **r, **_label_cols(st, c)} for c in out.cells for r in c.rows]
    )


def per_network_table(out: RunOutput, st: RunSettings) -> pd.DataFrame:
    return pd.DataFrame(
        [{"cell_index": c.index, **r, **_label_cols(st, c)} for c in out.cells for r in c.per_network]
    )


def contrasts_table(
    out: RunOutput,
    st: RunSettings,
    *,
    key: str = "rho_A",
    reference: float = 0.0,
    outcomes: Sequence[str] = ("L_sys", "F_n"),
) -> pd.DataFrame:
    """Paired mean contrasts of every cell against the cell with `key` = `reference` and
    every other grid value
    equal (DeltaL for L_sys, spec 8), band per network. Empty if the grid has no such reference."""
    index: dict[tuple[Any, ...], CellOutput] = {}
    for c in out.cells:
        if key in c.params and c.params[key] == reference:
            index[tuple((k, v) for k, v in c.params.items() if k != key)] = c
    rows = []
    for c in out.cells:
        if key not in c.params or c.params[key] == reference:
            continue
        ref = index.get(tuple((k, v) for k, v in c.params.items() if k != key))
        if ref is None:
            continue
        for o in outcomes:
            b = contrast(c.runs, ref.runs, o, MEAN, resamples=st.bootstrap.resamples, seed=st.bootstrap.seed)
            rows.append(
                {
                    "cell_index": c.index,
                    "reference_index": ref.index,
                    "outcome": o,
                    "statistic": f"mean - mean[{key}={reference}]",
                    **band_row(b),
                    **_label_cols(st, c),
                }
            )
    return pd.DataFrame(rows)


# --- manifest ----------------------------------------------------------------------------------------------


def usable_cpus() -> int:
    """CPUs this process may run on (`os.sched_getaffinity` exists on Linux only)."""
    affinity = getattr(os, "sched_getaffinity", None)
    return len(affinity(0)) if affinity is not None else os.cpu_count() or 1


def machine_info(workers: int) -> dict[str, Any]:
    cpu = ""
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        cpu = platform.processor()
    mem = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                mem = int(line.split()[1]) // 1024
                break
    except OSError:
        pass
    usable = usable_cpus()
    import scipy

    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_model": cpu,
        "cpu_count": os.cpu_count(),
        "cpus_usable": usable,
        "memory_mb": mem,
        "workers": workers,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "pandas": pd.__version__,
    }


def sha256_file(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_runs_npz(out: RunOutput, path: Path) -> None:
    """Every run's outcome vector: key '<cell_index>/<outcome>' -> (seeds, networks) array. Not in git."""
    arrays = {f"{c.index:05d}/{k}": np.asarray(v) for c in out.cells for k, v in c.runs.values.items()}
    arrays["seeds"] = np.asarray(out.seeds)
    arrays["networks"] = np.asarray(list(out.networks))
    np.savez_compressed(path, **arrays)  # type: ignore[arg-type]


def config_files(cfg: ExperimentConfig) -> list[dict[str, str]]:
    return [
        {
            "path": str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p),
            "sha256": sha256_file(p),
        }
        for p in cfg.chain
    ]


def manifest(
    cfg: ExperimentConfig,
    out: RunOutput,
    *,
    state_digest: str,
    data_hashes: Mapping[str, str],
    files: Mapping[str, Path],
    command: str,
    started: str,
) -> dict[str, Any]:
    st = settings_of(cfg)
    first = out.cells[0].runs
    run_s = [c.run_seconds for c in out.cells]
    n_runs = sum(c.runs.n_seeds * len(c.runs.networks) for c in out.cells)
    return {
        "run_id": st.run_id,
        "role": st.role,
        "label": st.label,
        "unsourced": list(st.unsourced),
        "spec": "docs/01_SCIENCE_SPEC.md sections 7, 8, 12; ADR-0041, ADR-0042, ADR-0045",
        "git": git_hash(),
        "started_utc": started,
        "command": command,
        "config_files": config_files(cfg),
        "config": cfg.raw,
        "grid": {k: list(v) for k, v in cfg.grid.items()},
        "n_cells": len(out.cells),
        "n_runs": n_runs,
        "seeds": list(out.seeds),
        "network_seed": st.network_seed,
        "networks": dict(first.network_digests),
        "state_sha256": first.state_digest,
        "data": dict(data_hashes),
        "bootstrap": dataclasses.asdict(st.bootstrap),
        "mc_applicants": dataclasses.asdict(st.mc_applicants),
        "abri_windows": list(range(1, cfg.model.time.steps + 1)),
        "pilot_p2_resamples": 9999,
        "runtime": {
            "wall_seconds": out.wall_seconds,
            "sum_cell_run_seconds": float(sum(run_s)),
            "sum_cell_summary_seconds": float(sum(c.summary_seconds for c in out.cells)),
            "mean_seconds_per_run": float(sum(run_s)) / n_runs,
            "parallel_efficiency": float(sum(run_s) + sum(c.summary_seconds for c in out.cells))
            / (out.wall_seconds * out.workers),
        },
        "machine": machine_info(out.workers),
        "files": {name: {"sha256": sha256_file(p), "bytes": p.stat().st_size} for name, p in files.items()},
        "not_in_git": ["runs.npz"],
        "reproduce": f"uv run {command}",
    }


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")


def network_digest(networks: Mapping[str, np.ndarray]) -> str:
    return digest(*(np.asarray(networks[k], float) for k in networks))
