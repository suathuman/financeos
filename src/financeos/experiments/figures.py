"""Gate G2 figures from the committed tables (ADR-0045 pt 5): outcome over rho_A per shock type with the
network
band (min and max over networks, never a mean over networks; ADR-0041 pt 2) and the networks at the band ends.

Reads `cells.csv`, `summary.csv`, `contrasts.csv` of a run directory, so figures can be redrawn without the
raw runs. Colours: categorical slots 1-3 of the reference palette (one per alpha, fixed order). Matplotlib is
in the `viz` extra.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

SERIES = ("#2a78d6", "#eb6834", "#1baf7a")  # categorical slots 1-3 (validated all-pairs, light surface)
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SHOCK_ORDER = ("rate", "housing", "liquidity", "combined")
SHORT = {"shock.type": "shock", "ai_signal.reaction_threshold": "tau_AI (UNSOURCED)"}  # panel titles
EQUAL_RTOL = 1e-9  # band narrower than this (relative): the extreme network names carry no information


def _merge(run_dir: Path, table: str) -> pd.DataFrame:
    cells = pd.read_csv(run_dir / "cells.csv")
    t = pd.read_csv(run_dir / table)
    keep = [
        c
        for c in cells.columns
        if c not in ("label", "unsourced", "runs", "run_seconds", "summary_seconds", "seconds_per_run")
    ]
    return t.merge(cells[keep], on="cell_index", how="left")


def _select(df: pd.DataFrame, fixed: Mapping[str, Any]) -> pd.DataFrame:
    m = pd.Series(True, index=df.index)
    for k, v in fixed.items():
        m &= df[k] == v
    return df[m]


def band_panel(
    ax: Any, df: pd.DataFrame, x: str, line_key: str, line_vals: Sequence[Any], annotate: Any
) -> list[dict[str, Any]]:
    """Shaded band min..max of the point estimates per line value (both edges drawn) and, dashed, the extreme
    95% bootstrap CI bounds over the networks; extreme network names at the last x for the line value
    `annotate` ("networks equal" when the band is narrower than EQUAL_RTOL). Lines that coincide are named in
    the panel. Returns the plotted rows (figure data)."""
    out = []
    drawn: list[tuple[Any, pd.DataFrame]] = []
    for i, lv in enumerate(line_vals):
        d = df[df[line_key] == lv].sort_values(x)
        if d.empty:
            continue
        col = SERIES[i % len(SERIES)]
        ax.fill_between(d[x], d["min"], d["max"], color=col, alpha=0.16, linewidth=0)
        ax.plot(d[x], d["min"], color=col, lw=1.5, marker="o", ms=3.5, label=f"{line_key} = {lv}")
        ax.plot(d[x], d["max"], color=col, lw=1.5, marker="o", ms=3.5)
        if {"ci_low", "ci_high"} <= set(d.columns):
            ax.plot(d[x], d["ci_low"], color=col, lw=0.8, ls="--", alpha=0.8)
            ax.plot(d[x], d["ci_high"], color=col, lw=0.8, ls="--", alpha=0.8)
        if lv == annotate:
            last = d.iloc[-1]
            if abs(last["max"] - last["min"]) <= EQUAL_RTOL * max(1.0, abs(last["max"])):
                ax.annotate("networks equal (rel. 1e-9)", (last[x], last["max"]), xytext=(4, 4),
                            textcoords="offset points", fontsize=6.5, color=INK2)
            else:
                ax.annotate(f"max: {last['argmax']}", (last[x], last["max"]), xytext=(4, 4),
                            textcoords="offset points", fontsize=6.5, color=INK2)
                ax.annotate(f"min: {last['argmin']}", (last[x], last["min"]), xytext=(4, -10),
                            textcoords="offset points", fontsize=6.5, color=INK2)
        drawn.append((lv, d))
        out += d.assign(line=lv).to_dict("records")
    same = [lv for lv, d in drawn[1:] if len(d) == len(drawn[0][1])
            and (d[["min", "max"]].to_numpy() == drawn[0][1][["min", "max"]].to_numpy()).all()]
    if same:
        names = ", ".join(str(v) for v in [drawn[0][0], *same])
        ax.text(0.02, 0.96, f"{line_key} {names}: identical", transform=ax.transAxes, fontsize=6.5,
                color=INK2, va="top")
    return out


def rho_figure(
    run_dir: Path,
    *,
    table: str,
    outcome: str,
    statistic: str,
    fixed: Mapping[str, Any],
    rows: tuple[str, Sequence[Any]],
    cols: tuple[str, Sequence[Any]],
    lines: tuple[str, Sequence[Any]],
    ylabel: str,
    title: str,
    path: Path,
    note: str = "",
) -> pd.DataFrame:
    """One figure: rows x columns of panels, x = rho_A, one band per line value. Returns the figure data."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    df = _merge(run_dir, table)
    df = df[(df["outcome"] == outcome) & (df["statistic"] == statistic)]
    df = _select(df, fixed)
    rk, rv = rows
    ck, cv = cols
    lk, lv = lines
    fig, axes = plt.subplots(
        len(rv),
        len(cv),
        figsize=(3.1 * len(cv), 2.6 * len(rv) + 0.9),
        sharex=True,
        squeeze=False,
        facecolor=SURFACE,
    )
    data = []
    for i, r in enumerate(rv):
        for j, c in enumerate(cv):
            ax = axes[i][j]
            ax.set_facecolor(SURFACE)
            sub = df[(df[rk] == r) & (df[ck] == c)]
            data += [{**d, rk: r, ck: c} for d in band_panel(ax, sub, "rho_A", lk, lv, annotate=lv[-1])]
            ax.set_title(f"{SHORT.get(ck, ck)} = {c}\n{SHORT.get(rk, rk)} = {r}", fontsize=8, color=INK)
            ax.grid(True, color=GRID, lw=0.6)
            ax.tick_params(labelsize=7, colors=INK2)
            for s in ax.spines.values():
                s.set_color(GRID)
            if j == 0:
                ax.set_ylabel(ylabel, fontsize=7.5, color=INK2)
            if i == len(rv) - 1:
                ax.set_xlabel("rho_A (latent, swept)", fontsize=7.5, color=INK2)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.965), ncol=len(lv), fontsize=7.5,
               frameon=False)
    fig.suptitle(title, fontsize=9, color=INK, y=0.995)
    import textwrap

    foot = ("Band = min and max of the point estimates over the networks (maxent, ACvP, greedy, ensemble "
            "draws), never averaged; dashed = extreme 95% bootstrap CI bounds over the networks. " + note)
    fig.text(0.5, 0.012, "\n".join(textwrap.wrap(foot, 190)), ha="center", va="bottom", fontsize=6.5,
             color=INK2)
    fig.tight_layout(rect=(0, 0.07, 1, 0.94))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)
    return pd.DataFrame(data)


