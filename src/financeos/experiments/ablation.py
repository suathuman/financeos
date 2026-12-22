"""Exploratory ablation runs (spec 8.3 "Ablations", ADR-0099): leave-one-out and add-one per channel.

A run file is a Shapley run file (`experiments.shapley`) with one more key, `reference`: the archived Shapley
run of the same rows and seeds. Every row runs the 12 coalitions the ablations need on every network of the
band (common random numbers). Outputs (results/<run_id>/): summary.csv (mean and CI per row x network x
outcome x player x ablation), coalitions.csv, band.csv (extremes over networks, spec 8.1), reference.csv (the
check against the reference run, ADR-0099 pt 4), report.md, manifest.json. Aggregates only.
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

from financeos.counterfactual import shapley as SH
from financeos.engine.run import band_for_config
from financeos.experiments import shapley as SHX
from financeos.provenance import REPO_ROOT, digest

KEYS = SHX.KEYS | {"reference"}
REF_RTOL = 1e-9  # ADR-0099 pt 4: coalition means equal the reference run's within this relative tolerance
REF_ATOL = 1e-6  # CHF mn (and banks for F_n)
TIE_RTOL = SHX.TIE_RTOL


@dataclass(frozen=True)
class AblationRun:
    run: SHX.ShapleyRun
    reference: Path  # archived Shapley run directory (coalitions.csv, band.csv)


def load(path: str | Path) -> AblationRun:
    p = Path(path)
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(d, dict) or set(d) != KEYS:
        raise ValueError(f"{p}: keys must be {sorted(KEYS)}")
    ref = (REPO_ROOT / str(d["reference"])).resolve()
    run = SHX.parse({k: v for k, v in d.items() if k != "reference"}, p)
    return AblationRun(run=run, reference=ref)


@lru_cache(maxsize=1)
def _state(run_path: str) -> Any:
    from financeos.experiments.runner import load_state

    run = load(run_path).run
    return load_state(SHX.model_for(run, run.rows[0]))


def _task(args: tuple[str, int, str, np.ndarray]) -> dict[str, Any]:
    run_path, row_index, net_name, network = args
    run = load(run_path).run
    row = run.rows[row_index]
    state, _ = _state(run_path)
    t0 = time.perf_counter()
    out = SH.summarize_ablations(SHX.model_for(run, row), state, network, run.seed_range,
                                 resamples=run.resamples)
    return {"row": row.name, "network": net_name, "seconds": time.perf_counter() - t0, **out}


def execute(
    run_path: str | Path, workers: int
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str]]:
    run_path = str(Path(run_path).resolve())
    run = load(run_path).run
    state, hashes = _state(run_path)
    models = [SHX.model_for(run, r) for r in run.rows]
    for m in models[1:]:
        if (m.n_banks, m.bank_sample, m.network) != (models[0].n_banks, models[0].bank_sample,
                                                       models[0].network):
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


# --- tables ------------------------------------------------------------------------------------------------


def tables(results: Sequence[Mapping[str, Any]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """summary: row x network x outcome x player x ablation; coalitions: row x network x coalition."""
    lines, coal = [], []
    for r in results:
        for p in SH.PLAYERS:
            for kind in SH.ABLATIONS:
                for o in SH.OUTCOMES:
                    rec = r["ablations"][p][kind][o]
                    lines.append({"row": r["row"], "network": r["network"], "outcome": o, "player": p,
                                  "ablation": kind, "mean": rec["mean"], "lo": rec["ci"][0],
                                  "hi": rec["ci"][1], "null_identity": rec["null_identity"]})
        for c in r["coalitions"]:
            coal.append({"row": r["row"], "network": r["network"], **c})
    return pd.DataFrame(lines), pd.DataFrame(coal)


def band_table(summary: pd.DataFrame) -> pd.DataFrame:
    """Per row x outcome x player x ablation: extremes over networks of the mean (networks at the ends, blank
    when every network gives the same value), the lowest and highest CI bounds and the null count."""
    band = []
    for (row, outcome, player, kind), g in summary.groupby(["row", "outcome", "player", "ablation"],
                                                           sort=False):
        rec: dict[str, Any] = {
            "row": row, "outcome": outcome, "player": player, "ablation": kind, "networks": len(g),
            "mean_min": g["mean"].min(), "mean_min_at": g.loc[g["mean"].idxmin(), "network"],
            "mean_max": g["mean"].max(), "mean_max_at": g.loc[g["mean"].idxmax(), "network"],
            "ci_lo": g["lo"].min(), "ci_hi": g["hi"].max(),
            "null_identity": int(g["null_identity"].astype(bool).sum()),
        }
        if np.isclose(rec["mean_min"], rec["mean_max"], rtol=TIE_RTOL, atol=0.0):
            rec["mean_min_at"] = rec["mean_max_at"] = ""
        band.append(rec)
    return pd.DataFrame(band)


def reference_check(coal: pd.DataFrame, reference: Path) -> pd.DataFrame:
    """Every coalition mean of this run against the reference run's (ADR-0099 pt 4): one line per row x
    network x coalition x component with both values and whether they agree within REF_RTOL / REF_ATOL."""
    ref = pd.read_csv(reference / "coalitions.csv")
    m = coal.merge(ref, on=["row", "network", "coalition"], how="left", suffixes=("", "_ref"),
                   indicator=True)
    if (m["_merge"] != "both").any():
        bad = m.loc[m["_merge"] != "both", ["row", "network", "coalition"]].head(3).to_dict("records")
        raise ValueError(f"coalitions missing from the reference run {reference}: {bad}")
    out = []
    for k in SH.COMPONENTS:
        a, b = m[k].to_numpy(float), m[f"{k}_ref"].to_numpy(float)
        ok = np.isclose(a, b, rtol=REF_RTOL, atol=REF_ATOL)
        out.append(pd.DataFrame({"row": m["row"], "network": m["network"], "coalition": m["coalition"],
                                 "component": k, "value": a, "reference": b, "agrees": ok}))
    return pd.concat(out, ignore_index=True)


def phi_band(reference: Path) -> pd.DataFrame:
    """The reference run's Shapley band of L_sys (row x player: phi_min .. phi_max), for the side-by-side
    view; the totals are dropped."""
    b = pd.read_csv(reference / "band.csv")
    b = b[(b["outcome"] == "L_sys") & (b["player"] != "total")]
    return b[["row", "player", "phi_min", "phi_max", "null_identity", "networks"]]


# --- report ------------------------------------------------------------------------------------------------


def _fmt(x: Any) -> str:
    return SHX._fmt(x)


def _rng(lo: float, hi: float) -> str:
    if np.isclose(lo, hi, rtol=TIE_RTOL, atol=0.0):
        return _fmt(float(lo))
    return f"{_fmt(float(lo))} .. {_fmt(float(hi))}"


def side_by_side(band: pd.DataFrame, phi: pd.DataFrame, outcome: str = "L_sys") -> pd.DataFrame:
    """Per row x player: LOO, ADD (min .. max over networks, `null` when 0 on every seed of every network)
    and, for L_sys, phi from the reference run."""
    b = band[band["outcome"] == outcome]
    lines = []
    for (row, player), g in b.groupby(["row", "player"], sort=False):
        rec: dict[str, Any] = {"row": row, "player": player}
        for kind, name in (("loo", "leave-one-out"), ("add", "add-one")):
            r = g[g["ablation"] == kind].iloc[0]
            null = int(r["null_identity"]) == int(r["networks"])
            rec[name] = "null" if null else _rng(r["mean_min"], r["mean_max"])
            rec[f"{name} CI"] = "" if null else f"[{_fmt(float(r['ci_lo']))}, {_fmt(float(r['ci_hi']))}]"
        if outcome == "L_sys":
            p = phi[(phi["row"] == row) & (phi["player"] == player)]
            if len(p):
                pr = p.iloc[0]
                null = int(pr["null_identity"]) == int(pr["networks"])
                rec["Shapley phi"] = "null" if null else _rng(pr["phi_min"], pr["phi_max"])
        lines.append(rec)
    return pd.DataFrame(lines)


def checks(ref: pd.DataFrame, band: pd.DataFrame) -> list[str]:
    """Facts computed from the outputs (never hand-written)."""
    bad = ref[~ref["agrees"]]
    n = len(ref)
    if bad.empty:
        first = (f"1. Reference check: all {n} coalition means (row x network x coalition x component) equal "
                 f"the reference run's within relative {REF_RTOL:g} / absolute {REF_ATOL:g}.")
    else:
        rows = ", ".join(f"`{r}`" for r in bad["row"].drop_duplicates())
        big = float((bad["value"] - bad["reference"]).abs().max())
        first = (f"1. Reference check: {len(bad)} of {n} coalition means differ from the reference run "
                 f"beyond relative {REF_RTOL:g} / absolute {REF_ATOL:g} (rows {rows}; largest absolute "
                 f"difference {big:.3g}). The engine changed since the reference run; lines in "
                 "`reference.csv`. Finding, not an error.")
    lines = [first,
             "2. Switches that do nothing (L_sys difference 0 on every seed of every network), by row:"]
    lsys = band[band["outcome"] == "L_sys"]
    for row, g in lsys.groupby("row", sort=False):
        null = g[g["null_identity"] == g["networks"]]
        names = [f"{r.player} ({r.ablation})" for r in null.itertuples()]
        lines.append(f"   - `{row}`: {', '.join(names) if names else 'none'}.")
    return lines


def report(arun: AblationRun, band: pd.DataFrame, ref: pd.DataFrame, n_banks: int) -> str:
    run = arun.run
    phi = phi_band(arun.reference)
    rel = arun.reference.relative_to(REPO_ROOT).as_posix() if arun.reference.is_relative_to(REPO_ROOT) \
        else str(arun.reference)
    return f"""# {run.run_id}: channel ablations, leave-one-out and add-one (exploratory, ADR-0099)

