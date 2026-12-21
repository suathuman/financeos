"""Research API (docs/06 section 5, docs/02 `api`, ADR-0092): a thin wrapper over the engine and the theory.

`run_scenario(...)` runs the full systemic engine (`engine.run.run`) on the committed 30-bank 2025 state for a
block of seeds and returns *aggregate* outcomes only, as plain JSON types (Hard Rule 6: no per-bank output).
`equilibrium(...)` solves the two-bank adoption game and the planner problem for one parameter cell.

Every call is exploratory, never a result of the study: seeds must lie inside one registered `exploratory`
block of `experiments/seed_registry.yaml` (ADR-0045 pt 4), so a confirmatory run can never reuse them.
Base model: `experiments/configs/pd_pilot_v3.yaml` with the PD-bias channel off; `severity` multiplies both
macro loadings of the credit segments (1 = the base calibration). rho_A and theta are latent mechanism
parameters (Hard Rule 3). Money in CHF mn.

Quickstart::

    from financeos import api
    out = api.run_scenario(shock="combined", rho=0.8, alpha=0.7, network="maximum_entropy", n_seeds=10)
    out["per_network"]["maxent"]["L_sys_mean"]      # mean systemic loss, CHF mn
    api.equilibrium(accuracy_gain=0.05, rho_A=1.0)["in_p2"]
"""

from __future__ import annotations

import copy
import hashlib
import math
import numbers
import subprocess
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
import yaml

from financeos.config import deep_merge, load_config
from financeos.config.schema import ModelConfig, build
from financeos.credit.decisions import CreditShock
from financeos.engine.run import band_for_config, run
from financeos.experiments.registry import REGISTRY, SeedRegistryError, check_seeds, load_registry
from financeos.experiments.runner import load_state
from financeos.provenance import IN_CHECKOUT, REPO_ROOT, package_version
from financeos.theory.two_bank import TwoBankConfig, analyse

__all__ = [
    "DEFAULT_SEED",
    "LABEL",
    "NETWORKS",
    "SHOCK_TYPES",
    "SeedRegistryError",
    "equilibrium",
    "model_config",
    "network_seed",
    "per_seed_runs",
    "run_scenario",
    "suppress",
    "system_state",
]

BASE_CONFIG = REPO_ROOT / "experiments" / "configs" / "pd_pilot_v3.yaml"
THEORY_CONFIG = REPO_ROOT / "experiments" / "configs" / "theory" / "two_bank.yaml"
DEFAULT_SEED = 9_100_000  # demo_live block (exploratory), experiments/seed_registry.yaml
SHOCK_TYPES = ("combined", "rate", "housing")
NETWORKS = ("ensemble", "maximum_entropy")
LABEL = "Exploratory run, not a result of the study (ADR-0092)."
SIGMA_H = 0.8
SUPPRESSED = (
    "shareholders_banks",
    "shareholders_rest",
    "external_creditors",
    "senior",
    "deadweight",
    "direct_credit_loss",
)
COMPONENTS = SUPPRESSED[:5]
BAND_TOL = 1e-9  # relative width below which a network band counts as flat (float noise)


@lru_cache(maxsize=1)
def _base_raw_cached() -> dict[str, Any]:
    raw = load_config(BASE_CONFIG).model_raw
    return deep_merge(raw, {"channels": {"pd_bias": False}})


def _base_raw() -> dict[str, Any]:
    """Base model config (PD-bias channel off) as a fresh deep copy: callers cannot alter the cached one."""
    return copy.deepcopy(_base_raw_cached())


def network_seed() -> int:
    """Seed of the reconstructed-network band: `experiment.network_seed` of the base config."""
    with BASE_CONFIG.open(encoding="utf-8") as f:
        return int(yaml.safe_load(f)["experiment"]["network_seed"])


def _real(name: str, x: Any) -> float:
    """A finite real number; bool, str, None and NaN / inf are refused (ValueError)."""
    if isinstance(x, bool) or not isinstance(x, numbers.Real) or not math.isfinite(float(x)):
        raise ValueError(f"{name} must be a finite real number, got {x!r}")
    return float(x)