def _vals(cells: pd.DataFrame, key: str) -> list[Any]:
    return sorted(cells[key].unique().tolist()) if key in cells.columns else []


def pilot_figures(run_dir: Path) -> list[Path]:
    """Gate G2 figures of a pilot run directory (main or unsourced AI variant). Returns the written files."""
    cells = pd.read_csv(run_dir / "cells.csv")
    label = str(cells["label"].iloc[0])
    unsourced = cells["unsourced"].iloc[0]
    tag = "" if (not isinstance(unsourced, str) or not unsourced) else f" UNSOURCED: {unsourced}."
    shocks = [s for s in SHOCK_ORDER if s in set(cells["shock.type"])]
    alphas = _vals(cells, "alpha")
    out_dir = run_dir / "figures"
    written: list[Path] = []
    spread = 0.1 if 0.1 in _vals(cells, "beta_spread") else _vals(cells, "beta_spread")[0]
    n_seeds = int(pd.read_csv(run_dir / "summary.csv", usecols=["n_seeds"])["n_seeds"].iloc[0])
    base_note = (
        f"beta_spread {spread} (base). {n_seeds} pilot seeds: exploratory, not a P2 result. "
        f"rho_A is latent (Hard Rule 3).{tag}"
    )
    tau_key = "ai_signal.reaction_threshold"
    row_sets: list[tuple[str, dict[str, Any], tuple[str, list[Any]]]] = []
    if tau_key in cells.columns:
        for g in _vals(cells, "accuracy_gain"):
            row_sets.append(
                (
                    f"gain{g}_theta0.2",
                    {"accuracy_gain": g, "beta_spread": spread, "theta": 0.2},
                    (tau_key, _vals(cells, tau_key)),
                )
            )
    else:
        for g in _vals(cells, "accuracy_gain"):
            row_sets.append(
                (f"gain{g}", {"accuracy_gain": g, "beta_spread": spread}, ("theta", _vals(cells, "theta")))
            )
    specs = [
        ("summary.csv", "L_sys", "mean", "E[L_sys], CHF mn", "Lsys"),
        ("contrasts.csv", "L_sys", "mean - mean[rho_A=0.0]", "DeltaL vs rho_A = 0, CHF mn", "DeltaL"),
        ("summary.csv", "any_failure", "mean", "share of runs with a failure", "failshare"),
    ]
    for name, fixed, rows in row_sets:
        for table, outcome, stat, ylabel, short in specs:
            path = out_dir / f"{label}_{short}_vs_rho_{name}.png"
            data = rho_figure(
                run_dir,
                table=table,
                outcome=outcome,
                statistic=stat,
                fixed=fixed,
                rows=rows,
                cols=("shock.type", shocks),
                lines=("alpha", alphas),
                ylabel=ylabel,
                title=f"{label}: {ylabel} over rho_A ({', '.join(f'{k} {v}' for k, v in fixed.items())})",
                path=path,
                note=base_note,
            )
            data.to_csv(path.with_suffix(".csv"), index=False, float_format="%.10g")
            written += [path, path.with_suffix(".csv")]
    return written
