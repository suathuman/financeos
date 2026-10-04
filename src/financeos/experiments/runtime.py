"""Runtime extrapolation (build plan M3; docs/02 section 4): measured seconds per run -> target runtime.

Units: seconds and hours. Per-run cost = cell run time / (seeds x networks) measured in the pilot, per shock
type (the funding shock and failures change the number of steps). The target's run count = its grid cells x (3
benchmarks + draws) x seeds, per shock type. CPU time / (workers x the measured parallel efficiency) = wall
time on the measuring machine. Other machines: the same per-core speed is ASSUMED (labelled); `timing`
measures it there. The summary bootstrap is scaled linearly in the number of runs [ASSUMPTION: cost
proportional to resamples x seeds x networks per statistic, same B].
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from financeos.config.experiment import ExperimentConfig, expand_grid, expand_variant


@dataclass(frozen=True)
class Target:
    """A target run: config, a multiplier for dimensions the config does not have yet (e.g. theta, G110),
    and a
    note saying what the multiplier stands for."""

    name: str
    config: ExperimentConfig
    multiplier: int = 1
    note: str = ""
    cell_filter: Any = None  # optional callable(GridCell) -> bool
    variant: str | None = None  # run the cells of this `variants:` entry instead of the grid (ADR-0050 pt 10)


def measured(run_dir: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Per shock type: runs, run seconds, seconds per run, summary seconds per run; and the run manifest."""
    cells = pd.read_csv(run_dir / "cells.csv")
    man = json.loads((run_dir / "manifest.json").read_text())
    g = cells.groupby("shock.type").agg(
        runs=("runs", "sum"), run_seconds=("run_seconds", "sum"), summary_seconds=("summary_seconds", "sum")
    )
    g["seconds_per_run"] = g["run_seconds"] / g["runs"]
    g["summary_seconds_per_run"] = g["summary_seconds"] / g["runs"]
    return g, man


def target_runs(t: Target) -> dict[str, int]:
    """Runs per shock type of a target (cells x networks x seeds x multiplier)."""
    out: dict[str, int] = {}
    if t.variant is None:
        cells = expand_grid(t.config)
    else:
        cells = expand_variant(t.config, next(v for v in t.config.variants if v.name == t.variant))
    for c in cells:
        if t.cell_filter is not None and not t.cell_filter(c):
            continue
        m = c.config
        n = (3 + m.network.draws if m.network.method == "ensemble" else 1) * m.seeds * t.multiplier
        out[m.shock.type] = out.get(m.shock.type, 0) + n
    return out


def extrapolate(run_dir: Path, targets: Sequence[Target], cores: Sequence[int] = (4, 8, 16)) -> pd.DataFrame:
    per, man = measured(run_dir)
    eff = float(man["runtime"]["parallel_efficiency"])
    workers = int(man["machine"]["workers"])
    rows = []
    for t in targets:
        runs = target_runs(t)
        missing = sorted(set(runs) - set(per.index))
        if missing:
            raise ValueError(f"{t.name}: no measured run time for shock types {missing}")
        cpu = sum(n * per.loc[s, "seconds_per_run"] for s, n in runs.items())
        summ = sum(n * per.loc[s, "summary_seconds_per_run"] for s, n in runs.items())
        row = {
            "target": t.name,
            "note": t.note,
            "runs": sum(runs.values()),
            "cpu_hours_runs": cpu / 3600,
            "cpu_hours_summary_assumed_linear": summ / 3600,
            f"wall_hours_measuring_machine_{workers}_workers": (cpu + summ) / (workers * eff) / 3600,
        }
        for k in cores:
            row[f"wall_hours_{k}_cores_same_per_core_speed_ASSUMED"] = (cpu + summ) / (k * eff) / 3600
        rows.append(row)
    return pd.DataFrame(rows)
