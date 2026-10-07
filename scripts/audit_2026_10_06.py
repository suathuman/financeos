"""Audit checks of 2026-10-06 (docs/AUDIT_2026-10-06.md). alpha = 0 only: no bank adopts, no gap is computed.

    uv run python scripts/audit_2026_10_06.py

1. Capital headroom at the base scenario (pilot_v2 model, combined, 99.9% factor): range over the sample
   banks of the step-1 credit loss as a share of net worth and of the final net worth / RWA. Only the range
   is printed (no node index, G52).
2. Severity scan: the factor M of the combined scenario (split equally between rate and housing as ADR-0038
   pt 14) at which a sample bank first fails by solvency, for f_E = 0 (main) and f_E = regulatory_minimum.
   10 seeds, the maximum-entropy network of the 2025 state.
Exploratory checks for the audit, not results of the study; seeds 5,000,000.. are not used anywhere else.
"""
from __future__ import annotations

import sys
from typing import Any

import numpy as np

from financeos.config import deep_merge, load_config
from financeos.config.schema import ModelConfig, build
from financeos.credit.decisions import CreditShock
from financeos.engine.run import run
from financeos.experiments.runner import load_state

SEEDS = range(5_000_000, 5_000_010)
FACTORS = (2.33, 3.09, 3.4, 3.72, 4.0, 4.5, 5.0)


def model(overrides: dict[str, Any]) -> ModelConfig:
    cfg = load_config("experiments/configs/pilot_v2.yaml")
    # the audit predates the PD-bias channel; its main specification changes no output here (ADR-0054 pt 10)
    raw = deep_merge(cfg.model_raw, {"channels": {"pd_bias": False}})
    return build(ModelConfig, deep_merge(raw, overrides))


def headroom() -> None:
    mc = model({"shock": {"type": "combined"}})
    s, _ = load_state(mc)
    r = run(mc, s, s.network.T.copy(), CreditShock.from_config(mc), SEEDS[0])
    rec, b = r.records[0], r.is_bank
    nw0 = rec.net_worth_pre[b] + rec.credit_loss[b]
    print("1. base combined scenario (99.9%), sample banks:")
    print(f"   net worth / RWA at t = 0: {np.min(nw0 / s.rwa[b]):.3f} .. {np.max(nw0 / s.rwa[b]):.3f}")
    share = rec.credit_loss[b] / nw0
    print(f"   step-1 credit loss / net worth: {share.min():.3f} .. {share.max():.3f}")
    end = r.net_worth[b] / s.rwa[b]
    failed = int(r.failed_solvency[b].sum())
    print(f"   final net worth / RWA: {end.min():.3f} .. {end.max():.3f}; solvency failures {failed}")


def scan() -> None:
    print("2. factor M of the combined scenario -> seeds (of 10) with >= 1 solvency failure of a sample bank")
    for threshold in (0.0, "regulatory_minimum"):
        row = []
        for m in FACTORS:
            seg = {"macro_per_bp": m / 2 / 200, "macro_per_housing_drop": m / 2 / 0.15}
            mc = model({"shock": {"type": "combined"}, "failure": {"solvency_threshold": threshold},
                        "credit": {"mortgage": seg, "corporate": seg}})
            s, _ = load_state(mc)
            hits = 0
            for seed in SEEDS:
                r = run(mc, s, s.network.T.copy(), CreditShock.from_config(mc), seed)
                hits += int((r.failed_solvency & r.is_bank).any())
            row.append(f"M={m}: {hits}")
        print(f"   f_E = {threshold}: " + ", ".join(row))


def main() -> int:
    headroom()
    scan()
    return 0


if __name__ == "__main__":
    sys.exit(main())
