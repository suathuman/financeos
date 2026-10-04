"""`report.md` of a run directory: every number in it is computed here from the run (Hard Rule 2)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from financeos.experiments.pilot import (
    CANDIDATE_SPREAD,
    CANDIDATE_THETA,
    CREDIT_SHOCKS,
    PILOT_LABEL,
    ranking_note,
)


def md_table(df: pd.DataFrame, cols: Sequence[str] | None = None, fmt: str = "{:.6g}") -> list[str]:
    if df.empty:
        return ["(none)"]
    cols = list(cols or df.columns)

    def cell(v: Any) -> str:
        if isinstance(v, float | np.floating):
            return fmt.format(v)
        return str(v)

    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(cell(r[c]) for c in cols) + " |" for _, r in df.iterrows()]
    return lines


def prop3_check(contrasts: pd.DataFrame, cells: pd.DataFrame) -> list[str]:
    """Max |DeltaL| at theta 0 (Prop. 3: no rho channel in the large-pool engine at theta = 0)."""
    if contrasts.empty or "theta" not in cells.columns:
        return []
    c = contrasts[contrasts["outcome"] == "L_sys"].merge(cells[["cell_index", "theta"]], on="cell_index")
    out = []
    for th, d in c.groupby("theta"):
        m = float(np.maximum(d["min"].abs(), d["max"].abs()).max())
        out.append(f"- theta {th}: max over cells and networks of |DeltaL vs rho_A = 0| = {m:.6g} CHF mn")
    return out


def p2_overview(groups: pd.DataFrame) -> list[str]:
    if groups.empty:
        return ["(no alpha grid)"]
    keys = [k for k in ("shock.type", "theta") if k in groups.columns]
    g = (
        groups.groupby(keys)
        .agg(
            groups=("group", "count"),
            median_gap_pos=("median_gap_draws", lambda s: int((s > 0).sum())),
            max_median_gap=("median_gap_draws", "max"),
            min_median_gap=("median_gap_draws", "min"),
            max_share_draws_p05=("share_draws_p05", "max"),
        )
        .reset_index()
    )
    return md_table(g)


def candidate_lines(cands: dict[str, pd.DataFrame]) -> list[str]:
    out = []
    cols = [
        "shock.type",
        "accuracy_gain",
        "rho_A",
        "theta",
        "beta_spread",
        "median_gap_draws",
        "min_gap_draws",
        "max_gap_draws",
        "share_draws_gap_pos",
        "share_draws_p05",
    ]
    for name, df in cands.items():
        out += [f"Set {name}:", ""] + md_table(df, [c for c in cols if c in df.columns]) + [""]
    return out


def render(
    *,
    man: dict[str, Any],
    cells: pd.DataFrame,
    contrasts: pd.DataFrame,
    groups: pd.DataFrame,
    cands: dict[str, pd.DataFrame],
    warnings: list[str],
    runtime: pd.DataFrame | None,
    per_shock: pd.DataFrame,
    figures: Sequence[str],
    extra: Sequence[str] = (),
    failures: Sequence[str] = (),
) -> str:
    rt = man["runtime"]
    mach = man["machine"]
    lines = [
        f"# Run `{man['run_id']}` ({man['role']}, label `{man['label']}`) - generated, do not edit",
        "",
        f"Git `{man['git']}`, started {man['started_utc']} UTC. Command: `{man['reproduce']}`.",
        f"Cells {man['n_cells']}, runs {man['n_runs']}, seeds {man['seeds'][0]}..{man['seeds'][-1]} "
        f"({len(man['seeds'])}), networks {len(man['networks'])} "
        f"({', '.join(list(man['networks'])[:4])}, ...), "
        f"network seed {man['network_seed']}.",
        f"Unsourced values in this run: {', '.join(man['unsourced']) or 'none'}.",
        "Every value below is exploratory: pilot seeds, never a P2 decision. Pilot tails (VaR / ES at 0.99 "
        "with "
        f"{len(man['seeds'])} seeds = the sample maximum) are not interpretable (G100). No output names a "
        "bank "
        "(anonymous network names only, G52).",
        "",
        "## Runtime",
        "",
        f"Machine: {mach['cpu_model']} ({mach['cpus_usable']} usable CPUs, {mach['memory_mb']} MB), "
        f"{mach['platform']}, Python {mach['python']}, numpy {mach['numpy']}; {mach['workers']} workers.",
        f"Wall {rt['wall_seconds']:.1f} s; run time summed over cells {rt['sum_cell_run_seconds']:.1f} s, "
        f"summaries {rt['sum_cell_summary_seconds']:.1f} s; parallel efficiency "
        f"{rt['parallel_efficiency']:.3f}; "
        f"mean {rt['mean_seconds_per_run'] * 1e3:.3f} ms per run.",
        "",
    ]
    lines += md_table(per_shock.reset_index(), fmt="{:.6g}") + [""]
    if runtime is not None:
        lines += [
            "Extrapolation (runtime.csv; local columns assume the same per-core speed, measure locally with "
            "`python -m financeos.experiments timing`):",
            "",
        ]
        lines += md_table(runtime, fmt="{:.4g}") + [""]
    lines += ["## Warnings stated in advance (ADR-0038 / ADR-0039 / ADR-0040), with pilot numbers", ""]
    if man["role"] == "pilot":
        note = ("- s_sell = 0 (ADR-0039 pt 10): the AI-signal channel is off in the main pilot; see the "
                "unsourced variant's report for what it does with tau_AI swept.")
        warnings = [*warnings, note]
    lines += [*warnings, ""]
    if failures:
        lines += ["## Failures (counts only, G52)", ""] + list(failures) + [""]
    p3 = prop3_check(contrasts, cells)
    if p3:
        lines += ["## Prop. 3 check (theta = 0: no rho channel in the large-pool engine)", ""] + p3 + [""]
    lines += [
        "## Pilot P2 table (p2_pilot.csv, p2_pilot_groups.csv)",
        "",
        f"Status: {PILOT_LABEL}.",
        "Gap = single-split T = W(1) - W(alpha*_A) on half B over the pilot alphas, per network "
        "(ADR-0048 pt 1; the cross-fitted gap is in p2_pilot.csv as a secondary column); median over the "
        "ensemble draws per group.",
        "",
    ]
    lines += p2_overview(groups) + [""]
    if cands:
        lines += [
            "## Primary-cell candidates (rule ADR-0045 pt 8, fixed before the run; Suat decides at the "
            "freeze)",
            "",
            f"Set B ranks at theta {CANDIDATE_THETA}, beta_spread {CANDIDATE_SPREAD}, shocks "
            f"{', '.join(CREDIT_SHOCKS)}; ties to the lower rho_A, then the lower gain.",
            "",
        ]
        lines += candidate_lines(cands) + ranking_note(groups) + [""]
    if extra:
        lines += ["## Unsourced AI-signal variant vs main pilot", ""] + list(extra) + [""]
    lines += ["## Figures", ""] + [f"- `{f}`" for f in figures] + [""]
    return "\n".join(lines)
