"""Exploratory engine equilibrium runs (ADR-0095): best responses, planner and EXT per row and network.

`python -m financeos.experiments equilibrium experiments/configs/equilibrium_v1.yaml` writes
results/<run_id>/ (summary.csv, band.csv, report.md, manifest.json); `archive` copies it to docs/results/.
Aggregates only (ADR-0095 pt 7). The model is the API base (pd_pilot_v3 model, PD-bias channel off: in the
main specification it changes no loss, ADR-0052 pt 7) plus each row's overrides.
"""

from __future__ import annotations

import json
import os
import platform
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from financeos.config import deep_merge, load_config
from financeos.config.schema import ModelConfig, build
from financeos.counterfactual import adoption as A
from financeos.engine.run import band_for_config
from financeos.provenance import REPO_ROOT, digest

KEYS = {
    "run_id",
    "role",
    "label",
    "base",
    "seed_start",
    "seeds",
    "network_seed",
    "networks",
    "resamples",
    "rows",
}
ROW_KEYS = {"name", "ell", "model"}


@dataclass(frozen=True)
class Row:
    name: str
    ell: float
    model: Mapping[str, Any]  # model overrides (deep-merged into the base)


@dataclass(frozen=True)
class EqRun:
    run_id: str
    role: str
    label: str
    base: Path
    seed_start: int
    seeds: int
    network_seed: int
    networks: tuple[str, ...] | None  # None = the whole band
    resamples: int
    rows: tuple[Row, ...]

    @property
    def seed_range(self) -> range:
        return range(self.seed_start, self.seed_start + self.seeds)


def load(path: str | Path) -> EqRun:
    p = Path(path)
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(d, dict) or set(d) != KEYS:
        raise ValueError(f"{p}: keys must be {sorted(KEYS)}")
    if d["role"] != "exploratory":
        raise ValueError("equilibrium runs are exploratory (ADR-0095 pt 7)")
    if d["seeds"] < 4 or d["seeds"] % 2:
        raise ValueError("seeds must be even and >= 4 (two halves, ADR-0095 pt 5)")
    rows = []
    for i, r in enumerate(d["rows"]):
        if not isinstance(r, dict) or set(r) != ROW_KEYS:
            raise ValueError(f"rows[{i}]: keys must be {sorted(ROW_KEYS)}")
        rows.append(Row(name=str(r["name"]), ell=float(r["ell"]), model=dict(r["model"] or {})))
    if len({r.name for r in rows}) != len(rows):
        raise ValueError("row names must be unique")
    nets = d["networks"]
    return EqRun(
        run_id=d["run_id"],
        role=d["role"],
        label=d["label"],
        base=(p.parent / d["base"]).resolve(),
        seed_start=int(d["seed_start"]),
        seeds=int(d["seeds"]),
        network_seed=int(d["network_seed"]),
        networks=None if nets == "band" else tuple(nets),
        resamples=int(d["resamples"]),
        rows=tuple(rows),
    )


def model_for(run: EqRun, row: Row) -> ModelConfig:
    raw = load_config(run.base).model_raw
    raw = deep_merge(raw, {"channels": {"pd_bias": False}})
    return build(ModelConfig, deep_merge(raw, dict(row.model)))


@lru_cache(maxsize=1)
def _state(run_path: str) -> Any:
    from financeos.experiments.runner import load_state

    run = load(run_path)
    return load_state(model_for(run, run.rows[0]))


def _task(args: tuple[str, int, str, np.ndarray]) -> dict[str, Any]:
    run_path, row_index, net_name, network = args
    run = load(run_path)
    row = run.rows[row_index]
    state, _ = _state(run_path)
    t0 = time.perf_counter()
    out = A.summarize(
        model_for(run, row), state, network, run.seed_range, ell=row.ell, resamples=run.resamples
    )
    return {"row": row.name, "network": net_name, "seconds": time.perf_counter() - t0, **out}