**Exploratory, never a P2 decision.** Rows, network band and seeds {run.seed_start}..{run.seed_start +
run.seeds - 1} are those of the reference run `{rel}` (fixed by ADR-0096 before either run), {n_banks}
sample banks. rho_A and theta are latent mechanism parameters, not measurements of Swiss banks. Aggregates
only (G52). Leave-one-out = v(all on) - v(all on but k): what switching k off removes from the full
model. Add-one = v(k alone) - v(all off): what k does on its own. Shapley phi (from the reference run) is a
weighted average of all marginals of k and need not lie between them. The AI-signal channel is off in every
row and is not ablated (its effect: the unsourced sweep `pilot_ai_unsourced`). The section 5 expectation
"EXT shrinks when the convex channels are off" is not tested: EXT = 0 in every row of `equilibrium_v1`
(ADR-0095).

## Checks (computed from the outputs)

{chr(10).join(checks(ref, band))}

## L_sys (CHF mn): ablations next to Shapley

Values: min .. max over networks of the per-network mean (one value when every network agrees to 1e-9
relative); CI: lowest and highest 95% percentile-bootstrap bound over networks, per comparison and descriptive
(no multiple-comparison correction, no test). `null`: 0 on every seed of every network (the switch does
nothing in that row), not a precise estimate.

