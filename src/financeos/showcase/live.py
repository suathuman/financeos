"""Live engine explorer for the demo (ADR-0091). Exploratory: never a result of the study.

One call runs the full engine (`engine.run.run`) on the committed 30-bank 2025 state for a handful of
seeds and returns *aggregate* outcomes per seed only (systemic loss and its components, number of failed
sample banks): no per-bank outcome leaves this module (Hard Rule 6). Base model: the `pd_pilot_v3.yaml`
model (its combined shock and failure rule, see `base_facts`) with the PD-bias channel off; `severity`
multiplies both macro loadings of the credit segments (severity 1 = the base calibration, as in
`scripts/audit_2026_10_06.py`). Seeds come from the `demo_live` block of `experiments/seed_registry.yaml`.
rho_A is a latent mechanism parameter (Hard Rule 3), not a measured property of Swiss banks.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from financeos.config import deep_merge, load_config
from financeos.config.schema import ModelConfig, build
from financeos.credit.decisions import CreditShock
from financeos.engine.failure import REGULATORY_MINIMUM_TOTAL_CAPITAL
from financeos.engine.run import run
from financeos.experiments.runner import load_state
from financeos.showcase.sources import ROOT

SEED_START = 9_100_000  # demo_live block, experiments/seed_registry.yaml
SEED_COUNT = 200
BASE_CONFIG = ROOT / "experiments" / "configs" / "pd_pilot_v3.yaml"
SHOCK_TYPES = ("combined", "rate", "housing")
LABEL = "Exploratory live run, not a result of the study (ADR-0091)."


@dataclass(frozen=True)
class Scenario:
    """Inputs of one live scenario. alpha: share of banks (by size) on the shared model; rho_A: error
    correlation among adopters (latent); accuracy_gain: sigma_H - sigma_A; theta: model-level error share
    (latent,
    ADR-0017; 0.2 is the primary value of ADR-0048); severity: macro-loading multiplier."""

    shock: str = "combined"
    severity: float = 1.0
    alpha: float = 0.7
    rho_A: float = 0.8
    accuracy_gain: float = 0.3
    theta: float = 0.2
    n_seeds: int = 20

    def __post_init__(self) -> None:
        if self.shock not in SHOCK_TYPES:
            raise ValueError(f"shock must be one of {SHOCK_TYPES}")
        if not 0.0 < self.severity <= 10.0:
            raise ValueError("severity must be in (0, 10]")
        if not (0.0 <= self.alpha <= 1.0 and 0.0 <= self.rho_A <= 1.0):
            raise ValueError("alpha and rho_A must be in [0, 1]")
        if not 0.0 <= self.accuracy_gain < 0.8:
            raise ValueError("accuracy_gain must be in [0, sigma_H = 0.8)")
        if not 0.0 <= self.theta <= 1.0:
            raise ValueError("theta must be in [0, 1]")
        if not 1 <= self.n_seeds <= SEED_COUNT:
            raise ValueError(f"n_seeds must be in [1, {SEED_COUNT}]")


@lru_cache(maxsize=1)
def _base_raw() -> dict[str, Any]:
    raw = load_config(BASE_CONFIG).model_raw
    return deep_merge(raw, {"channels": {"pd_bias": False}})


def base_facts() -> dict[str, Any]:
    """Shock and failure rule of the base model, read from the config (for labels; nothing typed)."""
    raw = _base_raw()
    thr = raw["failure"]["solvency_threshold"]
    f_e = REGULATORY_MINIMUM_TOTAL_CAPITAL if thr == "regulatory_minimum" else float(thr)
    return {
        "size_bp": raw["shock"]["size_bp"],
        "housing_drop_pct": raw["shock"]["housing_drop"] * 100,
        "failure_pct": f_e * 100,
        "n_banks": raw["n_banks"],
    }


def severity_label() -> str:
    f = base_facts()
    return f"1 = base calibration: +{f['size_bp']:g} bp, −{f['housing_drop_pct']:g}% house prices"


def setting_label() -> str:
    f = base_facts()
    return (
        f"{f['n_banks']}-bank 2025 state, maximum-entropy interbank network, failure below "
        f"{f['failure_pct']:g}% of RWA."
    )


def model_for(sc: Scenario) -> ModelConfig:
    raw = _base_raw()
    seg: dict[str, Any] = {}
    for name in ("mortgage", "corporate"):
        base = raw["credit"][name]
        seg[name] = {
            "macro_per_bp": base["macro_per_bp"] * sc.severity,
            "macro_per_housing_drop": base["macro_per_housing_drop"] * sc.severity,
        }
    over = {
        "shock": {"type": sc.shock},
        "adoption": {"alpha": sc.alpha},
        "credit": {"rho_A": sc.rho_A, "accuracy_gain": sc.accuracy_gain, "theta": sc.theta, **seg},
    }
    return build(ModelConfig, deep_merge(raw, over))


@lru_cache(maxsize=4)
def _state(sample_key: str) -> Any:
    return load_state(model_for(Scenario()))[0]


def run_scenario(sc: Scenario) -> pd.DataFrame:
    """One row per seed: L_sys (total and components), direct credit loss, failed sample banks (CHF mn).
    Deterministic in `sc` (fixed seeds), so results are memoised; a copy is returned."""
    return _run_cached(sc).copy()


@lru_cache(maxsize=512)
def _run_cached(sc: Scenario) -> pd.DataFrame:
    mc = model_for(sc)
    state = _state("2025_v2")
    rows = []
    for seed in range(SEED_START, SEED_START + sc.n_seeds):
        r = run(mc, state, state.network.T.copy(), CreditShock.from_config(mc), seed)
        bank = np.asarray(r.is_bank, dtype=bool)
        rows.append(
            {
                "seed": seed,
                "L_sys": r.loss.total,
                "shareholders_banks": r.loss.shareholders_banks,
                "shareholders_rest": r.loss.shareholders_rest,
                "external_creditors": r.loss.ext,
                "senior": r.loss.senior,
                "deadweight": r.loss.deadweight,
                "direct_credit_loss": r.direct_credit_loss,
                "failed_banks": int((r.failed & bank).sum()),
                "failed_solvency": int((r.failed_solvency & bank).sum()),
                "failed_liquidity": int((r.failed_liquidity & bank).sum()),
            }
        )
    return suppress(pd.DataFrame(rows))


SUPPRESSED = (
    "shareholders_banks",
    "shareholders_rest",
    "external_creditors",
    "senior",
    "deadweight",
    "direct_credit_loss",
)


def suppress(runs: pd.DataFrame) -> pd.DataFrame:
    """Re-identification rule of ADR-0045 pt 10 (G52), applied per scenario.

    If any run has 0 < failed banks < 3, the deadweight cost (c_dw x a failed bank's assets) and everything it
    can be recovered from (direct loss and the other L_sys components) are set to NaN; L_sys and failure
    counts stay."""
    out = runs.copy()
    hit = bool(((out["failed_banks"] > 0) & (out["failed_banks"] < 3)).any())
    out["suppressed"] = hit
    if hit:
        out.loc[:, list(SUPPRESSED)] = float("nan")
    return out


def summary(runs: pd.DataFrame) -> dict[str, float]:
    """Mean, 95th percentile and maximum of L_sys over seeds; mean failures; amplification L_sys / direct."""
    loss = runs["L_sys"].to_numpy()
    direct = runs["direct_credit_loss"].to_numpy()
    return {
        "mean_L_sys": float(loss.mean()),
        "p95_L_sys": float(np.quantile(loss, 0.95)),
        "max_L_sys": float(loss.max()),
        "mean_failed": float(runs["failed_banks"].mean()),
        "share_runs_with_failure": float((runs["failed_banks"] > 0).mean()),
        "amplification": float(loss.sum() / direct.sum())
        if np.isfinite(direct).all() and direct.sum() > 0
        else float("nan"),
    }


def worlds(base: Scenario) -> pd.DataFrame:
    """The adoption worlds of docs/06 section 1, on the same seeds: nobody adopts (alpha 0), everybody
    adopts a
    model with independent errors (alpha 1, rho_A 0), everybody adopts the shared model (alpha 1, base
    rho_A)."""
    specs = [
        ("In-house models (alpha 0)", replace(base, alpha=0.0)),
        ("All adopt, uncorrelated borrower errors (rho_A 0)", replace(base, alpha=1.0, rho_A=0.0)),
        (f"All adopt, correlated borrower errors (rho_A {base.rho_A:g})", replace(base, alpha=1.0)),
    ]
    rows = []
    for name, sc in specs:
        runs = run_scenario(sc)
        rows.append({"world": name, **summary(runs)})
    return pd.DataFrame(rows)


def paired_effect(base: Scenario, severities: tuple[float, ...]) -> pd.DataFrame:
    """Adoption effect on the same seeds: L_sys(base alpha) - L_sys(alpha 0) per seed, then mean and a
    normal 95% interval over seeds (paired design: common random numbers), and the mean difference in
    failed banks."""
    rows = []
    for sev in severities:
        a = run_scenario(replace(base, severity=sev, alpha=0.0))
        b = run_scenario(replace(base, severity=sev))
        d = (b["L_sys"] - a["L_sys"]).to_numpy()
        half = 1.96 * d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float("nan")
        rows.append(
            {
                "severity": sev,
                "alpha": base.alpha,
                "diff_mean": float(d.mean()),
                "diff_lo": float(d.mean() - half),
                "diff_hi": float(d.mean() + half),
                "diff_pct": float(d.mean() / a["L_sys"].mean() * 100),
                "failed_diff": float((b["failed_banks"] - a["failed_banks"]).mean()),
            }
        )
    return pd.DataFrame(rows)


def effect_reading(effect: pd.DataFrame) -> str:
    """One sentence on the paired adoption effect, formatted from the table."""
    below = int((effect["diff_hi"] < 0).sum())
    above = int((effect["diff_lo"] > 0).sum())
    n = len(effect)
    alpha = float(effect["alpha"].iloc[0])
    return (
        f"Moving from in-house models to adoption α {alpha:g} changes mean systemic loss by "
        f"{effect['diff_pct'].min():+.2f}% to {effect['diff_pct'].max():+.2f}% across the {n} severities; "
        f"the 95% interval lies below zero at {below} and above zero at {above} of them. "
        + (
            "At this setting the more accurate shared model lowers systemic loss: no fragility wedge."
            if below and not above
            else "At this setting adoption raises systemic loss somewhere: a fragility wedge."
            if above
            else "No adoption effect is distinguishable from zero at this setting."
        )
    )


def severity_curve(base: Scenario, severities: tuple[float, ...]) -> pd.DataFrame:
    """Mean / p95 L_sys and mean failures against severity, for alpha 0 and the base alpha, same seeds."""
    rows = []
    for sev in severities:
        for alpha in sorted({0.0, base.alpha}):
            sc = replace(base, severity=sev, alpha=alpha)
            rows.append({"severity": sev, "alpha": alpha, **summary(run_scenario(sc))})
    return pd.DataFrame(rows)
