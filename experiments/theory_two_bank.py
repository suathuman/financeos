"""Two-bank P1/P2 region scan (spec section 10, ADR-0013). Writes results/<run_id>/ with a manifest.

Usage: uv run python experiments/theory_two_bank.py [experiments/configs/theory/two_bank.yaml]

Outputs (results/ is not committed; numbers in docs/outputs/theory_note.md come from summary.md):
  cells.csv      one row per (scenario, accuracy_gain, rho_A)
  summary.csv    one row per scenario: region sizes, overlap with the volatility benchmark, max EXT
  mc_check.csv   Monte Carlo (theory.one_factor) check of the max-EXT cell of each checked scenario
  summary.md     marginal tables used in the theory note
  manifest.json  git hash, dirty flag, config, seed, runtime, library versions
"""
from __future__ import annotations

import itertools
import json
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy
import yaml

from financeos.theory.one_factor import ToyConfig, simulate
from financeos.theory.two_bank import TwoBankConfig, analyse

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "experiments" / "configs" / "theory" / "two_bank.yaml"
TOP_KEYS = {"run_id", "base", "cells", "scenarios", "mc_check"}
CELL_KEYS = {"accuracy_gain", "rho_A"}
MC_KEYS = {"seed", "n_draws", "max_n_borrowers"}


def load_config(path: Path) -> dict[str, Any]:
    cfg = yaml.safe_load(path.read_text())
    if set(cfg) != TOP_KEYS:
        raise ValueError(f"top-level keys must be {sorted(TOP_KEYS)}, got {sorted(cfg)}")
    base_keys = {f for f in TwoBankConfig.__dataclass_fields__} - {"sigma_A", "rho_A"}
    if set(cfg["base"]) != base_keys:
        raise ValueError(f"base keys must be {sorted(base_keys)}, got {sorted(cfg['base'])}")
    if set(cfg["cells"]) != CELL_KEYS:
        raise ValueError(f"cells keys must be {sorted(CELL_KEYS)}")
    if not set(cfg["scenarios"]) <= base_keys:
        raise ValueError(f"unknown scenario keys: {sorted(set(cfg['scenarios']) - base_keys)}")
    if set(cfg["mc_check"]) != MC_KEYS:
        raise ValueError(f"mc_check keys must be {sorted(MC_KEYS)}")
    return cfg


def _linspace(spec: dict[str, Any]) -> np.ndarray:
    return np.round(np.linspace(spec["start"], spec["stop"], spec["num"]), 10)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def scan(cfg: dict[str, Any]) -> pd.DataFrame:
    gains, rhos = _linspace(cfg["cells"]["accuracy_gain"]), _linspace(cfg["cells"]["rho_A"])
    keys = list(cfg["scenarios"])
    rows = []
    for sid, values in enumerate(itertools.product(*(cfg["scenarios"][k] for k in keys))):
        scen = dict(zip(keys, values, strict=True))
        base = {**cfg["base"], **scen}
        for g in gains:
            for rho in rhos:
                tb = TwoBankConfig(sigma_A=float(base["sigma_H"] - g), rho_A=float(rho), **base)
                out = analyse(tb)
                aa, ah, hh = (out.profiles[p] for p in (("A", "A"), ("A", "H"), ("H", "H")))
                dec = out.decomposition[out.alpha_star] if out.alpha_star < 1.0 else None
                rows.append({
                    "scenario": sid, **scen, "accuracy_gain": g, "sigma_A": tb.sigma_A, "rho_A": rho,
                    "W0": out.welfare[0.0], "W05": out.welfare[0.5], "W1": out.welfare[1.0],
                    "equilibria": " ".join(f"{a:g}" for a in out.equilibria), "alpha_star": out.alpha_star,
                    "ext": out.ext, "ext_rel": out.ext / out.welfare[out.alpha_star] if out.ext else 0.0,
                    "in_p2": out.in_p2, "in_vol": out.in_volatility_region,
                    "sahoo_large_n": out.sahoo_large_n,
                    "alpha_star_vol": out.alpha_star_volatility,
                    "mean_loss_A": aa.mean_loss[0], "mean_loss_H": hh.mean_loss[0],
                    "p_fail_A": aa.p_fail[0], "p_fail_H": hh.p_fail[0],
                    "p_both_AA": aa.p_both, "p_both_AH": ah.p_both, "p_both_HH": hh.p_both,
                    "loss_corr_AA": aa.loss_corr, "loss_corr_AH": ah.loss_corr,
                    "d_credit": dec["credit"] if dec else np.nan,
                    "d_marginal": dec["marginal_failure"] if dec else np.nan,
                    "d_joint": dec["joint_failure"] if dec else np.nan,
                })
    return pd.DataFrame(rows)


