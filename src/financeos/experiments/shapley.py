"""Exploratory channel-attribution runs (spec 8.3, ADR-0096): exact Shapley over five channels.

A run file names a base model config and rows of model overrides. Every row runs the 2^5 coalitions on every
network of the band with the registered seeds (common random numbers). Outputs (results/<run_id>/):
summary.csv
(phi per row x network x outcome x player, and the totals), coalitions.csv (the coalition table per network),
band.csv and coalition_band.csv (extremes over networks, spec 8.1), report.md, manifest.json. Aggregates only.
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
from financeos.counterfactual import shapley as SH
from financeos.engine.run import band_for_config
from financeos.provenance import REPO_ROOT, digest

TIE_RTOL = 1e-9  # extremes equal to this relative tolerance (summation order) are not located at a network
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
ROW_KEYS = {"name", "model"}


@dataclass(frozen=True)
class Row:
    name: str
    model: Mapping[str, Any]  # model overrides (deep-merged into the base)


@dataclass(frozen=True)
class ShapleyRun:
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


def load(path: str | Path) -> ShapleyRun:
    p = Path(path)
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(d, dict) or set(d) != KEYS:
        raise ValueError(f"{p}: keys must be {sorted(KEYS)}")
    return parse(d, p)


def parse(d: Mapping[str, Any], p: Path) -> ShapleyRun:
    """A run from its YAML mapping `d` (keys KEYS) read from `p` (the base path is relative to it)."""
    if d["role"] != "exploratory":
        raise ValueError("Shapley runs are exploratory (ADR-0096 pt 8)")
    if int(d["seeds"]) < 2:
        raise ValueError("seeds must be >= 2")
    rows = []
    for i, r in enumerate(d["rows"]):
        if not isinstance(r, dict) or set(r) != ROW_KEYS:
            raise ValueError(f"rows[{i}]: keys must be {sorted(ROW_KEYS)}")
        rows.append(Row(name=str(r["name"]), model=dict(r["model"] or {})))
    if len({r.name for r in rows}) != len(rows):
        raise ValueError("row names must be unique")
    nets = d["networks"]
    return ShapleyRun(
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


def model_for(run: ShapleyRun, row: Row) -> ModelConfig:
    """Base model with the PD-bias channel off (as equilibrium_v1, ADR-0096 pt 8) and the row's overrides."""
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
    out = SH.summarize(model_for(run, row), state, network, run.seed_range, resamples=run.resamples)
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
    return results, hashes, {n: digest(np.asarray(band[n])) for n in names}


# --- tables --------------------------------------------------------------------------------------------


