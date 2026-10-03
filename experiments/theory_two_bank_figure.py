"""Toy figure for the two-bank scan: EXT over (accuracy_gain, rho_A) (build plan M1, ADR-0015).

Usage: uv run python experiments/theory_two_bank_figure.py [experiments/configs/theory/two_bank_figure.yaml]

Reads results/<source_run>/cells.csv (written by experiments/theory_two_bank.py) and writes
results/<run_id>/:
  <basename>.png/.pdf  2 x (n_rows * n_cols) panels: top row EXT heatmaps for the base scenario with the
                       private-equilibrium and social-optimum boundaries; bottom row the number of
                       scenarios (other scenario keys varied) in which each cell is in P2
  panel_data.csv       every plotted cell value
  figure_summary.md    per-panel numbers quoted in the theory note
  manifest.json        git hash, config, source manifest and sha256 of cells.csv, runtime
The PNG and its manifest are also copied to `outputs.publish_png_to` (theory note figure folder).
No number is typed by hand: titles, colour limits and annotations are computed from cells.csv.
"""
from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "experiments" / "configs" / "theory" / "two_bank_figure.yaml"
TOP_KEYS = {"run_id", "source_run", "panel_rows", "panel_cols", "fixed", "outputs"}
OUT_KEYS = {"basename", "formats", "dpi", "publish_png_to"}
Segment = tuple[tuple[float, float], tuple[float, float]]


def load_config(path: Path) -> dict[str, Any]:
    cfg = yaml.safe_load(path.read_text())
    if set(cfg) != TOP_KEYS:
        raise ValueError(f"top-level keys must be {sorted(TOP_KEYS)}, got {sorted(cfg)}")
    if cfg["fixed"] != "from_base":
        raise ValueError("fixed must be 'from_base' (ADR-0015: the shown scenario is the scan base)")
    if set(cfg["outputs"]) != OUT_KEYS:
        raise ValueError(f"outputs keys must be {sorted(OUT_KEYS)}")
    for side in ("panel_rows", "panel_cols"):
        if set(cfg[side]) != {"key", "values"} or not cfg[side]["values"]:
            raise ValueError(f"{side} needs 'key' and a non-empty 'values'")
    if cfg["panel_rows"]["key"] == cfg["panel_cols"]["key"]:
        raise ValueError("panel_rows and panel_cols must use different keys")
    return cfg


def grid_edges(centres: np.ndarray) -> np.ndarray:
    """Cell edges for sorted, equally spaced cell centres (pcolormesh and boundary drawing)."""
    c = np.asarray(centres, dtype=float)
    if c.size < 2:
        raise ValueError("need at least two grid points")
    step = np.diff(c)
    if not np.allclose(step, step[0]):
        raise ValueError("grid must be equally spaced")
    return np.concatenate([c - step[0] / 2, [c[-1] + step[0] / 2]])


