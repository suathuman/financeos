"""Pilot analysis (ADR-0045 pts 7-9): exploratory P2 table, primary-cell candidates, warnings stated before.

Units: gaps and losses CHF mn; p-values and shares decimals. Everything here is exploratory on pilot seeds and
is never a P2 decision (`metrics.inference.p2_decision` refuses pilot seeds by design).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from financeos.experiments.runner import CellOutput, RunOutput
from financeos.metrics.inference import DRAW_PREFIX, P2_RESAMPLES, p2_test

PILOT_LABEL = "pilot, exploratory, pilot seeds: not a P2 decision"
CREDIT_SHOCKS = ("rate", "housing", "combined")  # shock types with credit losses (liquidity has none)
CANDIDATE_THETA = 0.2  # ADR-0045 pt 8 (ADR-0017 pt 4)
CANDIDATE_SPREAD = 0.1  # base beta_spread (ADR-0019)
SET_A = {"accuracy_gain": 0.3, "rho_A": 0.8}  # base technology (base.yaml), outcome-blind set


def alpha_groups(out: RunOutput) -> list[tuple[dict[str, Any], dict[float, CellOutput]]]:
    """Cells grouped by every grid value except alpha, in first-appearance order."""
    groups: dict[tuple[Any, ...], tuple[dict[str, Any], dict[float, CellOutput]]] = {}
    for c in out.cells:
        if "alpha" not in c.params:
            continue
        rest = {k: v for k, v in c.params.items() if k != "alpha"}
        key = tuple(rest.items())
        groups.setdefault(key, (rest, {}))[1][float(c.params["alpha"])] = c
    return list(groups.values())


def p2_pilot(
    out: RunOutput, *, seed: int, resamples: int = P2_RESAMPLES
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per (group, network): single-split gap T and its one-sided bootstrap p (the pre-registered test,
    ADR-0048 pt 1, on pilot seeds) and the cross-fitted gap (secondary); per group: median T over the
    ensemble draws, share of draws with T > 0 and with p <= 0.05, benchmark gaps. pilot_v1 (archived) was
    made with the earlier cross-fitted statistic (git ca4ad38)."""
    rows, summary = [], []
    for gi, (rest, by_alpha) in enumerate(alpha_groups(out)):
        alphas = sorted(by_alpha)
        if 1.0 not in alphas or alphas[0] >= 1.0:
            continue
        nets = by_alpha[1.0].runs.networks
        group_rows = []
        for k, net in enumerate(nets):
            losses = {a: by_alpha[a].runs.column("L_sys", net) for a in alphas}
            rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(gi, k)))
            t = p2_test(losses, kappa=0.0, resamples=resamples, rng=rng)
            cf = t.cross_fit
            group_rows.append(
                {
                    "group": gi,
                    **rest,
                    "network": net,
                    "alpha_star": t.split.alpha_star,
                    "gap": t.split.gap,
                    "p_value": t.p_value,
                    "cross_fit_alpha_star_a": cf.alpha_star_a,
                    "cross_fit_alpha_star_b": cf.alpha_star_b,
                    "cross_fit_gap": cf.gap,
                    "resamples": resamples,
                    "status": PILOT_LABEL,
                }
            )
        rows += group_rows
        draws = [r for r in group_rows if r["network"].startswith(DRAW_PREFIX)]
        gaps = np.array([r["gap"] for r in draws])
        bench = {r["network"]: r["gap"] for r in group_rows if not r["network"].startswith(DRAW_PREFIX)}
        summary.append(
            {
                "group": gi,
                **rest,
                "n_draws": len(draws),
                "median_gap_draws": float(np.median(gaps)) if gaps.size else float("nan"),
                "min_gap_draws": float(gaps.min()) if gaps.size else float("nan"),
                "max_gap_draws": float(gaps.max()) if gaps.size else float("nan"),
                "share_draws_gap_pos": float(np.mean(gaps > 0)) if gaps.size else float("nan"),
                "share_draws_p05": float(np.mean([r["p_value"] <= 0.05 for r in draws]))
                if draws
                else float("nan"),
                **{f"gap_{k}": v for k, v in bench.items()},
                "status": PILOT_LABEL,
            }
        )
    return pd.DataFrame(rows), pd.DataFrame(summary)


