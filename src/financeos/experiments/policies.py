"""Exploratory policy runs (spec 2.3, ADR-0097): each policy level against `policy: none` on the same seeds
and networks.

A run file names a base model config, policy levels and rows of model overrides. Outputs (results/<run_id>/):
summary.csv (row x network x level x outcome: paired change, CI, reference mean, realised adoption), band.csv
(extremes over networks, spec 8.1), report.md, manifest.json. Aggregates only (G52).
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
from financeos.counterfactual import policy as PO
from financeos.engine.run import band_for_config
from financeos.engine.state import SystemState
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
    "levels",
    "rows",
    "scope",
}
ROW_KEYS = {"name", "model"}
LEVEL_KEYS = {"label", "policy"}
SHARE_RULE = 0.8  # share of networks (spec 9) for "reduces E[L_sys]" / "raises E[L_sys]" counts


@dataclass(frozen=True)
class Row:
    name: str
    model: Mapping[str, Any]


@dataclass(frozen=True)
class Level:
    label: str
    policy: Mapping[str, Any]


@dataclass(frozen=True)
class PolicyRun:
    run_id: str
    role: str
    label: str
    base: Path
    seed_start: int
    seeds: int
    network_seed: int
    networks: tuple[str, ...] | None
    resamples: int
    levels: tuple[Level, ...]
    rows: tuple[Row, ...]
    scope: str  # what the run can and cannot say (ADR-0097 pt 8), printed at the top of the report

    @property
    def seed_range(self) -> range:
        return range(self.seed_start, self.seed_start + self.seeds)


def load(path: str | Path) -> PolicyRun:
    p = Path(path)
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(d, dict) or set(d) != KEYS:
        raise ValueError(f"{p}: keys must be {sorted(KEYS)}")
    if d["role"] != "exploratory":
        raise ValueError("policy runs are exploratory (ADR-0097 pt 8)")
    if int(d["seeds"]) < 2:
        raise ValueError("seeds must be >= 2")
    if "P3" not in str(d["scope"]):
        raise ValueError("scope must say what the run implies for P3 (ADR-0097 pt 8)")
    rows, levels = [], []
    for i, r in enumerate(d["rows"]):
        if not isinstance(r, dict) or set(r) != ROW_KEYS:
            raise ValueError(f"rows[{i}]: keys must be {sorted(ROW_KEYS)}")
        rows.append(Row(name=str(r["name"]), model=dict(r["model"] or {})))
    for i, lv in enumerate(d["levels"]):
        if not isinstance(lv, dict) or set(lv) != LEVEL_KEYS:
            raise ValueError(f"levels[{i}]: keys must be {sorted(LEVEL_KEYS)}")
        levels.append(Level(label=str(lv["label"]), policy=dict(lv["policy"])))
    for what, names in (("row", [r.name for r in rows]), ("level", [lv.label for lv in levels])):
        if len(set(names)) != len(names):
            raise ValueError(f"{what} names must be unique")
    nets = d["networks"]
    run = PolicyRun(
        run_id=d["run_id"],
        role=d["role"],
        label=d["label"],
        base=(p.parent / d["base"]).resolve(),
        seed_start=int(d["seed_start"]),
        seeds=int(d["seeds"]),
        network_seed=int(d["network_seed"]),
        networks=None if nets == "band" else tuple(nets),
        resamples=int(d["resamples"]),
        levels=tuple(levels),
        rows=tuple(rows),
        scope=" ".join(str(d["scope"]).split()),
    )
    for row in run.rows:  # every level must build (unknown or refused policies fail here, before any run)
        model_for(run, row)
        for lv in run.levels:
            model_for(run, row, lv)
    return run


def model_for(run: PolicyRun, row: Row, level: Level | None = None) -> ModelConfig:
    """Base model with the PD-bias channel off (as equilibrium_v1 / shapley_v1), the row's overrides and the
    level's policy (`none` without a level)."""
    raw = load_config(run.base).model_raw
    raw = deep_merge(raw, {"channels": {"pd_bias": False}})
    raw = deep_merge(raw, dict(row.model))
    raw["policy"] = "none" if level is None else dict(level.policy)
    return build(ModelConfig, raw)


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
    levels = {lv.label: model_for(run, row, lv) for lv in run.levels}
    out = PO.summarize(model_for(run, row), levels, state, network, run.seed_range, resamples=run.resamples)
    return {"row": row.name, "network": net_name, "seconds": time.perf_counter() - t0, "levels": out}


