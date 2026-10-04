"""Stress pilot (ADR-0048 pt 3, ADR-0050): solvency-failure shares at alpha = 0 and the stress-tier selection.

Units: shares are decimals (share of seeds); no loss level enters the rule. Everything here runs on alpha = 0
cells only (`check_alpha_zero`), so no gap W(1) - W(alpha) exists or is computed; this module does not use
`metrics.inference`. Counts and shares only, no node label (G52, Hard Rule 6).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from financeos.config.experiment import ExperimentConfig, GridCell, resolve_key, row_index
from financeos.experiments.runner import G114_LABEL, RunOutput, caveats_of

DRAW_PREFIX = "draw_"  # ensemble draws of the band (ADR-0020); this module does not import metrics.inference

BAND = (0.10, 0.90)  # ADR-0048 pt 3: closed band for the median solvency-failure share over the draws
CREDIT_SHOCKS = ("rate", "housing", "combined")
ALPHA_PATH = ("adoption", "alpha")


class StressPilotError(ValueError):
    """A stress-row run that could see a gap (alpha != 0) or is otherwise inconsistent."""


def check_alpha_zero(cfg: ExperimentConfig, cells: Sequence[GridCell]) -> None:
    """Refuse alpha in the grid, a row that sets alpha, and any cell with alpha != 0 (ADR-0050 pt 4)."""
    if any(resolve_key(k) == ALPHA_PATH for k in cfg.grid):
        raise StressPilotError("a stress-row run has alpha = 0 only: alpha may not be a grid key "
                               "(ADR-0048 pt 3)")
    for d in cfg.stress_rows:
        for lev in d.levels:
            if any(resolve_key(k) == ALPHA_PATH for k in lev.params):
                raise StressPilotError(f"stress row {d.name!r} sets alpha: refused (ADR-0048 pt 3)")
    bad = [c.index for c in cells if c.config.adoption.alpha != 0.0]
    if bad:
        raise StressPilotError(f"cells {bad[:5]} have alpha != 0: a stress-row run has alpha = 0 only")


def shares(out: RunOutput, cfg: ExperimentConfig) -> pd.DataFrame:
    """One row per cell x network: share of seeds with >= 1 solvency failure (the selection measure), with
    >= 1 liquidity failure and with any failure (reported only)."""
    rows = []
    for c in out.cells:
        idx = row_index(cfg, c.params)
        sol = np.asarray(c.runs.values["F_solvency"]) >= 1
        liq = np.asarray(c.runs.values["F_liquidity"]) >= 1
        anyf = np.asarray(c.runs.values["F_n"]) >= 1
        for k, net in enumerate(c.runs.networks):
            rows.append({
                "cell_index": c.index,
                **c.params,
                "row_index": ",".join(str(i) for i in idx),
                "network": net,
                "solvency_failure_share": float(sol[:, k].mean()),
                "liquidity_failure_share": float(liq[:, k].mean()),
                "any_failure_share": float(anyf[:, k].mean()),
                "n_seeds": int(sol.shape[0]),
                "caveats": caveats_of(c),
            })
    return pd.DataFrame(rows)


def failure_map(sh: pd.DataFrame, cfg: ExperimentConfig) -> pd.DataFrame:
    """One row per cell: median / min / max over the ensemble draws of the solvency-failure share, the
    benchmarks' shares, the number of non-base rows, the index vector and the band flag (ADR-0050 pt 5)."""
    dims = [d.name for d in cfg.stress_rows]
    rows = []
    for ci, d in sh.groupby("cell_index", sort=True):
        first = d.iloc[0]
        draws = d[d["network"].str.startswith(DRAW_PREFIX)]
        if draws.empty:
            raise StressPilotError("the band has no ensemble draws: the rule takes the median over the draws")
        v = draws["solvency_failure_share"].to_numpy()
        idx = tuple(int(x) for x in str(first["row_index"]).split(","))
        med = float(np.median(v))
        rows.append({
            "cell_index": int(ci),
            "shock.type": first["shock.type"],
            **{k: first[k] for k in dims},
            "row_index": first["row_index"],
            "n_nonbase": sum(1 for i in idx if i > 0),
            "median_solvency_share_draws": med,
            "min_solvency_share_draws": float(v.min()),
            "max_solvency_share_draws": float(v.max()),
            **{f"solvency_share_{n}": float(x) for n, x in
               zip(d.loc[~d["network"].str.startswith(DRAW_PREFIX), "network"],
                   d.loc[~d["network"].str.startswith(DRAW_PREFIX), "solvency_failure_share"], strict=True)},
            "median_any_failure_share_draws": float(np.median(draws["any_failure_share"])),
            "median_liquidity_failure_share_draws": float(np.median(draws["liquidity_failure_share"])),
            "in_band": BAND[0] <= med <= BAND[1],
            "caveats": first["caveats"],
        })
    return pd.DataFrame(rows)