def tables(results: Sequence[Mapping[str, Any]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """summary: row x network x outcome x player (and 'total'); coalitions: row x network x coalition."""
    lines, coal = [], []
    for r in results:
        for o in SH.OUTCOMES:
            t = r["total"][o]
            lines.append(
                {
                    "row": r["row"],
                    "network": r["network"],
                    "outcome": o,
                    "player": "total",
                    "phi": t["mean"],
                    "lo": t["ci"][0],
                    "hi": t["ci"][1],
                    "share": t["share"],
                    "null_identity": False,
                }
            )
            for p in SH.PLAYERS:
                rec = r["players"][p][o]
                lines.append(
                    {
                        "row": r["row"],
                        "network": r["network"],
                        "outcome": o,
                        "player": p,
                        "phi": rec["phi"],
                        "lo": rec["ci"][0],
                        "hi": rec["ci"][1],
                        "share": rec["share"],
                        "null_identity": rec["null_identity"],
                    }
                )
        for c in r["coalitions"]:
            coal.append({"row": r["row"], "network": r["network"], **c})
    return pd.DataFrame(lines), pd.DataFrame(coal)


def band_table(summary: pd.DataFrame) -> pd.DataFrame:
    """Per row x outcome x player: extremes over networks of phi (networks at the ends, blank when every
    network gives the same value), the lowest and highest CI bounds, the share range and the null count."""
    band = []
    for (row, outcome, player), g in summary.groupby(["row", "outcome", "player"], sort=False):
        rec: dict[str, Any] = {
            "row": row,
            "outcome": outcome,
            "player": player,
            "networks": len(g),
            "phi_min": g["phi"].min(),
            "phi_min_at": g.loc[g["phi"].idxmin(), "network"],
            "phi_max": g["phi"].max(),
            "phi_max_at": g.loc[g["phi"].idxmax(), "network"],
            "ci_lo": g["lo"].min(),
            "ci_hi": g["hi"].max(),
            "share_min": g["share"].min(),
            "share_max": g["share"].max(),
            "null_identity": int(g["null_identity"].astype(bool).sum()),
        }
        if np.isclose(rec["phi_min"], rec["phi_max"], rtol=TIE_RTOL, atol=0.0):
            rec["phi_min_at"] = rec["phi_max_at"] = ""
        band.append(rec)
    return pd.DataFrame(band)


def coalition_band(coal: pd.DataFrame) -> pd.DataFrame:
    """Per row x coalition: min .. max over networks of each component's mean."""
    g = coal.groupby(["row", "coalition"], sort=False)
    out = g[list(SH.COMPONENTS)].agg(["min", "max"])
    out.columns = [f"{a}_{b}" for a, b in out.columns]
    return out.reset_index()


def checks(worst: float, band: pd.DataFrame, cband: pd.DataFrame) -> list[str]:
    """Facts computed from the outputs (never hand-written); `worst` = largest relative efficiency error."""
    lines = [
        f"1. Efficiency (sum of phi = v(all on) - v(all off)) on every seed, outcome, row, network: largest "
        f"relative error {worst:.2g} (bound {SH.EFFICIENCY_RTOL:g}).",
    ]
    lines.append("2. Players null by identity (phi of L_sys is 0 on every seed of every network), by row:")
    nulls = band[(band["player"] != "total") & (band["null_identity"] == band["networks"])]
    nulls = nulls[nulls["outcome"] == "L_sys"]
    for row in band["row"].drop_duplicates():
        names = nulls.loc[nulls["row"] == row, "player"].tolist()
        lines.append(f"   - `{row}`: {', '.join(names) if names else 'none'}.")
    no_fail = [row for row, g in cband.groupby("row", sort=False) if float(g["F_n_max"].max()) == 0.0]
    lines.append(
        "3. Rows where no bank fails in any coalition on any network: "
        + (", ".join(f"`{r}`" for r in no_fail) if no_fail else "none")
        + "."
    )
    return lines


def _fmt(x: Any) -> str:
    if isinstance(x, float):
        if x != x:  # NaN: undefined share
            return ""
        return f"{x:,.1f}" if x == 0 or abs(x) >= 1 else f"{x:.3g}"
    return str(x)


def _md(df: pd.DataFrame) -> list[str]:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
    return out + ["| " + " | ".join(_fmt(v) for v in rec) + " |" for rec in df.itertuples(index=False)]


def report(run: ShapleyRun, worst: float, band: pd.DataFrame, cband: pd.DataFrame, n_banks: int) -> str:
    main = band[band["outcome"] == "L_sys"].drop(columns=["outcome"])
    fails = band[band["outcome"] == "F_n"].drop(columns=["outcome", "share_min", "share_max"])
    ctab = cband[
        ["row", "coalition", "L_sys_min", "L_sys_max", "mtm_loss_max", "L_deadweight_max", "F_n_max"]
    ]
    return f"""# {run.run_id}: channel attribution, exact Shapley over five channels (exploratory, ADR-0096)

**Exploratory, never a P2 decision.** Seeds {run.seed_start}..{run.seed_start + run.seeds - 1}
(registered block `{run.run_id}`), {n_banks} sample banks. rho_A and theta are latent mechanism parameters,
not measurements of Swiss banks. Aggregates only (G52). Players (spec 8.3): ai_correlation (rho_A vs 0,
accuracy unchanged), clearing, firesale, housing, run. Held fixed in every coalition: AI-signal channel
(off), default costs (on), PD-bias channel (off); deadweight losses are attributed to the channels that
cause the failures (G159).

## Checks (computed from the outputs)

{chr(10).join(checks(worst, band, cband))}

## Shapley values of mean L_sys (CHF mn)

`phi_min` .. `phi_max`: extremes over networks of the per-network Shapley value with the networks at the ends
(blank when every network gives the same value to 1e-9 relative); `ci_lo` / `ci_hi`: lowest and highest
95% percentile-bootstrap bound over networks; shares of the total v(all on) - v(all off), blank when the
total is below epsilon (spec 8); negative values are kept. `null_identity`: networks where phi is 0 on
every seed. Player `total` is the total. Shapley splits an interaction equally between its players: read
the coalition table below.

{chr(10).join(_md(main))}

## Shapley values of mean F_n (failed sample banks)

{chr(10).join(_md(fails))}

## Coalition table (mean over seeds, min .. max over networks; CHF mn, F_n in banks)

{chr(10).join(_md(ctab))}

Per-network lines: `summary.csv`, `coalitions.csv`; all components: `coalition_band.csv`. Settings and hashes:
`manifest.json`.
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
    summary, coal = tables(results)
    band, cband = band_table(summary), coalition_band(coal)
    summary.to_csv(out_dir / "summary.csv", index=False)
    coal.to_csv(out_dir / "coalitions.csv", index=False)
    band.to_csv(out_dir / "band.csv", index=False)
    cband.to_csv(out_dir / "coalition_band.csv", index=False)
    state, _ = _state(str(run_path))
    worst = max(float(r["efficiency_max_error"]) for r in results)
    (out_dir / "report.md").write_text(
        report(run, worst, band, cband, int(np.sum(state.is_bank))), encoding="utf-8"
    )
    rel = run_path.relative_to(REPO_ROOT).as_posix() if run_path.is_relative_to(REPO_ROOT) else str(run_path)
    base_rel = (
        run.base.relative_to(REPO_ROOT).as_posix() if run.base.is_relative_to(REPO_ROOT) else str(run.base)
    )
    manifest = {
        "run_id": run.run_id,
        "role": run.role,
        "label": run.label,
        "adr": "ADR-0096",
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
        "networks": dict(net_digests),
        "bootstrap": {"resamples": run.resamples, "seed": SH.BOOTSTRAP_SEED},
        "players": list(SH.PLAYERS),
        "efficiency_rtol": SH.EFFICIENCY_RTOL,
        "efficiency_max_error": max(float(r["efficiency_max_error"]) for r in results),
        "data": dict(hashes),
        "seconds_per_task": {f"{r['row']}|{r['network']}": round(r["seconds"], 2) for r in results},
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def rerender(out_dir: Path, run_path: Path) -> None:
    """Rebuild band.csv, coalition_band.csv and report.md from summary.csv, coalitions.csv and manifest.json
    (after a report fix; values unchanged)."""
    summary = pd.read_csv(out_dir / "summary.csv")
    coal = pd.read_csv(out_dir / "coalitions.csv")
    worst = float(json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))["efficiency_max_error"])
    band, cband = band_table(summary), coalition_band(coal)
    band.to_csv(out_dir / "band.csv", index=False)
    cband.to_csv(out_dir / "coalition_band.csv", index=False)
    run = load(run_path)
    state, _ = _state(str(Path(run_path).resolve()))
    (out_dir / "report.md").write_text(
        report(run, worst, band, cband, int(np.sum(state.is_bank))), encoding="utf-8"
    )


def _sha(p: Path) -> str:
    import hashlib

    return hashlib.sha256(p.read_bytes()).hexdigest()
