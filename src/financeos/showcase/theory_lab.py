"""Two-bank theory lab for the demo (ADR-0091): recomputes one panel of the theory scan on request.

Uses `theory.two_bank.analyse` with the `base` block of `experiments/configs/theory/two_bank.yaml` (the
theory_two_bank_v1 scan, ADR-0013) and its (accuracy gain x rho_A) cell grid; the user picks convexity
gamma, pool
size m and the failure cost. Every parameter is an uncalibrated mechanism parameter [ASSUMPTION].
EXT = W(private equilibrium) - W(social optimum) >= 0; P2 = full adoption is an equilibrium and is
systemically dominated (theory note, Prop. 2).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
import yaml

from financeos.showcase.sources import ROOT
from financeos.theory.two_bank import TwoBankConfig, analyse

CONFIG = ROOT / "experiments" / "configs" / "theory" / "two_bank.yaml"


@lru_cache(maxsize=1)
def _config() -> dict[str, Any]:
    with CONFIG.open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    return data


def base() -> dict[str, Any]:
    return dict(_config()["base"])


def grid(coarse: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """(accuracy gains, rho_A values) of the scan; `coarse` > 1 keeps every coarse-th value."""
    cells = _config()["cells"]
    g = np.linspace(
        cells["accuracy_gain"]["start"], cells["accuracy_gain"]["stop"], cells["accuracy_gain"]["num"]
    )
    r = np.linspace(cells["rho_A"]["start"], cells["rho_A"]["stop"], cells["rho_A"]["num"])
    return g[::coarse], r[::coarse]


@lru_cache(maxsize=32)
def panel(convexity: float, n_borrowers: int, failure_cost: float, coarse: int = 1) -> pd.DataFrame:
    """One row per (accuracy_gain, rho_A) cell: EXT, P2 flag, volatility-benchmark flag, private
    equilibria."""
    b = base()
    b.update(convexity=float(convexity), n_borrowers=int(n_borrowers), failure_cost=float(failure_cost))
    gains, rhos = grid(coarse)
    rows = []
    for g in gains:
        for rho in rhos:
            cfg = TwoBankConfig(sigma_A=float(b["sigma_H"] - g), rho_A=float(rho), **b)
            a = analyse(cfg)
            rows.append(
                {
                    "accuracy_gain": round(float(g), 4),
                    "rho_A": round(float(rho), 4),
                    "ext": a.ext,
                    "in_p2": a.in_p2,
                    "in_vol": a.in_volatility_region,
                    "alpha_star": a.alpha_star,
                    "equilibria": ", ".join(f"{e:g}" for e in a.equilibria),
                }
            )
    return pd.DataFrame(rows)