def select(fmap: pd.DataFrame, cfg: ExperimentConfig, shocks: Sequence[str] = CREDIT_SHOCKS) -> pd.DataFrame:
    """ADR-0048 pt 3: per shock type the in-band row vector with the fewest non-base rows, ties to the
    lexicographically smallest index vector (dimension order of the config); none -> the corner's shares."""
    dims = [d.name for d in cfg.stress_rows]
    corner = ",".join(str(len(d.levels) - 1) for d in cfg.stress_rows)
    out: list[dict[str, Any]] = []
    for shock in shocks:
        m = fmap[fmap["shock.type"] == shock]
        if m.empty:
            continue
        cand = m[m["in_band"]].copy()
        n_band = len(cand)
        if n_band:
            cand["_key"] = [tuple(int(x) for x in r.split(",")) for r in cand["row_index"]]
            cand = cand.sort_values(by=["n_nonbase", "_key"], kind="mergesort")
            best = cand.iloc[0]
            out.append({"shock.type": shock, "selected": True, "in_band_vectors": n_band,
                        **{k: best[k] for k in dims}, "row_index": best["row_index"],
                        "n_nonbase": int(best["n_nonbase"]),
                        "median_solvency_share_draws": best["median_solvency_share_draws"],
                        "min_solvency_share_draws": best["min_solvency_share_draws"],
                        "max_solvency_share_draws": best["max_solvency_share_draws"],
                        "note": "", "caveats": best["caveats"]})
        else:
            c = m[m["row_index"] == corner].iloc[0]
            out.append({"shock.type": shock, "selected": False, "in_band_vectors": 0,
                        **{k: "" for k in dims}, "row_index": "", "n_nonbase": np.nan,
                        "median_solvency_share_draws": np.nan, "min_solvency_share_draws": np.nan,
                        "max_solvency_share_draws": np.nan,
                        "note": (f"no row vector in band; most severe corner ({corner}): median "
                                 f"{c['median_solvency_share_draws']:.4g}, draws "
                                 f"{c['min_solvency_share_draws']:.4g}..{c['max_solvency_share_draws']:.4g}"),
                        "caveats": c["caveats"]})
    return pd.DataFrame(out)


def responsiveness(
    sh: pd.DataFrame, fmap: pd.DataFrame, shocks: Sequence[str] = CREDIT_SHOCKS
) -> pd.DataFrame:
    """Per shock type (reported only, never part of the rule): cells, cells where the solvency-failure share
    is 0 or 1 on every network (no response to the seeds, i.e. to the credit draws), cells with a draw median
    strictly inside (0, 1), and the highest median with its row vector(s)."""
    rows = []
    for shock in shocks:
        m = fmap[fmap["shock.type"] == shock]
        if m.empty:
            continue
        s = sh[sh["shock.type"] == shock]
        v = s["solvency_failure_share"]
        binary = (v.isin([0.0, 1.0])).groupby(s["cell_index"]).all()
        top = float(m["median_solvency_share_draws"].max())
        at = m[m["median_solvency_share_draws"] == top]["row_index"].tolist()
        rows.append({
            "shock.type": shock,
            "cells": len(m),
            "cells_share_0_or_1_on_every_network": int(binary.sum()),
            "cells_median_strictly_between_0_and_1": int(((m["median_solvency_share_draws"] > 0)
                                                          & (m["median_solvency_share_draws"] < 1)).sum()),
            "cells_median_1": int((m["median_solvency_share_draws"] == 1).sum()),
            "max_median": top,
            "row_vectors_at_max": ";".join(at[:6]) + (f";... ({len(at)} vectors)" if len(at) > 6 else ""),
            "caveats": m["caveats"].iloc[0],
        })
    return pd.DataFrame(rows)


def selected_overrides(sel_row: pd.Series, cfg: ExperimentConfig) -> dict[str, Any]:
    """The parameter values of a selected row vector (for the rq2 variants, ADR-0050 pt 9)."""
    out: dict[str, Any] = {}
    for d in cfg.stress_rows:
        lev = next(x for x in d.levels if x.label == sel_row[d.name])
        out.update(lev.params)
    return out


__all__ = ["BAND", "G114_LABEL", "StressPilotError", "check_alpha_zero", "failure_map", "select", "shares"]
