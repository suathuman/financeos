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


def caveat_lines(cells: pd.DataFrame) -> list[str]:
    """Header line per caveat text of the run's cells (G114 for liquidity / combined, ADR-0048 pt 5)."""
    if "caveats" not in cells.columns:
        return []
    out = []
    for text in sorted({c for c in cells["caveats"].dropna() if c}):
        has = cells["caveats"] == text
        shocks = sorted(set(cells.loc[has, "shock.type"])) if "shock.type" in cells else []
        out.append(f"Caveat on every {' / '.join(shocks) or 'labelled'} row: {text}.")
    return out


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
        *caveat_lines(cells),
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


def stress_pivot(
    fmap: pd.DataFrame, shock: str, row_dims: Sequence[str], col_dims: Sequence[str]
) -> list[str]:
    """Median solvency-failure share of one shock type as a (row dims) x (column dims) markdown table; an
    asterisk marks the in-band cells."""
    d = fmap[fmap["shock.type"] == shock].copy()
    d["_r"] = d[list(row_dims)].astype(str).agg(" / ".join, axis=1)
    d["_c"] = d[list(col_dims)].astype(str).agg(" / ".join, axis=1)
    d["_v"] = [f"{v:.3f}{'*' if b else ''}" for v, b in zip(d["median_solvency_share_draws"], d["in_band"],
                                                            strict=True)]
    rows = list(dict.fromkeys(d["_r"]))
    cols = list(dict.fromkeys(d["_c"]))
    t = pd.DataFrame([{" / ".join(row_dims): r, **{c: d[(d["_r"] == r) & (d["_c"] == c)]["_v"].iloc[0]
                                                    for c in cols}} for r in rows])
    return md_table(t)