{chr(10).join(SHX._md(side_by_side(band, phi)))}

## F_n (failed sample banks)

{chr(10).join(SHX._md(side_by_side(band, phi, "F_n")))}

Per-network lines: `summary.csv`, `coalitions.csv`; network extremes: `band.csv`; reference check:
`reference.csv`. Settings and hashes: `manifest.json`.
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
    arun = load(run_path)
    run = arun.run
    out_dir.mkdir(parents=True, exist_ok=True)
    summary, coal = tables(results)
    band = band_table(summary)
    ref = reference_check(coal, arun.reference)
    summary.to_csv(out_dir / "summary.csv", index=False)
    coal.to_csv(out_dir / "coalitions.csv", index=False)
    band.to_csv(out_dir / "band.csv", index=False)
    ref.to_csv(out_dir / "reference.csv", index=False)
    state, _ = _state(str(run_path))
    (out_dir / "report.md").write_text(report(arun, band, ref, int(np.sum(state.is_bank))), encoding="utf-8")
    rel = run_path.relative_to(REPO_ROOT).as_posix() if run_path.is_relative_to(REPO_ROOT) else str(run_path)
    base_rel = (run.base.relative_to(REPO_ROOT).as_posix() if run.base.is_relative_to(REPO_ROOT)
                else str(run.base))
    manifest = {
        "run_id": run.run_id, "role": run.role, "label": run.label, "adr": "ADR-0099", "git": git,
        "started": started, "wall_seconds": round(wall, 1), "workers": workers,
        "machine": {"platform": platform.platform(), "python": platform.python_version(),
                    "cpus": os.cpu_count()},
        "config": {"path": rel, "sha256": SHX._sha(run_path)},
        "base": {"path": base_rel, "sha256": SHX._sha(run.base)},
        "reference": {"path": arun.reference.relative_to(REPO_ROOT).as_posix()
                      if arun.reference.is_relative_to(REPO_ROOT) else str(arun.reference),
                      "coalitions_sha256": SHX._sha(arun.reference / "coalitions.csv"),
                      "agrees": bool(ref["agrees"].all())},
        "seeds": {"start": run.seed_start, "count": run.seeds},
        "network_seed": run.network_seed,
        "networks": dict(net_digests),
        "bootstrap": {"resamples": run.resamples, "seed": SH.BOOTSTRAP_SEED + SH.ABLATION_SEED_OFFSET},
        "players": list(SH.PLAYERS),
        "data": dict(hashes),
        "seconds_per_task": {f"{r['row']}|{r['network']}": round(r["seconds"], 2) for r in results},
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                           encoding="utf-8")


def rerender(out_dir: Path, run_path: Path) -> None:
    """Rebuild band.csv, reference.csv and report.md from summary.csv and coalitions.csv (values
    unchanged)."""
    arun = load(run_path)
    summary = pd.read_csv(out_dir / "summary.csv")
    coal = pd.read_csv(out_dir / "coalitions.csv")
    band = band_table(summary)
    ref = reference_check(coal, arun.reference)
    band.to_csv(out_dir / "band.csv", index=False)
    ref.to_csv(out_dir / "reference.csv", index=False)
    state, _ = _state(str(Path(run_path).resolve()))
    (out_dir / "report.md").write_text(report(arun, band, ref, int(np.sum(state.is_bank))), encoding="utf-8")