def _integer(name: str, x: Any) -> int:
    """An integer (Python or numpy); bool, float and str are refused (ValueError)."""
    if isinstance(x, bool) or not isinstance(x, numbers.Integral):
        raise ValueError(f"{name} must be an integer, got {x!r}")
    return int(x)


def _check(
    shock: str, severity: float, alpha: float, rho: float, accuracy_gain: float, theta: float, network: str
) -> None:
    if shock not in SHOCK_TYPES:
        raise ValueError(f"shock must be one of {SHOCK_TYPES}")
    for name, x in (
        ("severity", severity),
        ("alpha", alpha),
        ("rho", rho),
        ("accuracy_gain", accuracy_gain),
        ("theta", theta),
    ):
        _real(name, x)
    if not 0.0 < severity <= 10.0:
        raise ValueError("severity must be in (0, 10]")
    if not (0.0 <= alpha <= 1.0 and 0.0 <= rho <= 1.0):
        raise ValueError("alpha and rho must be in [0, 1]")
    if not 0.0 <= accuracy_gain < SIGMA_H:
        raise ValueError(f"accuracy_gain must be in [0, sigma_H = {SIGMA_H:g})")
    if not 0.0 <= theta <= 1.0:
        raise ValueError("theta must be in [0, 1]")
    if network not in NETWORKS:
        raise ValueError(f"network must be one of {NETWORKS}")


def model_config(
    shock: str = "combined",
    severity: float = 1.0,
    alpha: float = 0.7,
    rho: float = 0.8,
    accuracy_gain: float = 0.3,
    theta: float = 0.2,
    network: str = "ensemble",
) -> ModelConfig:
    """Validated model config of one scenario (base config + overrides)."""
    _check(shock, severity, alpha, rho, accuracy_gain, theta, network)
    raw = _base_raw()
    seg: dict[str, Any] = {}
    for name in ("mortgage", "corporate"):
        b = raw["credit"][name]
        seg[name] = {
            "macro_per_bp": b["macro_per_bp"] * severity,
            "macro_per_housing_drop": b["macro_per_housing_drop"] * severity,
        }
    over = {
        "shock": {"type": shock},
        "adoption": {"alpha": alpha},
        "credit": {"rho_A": rho, "accuracy_gain": accuracy_gain, "theta": theta, **seg},
        "network": {"method": network},
    }
    return build(ModelConfig, deep_merge(raw, over))


@lru_cache(maxsize=1)
def system_state() -> Any:
    """The committed 30-bank 2025 system state of the base config (built once per process)."""
    return load_state(model_config())[0]


@lru_cache(maxsize=1)
def _networks_cached() -> dict[str, np.ndarray]:
    nets = band_for_config(model_config(), system_state(), network_seed())
    for x in nets.values():
        x.flags.writeable = False  # the engine copies before use; callers cannot corrupt the band
    return nets


def _networks() -> dict[str, np.ndarray]:
    return dict(_networks_cached())


def _network_set(network: str) -> dict[str, np.ndarray]:
    if network == "maximum_entropy":
        # the state's own maximum-entropy network (X, i lends to j); equals the band's maxent member (test)
        return {"maxent": system_state().network.T}
    return _networks()


def per_seed_runs(mc: ModelConfig, network: np.ndarray, seeds: range) -> pd.DataFrame:
    """One row per seed: L_sys and its components, direct credit loss, failed sample banks (CHF mn, counts).
    Aggregates only, with the re-identification rule applied (`suppress`)."""
    return suppress(_raw_runs(mc, network, seeds))


def _raw_runs(mc: ModelConfig, network: np.ndarray, seeds: range) -> pd.DataFrame:
    state = system_state()
    rows = []
    for seed in seeds:
        r = run(mc, state, network.copy(), CreditShock.from_config(mc), seed)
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
    return pd.DataFrame(rows)


def suppress(runs: pd.DataFrame) -> pd.DataFrame:
    """Re-identification rule of ADR-0045 pt 10 (G52), applied per scenario and network.

    If any run has 0 < failed banks < 3, the deadweight cost (c_dw x a failed bank's assets) and everything it
    can be recovered from (direct loss and the other L_sys components) are set to NaN; L_sys and failure
    counts stay."""
    out = runs.copy()
    hit = bool(((out["failed_banks"] > 0) & (out["failed_banks"] < 3)).any())
    out["suppressed"] = hit
    if hit:
        out.loc[:, list(SUPPRESSED)] = float("nan")
    return out


