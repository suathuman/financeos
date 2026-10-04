"""Derived base values of ADR-0038 (parameter mapping), printed with their inputs.

    uv run python scripts/calibrate_parameters.py

Every input is a sourced value in docs/PARAMETER_SOURCES.md or a value already in base.yaml; the script only
applies the mappings of ADR-0038. Its output is copied into experiments/configs/base.yaml and assumptions.yml
(tests/test_parameter_mapping.py recomputes it and fails if the configs drift).
"""
from __future__ import annotations

import math
import sys

import numpy as np
from scipy import optimize, special

from financeos.credit.decisions import SegmentParams, expected_loss_rate
from financeos.data.build import DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, build
from financeos.engine.state import build_state
from financeos.network.reconstruct import maximum_entropy

# --- sourced inputs (docs/PARAMETER_SOURCES.md) -------------------------------------------------------------
IRB_CONFIDENCE = 0.999  # BCBS (2005) section 5.1: "The confidence level is fixed at 99.9%"
R_MORTGAGE = 0.15  # BCBS (2005): residential mortgages, R = 0.15
PD_MORTGAGE = 0.004  # ZKB CR6 30.06.2025, retail mortgages, average PD 0.4%
PD_CORPORATE = 0.010  # ZKB CR6 30.06.2025, corporates other financing (F-IRB), average PD 1.0%
APPROVAL_SHARE = 0.97  # SECO KMU-Finanzierung 2021: 97% of processed SME credit applications approved
RUNOFF_30D = 0.10  # LiqO Annex 2 item 1.1.2: retail less stable deposits, 30-day outflow rate 10%
FIRE_SALE_PRICE_AT_FULL_SALE = 0.5  # Cifuentes, Ferrucci & Shin (2005): price halves if all holdings are sold

# --- base-cell values already in base.yaml (the threshold is calibrated once at the base cell) -------------
SIGMA_H, THETA, BETA_SPREAD = 0.8, 0.0, 0.1
SIZE_BP, HOUSING_DROP = 200.0, 0.15

_GH_M, _GH_W = np.polynomial.hermite_e.hermegauss(80)
_GH_W = _GH_W / _GH_W.sum()


def corporate_r(pd: float) -> float:
    """Basel II corporate asset correlation at PD (BCBS 2005, p. 13 formula, no SME size adjustment)."""
    w = (1.0 - math.exp(-50.0 * pd)) / (1.0 - math.exp(-50.0))
    return 0.12 * w + 0.24 * (1.0 - w)


def ttc_pd_of_approved(d: float, beta: float, a: float) -> float:
    """Through-the-cycle default share of the approved pool of an in-house bank: E_M E_b[LR] with LGD 1."""
    seg = SegmentParams(approval_share=a, macro_loading=beta, default_threshold=d, lgd=1.0,
                        macro_per_bp=0.0, macro_per_housing_drop=0.0)
    vals = [expected_loss_rate(float(m), SIGMA_H, theta=THETA, beta_spread=BETA_SPREAD, segment=seg)
            for m in _GH_M]
    return float(_GH_W @ np.array(vals))


def threshold(pd: float, beta: float, a: float) -> float:
    """d such that the approved pool's through-the-cycle PD equals the reported (booked-portfolio) PD."""
    return float(optimize.brentq(lambda d: ttc_pd_of_approved(d, beta, a) - pd, 0.0, 10.0, xtol=1e-12))


def calibrate() -> dict[str, float]:
    beta_m = 2.0 * R_MORTGAGE
    beta_c = 2.0 * corporate_r(PD_CORPORATE)
    half = float(special.ndtri(IRB_CONFIDENCE)) / 2.0
    bb = build(DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST)
    m = bb.interbank["creditor_exact"]
    s = build_state(bb.table, m, maximum_entropy(m.assets, m.liabilities))
    holdings = float(s.holdings.sum())
    return {
        "mortgage.macro_loading": beta_m,
        "corporate.macro_loading": beta_c,
        "mortgage.default_threshold": threshold(PD_MORTGAGE, beta_m, APPROVAL_SHARE),
        "corporate.default_threshold": threshold(PD_CORPORATE, beta_c, APPROVAL_SHARE),
        "macro_per_bp": half / SIZE_BP,
        "macro_per_housing_drop": half / HOUSING_DROP,
        "deposit_run.outflow_share": 1.0 - (1.0 - RUNOFF_30D) ** (7.0 / 30.0),
        "system_holdings_chf_mn": holdings,
        "firesale.depth": holdings / -math.log(FIRE_SALE_PRICE_AT_FULL_SALE),
    }


def main() -> int:
    for k, v in calibrate().items():
        print(f"{k:32s} {v:.10g}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
