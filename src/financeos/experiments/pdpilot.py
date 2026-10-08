"""Exploratory pilot of the PD-bias channel (spec 2.2.10, docs/06_PRODUCTS.md section 7, ADR-0056).

Units: CHF mn for RG, TS, HS, Req and L_sys; decimals for shares, PC and CR; steps for the detection lag.
`execute(cfg, workers)` runs every cell of every variant of an experiment config (variants = the channel's
rows, each with its own sweep over alpha x providers x theta) with `metrics.outcomes.run_cell` over the same
seeds and the same network band (cells paired by construction, ADR-0041 pt 5) and writes the raw seeds x
networks arrays to results/<run_id>/runs.npz (git-ignored). `report(run_dir, out_dir)` turns them into the
Q1-Q3 tables and figures of docs/06_PRODUCTS.md section 7 with a manifest (git hash, config sha256, seeds,
network digests, data hashes). Group aggregates with fewer than 3 banks behind them are suppressed (G52,
ADR-0054 pt 7); no output carries a bank label. Exploratory: pilot seeds, never a P2 decision or a
confirmatory claim."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import multiprocessing as mp
import platform
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from financeos.config.experiment import ExperimentConfig, GridCell, expand_variant
from financeos.config.schema import ModelConfig
from financeos.engine.run import (
    PD_BASE,
    PD_OUTCOMES,
    PD_REQUIREMENT,
    PD_SHARED,
    RunResult,
    ShockInput,
    band_for_config,
)
from financeos.experiments.report import md_table
from financeos.metrics.indices import pc_from_realization
from financeos.metrics.inference import DRAW_PREFIX
from financeos.metrics.outcomes import (
    MEAN,
    BandEstimate,
    CellRuns,
    contrast,
    estimate,
    suppressed_outcomes,
    var,
)
from financeos.provenance import digest, git_hash

EXISTING = (
    "L_sys",
    "F_n",
    "F_a",
    "F_solvency",
    "F_liquidity",
    "direct_credit_loss",
    "mtm_loss",
    "LiqShort",
    "dCredit",
    "HPI",
    "TTF",
    "clearing_shortfall",
    "L_deadweight",
)
SHARE_RULE = 0.8  # spec 9 / ADR-0052 pt 14: share of ensemble networks
CI_LEVEL = 0.95
MAIN, OFF, TRUE_VIEW = "main", "off_check", "trigger_true"
REF_NONE, REF_PARTIAL, REF_CONSTANT = "reference_none", "reference_partial", "reference_constant"
FLOOR_LABEL = "floors not applied (SA-BIZ weights null, G127): upper bound of the capital released"
CAVEAT = (
    "Exploratory pilot (pilot seeds; never a P2 decision). rho_A and theta are latent mechanism parameters, "
    "not measurements of Swiss banks (Hard Rule 3). Main specification: reported data, reported trigger, no "
    "capital response: it changes no existing loss by construction; loss effects come from the rows "
    "(true-view trigger; capital response with reference_data, floors not applied, G127). IRB coverage from "
    "verified Pillar 3 values only (3 IRB banks, missing -> standardised); provisions use off (every bank "
    "`incurred`, G127); limits use off (G122); pool-level PDs (G121, G128)."
)


# --- execution ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PDCell:
    index: int
    variant: str
    params: dict[str, Any]
    runs: CellRuns
    seconds: float


DIAG_KEYS = frozenset({("pd_bias", "mortgage_floor"), ("pd_bias", "output_floor"),
                       ("pd_bias", "output_floor_default"), ("pd_bias", "requirement_view"),
                       ("pd_bias", "requirement_numerator"), ("pd_bias", "corporate_floor")})


# outcomes a diagnostic cell stores: the regulatory measure, the shared counts and the requirement view; every
# other outcome (losses, PC, the economic measure) is the parent's by construction (ADR-0060 pt 10)
DIAG_OUTCOMES = (*PD_BASE, *PD_SHARED, *PD_REQUIREMENT)


def _leaf_diff(a: Any, b: Any, path: tuple[str, ...] = ()) -> set[tuple[str, ...]]:
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        out: set[tuple[str, ...]] = set()
        for k in set(a) | set(b):
            out |= _leaf_diff(a.get(k), b.get(k), (*path, str(k)))
        return out
    return set() if a == b else {path}


def cells_of(cfg: ExperimentConfig) -> list[tuple[str, GridCell]]:
    """(variant name, cell) for every variant that runs (no `diagnostic_of`), in config order."""
    out = []
    for v in cfg.variants:
        if v.diagnostic_of is None:
            out += [(v.name, c) for c in expand_variant(cfg, v)]
    if not out:
        raise ValueError("the PD pilot config needs variants with sweeps")
    nets = {c.config.network for _, c in out}
    if len(nets) != 1 or len({c.config.seeds for _, c in out}) != 1:
        raise ValueError("every cell must share the network section and the seed count (paired cells)")
    return out


def diagnostics_of(cfg: ExperimentConfig) -> dict[str, list[Any]]:
    """parent variant -> its diagnostic variants (ADR-0060 pt 10). A diagnostic variant may differ from its
    parent only in DIAG_KEYS and must have the same sweep; every parent cell must be a main view (reported
    data, reported trigger, no capital response, channel on), so the state is untouched and the loss path is
    the parent's."""
    from financeos.credit.pdbias import PDBiasParams

    out: dict[str, list[Any]] = {}
    by = {v.name: v for v in cfg.variants}
    for v in cfg.variants:
        if v.diagnostic_of is None:
            continue
        parent = by[v.diagnostic_of]
        extra = _leaf_diff(v.raw, parent.raw) - DIAG_KEYS
        if extra:
            allowed = sorted(".".join(x) for x in DIAG_KEYS)
            raise ValueError(f"diagnostic variant {v.name!r} differs from {parent.name!r} in "
                             f"{sorted('.'.join(x) for x in extra)}: only {allowed}")
        if v.sweep != parent.sweep:
            raise ValueError(f"diagnostic variant {v.name!r} needs the sweep of {parent.name!r}")
        for c in expand_variant(cfg, parent):
            pc = c.config
            if not pc.channels.pd_bias or not PDBiasParams.from_config(pc, 0.08).main_view:
                raise ValueError(f"diagnostic variant {v.name!r}: parent {parent.name!r} is not a main view "
                                 "(reported data, reported trigger, no capital response, channel on)")
        out.setdefault(parent.name, []).append(v)
    return out


