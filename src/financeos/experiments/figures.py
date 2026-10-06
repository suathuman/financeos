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

import numpy as np
import pandas as pd

from financeos.experiments.runner import G114_LABEL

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
        if c not in ("label", "unsourced", "caveats", "runs", "run_seconds", "summary_seconds",
                     "seconds_per_run")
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
            flagged = "caveats" in sub.columns and bool(sub["caveats"].eq(G114_LABEL).any())
            cav = f"\n{G114_LABEL}" if flagged else ""
            ax.set_title(f"{SHORT.get(ck, ck)} = {c}\n{SHORT.get(rk, rk)} = {r}{cav}", fontsize=8, color=INK)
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


SEQ_BLUE = ("#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b")  # sequential ramp
MARK = "#eb6834"  # categorical slot 2: the selected row vector


def stress_map_figure(run_dir: Path, dims: Sequence[str]) -> list[Path]:
    """Stress pilot (ADR-0050 pt 7): per shock type a heatmap of the median (over the ensemble draws) share of
    runs with >= 1 solvency failure; `dims` = the stress-row dimensions in config order, the first half
    (rounded up) form the rows (pilot_v2: severity, approval, depth), the rest the columns (run-off, trigger).
    In-band cells ([0.10, 0.90]) outlined, the selected row vector ringed. Reads stress_map.csv and
    stress_selection.csv; writes the PNG and its data CSV."""
    import textwrap

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    fmap = pd.read_csv(run_dir / "stress_map.csv")
    sel = pd.read_csv(run_dir / "stress_selection.csv")
    dims = list(dims)
    row_dims, col_dims = dims[: (len(dims) + 1) // 2], dims[(len(dims) + 1) // 2:]
    idx = fmap["row_index"].str.split(",", expand=True).astype(int)
    fmap = fmap.assign(**{f"_i{k}": idx[k] for k in range(len(dims))})
    rk = [f"_i{k}" for k in range(len(row_dims))]
    ck = [f"_i{k}" for k in range(len(row_dims), len(dims))]
    shocks = [s for s in SHOCK_ORDER if s in set(fmap["shock.type"])]
    cmap = LinearSegmentedColormap.from_list("seq_blue", SEQ_BLUE)
    fig, axes = plt.subplots(1, len(shocks), figsize=(5.2 * len(shocks), 6.4), squeeze=False,
                             facecolor=SURFACE)
    image = None
    for j, shock in enumerate(shocks):
        ax = axes[0][j]
        ax.set_facecolor(SURFACE)
        d = fmap[fmap["shock.type"] == shock]
        rows = sorted({tuple(r) for r in d[rk].to_numpy()})
        cols = sorted({tuple(c) for c in d[ck].to_numpy()})
        grid = np.full((len(rows), len(cols)), np.nan)
        band = np.zeros_like(grid, dtype=bool)
        for _, r in d.iterrows():
            a, b = rows.index(tuple(r[rk])), cols.index(tuple(r[ck]))
            grid[a, b] = r["median_solvency_share_draws"]
            band[a, b] = bool(r["in_band"])
        image = ax.imshow(grid, cmap=cmap, vmin=0.0, vmax=1.0, aspect="auto")
        for a in range(len(rows)):
            for b in range(len(cols)):
                v = grid[a, b]
                ax.text(b, a, f"{v:.2f}", ha="center", va="center", fontsize=6,
                        color=SURFACE if v > 0.55 else INK)
                if band[a, b]:
                    ax.add_patch(plt.Rectangle((b - 0.5, a - 0.5), 1, 1, fill=False, ec=INK, lw=1.2))
        s = sel[(sel["shock.type"] == shock) & (sel["selected"])]
        if not s.empty:
            v = [int(x) for x in str(s.iloc[0]["row_index"]).split(",")]
            a, b = rows.index(tuple(v[: len(rk)])), cols.index(tuple(v[len(rk):]))
            ax.add_patch(plt.Rectangle((b - 0.45, a - 0.45), 0.9, 0.9, fill=False, ec=MARK, lw=2.4))
        labels = {k: [str(x) for x in fmap.drop_duplicates(f"_i{k}").sort_values(f"_i{k}")[dims[k]]]
                  for k in range(len(dims))}
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([" | ".join(labels[k][t] for k, t in enumerate(r)) for r in rows], fontsize=6.5,
                           color=INK2)
        ax.set_xticks(range(len(cols)))
        ax.set_xticklabels(["\n".join(labels[len(rk) + k][t] for k, t in enumerate(c)) for c in cols],
                           fontsize=6.5, color=INK2)
        cav = str(d["caveats"].iloc[0]) if isinstance(d["caveats"].iloc[0], str) else ""
        ax.set_title(f"shock = {shock}" + (f"\n{cav}" if cav else ""), fontsize=8.5, color=INK)
        ax.set_xlabel(" / ".join(col_dims), fontsize=7.5, color=INK2)
        if j == 0:
            ax.set_ylabel(" | ".join(row_dims), fontsize=7.5, color=INK2)
        for sp in ax.spines.values():
            sp.set_color(GRID)
    fig.subplots_adjust(left=0.13, right=0.88, top=0.9, bottom=0.14, wspace=0.55)
    if image is not None:
        cax = fig.add_axes((0.905, 0.14, 0.01, 0.76))
        cb = fig.colorbar(image, cax=cax)
        cb.ax.tick_params(labelsize=7, colors=INK2)
        cb.set_label("median over draws: share of runs with >= 1 solvency failure", fontsize=7.5, color=INK2)
    fig.suptitle("pilot_v2 (alpha = 0 only, no gap computed): solvency-failure share by stress row vector",
                 fontsize=9.5, color=INK)
    foot = ("Black outline: median share in [0.10, 0.90] (ADR-0048 pt 3). Orange ring: selected row vector "
            "(fewest non-base rows, ties to the smallest index vector). Base technology gain 0.3, rho_A 0.8, "
            "theta 0.2, beta_spread 0.1; 50 pilot seeds; median over 20 ensemble draws. Liquidity failures "
            "not counted (G114). Exploratory pilot, not a P2 result.")
    fig.text(0.5, 0.01, "\n".join(textwrap.wrap(foot, 200)), ha="center", va="bottom", fontsize=6.8,
             color=INK2)
    out = run_dir / "figures" / "stress_solvency_share_map.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150, facecolor=SURFACE)
    plt.close(fig)
    data = out.with_suffix(".csv")
    fmap.drop(columns=[f"_i{k}" for k in range(len(dims))]).to_csv(data, index=False, float_format="%.10g")
    return [out, data]