def _num(x: float) -> float | None:
    return float(x) if np.isfinite(x) else None


def _outcomes(runs: pd.DataFrame, per_seed: bool) -> dict[str, Any]:
    loss = runs["L_sys"].to_numpy(dtype=float)
    direct = runs["direct_credit_loss"].to_numpy(dtype=float)
    hidden = bool(runs["suppressed"].iloc[0])
    out: dict[str, Any] = {
        "L_sys_mean": float(loss.mean()),
        "L_sys_sd": float(loss.std(ddof=1)) if len(loss) > 1 else None,
        "L_sys_p95": float(np.quantile(loss, 0.95)),
        "L_sys_max": float(loss.max()),
        "failed_banks_mean": float(runs["failed_banks"].mean()),
        "failed_solvency_mean": float(runs["failed_solvency"].mean()),
        "failed_liquidity_mean": float(runs["failed_liquidity"].mean()),
        "share_runs_with_failure": float((runs["failed_banks"] > 0).mean()),
        "suppressed": hidden,
        "direct_credit_loss_mean": None if hidden else _num(direct.mean()),
        "amplification": None if hidden or direct.sum() <= 0 else float(loss.sum() / direct.sum()),
        "components": None if hidden else {c: float(runs[c].mean()) for c in COMPONENTS},
    }
    if per_seed:
        out["runs"] = [
            {k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in r.items()}
            for r in runs.astype(object).to_dict(orient="records")
        ]
        for r in out["runs"]:
            r["seed"], r["suppressed"] = int(r["seed"]), bool(r["suppressed"])
            for k in ("failed_banks", "failed_solvency", "failed_liquidity"):
                r[k] = int(r[k])
            for k in ("L_sys", *SUPPRESSED):
                r[k] = None if r[k] is None else float(r[k])
    return out


def _sha(path: Any) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _code_tree() -> str | None:
    """Git tree id of src/financeos at HEAD, with "-dirty" if the working tree differs there; None outside a
    checkout (the installed package reports its version instead, ADR-0094)."""
    if not IN_CHECKOUT:
        return None
    try:
        tree = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD:src/financeos"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", "src/financeos"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return tree + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def run_scenario(
    shock: str = "combined",
    rho: float = 0.8,
    alpha: float = 0.7,
    policy: str | None = None,
    seed: int = DEFAULT_SEED,
    network: str = "ensemble",
    *,
    severity: float = 1.0,
    accuracy_gain: float = 0.3,
    theta: float = 0.2,
    n_seeds: int = 20,
    per_seed: bool = False,
) -> dict[str, Any]:
    """Run one exploratory scenario on seeds `seed .. seed + n_seeds - 1` and every network of `network`.

    shock: "combined" | "rate" | "housing" (base sizes from the base config); rho: error correlation among
    adopters rho_A (latent); alpha: share of banks (by size) on the shared model; policy: must be None (the
    policy layer, docs/06 section 2, is not built yet); network: "ensemble" (the reporting band: maxent, acvp,
    greedy and the ensemble draws; outcomes are reported per network and as a range, never averaged) or
    "maximum_entropy" (one network, as the demo uses); severity: macro-loading multiplier; accuracy_gain:
    sigma_H - sigma_A; theta: model-level error share (latent); per_seed: also return the per-seed aggregate
    rows. Returns plain JSON types; money in CHF mn.
    """
    if policy is not None:
        raise NotImplementedError("policies (docs/06 section 2) are not built yet; pass policy=None")
    n_seeds, seed = _integer("n_seeds", n_seeds), _integer("seed", seed)
    if n_seeds < 1:
        raise ValueError("n_seeds must be a positive integer")
    mc = model_config(shock, severity, alpha, rho, accuracy_gain, theta, network)
    blocks = load_registry()
    if not any(
        b.role == "exploratory" and b.start <= seed and seed + n_seeds <= b.start + b.count for b in blocks
    ):
        raise SeedRegistryError(
            f"exploratory seeds {seed}..{seed + n_seeds - 1} are not inside one registered "
            "exploratory block (experiments/seed_registry.yaml)"
        )  # checked before any set
    seeds = range(seed, seed + n_seeds)
    check_seeds("exploratory", seeds, blocks)
    block = next(b.name for b in blocks if b.role == "exploratory" and set(seeds) <= set(b.seeds))
    per_network = {
        name: _outcomes(per_seed_runs(mc, x, seeds), per_seed) for name, x in _network_set(network).items()
    }
    rng: dict[str, Any] = {}
    for key in ("L_sys_mean", "L_sys_p95", "failed_banks_mean"):
        vals = {k: o[key] for k, o in per_network.items()}
        lo, hi = min(vals, key=lambda k: vals[k]), max(vals, key=lambda k: vals[k])
        flat = vals[hi] - vals[lo] <= BAND_TOL * max(abs(vals[hi]), 1.0)
        # no end networks when the band is flat: an ordering of float noise would read as a finding
        rng[key] = {
            "min": vals[lo],
            "max": vals[hi],
            "at_min": None if flat else lo,
            "at_max": None if flat else hi,
        }
    degenerate = all(r["at_min"] is None for r in rng.values())
    return {
        "label": LABEL,
        "units": "CHF mn",
        "inputs": {
            "shock": shock,
            "rho": rho,
            "alpha": alpha,
            "policy": policy,
            "severity": severity,
            "accuracy_gain": accuracy_gain,
            "theta": theta,
        },
        "seeds": {"start": int(seed), "count": n_seeds, "block": block},
        "network": {
            "method": network,
            "networks": list(per_network),
            "network_seed": network_seed() if network == "ensemble" else None,
        },
        "per_network": per_network,
        "range": rng,
        "band_degenerate": degenerate,
        "suppressed": any(o["suppressed"] for o in per_network.values()),
        "provenance": {
            "base_config": BASE_CONFIG.relative_to(REPO_ROOT).as_posix(),
            "base_config_sha256": _sha(BASE_CONFIG),
            "seed_registry": REGISTRY.relative_to(REPO_ROOT).as_posix(),
            "code_tree": _code_tree(),
            "package_version": package_version(),
            "mode": "checkout" if IN_CHECKOUT else "installed",
        },
    }