_CTX: list[Any] = []


def _init(ctx: tuple[Any, ...]) -> None:
    _CTX[:] = [ctx]


def _pc_metric(r: RunResult, shock: ShockInput) -> float:
    z = shock.realization  # type: ignore[attr-defined]
    return pc_from_realization(z, r.initial_total_assets, r.is_bank, shock.params.providers).value  # type: ignore[attr-defined]


def run_cell_diagnostics(config: ModelConfig, diag_configs: Sequence[ModelConfig], state: Any,
                         networks: Mapping[str, Any], seeds: Sequence[int], *, irb: Any,
                         data_hashes: Mapping[str, str] | None = None) -> tuple[CellRuns, list[CellRuns]]:
    """One parent cell (a main view) run over every seed and network, plus the PD outcomes of each diagnostic
    configuration computed from the same runs (`RunResult.pd_outcomes(views=...)`; ADR-0060 pt 10). A
    diagnostic cell stores DIAG_OUTCOMES only: every other outcome is the parent's, by construction."""
    from financeos.credit.pdbias import PDBiasParams, capital_views
    from financeos.engine.run import run, with_network
    from financeos.metrics.outcomes import CreditShock, outcome_vector

    names = tuple(networks)
    rows: list[list[dict[str, float]]] = []
    drows: list[list[list[dict[str, float]]]] = [[] for _ in diag_configs]
    digests: dict[str, str] = {}
    state_digest: str | None = None
    system_assets = float("nan")
    s0 = with_network(state, networks[names[0]])
    for seed in seeds:
        shock = CreditShock.from_config(config)
        row: list[dict[str, float]] = []
        drow: list[list[dict[str, float]]] = [[] for _ in diag_configs]
        dviews = None
        for name in names:
            r = run(config, state, networks[name], shock, seed, data_hashes=data_hashes, irb=irb)
            vec = outcome_vector(r)
            vec["PC"] = float(_pc_metric(r, shock))
            row.append(vec)
            if dviews is None:  # t = 0 quantities: the same for every network of the seed
                assert r.pd_bias is not None and shock.realization is not None
                dviews = [capital_views(PDBiasParams.from_config(dc, r.pd_bias.f_e), shock.params,
                                        shock.realization, s0, irb, seed) for dc in diag_configs]
            for k, v in enumerate(dviews):
                o = r.pd_outcomes(views=v)
                drow[k].append({key: o[key] for key in DIAG_OUTCOMES})
            digests.setdefault(name, r.manifest["inputs"]["network_sha256"])
            state_digest = r.manifest["inputs"]["state_sha256"]
            system_assets = float(np.sum(r.initial_total_assets))
        rows.append(row)
        for k in range(len(diag_configs)):
            drows[k].append(drow[k])

    def cell(rs: list[list[dict[str, float]]]) -> CellRuns:
        keys = list(rs[0][0])
        values = {key: np.array([[x[key] for x in rs[i]] for i in range(len(seeds))]) for key in keys}
        return CellRuns(seeds=tuple(seeds), networks=names, values=values, system_assets=system_assets,
                        network_digests=dict(digests), state_digest=state_digest)

    return cell(rows), [cell(d) for d in drows]