def pivot(cells: pd.DataFrame, value: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (gains, rhos, Z) with Z[i, j] = value at rho_A = rhos[i], accuracy_gain = gains[j].

    Requires exactly one row per (accuracy_gain, rho_A).
    """
    if cells.duplicated(["accuracy_gain", "rho_A"]).any():
        raise ValueError("more than one row per (accuracy_gain, rho_A): panel not unique")
    table = cells.pivot(index="rho_A", columns="accuracy_gain", values=value).sort_index().sort_index(axis=1)
    if table.isna().to_numpy().any():
        raise ValueError("incomplete (accuracy_gain, rho_A) grid")
    return table.columns.to_numpy(float), table.index.to_numpy(float), table.to_numpy()


def label_boundaries(labels: np.ndarray, x_edges: np.ndarray, y_edges: np.ndarray) -> list[Segment]:
    """Cell-edge segments separating neighbouring cells with different labels.

    labels[i, j] belongs to the cell [x_edges[j], x_edges[j+1]] x [y_edges[i], y_edges[i+1]]. The step
    boundary is drawn exactly on the grid (no interpolation between scanned cells).
    """
    lab = np.asarray(labels)
    ny, nx = lab.shape
    if x_edges.size != nx + 1 or y_edges.size != ny + 1:
        raise ValueError("edges do not match labels")
    segs: list[Segment] = []
    for i in range(ny):
        for j in range(nx):
            if j + 1 < nx and lab[i, j] != lab[i, j + 1]:
                segs.append(((x_edges[j + 1], y_edges[i]), (x_edges[j + 1], y_edges[i + 1])))
            if i + 1 < ny and lab[i, j] != lab[i + 1, j]:
                segs.append(((x_edges[j], y_edges[i + 1]), (x_edges[j + 1], y_edges[i + 1])))
    return segs


def private_alpha(equilibria: str) -> float:
    """Largest pure-equilibrium adoption share from the scan's space-separated `equilibria` column."""
    vals = [float(v) for v in str(equilibria).split()]
    if not vals:
        raise ValueError("cell without equilibrium")
    return max(vals)


def base_panel(cells: pd.DataFrame, base: dict[str, Any], scen_keys: list[str],
               row: tuple[str, Any], col: tuple[str, Any]) -> pd.DataFrame:
    """Cells of the scenario with row/col keys set and every other scenario key at its base value."""
    mask = (cells[row[0]] == row[1]) & (cells[col[0]] == col[1])
    for k in scen_keys:
        if k not in (row[0], col[0]):
            mask &= cells[k] == base[k]
    sub = cells[mask]
    if sub["scenario"].nunique() != 1:
        raise ValueError(f"base panel {row}, {col} matches {sub['scenario'].nunique()} scenarios, need 1")
    return sub


def p2_counts(cells: pd.DataFrame, row: tuple[str, Any], col: tuple[str, Any]) -> tuple[pd.DataFrame, int]:
    """Per (accuracy_gain, rho_A): number of scenarios (row/col fixed, rest varied) with the cell in P2."""
    sub = cells[(cells[row[0]] == row[1]) & (cells[col[0]] == col[1])]
    n_scen = int(sub["scenario"].nunique())
    counts = sub.groupby(["accuracy_gain", "rho_A"], as_index=False)["in_p2"].sum()
    return counts.rename(columns={"in_p2": "n_scen_p2"}), n_scen


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _draw_segments(ax: Any, segs: list[Segment], **kw: Any) -> None:
    for (x0, y0), (x1, y1) in segs:
        ax.plot([x0, x1], [y0, y1], solid_capstyle="butt", **kw)


def main(path: Path) -> Path:
    t0 = time.time()
    git_hash, git_dirty = _git("rev-parse", "HEAD"), bool(_git("status", "--porcelain"))  # before writing
    cfg = load_config(path)
    src = ROOT / "results" / cfg["source_run"]
    cells_path = src / "cells.csv"
    if not cells_path.exists():
        raise FileNotFoundError(f"{cells_path} missing: run experiments/theory_two_bank.py first")
    src_manifest = json.loads((src / "manifest.json").read_text())
    base = src_manifest["config"]["base"]
    scen_keys = list(src_manifest["config"]["scenarios"])
    cells = pd.read_csv(cells_path)
    cells["alpha_priv"] = cells["equilibria"].map(private_alpha)

    rk, rvals = cfg["panel_rows"]["key"], cfg["panel_rows"]["values"]
    ck, cvals = cfg["panel_cols"]["key"], cfg["panel_cols"]["values"]
    for k, vals in ((rk, rvals), (ck, cvals)):
        if k not in scen_keys:
            raise ValueError(f"{k} is not a scenario key of {cfg['source_run']}")
        missing = set(vals) - set(cells[k].unique())
        if missing:
            raise ValueError(f"{k} values {sorted(missing)} not in the source scan")
    panels = [(rv, cv) for rv in rvals for cv in cvals]

    out_dir = ROOT / "results" / cfg["run_id"]
    out_dir.mkdir(parents=True, exist_ok=True)

    base_data, count_data, rows_csv, summary = [], [], [], []
    for rv, cv in panels:
        bp = base_panel(cells, base, scen_keys, (rk, rv), (ck, cv))
        cnt, n_scen = p2_counts(cells, (rk, rv), (ck, cv))
        base_data.append(bp)
        count_data.append((cnt, n_scen))
        merged = bp[["accuracy_gain", "rho_A", "ext", "in_p2", "alpha_star", "alpha_priv", "in_vol"]].merge(
            cnt, on=["accuracy_gain", "rho_A"], validate="one_to_one")
        merged.insert(0, ck, cv)
        merged.insert(0, rk, rv)
        merged.insert(0, "base_scenario", int(bp["scenario"].iloc[0]))
        merged["n_scen"] = n_scen
        rows_csv.append(merged)
        summary.append({
            rk: rv, ck: cv, "base_scenario": int(bp["scenario"].iloc[0]),
            "base_p2_cells": int(bp["in_p2"].sum()), "base_max_ext": float(bp["ext"].max()),
            "base_p2_not_vol": int((bp["in_p2"] & ~bp["in_vol"]).sum()),
            "base_alpha_priv_values": " ".join(f"{a:g}" for a in sorted(bp["alpha_priv"].unique())),
            "n_scen": n_scen, "cells_in_p2_any_scen": int((cnt["n_scen_p2"] > 0).sum()),
            "max_scen_p2_per_cell": int(cnt["n_scen_p2"].max()),
            "p2_cell_scen_pairs": int(cnt["n_scen_p2"].sum()),
        })
    panel_df = pd.concat(rows_csv, ignore_index=True)
    panel_df.to_csv(out_dir / "panel_data.csv", index=False)

    vmax_ext = max(float(b["ext"].max()) for b in base_data)
    vmax_cnt = max(int(c["n_scen_p2"].max()) for c, _ in count_data)
    n_scen_all = {n for _, n in count_data}
    rest_keys = [k for k in scen_keys if k not in (rk, ck) and cells[k].nunique() > 1]

    ncol = len(panels)
    fig, axes = plt.subplots(2, ncol, figsize=(3.3 * ncol + 1.2, 7.4), sharex=True, sharey=True,
                             squeeze=False, layout="constrained")
    # Sequential single-hue ramps, light end trimmed so the smallest P2 value stays distinct from grey.
    cmap_ext = matplotlib.colors.ListedColormap(plt.get_cmap("Blues")(np.linspace(0.2, 1.0, 256)))
    cmap_cnt = matplotlib.colors.ListedColormap(plt.get_cmap("Oranges")(np.linspace(0.2, 1.0, 256)))
    empty_colour = "#f2f2f2"
    eq_kw: dict[str, Any] = {"color": "#d62728", "lw": 2.0}
    opt_kw: dict[str, Any] = {"color": "#111111", "lw": 1.6, "ls": "--"}
    vol_kw: dict[str, Any] = {"color": "#7f7f7f", "lw": 1.0, "ls": ":"}
    mesh_ext = mesh_cnt = None
    for j, ((rv, cv), bp, (cnt, n_scen)) in enumerate(zip(panels, base_data, count_data, strict=True)):
        gains, rhos, ext = pivot(bp, "ext")
        _, _, p2 = pivot(bp, "in_p2")
        _, _, a_star = pivot(bp, "alpha_star")
        _, _, a_priv = pivot(bp, "alpha_priv")
        _, _, vol = pivot(bp, "in_vol")
        xe, ye = grid_edges(gains), grid_edges(rhos)

        ax = axes[0, j]
        ax.set_facecolor(empty_colour)
        z = np.ma.masked_where(~p2.astype(bool), ext)
        mesh_ext = ax.pcolormesh(xe, ye, z, cmap=cmap_ext, vmin=0.0, vmax=vmax_ext if vmax_ext > 0 else 1.0,
                                 shading="flat", edgecolors="white", linewidth=0.3)
        _draw_segments(ax, label_boundaries(vol.astype(bool), xe, ye), **vol_kw)
        _draw_segments(ax, label_boundaries(a_star, xe, ye), **opt_kw)
        _draw_segments(ax, label_boundaries(a_priv, xe, ye), **eq_kw)
        n_p2 = int(p2.sum())
        title = f"{rk} = {rv:g}, {ck} = {cv:g}\nbase scenario: {n_p2} P2 cell{'s' if n_p2 != 1 else ''}"
        ax.set_title(title, fontsize=9)
        if n_p2 == 0:
            ax.text(0.5, 0.5, "P2 region empty", transform=ax.transAxes, ha="center", va="center",
                    fontsize=9, color="#444444")
        privs = sorted(set(a_priv.ravel()))
        ax.text(0.98, 0.02, "private eq.: alpha = " + ", ".join(f"{a:g}" for a in privs),
                transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color=eq_kw["color"])

        ax = axes[1, j]
        ax.set_facecolor(empty_colour)
        _, _, cz = pivot(cnt, "n_scen_p2")
        zc = np.ma.masked_where(cz == 0, cz)
        mesh_cnt = ax.pcolormesh(xe, ye, zc, cmap=cmap_cnt, vmin=0.5, vmax=max(vmax_cnt, 1) + 0.5,
                                 shading="flat", edgecolors="white", linewidth=0.3)
        _draw_segments(ax, label_boundaries(vol.astype(bool), xe, ye), **vol_kw)
        n_any = int((cz > 0).sum())
        ax.set_title(f"{n_any} cell{'s' if n_any != 1 else ''} in P2 in >= 1 of {n_scen} scenarios",
                     fontsize=9)
        if n_any == 0:
            ax.text(0.5, 0.5, "P2 region empty\nin every scenario", transform=ax.transAxes, ha="center",
                    va="center", fontsize=9, color="#444444")
        ax.set_xlabel("accuracy gain  sigma_H - sigma_A")
    for i in range(2):
        axes[i, 0].set_ylabel("rho_A (latent, ADR-0003)")
        axes[i, 0].set_xlim(xe[0], xe[-1])
        axes[i, 0].set_ylim(ye[0], ye[-1])

    assert mesh_ext is not None and mesh_cnt is not None
    cb1 = fig.colorbar(mesh_ext, ax=axes[0, :], shrink=0.9, pad=0.01)
    cb1.set_label("EXT = W(1) - W(alpha*)  (P2 cells)", fontsize=8)
    cb2 = fig.colorbar(mesh_cnt, ax=axes[1, :], shrink=0.9, pad=0.01)
    cb2.set_label("scenarios with the cell in P2", fontsize=8)
    cb2.locator = matplotlib.ticker.MaxNLocator(integer=True)
    cb2.update_ticks()
    handles = [
        Line2D([], [], **eq_kw, label="private equilibrium boundary (none if alpha constant)"),
        Line2D([], [], **opt_kw, label="social optimum boundary (alpha* changes)"),
        Line2D([], [], **vol_kw, label="N = 2 volatility region boundary (Sahoo & Sahoo analogue)"),
        Patch(facecolor=empty_colour, edgecolor="#bbbbbb", label="not in P2"),
    ]
    fig.legend(handles=handles, loc="outside lower center", ncol=2, fontsize=8, frameon=False)
    other = ", ".join(f"{k} = {base[k]:g}" for k in rest_keys)
    n_scen_txt = "/".join(str(n) for n in sorted(n_scen_all))
    fig.suptitle("Two-bank model (uncalibrated, stylized): private-social wedge EXT over "
                 "(accuracy gain, rho_A)\n"
                 f"top: base scenario ({other}); bottom: all {n_scen_txt} scenarios per panel "
                 f"({', '.join(rest_keys)} varied)", fontsize=9)

    o = cfg["outputs"]
    written = []
    for fmt in o["formats"]:
        p = out_dir / f"{o['basename']}.{fmt}"
        meta: dict[str, Any] = ({"Software": None} if fmt == "png"
                                else {"Creator": None, "Producer": None, "CreationDate": None})
        fig.savefig(p, dpi=o["dpi"], metadata=meta)
        written.append(p)
    plt.close(fig)

    summ = pd.DataFrame(summary)
    md = [f"Figure `{o['basename']}` from `{cfg['source_run']}/cells.csv` (sha256 "
          f"{_sha256(cells_path)[:12]}). Base scenario keys: {other}. Max EXT over the top-row panels: "
          f"{vmax_ext:.4f}.", "",
          f"| {rk} | {ck} | base P2 cells | base max EXT | private eq. alpha (base) | cells in P2 in >= 1 "
          "scenario | max scenarios per cell | (cell, scenario) pairs in P2 | scenarios |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    p2_not_vol = int((cells["in_p2"] & ~cells["in_vol"]).sum())
    for r in summ.itertuples(index=False):
        d = r._asdict()
        md.append(f"| {d[rk]:g} | {d[ck]:g} | {d['base_p2_cells']} | {d['base_max_ext']:.4f} | "
                  f"{d['base_alpha_priv_values']} | {d['cells_in_p2_any_scen']} | "
                  f"{d['max_scen_p2_per_cell']} | "
                  f"{d['p2_cell_scen_pairs']} | {d['n_scen']} |")
    priv_counts = cells["alpha_priv"].value_counts().sort_index()
    a_star_p2 = cells.loc[cells["in_p2"], "alpha_star"].value_counts().sort_index()
    md += ["", f"P2 cells outside the N = 2 volatility region, whole scan: {p2_not_vol}.",
           "Social optimum alpha* in P2 cells, whole scan: "
           + (", ".join(f"alpha* = {a:g}: {n}" for a, n in a_star_p2.items()) or "no P2 cell") + ".",
           "Largest private equilibrium alpha_priv, whole scan: "
           + ", ".join(f"{a:g}: {n} cells" for a, n in priv_counts.items()) + "."]
    text = "\n".join(md) + "\n"
    (out_dir / "figure_summary.md").write_text(text)

    published = None
    if o["publish_png_to"]:
        pub_dir = ROOT / o["publish_png_to"]
        pub_dir.mkdir(parents=True, exist_ok=True)
        published = pub_dir / f"{o['basename']}.png"
        shutil.copyfile(out_dir / f"{o['basename']}.png", published)

    manifest = {
        "run_id": cfg["run_id"], "git_hash": git_hash, "git_dirty": git_dirty,
        "config_path": str(path.relative_to(ROOT)), "config": cfg, "seed": None,
        "source_run": cfg["source_run"],
        "source_cells_sha256": _sha256(cells_path), "source_manifest": src_manifest,
        "data_snapshots": [], "outputs": {p.name: _sha256(p) for p in written},
        "published_png": str(published.relative_to(ROOT)) if published else None,
        "runtime_seconds": round(time.time() - t0, 1), "python": platform.python_version(),
        "matplotlib": matplotlib.__version__, "pandas": pd.__version__, "numpy": np.__version__,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    if published:
        shutil.copyfile(out_dir / "manifest.json", published.with_suffix(".manifest.json"))
    print(text)
    print(f"wrote {out_dir} in {manifest['runtime_seconds']} s")
    return out_dir


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_CONFIG)
