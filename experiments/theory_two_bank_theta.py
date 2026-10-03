"""Two-bank scan with model-level error theta, large-pool limit (spec 2 + 10, ADR-0017, ADR-0019).

Usage: uv run python experiments/theory_two_bank_theta.py [experiments/configs/theory/two_bank_theta.yaml]

Outputs in results/<run_id>/ (not committed; numbers in docs/outputs/theory_note.md come from summary.md):
  cells.csv.gz    one row per (scenario, accuracy_gain, rho_A): W, equilibria, alpha*, EXT, P2, moments
  theta_star.csv  one row per (scenario without theta, accuracy_gain, rho_A): theta*, monotone flag
  summary.csv     one row per scenario
  mc_check.csv    explicit-borrower Monte Carlo check of the cells selected by ADR-0019 pt 8
  summary.md      tables used in the theory note
  manifest.json   git hash, dirty flag, config, seed, runtime, library versions
"""
from __future__ import annotations

import itertools
import json
import platform
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import fields
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy
import yaml

from financeos.theory.two_bank import analyse_profiles
from financeos.theory.two_bank_theta import (
    PROFILES,
    ThetaConfig,
    profile_moments,
    profile_result,
    simulate_mc,
    tech_outcome,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "experiments" / "configs" / "theory" / "two_bank_theta.yaml"
TOP_KEYS = {"run_id", "base", "cells", "scenarios", "primary_theta", "mc_check"}
CELL_KEYS = {"accuracy_gain", "rho_A"}
MC_KEYS = {"seed", "n_draws", "n_borrowers"}
WELFARE_KEYS = {"convexity", "failure_cost", "private_failure_cost"}    # do not change loss/failure laws
FIELDS = {f.name for f in fields(ThetaConfig)}
BASE_KEYS = FIELDS - {"sigma_A", "rho_A", "theta"}
# Base scenario of the theta* maps (ADR-0019 pt 7): every non-theta key at its `base` value.
MAP_KEYS = ("convexity", "failure_cost", "macro_sd", "capital_ratio", "private_failure_cost")


def load_config(path: Path) -> dict[str, Any]:
    cfg = yaml.safe_load(path.read_text())
    if set(cfg) != TOP_KEYS:
        raise ValueError(f"top-level keys must be {sorted(TOP_KEYS)}, got {sorted(cfg)}")
    if set(cfg["base"]) != BASE_KEYS:
        raise ValueError(f"base keys must be {sorted(BASE_KEYS)}, got {sorted(cfg['base'])}")
    if set(cfg["cells"]) != CELL_KEYS:
        raise ValueError(f"cells keys must be {sorted(CELL_KEYS)}")
    scen = cfg["scenarios"]
    if not set(scen) <= BASE_KEYS | {"theta"} or "theta" not in scen:
        raise ValueError("scenario keys must be base keys plus theta (theta is always swept)")
    if 0.0 not in scen["theta"]:
        raise ValueError("theta = 0 must always be in the grid (ADR-0017 pt 4)")
    if not set(cfg["primary_theta"]) <= set(scen["theta"]):
        raise ValueError("primary_theta must be grid values")
    if set(cfg["mc_check"]) != MC_KEYS:
        raise ValueError(f"mc_check keys must be {sorted(MC_KEYS)}")
    return cfg


def _linspace(spec: dict[str, Any]) -> np.ndarray:
    return np.round(np.linspace(spec["start"], spec["stop"], spec["num"]), 10)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _theta_cfg(base: dict[str, Any], sigma_a: float, rho: float) -> ThetaConfig:
    return ThetaConfig(sigma_A=sigma_a, rho_A=rho, **base)


def scan(cfg: dict[str, Any]) -> pd.DataFrame:
    gains, rhos = _linspace(cfg["cells"]["accuracy_gain"]), _linspace(cfg["cells"]["rho_A"])
    keys = list(cfg["scenarios"])
    phys_keys = [k for k in keys if k not in WELFARE_KEYS]
    groups: dict[tuple[Any, ...], list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for sid, values in enumerate(itertools.product(*(cfg["scenarios"][k] for k in keys))):
        scen = dict(zip(keys, values, strict=True))
        groups[tuple(scen[k] for k in phys_keys)].append((sid, scen))
    sigma_h = float(cfg["base"]["sigma_H"])
    sigmas = [float(sigma_h - g) for g in gains] + [sigma_h]

    # Warm the tech-outcome cache in kernel order (theta, sigma outermost) so kernels are built once.
    for theta in cfg["scenarios"]["theta"]:
        for s in sigmas:
            for pv in groups:
                phys = {**cfg["base"], **dict(zip(phys_keys, pv, strict=True))}
                if phys["theta"] == theta:
                    tech_outcome(_theta_cfg(phys, sigma_h, 0.0).physics(), s)

    frames = []
    for pv, members in groups.items():
        phys = {**cfg["base"], **dict(zip(phys_keys, pv, strict=True))}
        moms: dict[tuple[float, float], dict[tuple[str, str], Any]] = {}
        for g in gains:
            c0 = _theta_cfg(phys, float(sigma_h - g), 0.0)
            fixed = {p: profile_moments(c0, p) for p in PROFILES if p != ("A", "A")}
            for rho in rhos:
                aa = profile_moments(c0.with_(rho_A=float(rho)), ("A", "A"))
                moms[(g, rho)] = {**fixed, ("A", "A"): aa}
        for sid, scen in members:
            full = {**cfg["base"], **scen}
            cols: dict[str, list[Any]] = defaultdict(list)
            for g in gains:
                for rho in rhos:
                    c = _theta_cfg(full, float(sigma_h - g), float(rho))
                    m = moms[(g, rho)]
                    profs = {p: profile_result(m[p], c.failure_cost, c.convexity) for p in PROFILES}
                    out = analyse_profiles(c, profs)
                    aa, ah, hh = profs[("A", "A")], profs[("A", "H")], profs[("H", "H")]
                    dec = out.decomposition[out.alpha_star] if out.alpha_star < 1.0 else None
                    row = {
                        "scenario": sid, **scen, "accuracy_gain": g, "sigma_A": c.sigma_A, "rho_A": rho,
                        "W0": out.welfare[0.0], "W05": out.welfare[0.5], "W1": out.welfare[1.0],
                        "equilibria": " ".join(f"{a:g}" for a in out.equilibria),
                        "alpha_star": out.alpha_star, "ext": out.ext,
                        "ext_rel": out.ext / out.welfare[out.alpha_star] if out.ext else 0.0,
                        "in_p2": out.in_p2, "in_vol": out.in_volatility_region,
                        "sahoo_large_n": out.sahoo_large_n,
                        "mean_loss_A": aa.mean_loss[0], "mean_loss_H": hh.mean_loss[0],
                        "p_fail_A": aa.p_fail[0], "p_fail_H": hh.p_fail[0],
                        "p_both_AA": aa.p_both, "p_both_AH": ah.p_both, "p_both_HH": hh.p_both,
                        "loss_corr_AA": aa.loss_corr, "loss_corr_AH": ah.loss_corr,
                        "d_credit": dec["credit"] if dec else np.nan,
                        "d_marginal": dec["marginal_failure"] if dec else np.nan,
                        "d_joint": dec["joint_failure"] if dec else np.nan,
                    }
                    for k, v in row.items():
                        cols[k].append(v)
            frames.append(pd.DataFrame(cols))
    return pd.concat(frames, ignore_index=True).sort_values(["scenario", "accuracy_gain", "rho_A"],
                                                            ignore_index=True)


def theta_star(cells: pd.DataFrame, scen_keys: list[str]) -> pd.DataFrame:
    """theta* = smallest grid theta with P2 (ADR-0019 pt 7); monotone = in P2 at every larger grid theta."""
    other = [k for k in scen_keys if k != "theta"] + ["accuracy_gain", "rho_A"]
    rows = []
    for key, g in cells.sort_values("theta").groupby(other, sort=True):
        flags = g["in_p2"].to_numpy()
        th = g["theta"].to_numpy()
        hit = np.nonzero(flags)[0]
        star = float(th[hit[0]]) if len(hit) else np.nan
        mono = bool(flags[hit[0]:].all()) if len(hit) else True
        rows.append({**dict(zip(other, key, strict=True)), "theta_star": star, "monotone": mono,
                     "n_theta_in_p2": int(flags.sum())})
    return pd.DataFrame(rows)


def summarise(cells: pd.DataFrame, scen_keys: list[str]) -> pd.DataFrame:
    def one(g: pd.DataFrame) -> pd.Series:
        p2, vol = g["in_p2"], g["in_vol"]
        best = g.loc[g["ext"].idxmax()]
        return pd.Series({
            "n_cells": len(g), "n_p2": int(p2.sum()), "n_vol": int(vol.sum()),
            "n_p2_not_vol": int((p2 & ~vol).sum()),
            "n_p2_with_pA_gt_pH": int((p2 & (g["p_fail_A"] > g["p_fail_H"])).sum()),
            "max_ext": best["ext"], "max_ext_rel": best["ext_rel"],
            "argmax_gain": best["accuracy_gain"] if best["ext"] > 0 else np.nan,
            "argmax_rho": best["rho_A"] if best["ext"] > 0 else np.nan,
        })
    return cells.groupby(["scenario", *scen_keys], sort=True).apply(one, include_groups=False).reset_index()


def select_mc_cells(cfg: dict[str, Any], cells: pd.DataFrame) -> pd.DataFrame:
    """ADR-0019 pt 8: (a) max-EXT P2 cell per (theta > 0, beta_spread); (b) base cell per theta."""
    picks = []
    for _, g in cells[cells["theta"] > 0].groupby(["theta", "beta_spread"], sort=True):
        p2 = g[g["in_p2"]]
        if len(p2):
            picks.append(p2.loc[p2["ext"].idxmax()].to_dict() | {"rule": "a: max-EXT P2 cell"})
    base = cfg["base"]
    sel = np.ones(len(cells), dtype=bool)
    for k in (*MAP_KEYS, "beta_spread"):
        sel &= cells[k].to_numpy() == base[k]
    sel &= (cells["accuracy_gain"] == cells["accuracy_gain"].min()) & (cells["rho_A"] == 1.0)
    for _, r in cells[sel].sort_values("theta").iterrows():
        picks.append(r.to_dict() | {"rule": "b: base cell, smallest gain, rho_A = 1"})
    return pd.DataFrame(picks)


def mc_check(cfg: dict[str, Any], picks: pd.DataFrame) -> pd.DataFrame:
    mc = cfg["mc_check"]
    rows = []
    for _, p in picks.iterrows():
        full = {**cfg["base"], **{k: p[k] for k in cfg["scenarios"]}}
        full = {k: float(v) for k, v in full.items()}
        c = _theta_cfg(full, float(p["sigma_A"]), float(p["rho_A"]))
        sim = simulate_mc(c, n_borrowers=int(mc["n_borrowers"]), n_draws=int(mc["n_draws"]),
                          seed=int(mc["seed"]))
        alt = float(p["alpha_star"]) if p["alpha_star"] < 1.0 else 0.5
        prof = {0.0: ("H", "H"), 0.5: ("A", "H"), 1.0: ("A", "A")}
        diff = sim[prof[1.0]]["system_loss"] - sim[prof[alt]]["system_loss"]   # common random numbers
        se = float(diff.std(ddof=1) / np.sqrt(len(diff)))
        w_semi = {0.0: p["W0"], 0.5: p["W05"], 1.0: p["W1"]}
        rows.append({
            "rule": p["rule"], "scenario": int(p["scenario"]), "theta": p["theta"],
            "beta_spread": p["beta_spread"], "convexity": p["convexity"], "failure_cost": p["failure_cost"],
            "macro_sd": p["macro_sd"], "capital_ratio": p["capital_ratio"],
            "accuracy_gain": p["accuracy_gain"], "rho_A": p["rho_A"], "in_p2": bool(p["in_p2"]),
            "alpha_alt": alt, "diff_semi": w_semi[1.0] - w_semi[alt], "diff_mc": float(diff.mean()),
            "diff_mc_se": se, "z_mc": float(diff.mean()) / se if se > 0 else np.nan,
            "p_fail_A_semi": p["p_fail_A"], "p_fail_A_mc": float(sim[prof[1.0]]["failed"][:, 0].mean()),
            "W1_semi": w_semi[1.0], "W1_mc": float(sim[prof[1.0]]["system_loss"].mean()),
        })
    return pd.DataFrame(rows)


def _fmt(v: float) -> str:
    return f"{v:g}"


def markdown(cfg: dict[str, Any], cells: pd.DataFrame, summary: pd.DataFrame, ts: pd.DataFrame,
             mc: pd.DataFrame) -> str:
    scen_keys = list(cfg["scenarios"])
    thetas = sorted(cells["theta"].unique())
    L: list[str] = []
    L.append(f"Scenarios: {len(summary)}; cells per scenario: {int(summary['n_cells'].iloc[0])}; "
             f"total cells: {len(cells)}. Large-pool limit (m -> infinity). lambda = 0 (P2 counts are upper "
             f"bounds with respect to the private failure cost).\n")
    L.append("By theta (all other scenario keys pooled):\n")
    L.append("| theta | P2 cells / cells | share | scenarios with P2 / scenarios | P2 not in vol region | "
             "P2 with P_A > P_H | alpha* = 0 in P2 | alpha* = 1/2 in P2 | max EXT | max EXT / W(alpha*) |")
    L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for th in thetas:
        g, s = cells[cells["theta"] == th], summary[summary["theta"] == th]
        p2 = g[g["in_p2"]]
        best = g["ext"].max()
        rel = g.loc[g["ext"].idxmax(), "ext_rel"] if best > 0 else 0.0
        L.append(f"| {_fmt(th)} | {len(p2)} / {len(g)} | {len(p2) / len(g):.1%} | "
                 f"{int((s['n_p2'] > 0).sum())} / {len(s)} | {int((~p2['in_vol']).sum())} | "
                 f"{int((p2['p_fail_A'] > p2['p_fail_H']).sum())} | {int((p2['alpha_star'] == 0).sum())} | "
                 f"{int((p2['alpha_star'] == 0.5).sum())} | {best:.4f} | {rel:.1%} |")
    L.append("")
    for key in [k for k in scen_keys if k != "theta" and cells[k].nunique() > 1]:
        vals = sorted(cells[key].unique())
        n_per = len(cells[(cells["theta"] == thetas[0]) & (cells[key] == vals[0])])
        L.append(f"P2 cells by theta and `{key}` ({n_per} cells per entry):\n")
        L.append(f"| theta \\ {key} | " + " | ".join(_fmt(v) for v in vals) + " |")
        L.append("| --- |" + " --- |" * len(vals))
        for th in thetas:
            g = cells[cells["theta"] == th]
            counts = " | ".join(str(int(g[g[key] == v]["in_p2"].sum())) for v in vals)
            L.append(f"| {_fmt(th)} | {counts} |")
        L.append("")
    # theta* distribution
    L.append(f"theta* (smallest grid theta with P2; ADR-0019 pt 7) over {len(ts)} (scenario without theta, "
             "accuracy_gain, rho_A) cells:\n")
    L.append("| theta* | cells | of which monotone |")
    L.append("| --- | --- | --- |")
    for th in thetas:
        g = ts[ts["theta_star"] == th]
        L.append(f"| {_fmt(th)} | {len(g)} | {int(g['monotone'].sum())} |")
    none = ts[ts["theta_star"].isna()]
    L.append(f"| none (no P2 for any grid theta) | {len(none)} | - |\n")
    L.append(f"Non-monotone cells (in P2 at some theta, not at a larger grid theta): "
             f"{int((~ts['monotone']).sum())}.\n")
    L.append("theta* by convexity (cells with a finite theta* / cells):\n")
    L.append("| convexity | " + " | ".join(f"theta* = {_fmt(t)}" for t in thetas) + " | none |")
    L.append("| --- |" + " --- |" * (len(thetas) + 1))
    for gam, g in ts.groupby("convexity"):
        L.append(f"| {_fmt(gam)} | " + " | ".join(str(int((g["theta_star"] == t).sum())) for t in thetas)
                 + f" | {int(g['theta_star'].isna().sum())} |")
    L.append("")
    # P2 location by accuracy gain and by rho_A
    for key, label in (("accuracy_gain", "accuracy gain"), ("rho_A", "rho_A")):
        L.append(f"P2 cells by {label} and theta (all scenarios pooled):\n")
        L.append(f"| {key} | " + " | ".join(f"theta = {_fmt(t)}" for t in thetas) + " |")
        L.append("| --- |" + " --- |" * len(thetas))
        for v in sorted(cells[key].unique()):
            g = cells[cells[key] == v]
            counts = " | ".join(str(int(g[g["theta"] == t]["in_p2"].sum())) for t in thetas)
            L.append(f"| {v:.2f} | {counts} |")
        L.append("")
    # failure-probability diagnostic (mechanism of Prop. 4)
    L.append("Interior failure probability of the in-house bank (0 < P_H < 1), physics cells by theta "
             "(one per beta_spread x macro_sd x capital_ratio; P_H does not depend on convexity, "
             "failure_cost, lambda or the cell):\n")
    L.append("| theta | macro_sd = 0 | macro_sd > 0 |")
    L.append("| --- | --- | --- |")
    for th in thetas:
        g = cells[(cells["theta"] == th)].drop_duplicates(["beta_spread", "macro_sd", "capital_ratio"])
        f0, f1 = g[g["macro_sd"] == 0], g[g["macro_sd"] > 0]
        inner = lambda d: f"{int(((d['p_fail_H'] > 0) & (d['p_fail_H'] < 1)).sum())} / {len(d)}"  # noqa: E731
        L.append(f"| {_fmt(th)} | {inner(f0)} | {inner(f1)} |")
    L.append("")
    # theta* maps
    base = cfg["base"]
    for spread in sorted(cells["beta_spread"].unique()):
        sel = ts["beta_spread"] == spread
        for k in MAP_KEYS:
            sel &= ts[k] == base[k]
        m = ts[sel]
        desc = ", ".join(f"{k} {_fmt(base[k])}" for k in MAP_KEYS)
        L.append(f"theta* map, base scenario ({desc}), beta_spread {_fmt(spread)}; "
                 "'-' = no P2 at any grid theta, '*' = non-monotone:\n")
        gains = sorted(m["accuracy_gain"].unique())
        L.append("| rho_A \\ gain | " + " | ".join(f"{g:.2f}" for g in gains) + " |")
        L.append("| --- |" + " --- |" * len(gains))
        for rho in sorted(m["rho_A"].unique(), reverse=True):
            r = m[m["rho_A"] == rho].set_index("accuracy_gain")
            cells_txt = []
            for g in gains:
                t = r.loc[g, "theta_star"]
                txt = "-" if np.isnan(t) else _fmt(t)
                cells_txt.append(txt + ("" if r.loc[g, "monotone"] else "*"))
            L.append(f"| {rho:.2f} | " + " | ".join(cells_txt) + " |")
        L.append("")
    # Monte Carlo
    if len(mc):
        sign_ok = int(((np.sign(mc["diff_mc"]) == np.sign(mc["diff_semi"])) & (mc["z_mc"].abs() > 2)).sum())
        within = int(((mc["diff_semi"] - mc["diff_mc"]).abs() <= 3 * mc["diff_mc_se"]).sum())
        L.append(f"Monte Carlo check (explicit borrowers, m = {cfg['mc_check']['n_borrowers']}, "
                 f"{cfg['mc_check']['n_draws']} draws, seed {cfg['mc_check']['seed']}; ADR-0019 pt 8): "
                 f"{len(mc)} cells; same sign with |z| > 2 in {sign_ok}; |diff_semi - diff_mc| <= 3 SE in "
                 f"{within}; median |W(1)_semi / W(1)_mc - 1| = "
                 f"{float(np.median(np.abs(mc['W1_semi'] / mc['W1_mc'] - 1))):.2%}.\n")
        L.append("| rule | theta | beta_spread | convexity | failure_cost | macro_sd | capital_ratio | "
                 "gain | rho_A | P2 | W(1) - W(alt) semi | MC (SE) | z | P_A semi | P_A MC |")
        L.append("| --- |" + " --- |" * 14)
        for _, r in mc.iterrows():
            L.append(f"| {r['rule'][0]} | {_fmt(r['theta'])} | {_fmt(r['beta_spread'])} | "
                     f"{_fmt(r['convexity'])} | "
                     f"{_fmt(r['failure_cost'])} | {_fmt(r['macro_sd'])} | {_fmt(r['capital_ratio'])} | "
                     f"{r['accuracy_gain']:.2f} | {r['rho_A']:.2f} | {'yes' if r['in_p2'] else 'no'} | "
                     f"{r['diff_semi']:.4f} | {r['diff_mc']:.4f} ({r['diff_mc_se']:.4f}) | {r['z_mc']:.1f} | "
                     f"{r['p_fail_A_semi']:.3f} | {r['p_fail_A_mc']:.3f} |")
        L.append("")
    return "\n".join(L)


def main(path: Path) -> Path:
    t0 = time.time()
    cfg = load_config(path)
    out_dir = ROOT / "results" / cfg["run_id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    scen_keys = list(cfg["scenarios"])
    cells = scan(cfg)
    t_scan = time.time() - t0
    summary = summarise(cells, scen_keys)
    ts = theta_star(cells, scen_keys)
    mc = mc_check(cfg, select_mc_cells(cfg, cells))
    cells.to_csv(out_dir / "cells.csv.gz", index=False)
    summary.to_csv(out_dir / "summary.csv", index=False)
    ts.to_csv(out_dir / "theta_star.csv", index=False)
    mc.to_csv(out_dir / "mc_check.csv", index=False)
    md = markdown(cfg, cells, summary, ts, mc)
    (out_dir / "summary.md").write_text(md, encoding="utf-8")
    manifest = {
        "run_id": cfg["run_id"], "git_hash": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")), "config_path": str(path.relative_to(ROOT)),
        "config": cfg, "seed": cfg["mc_check"]["seed"], "data_snapshots": [],
        "runtime_seconds": round(time.time() - t0, 1), "scan_seconds": round(t_scan, 1),
        "python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
        "pandas": pd.__version__,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    print(md)
    print(f"wrote {out_dir} in {manifest['runtime_seconds']} s")
    return out_dir


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_CONFIG)