def _run_one(index: int, variant: str, params: dict[str, Any], config: ModelConfig,
             diags: Sequence[tuple[int, str, ModelConfig]] = ()) -> list[PDCell]:
    from financeos.metrics.outcomes import run_cell

    state, networks, seeds, coverage, hashes = _CTX[0]
    t0 = time.perf_counter()
    if diags:
        main, dcells = run_cell_diagnostics(config, [d[2] for d in diags], state, networks, seeds,
                                            irb=coverage, data_hashes=hashes)
        sec = time.perf_counter() - t0
        out = [PDCell(index=index, variant=variant, params=dict(params), runs=main, seconds=sec)]
        out += [PDCell(index=i, variant=v, params=dict(params), runs=c, seconds=0.0)
                for (i, v, _), c in zip(diags, dcells, strict=True)]
        return out
    runs = run_cell(
        config,
        state,
        networks,
        seeds,
        extra={"PC": _pc_metric},
        data_hashes=hashes,
        irb=coverage if config.channels.pd_bias else None,
    )
    return [PDCell(index=index, variant=variant, params=dict(params), runs=runs,
                   seconds=time.perf_counter() - t0)]


def execute(
    cfg: ExperimentConfig, *, workers: int
) -> tuple[list[PDCell], Mapping[str, np.ndarray], tuple[int, ...], float, dict[str, str]]:
    """Run every cell (diagnostic variants from their parents' runs); returns (cells, networks, seeds, wall
    seconds, data hashes)."""
    from financeos.experiments.runner import load_coverage, load_state

    st = cfg.settings
    if st is None:
        raise ValueError("the config has no `experiment:` section")
    todo = cells_of(cfg)
    diag = diagnostics_of(cfg)
    n_full = len(todo)
    jobs: list[tuple[int, str, dict[str, Any], ModelConfig, list[tuple[int, str, ModelConfig]]]] = []
    nxt = n_full
    for i, (v, c) in enumerate(todo):
        ds = []
        for dv in diag.get(v, []):
            dc = next(g for g in expand_variant(cfg, dv) if g.params == c.params)
            ds.append((nxt, dv.name, dc.config))
            nxt += 1
        jobs.append((i, v, c.params, c.config, ds))
    model = todo[0][1].config
    state, hashes = load_state(model)
    coverage = load_coverage(model.bank_sample)
    networks = band_for_config(model, state, st.network_seed)
    seeds = st.seeds(model.seeds)
    ctx = (state, networks, seeds, coverage, hashes)
    t0 = time.perf_counter()
    if workers == 1:
        _init(ctx)
        out = [c for j in jobs for c in _run_one(*j)]
    else:
        method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
        with ProcessPoolExecutor(
            max_workers=workers, mp_context=mp.get_context(method), initializer=_init, initargs=(ctx,)
        ) as pool:
            futs = [pool.submit(_run_one, *j) for j in jobs]
            out = [c for f in futs for c in f.result()]
    return sorted(out, key=lambda c: c.index), networks, seeds, time.perf_counter() - t0, dict(hashes)