def summarise(cells: pd.DataFrame, scen_keys: list[str]) -> pd.DataFrame:
    def one(g: pd.DataFrame) -> pd.Series:
        p2, vol = g["in_p2"], g["in_vol"]
        best = g.loc[g["ext"].idxmax()]
        return pd.Series({
            "n_cells": len(g), "n_p2": int(p2.sum()), "n_vol": int(vol.sum()),
            "n_sahoo_large_n": int(g["sahoo_large_n"].sum()),
            "n_p2_and_vol": int((p2 & vol).sum()), "n_p2_not_vol": int((p2 & ~vol).sum()),
            "n_vol_not_p2": int((vol & ~p2).sum()),
            "n_p2_with_pA_gt_pH": int((p2 & (g["p_fail_A"] > g["p_fail_H"])).sum()),
            "max_ext": best["ext"], "max_ext_rel": best["ext_rel"],
            "argmax_gain": best["accuracy_gain"] if best["ext"] > 0 else np.nan,
            "argmax_rho": best["rho_A"] if best["ext"] > 0 else np.nan,
        })
    return cells.groupby(["scenario", *scen_keys], sort=True).apply(one, include_groups=False).reset_index()


def mc_check(cfg: dict[str, Any], cells: pd.DataFrame, summary: pd.DataFrame) -> pd.DataFrame:
    mc = cfg["mc_check"]
    rows = []
    todo = summary[(summary["n_p2"] > 0) & (summary["macro_sd"] == 0.0)
                   & (summary["n_borrowers"] <= mc["max_n_borrowers"])]
    for _, s in todo.iterrows():
        c = cells[(cells["scenario"] == s["scenario"]) & cells["in_p2"]]
        best = c.loc[c["ext"].idxmax()]
        base = {**cfg["base"], **{k: s[k] for k in cfg["scenarios"]}}
        toy = ToyConfig(
            n_banks=2, n_borrowers=int(base["n_borrowers"]), approval_share=base["approval_share"],
            sigma_shared=float(best["sigma_A"]), sigma_inhouse=base["sigma_H"],
            rho_shared=float(best["rho_A"]),
            macro_loading=base["macro_loading"], default_threshold=base["default_threshold"],
            stress_shock=base["stress_shock"], lgd=base["lgd"], capital_ratio=float(base["capital_ratio"]),
            firesale_scale=float(base["failure_cost"]), firesale_convexity=float(base["convexity"]),
            n_draws=int(mc["n_draws"]),
        )
        w = {a: simulate(toy, a, seed=int(mc["seed"]))["system_loss"] for a in (0.0, 0.5, 1.0)}
        a_star = float(best["alpha_star"])
        diff = w[1.0] - w[a_star]                       # paired (common random numbers)
        se = float(diff.std(ddof=1) / np.sqrt(len(diff)))
        rows.append({
            "scenario": int(s["scenario"]), "accuracy_gain": best["accuracy_gain"], "rho_A": best["rho_A"],
            "alpha_star": a_star, "ext_semi_analytic": best["ext"], "ext_mc": float(diff.mean()),
            "ext_mc_se": se,
            "z_mc": float(diff.mean()) / se if se > 0 else np.nan,
            "W1_semi": best["W1"], "W1_mc": float(w[1.0].mean()),
        })
    return pd.DataFrame(rows)