def render_stress(
    *,
    man: dict[str, Any],
    cfg: Any,
    fmap: pd.DataFrame,
    sel: pd.DataFrame,
    resp: pd.DataFrame,
    failures: Sequence[str],
    per_shock: pd.DataFrame,
    figures: Sequence[str],
) -> str:
    """report.md of a stress pilot (ADR-0050 pt 7). Every number is computed from the run."""
    from financeos.experiments.runner import G114_LABEL
    from financeos.experiments.stress import BAND

    rt, mach = man["runtime"], man["machine"]
    dims = [d.name for d in cfg.stress_rows]
    has_cav = "caveats" in fmap.columns
    flagged = sorted(set(fmap.loc[fmap["caveats"] == G114_LABEL, "shock.type"])) if has_cav else []
    lines = [
        f"# Run `{man['run_id']}` ({man['role']}, label `{man['label']}`) - generated, do not edit",
        "",
        f"Git `{man['git']}`, started {man['started_utc']} UTC. Command: `{man['reproduce']}`.",
        f"Cells {man['n_cells']}, runs {man['n_runs']}, seeds {man['seeds'][0]}..{man['seeds'][-1]} "
        f"({len(man['seeds'])}), networks {len(man['networks'])} ({', '.join(list(man['networks'])[:4])}, "
        f"...), network seed {man['network_seed']}.",
        "**alpha = 0 in every run** (no bank adopts): no gap W(1) - W(alpha) exists in this run and none is "
        "computed (ADR-0048 pt 3, enforced by `experiments.stress.check_alpha_zero`). Exploratory, pilot "
        "seeds, never a P2 decision. No output names a bank (G52); shares are counts of runs.",
        (f"Caveat: every {' / '.join(f'`{x}`' for x in flagged)} row: {G114_LABEL}. " if flagged else
         "Funding shock: sourced value (ADR-0044); no G114 caveat. ")
        + "The selection counts solvency failures only (ADR-0048 pt 5).",
        f"Unsourced values in this run: {', '.join(man['unsourced']) or 'none'}.",
        "",
        "## Rule (ADR-0048 pt 3, fixed before this run; implementation ADR-0050)",
        "",
        "Measure per cell: median over the ensemble draws of the share of runs (seeds) with at least one "
        f"solvency failure of a sample bank. In band: {BAND[0]:.2f} <= median <= {BAND[1]:.2f}. Per credit "
        "shock type the selected row vector is the in-band one with the fewest non-base rows; ties to the "
        "lexicographically smallest row-index vector in the order " + ", ".join(dims) + ". None in band: no "
        "stress cell, and the most severe corner's share is printed.",
        "",
        "Rows (level 0 = base; values from ADR-0038 via `scripts/calibrate_parameters.py`):",
        "",
    ]
    for d in cfg.stress_rows:
        def fmt(k: str, v: Any) -> str:
            return f"{k} = {v:.10g}" if isinstance(v, float) else f"{k} = {v}"

        levels = "; ".join(f"[{i}] {lev.label}: " + ", ".join(fmt(k, v) for k, v in lev.params.items())
                           for i, lev in enumerate(d.levels))
        lines.append(f"- {d.name}: {levels}")
    lines += ["", "## Selection (stress_selection.csv)", ""]
    lines += md_table(sel, fmt="{:.4g}") + [""]
    for _, r in sel.iterrows():
        if r["selected"]:
            lines.append(f"- {r['shock.type']}: selected row vector ({r['row_index']}) = "
                         + ", ".join(f"{k} {r[k]}" for k in dims)
                         + f"; {int(r['in_band_vectors'])} of "
                         + f"{int((fmap['shock.type'] == r['shock.type']).sum())} "
                         "row vectors in band.")
        else:
            lines.append(f"- {r['shock.type']}: no stress cell. {r['note']}.")
    lines += [
        "",
        "Corner = the last level of every dimension as listed (ADR-0050 pt 1). Note (added after the first "
        "run, ADR-0050 pt 11): a lower approval share is not a more severe level; the rank rule then "
        "approves only the applicants with the lowest estimates (ADR-0038 pt 12), so failures can fall as "
        "the approval share falls. The highest median per shock type is in the next table.",
        "",
        "## Response to the credit draws (stress_responsiveness.csv; reported, not part of the rule)",
        "",
        "A cell whose share is 0 or 1 on every network fails in all or in none of the 50 seeds: its failures "
        "do not respond to the credit draws.",
        "",
    ]
    lines += md_table(resp, fmt="{:.4g}") + [""]
    row_dims, col_dims = dims[: (len(dims) + 1) // 2], dims[(len(dims) + 1) // 2:]
    for shock in [s for s in ("rate", "housing", "combined") if s in set(fmap["shock.type"])]:
        cav = f" ({G114_LABEL})" if shock in flagged else ""
        lines += [f"## Failure-share map: {shock}{cav}", "",
                  f"Median over the draws of the solvency-failure share; * = in band. Rows: "
                  f"{' / '.join(row_dims)}; columns: {' / '.join(col_dims)}.", ""]
        lines += stress_pivot(fmap, shock, row_dims, col_dims) + [""]
    lines += ["## Failures (counts only, G52)", ""] + list(failures) + [""]
    lines += [
        "## Runtime",
        "",
        f"Machine: {mach['cpu_model']} ({mach['cpus_usable']} usable CPUs, {mach['memory_mb']} MB), "
        f"{mach['platform']}, Python {mach['python']}, numpy {mach['numpy']}; {mach['workers']} workers.",
        f"Wall {rt['wall_seconds']:.1f} s; run time summed over cells {rt['sum_cell_run_seconds']:.1f} s, "
        f"summaries {rt['sum_cell_summary_seconds']:.1f} s; parallel efficiency "
        f"{rt['parallel_efficiency']:.3f}; mean {rt['mean_seconds_per_run'] * 1e3:.3f} ms per run.",
        "",
    ]
    lines += md_table(per_shock.reset_index(), fmt="{:.6g}") + [""]
    lines += ["## Figures", ""] + [f"- `{f}`" for f in figures] + [""]
    return "\n".join(lines)