def write_raw(
    run_dir: Path,
    cfg: ExperimentConfig,
    config_path: Path,
    cells: Sequence[PDCell],
    networks: Mapping[str, np.ndarray],
    seeds: Sequence[int],
    wall: float,
    workers: int,
    hashes: Mapping[str, str],
    git: str,
    started: str,
) -> dict[str, Any]:
    """results/<run_id>/: runs.npz (raw, git-ignored), cells.json, manifest.json."""
    run_dir.mkdir(parents=True, exist_ok=True)
    arrays = {f"{c.index}|{k}": v for c in cells for k, v in c.runs.values.items()}
    np.savez_compressed(run_dir / "runs.npz", **arrays)  # type: ignore[arg-type]
    meta = [
        {
            "index": c.index,
            "variant": c.variant,
            "diagnostic_of": next(x for x in cfg.variants if x.name == c.variant).diagnostic_of,
            "params": c.params,
            "seconds": c.seconds,
            "config": dataclasses.asdict(_config_of(cfg, c)),
        }
        for c in cells
    ]
    (run_dir / "cells.json").write_text(json.dumps(meta, indent=1, sort_keys=True, default=str) + "\n")
    st = cfg.settings
    assert st is not None
    manifest = {
        "run_id": st.run_id,
        "role": st.role,
        "label": st.label,
        "module": "financeos.experiments.pdpilot",
        "spec": "docs/01_SCIENCE_SPEC.md 2.2.10, 8.1; docs/06_PRODUCTS.md section 7; ADR-0052, ADR-0054, "
        "ADR-0056",
        "git": git,
        "started": started,
        "config": str(config_path.name),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "config_chain_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in cfg.chain},
        "seeds": {"start": seeds[0], "count": len(seeds)},
        "network_seed": st.network_seed,
        "networks": {k: digest(np.asarray(v, float)) for k, v in networks.items()},
        "bootstrap": {"resamples": st.bootstrap.resamples, "seed": st.bootstrap.seed},
        "data": dict(hashes),
        "cells": len(cells),
        "runs": sum(c.runs.n_seeds * len(c.runs.networks) for c in cells),
        "wall_seconds": wall,
        "workers": workers,
        "platform": f"{platform.system()}-{platform.machine()}",
        "python": platform.python_version(),
        "numpy": np.__version__,
        "runs_npz_sha256": hashlib.sha256((run_dir / "runs.npz").read_bytes()).hexdigest(),
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


def _config_of(cfg: ExperimentConfig, c: PDCell) -> ModelConfig:
    v = next(x for x in cfg.variants if x.name == c.variant)
    return next(g.config for g in expand_variant(cfg, v) if g.params == c.params)


def load_raw(run_dir: Path) -> tuple[list[dict[str, Any]], dict[int, CellRuns], dict[str, Any]]:
    meta = json.loads((run_dir / "cells.json").read_text())
    manifest = json.loads((run_dir / "manifest.json").read_text())
    raw = np.load(run_dir / "runs.npz")
    vals: dict[int, dict[str, np.ndarray]] = {}
    for key in raw.files:
        i, name = key.split("|", 1)
        vals.setdefault(int(i), {})[name] = raw[key]
    nets = tuple(manifest["networks"])
    seeds = tuple(range(manifest["seeds"]["start"], manifest["seeds"]["start"] + manifest["seeds"]["count"]))
    cells = {
        i: CellRuns(
            seeds=seeds,
            networks=nets,
            values=v,
            system_assets=1.0,
            network_digests=manifest["networks"],
            state_digest="pilot",
        )
        for i, v in vals.items()
    }
    return meta, cells, manifest


# --- report helpers ----------------------------------------------------------------------------------------


def _key(m: Mapping[str, Any]) -> tuple[str, float, float, int]:
    p = m["params"]
    return m["variant"], float(p["theta"]), float(p["alpha"]), int(p["providers"])


def _fmt(x: float, nd: int = 1) -> str:
    if not math.isfinite(x):
        return "n/a"
    if abs(x) >= 1e5 or (0 < abs(x) < 1e-3):
        return f"{x:.3g}"
    return f"{x:,.{nd}f}".replace(",", "'")


def _band(b: BandEstimate, nd: int = 1) -> str:
    if b.minimum == b.maximum:
        core = _fmt(b.minimum, nd)
    else:
        core = f"{_fmt(b.minimum, nd)} .. {_fmt(b.maximum, nd)}"
    return f"{core} [{_fmt(b.ci_low, nd)}, {_fmt(b.ci_high, nd)}]"


def _ratio_band(cell: CellRuns, num: str, den: str, *, complement: bool = False) -> str:
    """Per network: sum over seeds of num / sum of den; band = min .. max over networks ('n/a' if den = 0)."""
    vals = []
    for k in cell.networks:
        d = float(cell.column(den, k).sum())
        if d > 0:
            r = float(cell.column(num, k).sum()) / d
            vals.append(1.0 - r if complement else r)
    if not vals:
        return "n/a"
    lo, hi = min(vals), max(vals)
    return _fmt(lo, 3) if lo == hi else f"{_fmt(lo, 3)} .. {_fmt(hi, 3)}"


def _lag_band(cell: CellRuns) -> str:
    vals = []
    for k in cell.networks:
        n = float(cell.column("DL_true_breaches", k).sum() - cell.column("DL_never_reported", k).sum())
        if n > 0:
            vals.append(float(cell.column("DL_lag_sum", k).sum()) / n)
    if not vals:
        return "n/a"
    return _fmt(min(vals), 2) if min(vals) == max(vals) else f"{_fmt(min(vals), 2)} .. {_fmt(max(vals), 2)}"


def _rule_holds(b: BandEstimate) -> tuple[bool, float]:
    """ADR-0052 pt 14: lower CI bound > 0 in at least 80% of the ensemble networks (benchmarks not
    counted)."""
    draws = [k for k in b.per_network if k.startswith(DRAW_PREFIX)]
    share = sum(1 for k in draws if b.per_network[k].ci_low > 0) / len(draws)
    return share >= SHARE_RULE, share


def _pc(cell: CellRuns) -> float:
    pc = cell.values["PC"]
    if not np.allclose(pc, pc.flat[0], rtol=1e-9, atol=0.0):  # networks share the marginals (rtol 1e-9)
        raise ValueError("PC varies within a cell (assignment by_size is deterministic)")
    return float(pc.flat[0])


# --- report ------------------------------------------------------------------------------------------------


def report(run_dir: Path, out_dir: Path, *, resamples: int, seed: int) -> dict[str, Any]:
    """Q1-Q3 tables, figures and report.md in out_dir (docs/results/<run_id>/)."""
    meta, cells, manifest = load_raw(run_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = {_key(m): m["index"] for m in meta}
    variants = sorted({k[0] for k in idx})
    thetas = sorted({k[1] for k in idx})
    alphas = sorted({k[2] for k in idx})
    provs = sorted({k[3] for k in idx})

    def cell(v: str, th: float, a: float, g: int) -> CellRuns | None:
        i = idx.get((v, th, a, g))
        return None if i is None else cells[i]

    lines = [
        f"# PD-bias exploratory pilot `{manifest['run_id']}` (generated, do not edit)",
        "",
        f"Generated by `python -m financeos.experiments pd-pilot report` from the raw arrays of git "
        f"`{manifest['git']}` (config `{manifest['config']}`, sha256 `{manifest['config_sha256'][:16]}`); "
        f"{manifest['runs']:,} runs, {manifest['cells']} cells, seeds {manifest['seeds']['start']} + "
        f"{manifest['seeds']['count']}, network band of {len(manifest['networks'])} networks (seed "
        f"{manifest['network_seed']}), bootstrap {resamples} resamples (seed {seed}), wall "
        f"{manifest['wall_seconds']:.0f} s on {manifest['workers']} workers. Design: ADR-0056.",
        "",
        f"**Caveat.** {CAVEAT}",
        "",
        "Band = min .. max over the networks of the per-network statistic over seeds, [extreme CI bounds] "
        "(ADR-0041); never a mean over networks. CHF mn unless stated.",
        "",
    ]
    checks = _checks(idx, cells, variants, thetas)
    lines += ["## 0. Stated in advance (ADR-0056 pt 9) and checked", ""] + checks + [""]
    tables: dict[str, pd.DataFrame] = {}

    # --- Q1 ---
    q1_rows, dl_rows = [], []
    for th in thetas:
        for g in provs:
            for a in alphas:
                c = cell(MAIN, th, a, g)
                if c is None:
                    continue
                sup = suppressed_outcomes(c)

                def est(o: str, stat: Any, c: CellRuns = c, sup: dict[str, str] = sup) -> str:
                    if o in sup:
                        return "suppressed (G52)"
                    count = {"RG_A": "n_irb_A", "RG_H": "n_irb_H"}.get(o)
                    if count is not None and np.all(c.values[count] == 0):
                        return "no IRB bank in the group"
                    return _band(estimate(c, o, stat, resamples=resamples, seed=seed))

                q1_rows.append(
                    {
                        "theta": th,
                        "providers": g,
                        "alpha": a,
                        "PC": round(_pc(c), 4),
                        "RG mean": est("RG", MEAN),
                        "RG p95": est("RG", var(0.95)),
                        "RG p99": est("RG", var(0.99)),
                        "RG share mean": (
                            "suppressed (G52)"
                            if "RG_share" in sup
                            else _band(estimate(c, "RG_share", MEAN, resamples=resamples, seed=seed), 4)
                        ),
                        "TS_rep(0) mean": est("TS_rep_0", MEAN),
                        "TS_true(0) mean": est("TS_true_0", MEAN),
                        "TS_rep(T) mean": est("TS_rep_T", MEAN),
                        "TS_true(T) mean": est("TS_true_T", MEAN),
                        "TS_true(T) p99": est("TS_true_T", var(0.99)),
                        "HS mean": est("HS", MEAN),
                        "HS p95": est("HS", var(0.95)),
                        "HS p99": est("HS", var(0.99)),
                        "CR": "suppressed (G52)"
                        if "Req_uncovered" in sup
                        else _ratio_band(c, "Req_uncovered", "Req_true", complement=True),
                    }
                )
                dl_rows.append(
                    {
                        "theta": th,
                        "providers": g,
                        "alpha": a,
                        "PC": round(_pc(c), 4),
                        "F_n mean": _band(estimate(c, "F_n", MEAN, resamples=resamples, seed=seed), 3),
                        "F_n_true mean": _band(
                            estimate(c, "F_n_true", MEAN, resamples=resamples, seed=seed), 3
                        ),
                        "HF mean": est("HF", MEAN),
                        "true breaches never reported (share)": "suppressed (G52)"
                        if "DL_never_reported" in sup
                        else _ratio_band(c, "DL_never_reported", "DL_true_breaches"),
                        "mean detection lag (steps)": "suppressed (G52)"
                        if "DL_lag_sum" in sup
                        else _lag_band(c),
                        "RG adopters mean": est("RG_A", MEAN),
                        "RG in-house mean": est("RG_H", MEAN),
                    }
                )
    tables["q1_hidden_gap"] = pd.DataFrame(q1_rows)
    tables["q1_detection"] = pd.DataFrame(dl_rows)
    lines += [
        "## Q1 Hidden capital gap by provider concentration (main specification)",
        "",
        "RG = f_E (RWA^true - RWA^rep) summed over sample banks (negative = the reported minimum is above "
        "the true one); TS = capital shortfall against the minimum; HS = TS^true(T) - TS^rep(T); CR = "
        "requirement coverage. PG is 0 in every run: every bank's provision basis is `incurred` (G127).",
        "",
        "\n".join(md_table(tables["q1_hidden_gap"], fmt="{:g}")),
        "",
        "### Q1 How late the reported view sees it",
        "",
        "F_n_true: banks failed or breaching the true minimum at some step; HF = F_n_true - F_n; never "
        "reported = true breaches without a reported breach within the horizon (ratio of sums over seeds); "
        "lag = first reported minus first true breach step over the others. Adopter / in-house RG with "
        "fewer than 3 IRB banks behind it is suppressed (G52).",
        "",
        "\n".join(md_table(tables["q1_detection"], fmt="{:g}")),
        "",
    ]

    # --- Q2 ---
    targets = [
        ("p99 HS (main)", MAIN, "HS", var(0.99)),
        ("E[TS_true(T)] (main)", MAIN, "TS_true_T", MEAN),
        ("E[L_sys] (trigger_view true)", TRUE_VIEW, "L_sys", MEAN),
        ("E[L_sys] (constant_ratio)", REF_CONSTANT, "L_sys", MEAN),
        ("E[L_sys] (partial_ratio)", REF_PARTIAL, "L_sys", MEAN),
        ("E[L_sys] (reference, no response)", REF_NONE, "L_sys", MEAN),
    ]
    q2_rows, q2_detail, fig2 = [], [], []
    for th in thetas:
        row: dict[str, Any] = {"theta": th}
        for label, v, o, stat in targets:
            pts = []
            for g in provs:
                ref = cell(v, th, 0.0, g)
                for a in alphas:
                    c = cell(v, th, a, g)
                    if a == 0.0 or c is None or ref is None:
                        continue
                    b = contrast(c, ref, o, stat, resamples=resamples, seed=seed)
                    holds, share = _rule_holds(b)
                    pts.append((_pc(c), g, a, holds, share, b))
                    q2_detail.append(
                        {
                            "theta": th,
                            "X": label,
                            "providers": g,
                            "alpha": a,
                            "PC": round(_pc(c), 4),
                            "contrast vs alpha 0": _band(b),
                            "share of draws with CI low > 0": round(share, 3),
                            "rule holds": holds,
                        }
                    )
                    fig2.append((label, th, _pc(c), g, b.minimum, b.maximum, b.ci_low, b.ci_high, holds))
            pts.sort(key=lambda x: (x[0], x[1], x[2]))
            hold = [p for p in pts if p[3]]
            if not hold:
                row[label] = "none"
            else:
                star = hold[0]
                later = [p for p in pts if p[0] > star[0] and not p[3]]
                row[label] = f"{star[0]:.4f} (G {star[1]}, alpha {star[2]})" + (
                    f"; fails again at PC {', '.join(f'{p[0]:.4f}' for p in later)}" if later else ""
                )
        q2_rows.append(row)
    tables["q2_threshold"] = pd.DataFrame(q2_rows)
    tables["q2_contrasts"] = pd.DataFrame(q2_detail)
    lines += [
        "## Q2 Concentration threshold PC* (exploratory; ADR-0052 pt 14 rule)",
        "",
        "PC*_X = the smallest grid PC at which the paired contrast of X against alpha = 0 (same providers, "
        "theta, row, seeds and networks) has its lower 95% bootstrap bound above 0 in at least 80% of the "
        "ensemble networks; 'none' if never; later failures listed (non-monotone). Rows with "
        f"reference_data: {FLOOR_LABEL}.",
        "",
        "\n".join(md_table(tables["q2_threshold"], fmt="{:g}")),
        "",
        "Every contrast: `q2_contrasts.csv`.",
        "",
    ]

    # --- Q3 ---
    lines += [
        "## Q3 Output floor (the only policy in this pilot)",
        "",
        "No run: under the main specification the reported RWA are the data, which already contain the "
        "floors binding at 31.12.2025, so the output floor cannot change any output by construction "
        "(ADR-0054 pt 4); "
        "under reference_data the floor needs the SA-BIZ risk weights of the two books, which are null until "
        "read from the CAO annexes (G127), and the engine refuses it. The Q3 floor effect is therefore not "
        "computable in this pilot; the other Q3 levers (provider diversity G, adoption caps, add-on) follow "
        "with the policies task.",
        "",
    ]

    # --- loss effects of the rows ---
    rows = []
    for th in thetas:
        for v in (TRUE_VIEW, REF_NONE, REF_PARTIAL, REF_CONSTANT):
            for g in provs:
                for a in alphas:
                    c, m = cell(v, th, a, g), cell(MAIN, th, a, g)
                    if c is None or m is None:
                        continue
                    sup = suppressed_outcomes(c)
                    rows.append(
                        {
                            "theta": th,
                            "row": v,
                            "providers": g,
                            "alpha": a,
                            "E[L_sys] row - main": _band(
                                contrast(c, m, "L_sys", MEAN, resamples=resamples, seed=seed)
                            ),
                            "E[F_n] row - main": _band(
                                contrast(c, m, "F_n", MEAN, resamples=resamples, seed=seed), 3
                            ),
                            "dE mean": "suppressed (G52)"
                            if "dE" in sup
                            else _band(estimate(c, "dE", MEAN, resamples=resamples, seed=seed)),
                        }
                    )
    tables["rows_vs_main"] = pd.DataFrame(rows)
    lines += [
        "## Loss effects of the rows against the main specification (paired, same seeds and networks)",
        "",
        f"dE = total change of t = 0 equity from the capital response. Reference rows: {FLOOR_LABEL}.",
        "",
        "\n".join(md_table(tables["rows_vs_main"], fmt="{:g}")),
        "",
    ]

    figs = _figures(out_dir, idx, cells, thetas, provs, alphas, fig2, resamples, seed)
    lines += ["## Figures", ""] + [f"- `{p.name}`" for p in figs] + [""]
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    rep_manifest = {
        **manifest,
        "report": {
            "git": git_hash(),
            "resamples": resamples,
            "seed": seed,
            "tables": sorted(f"{n}.csv" for n in tables),
            "figures": [p.name for p in figs],
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(rep_manifest, indent=1, sort_keys=True) + "\n")
    return rep_manifest


def _same(a: CellRuns, b: CellRuns, keys: Sequence[str]) -> bool:
    return all(np.array_equal(a.values[k], b.values[k]) for k in keys if k in a.values)


def _checks(
    idx: Mapping[tuple[str, float, float, int], int],
    cells: Mapping[int, CellRuns],
    variants: Sequence[str],
    thetas: Sequence[float],
) -> list[str]:
    """The statements of ADR-0056 pt 9, checked on the raw arrays (bit for bit where stated)."""
    out = []
    main_off = [(k, i) for k, i in idx.items() if k[0] == OFF]
    ok = all(_same(cells[i], cells[idx[(MAIN, *k[1:])]], EXISTING) for k, i in main_off)
    out.append(
        f"1. Main specification vs channel off ({len(main_off)} paired cells): every existing outcome "
        f"({', '.join(EXISTING)}) bit for bit equal: **{'yes' if ok else 'NO'}**."
    )
    zero = [(k, i) for k, i in idx.items() if k[1] == 0.0 and k[0] not in (MAIN, OFF)]
    ok0 = all(_same(cells[i], cells[idx[(MAIN, *k[1:])]], EXISTING) for k, i in zero)
    hid = all(
        np.all(cells[i].values[o] == 0.0)
        for k, i in idx.items()
        if k[1] == 0.0 and k[0] != OFF
        for o in ("RG", "HS", "HF", "dE")
    )
    out.append(
        f"2. theta = 0: every row equals the main specification bit for bit ({len(zero)} cells): "
        f"**{'yes' if ok0 else 'NO'}**; RG, HS, HF, dE exactly 0 in every theta = 0 run: "
        f"**{'yes' if hid else 'NO'}**."
    )
    a0 = [i for k, i in idx.items() if k[0] == MAIN and k[2] == 0.0 and k[1] > 0]
    neg = [float(np.mean(cells[i].values["RG"])) for i in a0]
    out.append(
        f"3. alpha = 0, theta > 0: mean RG over all runs of a cell is negative (the law overstates PDs on "
        f"average, ADR-0052 Computation reading 2) in {sum(x < 0 for x in neg)} of {len(neg)} cells."
    )
    bound = sum(
        int(np.sum(cells[i].values["n_gap_bound"])) for i in cells if "n_gap_bound" in cells[i].values
    )
    nonpos = sum(
        int(np.sum(cells[i].values["n_rwa_true_nonpos"]))
        for i in cells
        if "n_rwa_true_nonpos" in cells[i].values
    )
    by: dict[tuple[str, float], list[int]] = {}
    for k, i in idx.items():
        if "n_gap_bound" in cells[i].values:  # network-independent (t = 0): first network, one entry per seed
            acc = by.setdefault((k[0], k[1]), [0, 0])
            acc[0] += int(cells[i].values["n_gap_bound"][:, 0].sum())
            acc[1] += int(cells[i].values["n_irb"][:, 0].sum())
    hit = (
        "; ".join(
            f"{v} theta {th:g}: {a[0]} of {a[1]} bank x seed-cells"
            for (v, th), a in sorted(by.items())
            if a[0] > 0
        )
        or "none"
    )
    out.append(
        f"4. IRB gap bound (ADR-0054 pt 5) bound in {bound} bank-runs (all networks); by row and theta, "
        f"network-independent: {hit}; RWA^true <= 0 after the bound in {nonpos}."
    )
    t0 = [i for k, i in idx.items() if k[0] == MAIN]
    same_rg = all(np.all(cells[i].values["RG"] == cells[i].values["RG"][:, :1]) for i in t0)
    out.append(f"5. RG does not depend on the network (a t = 0 quantity): **{'yes' if same_rg else 'NO'}**.")
    rows = [(k, i) for k, i in idx.items() if k[0] not in (MAIN, OFF)]
    d_l = max(
        float(np.max(np.abs(cells[i].values["L_sys"] - cells[idx[(MAIN, *k[1:])]].values["L_sys"])))
        for k, i in rows
    )
    d_f = max(
        float(np.max(np.abs(cells[i].values["F_n"] - cells[idx[(MAIN, *k[1:])]].values["F_n"])))
        for k, i in rows
    )
    f_any = max(float(np.max(c.values["F_n"])) for c in cells.values())
    out.append(
        f"6. Rows vs main, run by run: max |L_sys(row) - L_sys(main)| = {d_l:.3g} CHF mn, max |F_n(row) - "
        f"F_n(main)| = {d_f:g}; largest F_n in any run of the pilot = {f_any:g}."
    )
    return out


def _figures(
    out_dir: Path,
    idx: Mapping[tuple[str, float, float, int], int],
    cells: Mapping[int, CellRuns],
    thetas: Sequence[float],
    provs: Sequence[int],
    alphas: Sequence[float],
    fig2: Sequence[tuple[Any, ...]],
    resamples: int,
    seed: int,
) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    paths = []
    fig, axes = plt.subplots(1, len(thetas), figsize=(4.2 * len(thetas), 3.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, th in zip(axes, thetas, strict=True):
        for g in provs:
            pcs, lo, hi = [], [], []
            for a in alphas:
                i = idx.get((MAIN, th, a, g))
                if i is None:
                    continue
                b = estimate(cells[i], "HS", var(0.99), resamples=resamples, seed=seed)
                pcs.append(_pc(cells[i]))
                lo.append(b.minimum)
                hi.append(b.maximum)
            order = np.argsort(pcs)
            p, lo_a, hi_a = np.array(pcs)[order], np.array(lo)[order], np.array(hi)[order]
            ax.fill_between(p, lo_a, hi_a, alpha=0.25)
            ax.plot(p, hi_a, marker="o", label=f"G = {g}")
        ax.set_title(f"theta = {th:g}" + (" (reference: nothing hidden)" if th == 0 else ""), fontsize=9)
        ax.set_xlabel("provider concentration PC")
        ax.axhline(0.0, color="grey", lw=0.6, ls="--")
    axes[0].set_ylabel("p99 hidden shortfall HS (CHF mn)")
    axes[0].legend(fontsize=8)
    fig.suptitle(
        "Hidden shortfall vs concentration (main spec.; band over networks). Exploratory, pilot seeds",
        fontsize=9,
    )
    fig.tight_layout()
    p1 = out_dir / "q1_hidden_shortfall_vs_pc.png"
    fig.savefig(p1, dpi=130)
    plt.close(fig)
    paths.append(p1)

    labels = list(dict.fromkeys(r[0] for r in fig2))
    if labels:
        fig, axes = plt.subplots(
            2, math.ceil(len(labels) / 2), figsize=(4.4 * math.ceil(len(labels) / 2), 6.6)
        )
        axes = np.atleast_1d(axes).ravel()
        for ax, lab in zip(axes, labels, strict=False):
            for th in thetas:
                pts = sorted((r for r in fig2 if r[0] == lab and r[1] == th), key=lambda r: r[2])
                if not pts:
                    continue
                x = np.array([r[2] for r in pts])
                ax.fill_between(x, [r[6] for r in pts], [r[7] for r in pts], alpha=0.15)
                ax.plot(x, [r[5] for r in pts], marker=".", lw=0.8, label=f"theta {th:g}")
                star = [r for r in pts if r[8]]
                if star:
                    ax.axvline(star[0][2], ls=":", lw=0.8)
            ax.axhline(0.0, color="grey", lw=0.6)
            ax.set_title(lab, fontsize=9)
            ax.set_xlabel("PC")
        axes[0].legend(fontsize=7)
        for ax in axes[len(labels) :]:
            ax.axis("off")
        fig.suptitle(
            "Paired contrast vs alpha = 0 (max over networks; shaded: extreme CI bounds); dotted: PC*. "
            "Exploratory",
            fontsize=9,
        )
        fig.tight_layout()
        p2 = out_dir / "q2_contrast_vs_pc.png"
        fig.savefig(p2, dpi=130)
        plt.close(fig)
        paths.append(p2)
    return paths


__all__ = ["PD_OUTCOMES", "cells_of", "execute", "load_raw", "report", "write_raw"]