def marginal_tables(summary: pd.DataFrame, scen_keys: list[str]) -> str:
    lines = []
    total = int(summary["n_cells"].sum())
    lines.append(f"Scenarios: {len(summary)}; cells per scenario: {int(summary['n_cells'].iloc[0])}; "
                 f"total cells: {total}.\n")
    tot = summary[["n_p2", "n_vol", "n_sahoo_large_n", "n_p2_and_vol", "n_p2_not_vol", "n_vol_not_p2",
                   "n_p2_with_pA_gt_pH"]].sum().astype(int)
    lines.append("| Total cells | P2 | Volatility region (N=2) | Large-N threshold | P2 and vol | "
                 "P2 not vol | "
                 "vol not P2 | P2 with P_A > P_H |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    lines.append(f"| {total} | {tot['n_p2']} | {tot['n_vol']} | {tot['n_sahoo_large_n']} "
                 f"| {tot['n_p2_and_vol']} "
                 f"| {tot['n_p2_not_vol']} | {tot['n_vol_not_p2']} | {tot['n_p2_with_pA_gt_pH']} |\n")
    for key in scen_keys:
        if summary[key].nunique() < 2:
            continue
        g = summary.groupby(key).agg(cells=("n_cells", "sum"), p2=("n_p2", "sum"), vol=("n_vol", "sum"),
                                     scen_with_p2=("n_p2", lambda s: int((s > 0).sum())),
                                     scen=("n_p2", "size"), max_ext=("max_ext", "max"),
                                     max_ext_rel=("max_ext_rel", "max"))
        lines.append(f"By `{key}`:\n")
        lines.append(f"| {key} | P2 cells / cells | share | scenarios with P2 / scenarios | "
                     "vol-region cells | "
                     "max EXT | max EXT / W(alpha*) |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for v, r in g.iterrows():
            lines.append(f"| {v:g} | {int(r.p2)} / {int(r.cells)} | {r.p2 / r.cells:.1%} | "
                         f"{int(r.scen_with_p2)} / {int(r.scen)} | {int(r.vol)} | {r.max_ext:.4f} | "
                         f"{r.max_ext_rel:.1%} |")
        lines.append("")
    return "\n".join(lines)


def main(path: Path) -> Path:
    t0 = time.time()
    cfg = load_config(path)
    out_dir = ROOT / "results" / cfg["run_id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    scen_keys = list(cfg["scenarios"])
    cells = scan(cfg)
    summary = summarise(cells, scen_keys)
    mc = mc_check(cfg, cells, summary)
    cells.to_csv(out_dir / "cells.csv", index=False)
    summary.to_csv(out_dir / "summary.csv", index=False)
    mc.to_csv(out_dir / "mc_check.csv", index=False)
    md = marginal_tables(summary, scen_keys)
    if len(mc):
        agree = int(((mc["ext_mc"] > 0) & (mc["z_mc"] > 2)).sum())
        ext_err = float(np.median(np.abs(mc["ext_semi_analytic"] - mc["ext_mc"])))
        w1_err = float(np.median(np.abs(mc["W1_semi"] / mc["W1_mc"] - 1)))
        md += (f"\nMonte Carlo check (one_factor, {cfg['mc_check']['n_draws']} draws, seed "
               f"{cfg['mc_check']['seed']}): {len(mc)} max-EXT cells checked; MC EXT > 0 with z > 2 in "
               f"{agree}; median |EXT_semi - EXT_mc| = {ext_err:.4f}; "
               f"median relative error of W(1) = {w1_err:.2%}.\n")
    (out_dir / "summary.md").write_text(md)
    manifest = {
        "run_id": cfg["run_id"], "git_hash": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")), "config_path": str(path.relative_to(ROOT)),
        "config": cfg, "seed": cfg["mc_check"]["seed"], "data_snapshots": [],
        "runtime_seconds": round(time.time() - t0, 1), "python": platform.python_version(),
        "numpy": np.__version__, "scipy": scipy.__version__, "pandas": pd.__version__,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    print(md)
    print(f"wrote {out_dir} in {manifest['runtime_seconds']} s")
    return out_dir


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_CONFIG)