def candidates(groups: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Primary-cell candidate sets of ADR-0045 pt 8 (rule fixed before the run). Set A: base technology per
    credit shock; set B: per credit shock, the (gain, rho_A) with the highest median draw gap at theta 0.2,
    beta_spread 0.1; ties to the lower rho_A, then the lower gain."""
    g = groups
    if g.empty or not {"accuracy_gain", "rho_A", "shock.type", "theta", "beta_spread"} <= set(g.columns):
        return {}
    base = g[(g["theta"] == CANDIDATE_THETA) & (g["beta_spread"] == CANDIDATE_SPREAD)]
    a = base[
        (base["accuracy_gain"] == SET_A["accuracy_gain"])
        & (base["rho_A"] == SET_A["rho_A"])
        & base["shock.type"].isin(CREDIT_SHOCKS)
    ]
    b_rows = []
    for shock in CREDIT_SHOCKS:
        s = base[base["shock.type"] == shock]
        if s.empty:
            continue
        s = s.sort_values(
            ["median_gap_draws", "rho_A", "accuracy_gain"], ascending=[False, True, True], kind="mergesort"
        )
        b_rows.append(s.iloc[0])
    return {"A (outcome-blind)": a, "B (pilot-ranked)": pd.DataFrame(b_rows)}


def ranking_note(groups: pd.DataFrame) -> list[str]:
    """How much of set B was decided by the tie rule: per credit shock, ranked groups at the top value."""
    if groups.empty or "shock.type" not in groups.columns:
        return []
    base = groups[(groups["theta"] == CANDIDATE_THETA) & (groups["beta_spread"] == CANDIDATE_SPREAD)]
    out = []
    for shock in CREDIT_SHOCKS:
        s = base[base["shock.type"] == shock]["median_gap_draws"]
        if s.empty:
            continue
        top = float(s.max())
        k = int((s == top).sum())
        if k > 1:
            out.append(f"- {shock}: {k} of {len(s)} ranked groups share the top median gap {top:.6g}: the "
                       "choice was made by the tie rule (lower rho_A, then lower gain), not by the gaps.")
    return out


def _band(out: RunOutput, cond: Mapping[str, Any], outcome: str) -> list[float]:
    """Means of `outcome` per network for the cells matching `cond` (flattened)."""
    vals: list[float] = []
    for c in out.cells:
        if all(c.params.get(k) == v for k, v in cond.items()):
            v = np.mean(c.runs.values[outcome], axis=0)
            vals += [float(x) for x in v]
    return vals


def failure_diagnostic(out: RunOutput) -> list[str]:
    """Counts of runs by (F_n, solvency failures, liquidity failures, first failure step) per shock type:
    counts only, no asset share or bank (G52)."""
    lines = []
    shocks = [s for s in ("rate", "housing", "liquidity", "combined")
              if any(c.params.get("shock.type") == s for c in out.cells)]
    for shock in shocks:
        cells = [c for c in out.cells if c.params.get("shock.type") == shock]
        cols = [np.concatenate([np.asarray(c.runs.values[k]).ravel() for c in cells])
                for k in ("F_n", "F_solvency", "F_liquidity", "TTF")]
        combos, counts = np.unique(np.column_stack(cols), axis=0, return_counts=True)
        parts = [f"F_n {a:g} (solvency {b:g}, liquidity {c:g}, first failure step {d:g}): {n} runs"
                 for (a, b, c, d), n in zip(combos, counts, strict=True)]
        lines.append(f"- {shock}: " + "; ".join(parts) + f" (of {int(counts.sum())})")
    return lines


def advance_warnings(out: RunOutput, housing_drop: float) -> list[str]:
    """Pilot numbers behind the warnings stated in advance (ADR-0045 pt 9). Text lines with values from the
    runs."""
    lines = []
    grid = {k for c in out.cells for k in c.params}
    if {"alpha", "rho_A", "theta", "beta_spread", "accuracy_gain", "shock.type"} <= grid:
        lines.append(
            "- Approval share 0.97 (ADR-0038 pt 12): relative change of mean direct credit loss from "
            "alpha 0 to alpha 1 (rho_A 0, theta 0, beta_spread 0.1), range over networks:"
        )
        for g in sorted({c.params["accuracy_gain"] for c in out.cells}):
            for shock in CREDIT_SHOCKS:
                base = {
                    "rho_A": 0.0,
                    "theta": 0.0,
                    "beta_spread": 0.1,
                    "accuracy_gain": g,
                    "shock.type": shock,
                }
                l0 = np.array(_band(out, {**base, "alpha": 0.0}, "direct_credit_loss"))
                l1 = np.array(_band(out, {**base, "alpha": 1.0}, "direct_credit_loss"))
                if l0.size and l1.size and np.all(l0 > 0):
                    rel = l1 / l0 - 1.0
                    lines.append(f"  - gain {g}, {shock}: {rel.min():+.4%} to {rel.max():+.4%}")
    hp = [c for c in out.cells if c.params.get("shock.type") in ("housing", "combined")]
    if hp:
        hpi = np.concatenate([np.mean(c.runs.values["HPI"], axis=0) for c in hp])
        dev = hpi - (1.0 - housing_drop)
        lines.append(
            f"- Housing feedback with o at its lower bound (ADR-0039 pt 5): mean HPI at the horizon over "
            f"the housing / combined cells and networks {hpi.min():.6f} to {hpi.max():.6f}; the part "
            f"beyond the scenario fall (1 - {housing_drop}) is {dev.min():+.2e} to {dev.max():+.2e}. "
            "With loss_steps 1 only the step-1 index (the scenario fall) reaches losses (ADR-0040 pt 5)."
        )
    return lines


def ai_comparison(out: RunOutput, main_npz: Any, main_cells: pd.DataFrame, keys: Sequence[str]) -> list[str]:
    """Unsourced AI variant vs the main pilot on the same seeds and networks (paired): reactions, L_sys, mtm
    loss, dCredit differences. `main_npz`: loaded runs.npz of the main pilot; `keys`: grid keys shared by both
    runs."""
    lookup = {tuple(row[k] for k in keys): int(row["cell_index"]) for _, row in main_cells.iterrows()}
    d_l, d_mtm, d_cr, react = [], [], [], []
    for c in out.cells:
        idx = lookup.get(tuple(c.params[k] for k in keys))
        if idx is None:
            continue
        d_l.append(np.abs(c.runs.values["L_sys"] - main_npz[f"{idx:05d}/L_sys"]).max())
        d_mtm.append(np.abs(c.runs.values["mtm_loss"] - main_npz[f"{idx:05d}/mtm_loss"]).max())
        d_cr.append(float((c.runs.values["dCredit"] - main_npz[f"{idx:05d}/dCredit"]).min()))
        steps = max(int(k.split("_w")[1]) for k in c.runs.values if k.startswith("ABRI_w"))
        react.append(float(np.max(c.runs.values[f"ABRI_w{steps}"])))
    if not d_l:
        return ["- No paired main-pilot cell found."]
    n_react = int(np.sum(np.array(react) > 0))
    return [
        f"- Paired with the main pilot (same seeds, networks): {len(d_l)} cells; cells where some bank "
        "reacted "
        f"in some run (ABRI at w = T > 0): {n_react}.",
        f"- max |L_sys(AI on) - L_sys(main)| over runs: {max(d_l):.6g} CHF mn; max |mtm loss difference|: "
        f"{max(d_mtm):.6g} CHF mn (s_sell = 0: no AI-driven sale, ADR-0039 pt 10).",
        f"- most negative dCredit(AI on) - dCredit(main) over runs: {min(d_cr):.6g} (lending cut k_cut).",
    ]