@lru_cache(maxsize=1)
def _theory_base() -> dict[str, Any]:
    with THEORY_CONFIG.open(encoding="utf-8") as f:
        return dict(yaml.safe_load(f)["base"])


def equilibrium(accuracy_gain: float = 0.05, rho_A: float = 1.0, **overrides: float) -> dict[str, Any]:
    """Two-bank adoption game and planner problem for one cell (spec section 2.1, ADR-0013).

    Parameters default to the `base` block of `experiments/configs/theory/two_bank.yaml`; `overrides` may
    replace any of them (e.g. convexity, n_borrowers, failure_cost). sigma_A = sigma_H - accuracy_gain.
    Returns the private equilibria (adoption shares), the social optimum alpha_star, welfare W(alpha), EXT and
    the P2 flag. Every parameter is an uncalibrated mechanism parameter."""
    b = copy.deepcopy(_theory_base())  # never write into the cached base
    unknown = set(overrides) - set(b)
    if unknown:
        raise ValueError(f"unknown parameters {sorted(unknown)}; allowed: {sorted(b)}")
    for k, v in overrides.items():
        b[k] = _integer(k, v) if k == "n_borrowers" else _real(k, v)
    accuracy_gain, rho_A = _real("accuracy_gain", accuracy_gain), _real("rho_A", rho_A)
    if not 0.0 <= accuracy_gain < float(b["sigma_H"]):
        raise ValueError("accuracy_gain must be in [0, sigma_H)")
    cfg = TwoBankConfig(sigma_A=float(b["sigma_H"] - accuracy_gain), rho_A=float(rho_A), **b)
    a = analyse(cfg)
    return {
        "parameters": {"accuracy_gain": float(accuracy_gain), "rho_A": float(rho_A), **b},
        "equilibria": [float(e) for e in a.equilibria],
        "alpha_star": float(a.alpha_star),
        "welfare": {f"{k:g}": float(v) for k, v in a.welfare.items()},
        "ext": float(a.ext),
        "in_p2": bool(a.in_p2),
        "in_volatility_region": bool(a.in_volatility_region),
        "label": "Theory model with uncalibrated mechanism parameters (theory note, Prop. 1-3).",
    }