def execute(
    run_path: str | Path, workers: int
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str]]:
    run_path = str(Path(run_path).resolve())
    run = load(run_path)
    state, hashes = _state(run_path)
    models = [model_for(run, r) for r in run.rows]
    for m in models[1:]:  # every row runs on the same state and band
        if (m.n_banks, m.bank_sample, m.network) != (
            models[0].n_banks,
            models[0].bank_sample,
            models[0].network,
        ):
            raise ValueError("rows must share the bank sample and the network settings")
    band = band_for_config(models[0], state, run.network_seed)
    names = run.networks or tuple(band)
    missing = [n for n in names if n not in band]
    if missing:
        raise ValueError(f"networks {missing} are not in the band {sorted(band)}")
    tasks = [(run_path, i, n, np.asarray(band[n])) for i in range(len(run.rows)) for n in names]
    if workers <= 1:
        results = [_task(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(_task, tasks))
    net_digests = {n: digest(np.asarray(band[n])) for n in names}
    return results, hashes, net_digests


def planner_table(results: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """The planner's curve: W = E[L_sys] per row x network x alpha on each seed half (by-size assignment)."""
    lines = []
    for r in results:
        pl = r["planner"]
        for a, wa, wb in zip(pl["alphas"], pl["W_half_a"], pl["W_half_b"], strict=True):
            lines.append(
                {"row": r["row"], "network": r["network"], "alpha": a, "W_half_a": wa, "W_half_b": wb}
            )
    return pd.DataFrame(lines)


def tables(results: Sequence[Mapping[str, Any]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """summary: one line per row x network x start; band: per row x start, extremes over networks."""
    lines = []
    for r in results:
        for e in r["equilibria"]:
            lines.append(
                {
                    "row": r["row"],
                    "network": r["network"],
                    "start": e["start"],
                    "converged": e["converged"],
                    "sweeps": e["sweeps"],
                    "alpha_priv": e["alpha_priv"],
                    "fragile_deviations": e["fragile_deviations"],
                    "W_eq": e["W"],
                    "dev_gain_min": e["dev_gain_min"],
                    "dev_gain_median": e["dev_gain_median"],
                    "ext_identity": e["ext_identity"],
                    "alpha_star": r["planner"]["alpha_star"],
                    "ext": e["ext"],
                    "ext_lo": e["ext_ci"][0],
                    "ext_hi": e["ext_ci"][1],
                    "ext_in_sample": e["ext_in_sample"],
                    "ext_pct_equity": e["ext_pct_equity"],
                }
            )
    summary = pd.DataFrame(lines)
    return summary, band_table(summary)


def band_table(summary: pd.DataFrame) -> pd.DataFrame:
    """Per row x start, extremes over networks of the CONVERGED equilibria only: a start that did not converge
    has no equilibrium profile (it is counted in `networks - converged`, never in an extreme)."""
    band = []
    for (row, start), g in summary.groupby(["row", "start"], sort=False):
        c = g[g["converged"].astype(bool)]
        rec: dict[str, Any] = {"row": row, "start": start, "networks": len(g), "converged": len(c)}
        if len(c):
            rec.update(
                {
                    "alpha_priv_min": c["alpha_priv"].min(),
                    "alpha_priv_max": c["alpha_priv"].max(),
                    "alpha_star_min": c["alpha_star"].min(),
                    "alpha_star_max": c["alpha_star"].max(),
                    "ext_min": c["ext"].min(),
                    "ext_min_at": c.loc[c["ext"].idxmin(), "network"],
                    "ext_max": c["ext"].max(),
                    "ext_max_at": c.loc[c["ext"].idxmax(), "network"],
                    "ext_ci_above_zero": int((c["ext_lo"] > 0).sum()),
                    "ext_ci_below_zero": int((c["ext_hi"] < 0).sum()),
                    "fragile_max": int(c["fragile_deviations"].max()),
                }
            )
            if rec["ext_min"] == rec["ext_max"]:  # no extreme to locate: every network gives the same EXT
                rec["ext_min_at"] = rec["ext_max_at"] = ""
            rec["ext_identity"] = int(c["ext_identity"].astype(bool).sum())
            rec["dev_gain_min"] = c["dev_gain_min"].min()
        band.append(rec)
    return pd.DataFrame(band)


def rerender(out_dir: Path, run_path: Path) -> None:
    """Rebuild band.csv and report.md from a run's summary.csv and planner.csv (values unchanged)."""
    summary = pd.read_csv(out_dir / "summary.csv")
    planner = pd.read_csv(out_dir / "planner.csv")
    band = band_table(summary)
    band.to_csv(out_dir / "band.csv", index=False)
    run = load(run_path)
    state, _ = _state(str(Path(run_path).resolve()))
    (out_dir / "report.md").write_text(
        report(run, band, int(np.sum(state.is_bank)), summary, planner), encoding="utf-8"
    )


def _fmt(x: Any) -> str:
    if isinstance(x, float):
        return f"{x:,.1f}" if x == 0 or abs(x) >= 1 else f"{x:.3g}"
    return str(x)


def curve_table(planner: pd.DataFrame) -> pd.DataFrame:
    """Planner curve per row x alpha: min .. max over networks of W on seed half B (the EXT half)."""
    g = planner.groupby(["row", "alpha"], sort=False)["W_half_b"]
    return g.agg(W_b_min="min", W_b_max="max").reset_index()


def checks(summary: pd.DataFrame, planner: pd.DataFrame) -> list[str]:
    """Facts computed from the outputs, stated in the report as yes / no (never hand-written)."""
    conv = summary[summary["converged"].astype(bool)]

    def yn(x: bool) -> str:
        return "**yes**" if x else "**no**"

    mono = all(
        bool(np.all(np.diff(g.sort_values("alpha")["W_half_a"].to_numpy()) < 0))
        and bool(np.all(np.diff(g.sort_values("alpha")["W_half_b"].to_numpy()) < 0))
        for _, g in planner.groupby(["row", "network"])
    )
    return [
        f"1. Every start converged: {yn(len(conv) == len(summary))} ({len(conv)} of {len(summary)}).",
        "2. Every converged equilibrium has alpha_priv = alpha*: "
        f"{yn(bool((conv['alpha_priv'] == conv['alpha_star']).all()))}.",
        "3. EXT = 0 by identity (equilibrium and planner give the same L_sys on every seed) for "
        f"{int(conv['ext_identity'].astype(bool).sum())} of {len(conv)} converged equilibria; the bootstrap"
        " CI is then degenerate and is no test.",
        f"4. W falls strictly with alpha on both seed halves for every row and network: {yn(mono)}.",
        "5. Smallest mean deviation gain of a bank at a converged equilibrium (CHF mn; > 0 means every bank "
        f"strictly prefers its choice): {_fmt(float(conv['dev_gain_min'].min()))}.",
    ]


def report(run: EqRun, band: pd.DataFrame, n_banks: int, summary: pd.DataFrame, planner: pd.DataFrame) -> str:
    def md(df: pd.DataFrame) -> list[str]:
        cols = list(df.columns)
        out = ["| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
        return out + ["| " + " | ".join(_fmt(v) for v in rec) + " |" for rec in df.itertuples(index=False)]

    lines = md(band)
    curve = md(curve_table(planner))
    return f"""# {run.run_id}: engine equilibrium, planner and EXT (exploratory, ADR-0095)

**Exploratory, never a P2 decision.** Seeds {run.seed_start}..{run.seed_start + run.seeds - 1}
(registered block `{run.run_id}`), {n_banks} sample banks, ell rows as in the config. rho_A and theta are
latent mechanism parameters, not measurements of Swiss banks. Aggregates only: no profile, bank label,
per-bank cost or failure probability is written (ADR-0095 pt 7). Scope: the rows of the config only (PD-bias
channel off, the theta and ell values listed); the planner searches the by-size grid only.

## Checks (computed from the outputs)

{chr(10).join(checks(summary, planner))}

## Equilibria by row and start

How to read (spec 3.1):
- `alpha_priv`: share of sample banks adopting at the best-response equilibrium reached from `start`.
- `alpha_star`: planner's share (largest minimiser of W = E[L_sys] on seed half A, by-size assignment).
- `ext`: W(equilibrium) - W(alpha*) on seed half B, CHF mn, with a 95% percentile-bootstrap CI; band
  columns give the extremes over the networks of the converged equilibria and the networks at the ends
  (blank when every network gives the same value).
- `ext_ci_above_zero`: networks where the CI lies above zero; `ext_identity`: networks where EXT = 0 by
  identity; `fragile_max`: most banks on one network whose deviation gain is not distinguishable from zero;
  `dev_gain_min`: smallest mean deviation gain over banks and networks (CHF mn).

{chr(10).join(lines)}

## Planner curve

W = E[L_sys] on seed half B (CHF mn) at each by-size adoption share, min .. max over the networks.

{chr(10).join(curve)}

Per-network lines: `summary.csv`, `planner.csv`. Run settings and hashes: `manifest.json`.
"""


def write(
    out_dir: Path,
    run_path: Path,
    results: Sequence[Mapping[str, Any]],
    hashes: Mapping[str, str],
    net_digests: Mapping[str, str],
    git: str,
    started: str,
    wall: float,
    workers: int,
) -> None:
    run = load(run_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary, band = tables(results)
    planner = planner_table(results)
    summary.to_csv(out_dir / "summary.csv", index=False)
    band.to_csv(out_dir / "band.csv", index=False)
    planner.to_csv(out_dir / "planner.csv", index=False)
    state, _ = _state(str(run_path))
    (out_dir / "report.md").write_text(
        report(run, band, int(np.sum(state.is_bank)), summary, planner), encoding="utf-8"
    )
    rel = run_path.relative_to(REPO_ROOT).as_posix() if run_path.is_relative_to(REPO_ROOT) else str(run_path)
    base_rel = (
        run.base.relative_to(REPO_ROOT).as_posix() if run.base.is_relative_to(REPO_ROOT) else str(run.base)
    )
    manifest = {
        "run_id": run.run_id,
        "role": run.role,
        "label": run.label,
        "adr": "ADR-0095",
        "git": git,
        "started": started,
        "wall_seconds": round(wall, 1),
        "workers": workers,
        "machine": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpus": os.cpu_count(),
        },
        "config": {"path": rel, "sha256": _sha(run_path)},
        "base": {"path": base_rel, "sha256": _sha(run.base)},
        "seeds": {"start": run.seed_start, "count": run.seeds},
        "network_seed": run.network_seed,
        "networks": net_digests,
        "bootstrap": {"resamples": run.resamples, "seed": A.BOOTSTRAP_SEED},
        "alpha_grid": list(A.ALPHA_GRID),
        "tie_rtol": A.TIE_RTOL,
        "data": dict(hashes),
        "seconds_per_task": {f"{r['row']}|{r['network']}": round(r["seconds"], 2) for r in results},
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _sha(p: Path) -> str:
    import hashlib

    return hashlib.sha256(p.read_bytes()).hexdigest()