def execute(
    run_path: str | Path, workers: int
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str]]:
    run_path = str(Path(run_path).resolve())
    run = load(run_path)
    state, hashes = _state(run_path)
    models = [model_for(run, r) for r in run.rows]
    for m in models[1:]:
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


# --- tables ------------------------------------------------------------------------------------------------

STATS = (*PO.OUTCOMES, PO.TAIL_KEY)


def tables(results: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """summary: row x network x level x outcome (paired change, CI, reference value, realised adoption)."""
    lines = []
    for r in results:
        ref = r["levels"]["none"]["adoption"]
        for label, rec in r["levels"].items():
            if label == "none":
                continue
            for o in STATS:
                lines.append(
                    {
                        "row": r["row"],
                        "network": r["network"],
                        "level": label,
                        "outcome": o,
                        "change": rec[o]["mean"],
                        "lo": rec[o]["ci"][0],
                        "hi": rec[o]["ci"][1],
                        "reference": rec[o]["base_mean"],
                        "adopters": rec["adoption"]["count"],
                        "adopters_count_share": rec["adoption"]["count_share"],
                        "adopters_asset_share": rec["adoption"]["asset_share"],
                        "reference_asset_share": ref["asset_share"],
                    }
                )
    return pd.DataFrame(lines)


def band_table(summary: pd.DataFrame) -> pd.DataFrame:
    """Per row x level x outcome: extremes over networks of the change (networks at the ends), extreme CI
    bounds, networks whose CI lies above / below zero, and the realised adoption range."""
    band = []
    for (row, level, outcome), g in summary.groupby(["row", "level", "outcome"], sort=False):
        rec: dict[str, Any] = {
            "row": row,
            "level": level,
            "outcome": outcome,
            "networks": len(g),
            "change_min": g["change"].min(),
            "change_min_at": g.loc[g["change"].idxmin(), "network"],
            "change_max": g["change"].max(),
            "change_max_at": g.loc[g["change"].idxmax(), "network"],
            "ci_lo": g["lo"].min(),
            "ci_hi": g["hi"].max(),
            "ci_above_zero": int((g["lo"] > 0).sum()),
            "ci_below_zero": int((g["hi"] < 0).sum()),
            "reference_min": g["reference"].min(),
            "reference_max": g["reference"].max(),
            "asset_share": g["adopters_asset_share"].iloc[0],
            "adopters": int(g["adopters"].iloc[0]),
            "count_share": g["adopters_count_share"].iloc[0],
        }
        if np.isclose(rec["change_min"], rec["change_max"], rtol=1e-9, atol=0.0):
            rec["change_min_at"] = rec["change_max_at"] = ""
        band.append(rec)
    return pd.DataFrame(band)


def checks(band: pd.DataFrame) -> list[str]:
    """Facts computed from the outputs: for each row and level, how many networks show a CI of the change in
    E[L_sys] entirely below zero (reduces) or above zero (raises), against the share rule."""
    lines = []
    ls = band[band["outcome"] == "L_sys"]
    for rec in ls.itertuples(index=False):
        n = int(rec.networks)
        lines.append(
            f"- `{rec.row}` / `{rec.level}`: E[L_sys] lower on {rec.ci_below_zero} of {n} networks, "
            f"higher on {rec.ci_above_zero} of {n} (share rule {SHARE_RULE:.0%}: "
            + (
                "reduces"
                if rec.ci_below_zero >= SHARE_RULE * n
                else "raises"
                if rec.ci_above_zero >= SHARE_RULE * n
                else "no clear sign"
            )
            + ")."
        )
    return lines


def _fmt(x: Any) -> str:
    if isinstance(x, float):
        if x != x:
            return ""
        return f"{x:,.1f}" if x == 0 or abs(x) >= 1 else f"{x:.3g}"
    return str(x)


def _md(df: pd.DataFrame) -> list[str]:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
    return out + ["| " + " | ".join(_fmt(v) for v in rec) + " |" for rec in df.itertuples(index=False)]


def identity_checks(run: PolicyRun, summary: pd.DataFrame, state: SystemState) -> list[str]:
    """Computed facts that say what the numbers are by construction (ADR-0097 pt 7), so no reader mistakes
    them for network or tail evidence: (a) where no bank fails with or without the policy, the change in
    L_sys equals the change in direct credit loss; (b) the book split's direct-loss change divided by s, per
    network; (c) the largest sample bank's asset share against each cap."""
    lines = []
    p = summary.pivot_table(
        index=["row", "network", "level"], columns="outcome", values=["change", "reference"]
    )
    for row in dict.fromkeys(summary["row"]):
        g = p.loc[row]
        quiet = (g[("change", "F_n")] == 0) & (g[("reference", "F_n")] == 0)
        if quiet.all():
            gap = (g[("change", "L_sys")] - g[("change", "direct_credit_loss")]).abs().max()
            lines.append(
                f"- `{row}`: no sample bank fails with or without any policy on any network; the change in "
                f"L_sys equals the change in direct credit loss (largest difference {gap:.2g} CHF mn)."
            )
        split = [lv for lv in run.levels if lv.policy.get("name") == "fallback_model"]
        if split:
            per = pd.concat([g.xs(lv.label, level="level")[("change", "direct_credit_loss")]
                             / float(lv.policy["crosscheck_share"]) for lv in split], axis=1)
            spread = float(((per.max(axis=1) - per.min(axis=1)) / per.abs().max(axis=1)).max())
            lines.append(
                f"- `{row}`: direct-loss change of the book split divided by s is the same for every s "
                f"(largest relative spread {spread:.1e}): linear in s by construction (spec 2.3)."
            )
    assets = np.asarray(state.total_assets)[np.asarray(state.is_bank)]
    top = float(assets.max() / assets.sum())
    caps = [
        float(lv.policy["max_provider_share"]) for lv in run.levels if lv.policy.get("name") == "adoption_cap"
    ]
    below = [c for c in caps if c < top]
    if below:
        lines.append(f"- The largest sample bank holds {top:.1%} of sample-bank assets, so cap "
                     + ", ".join(f"{c:g}" for c in below) + " admits no bank under by-size order (adoption "
                     "stops at the first bank that would breach the cap): it equals alpha 0.")
    return lines


def report(run: PolicyRun, band: pd.DataFrame, summary: pd.DataFrame, state: SystemState) -> str:
    n_banks = int(np.sum(state.is_bank))
    cols = [
        "row",
        "level",
        "adopters",
        "count_share",
        "asset_share",
        "networks",
        "change_min",
        "change_min_at",
        "change_max",
        "change_max_at",
        "ci_lo",
        "ci_hi",
        "ci_above_zero",
        "ci_below_zero",
        "reference_min",
        "reference_max",
    ]
    parts = []
    for outcome, title in (
        ("L_sys", "Change in mean systemic loss L_sys (CHF mn)"),
        (PO.TAIL_KEY, "Change in ES_0.95 of L_sys, the mean of the worst 5% of seeds (CHF mn)"),
        ("F_n", "Change in mean failed sample banks F_n"),
        ("direct_credit_loss", "Accuracy cost: change in mean direct credit loss (CHF mn)"),
        ("dCredit", "Credit-supply cost: change in mean dCredit (decimal share of new-lending capacity, "
                    "-0.01 = one point less; spec 7)"),
    ):
        parts.append(f"## {title}\n\n" + "\n".join(_md(band[band["outcome"] == outcome][cols])))
    levels = "; ".join(
        f"`{lv.label}` = {lv.policy['name']}("
        + ", ".join(f"{k} {v}" for k, v in lv.policy.items() if k != "name") + ")"
        for lv in run.levels
    )
    return f"""# {run.run_id}: policy contrasts (exploratory, ADR-0097)

**Exploratory, never a P3 decision.** {run.scope} Seeds
{run.seed_start}..{run.seed_start + run.seeds - 1} (registered block `{run.run_id}`), {n_banks} sample banks.
rho_A and theta are latent mechanism parameters, not measurements of Swiss banks. Policy levels are unsourced
sweeps (G164): {levels}. The fallback is a within-bank book split, not a two-model approval rule (G161); the
override equals the split and is not run separately (G162). Aggregates only (G52).

How to read: `change` = mean over seeds of (policy minus `policy: none`) on the same seeds and network;
`ci_lo` / `ci_hi`: lowest / highest 95% paired percentile-bootstrap bound over networks; `ci_above_zero` /
`ci_below_zero`: networks whose CI lies entirely above / below zero; `reference_*`: the no-policy value;
`adopters`, `count_share` / `asset_share`: realised number and share of sample banks on the shared model
(count / t = 0 assets) under the policy (the cap stops adoption at the first bank that would breach it,
spec 2.3). Band = extremes over networks with the networks at the ends (spec 8.1). The direct credit loss
books mortgage losses at the house-price-dependent LGD (spec 6.1 step a), so the "accuracy cost" carries the
housing feedback on credit losses. ES_0.95 is reported as a descriptive difference; its percentile-bootstrap
CI over 200 seeds rests on 10 tail seeds and is not a test.

## Checks (computed from the outputs)

{chr(10).join(checks(band))}
{chr(10).join(identity_checks(run, summary, state))}

{chr(10).join(parts)}

Per-network lines: `summary.csv`. Settings and hashes: `manifest.json`.
"""


def _sha(p: Path) -> str:
    import hashlib

    return hashlib.sha256(p.read_bytes()).hexdigest()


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
    summary = tables(results)
    band = band_table(summary)
    summary.to_csv(out_dir / "summary.csv", index=False)
    band.to_csv(out_dir / "band.csv", index=False)
    state, _ = _state(str(run_path))
    (out_dir / "report.md").write_text(report(run, band, summary, state), encoding="utf-8")
    rel = run_path.relative_to(REPO_ROOT).as_posix() if run_path.is_relative_to(REPO_ROOT) else str(run_path)
    base_rel = (
        run.base.relative_to(REPO_ROOT).as_posix() if run.base.is_relative_to(REPO_ROOT) else str(run.base)
    )
    manifest = {
        "run_id": run.run_id,
        "role": run.role,
        "label": run.label,
        "adr": "ADR-0097",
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
        "bootstrap": {"resamples": run.resamples, "seed": PO.BOOTSTRAP_SEED},
        "levels": {lv.label: dict(lv.policy) for lv in run.levels},
        "data": dict(hashes),
        "seconds_per_task": {f"{r['row']}|{r['network']}": round(r["seconds"], 2) for r in results},
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def rerender(out_dir: Path, run_path: Path) -> None:
    """Rebuild band.csv and report.md from summary.csv (after a report fix; values unchanged)."""
    summary = pd.read_csv(out_dir / "summary.csv")
    band = band_table(summary)
    band.to_csv(out_dir / "band.csv", index=False)
    run = load(run_path)
    state, _ = _state(str(Path(run_path).resolve()))
    (out_dir / "report.md").write_text(report(run, band, summary, state), encoding="utf-8")
