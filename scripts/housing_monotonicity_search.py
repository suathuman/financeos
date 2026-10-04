"""Targeted search for non-monotone outcomes with the housing channel (G98, ADR-0040 pt 11; G74, G87).

Draws random states and TEST VALUES (tests/engine_helpers.py; not sourced numbers, not a result) and counts
cases in which, with the same draws (common random numbers) and fire sales and runs on (AI-signal channel on
and off), a larger house-price fall (`shock.housing_drop`) or a stronger credit feedback (eta, o x 2):
  - raises the house-price index at the horizon (HPI),
  - lowers the direct credit losses,
  - lowers L_sys,
  - lowers the number of failed banks F_n.
Without fire sales, runs and the AI signal these are guaranteed and tested (tests/test_credit_housing.py);
with them they are not (units sold earlier escape later price falls, G74; reaction timing, G87). A count of 0
is not a proof. Usage:
    uv run python scripts/housing_monotonicity_search.py [--trials 300] [--seed 0]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from engine_helpers import TEST_HOUSING, housing_config, lending, random_state  # noqa: E402

from financeos.credit.decisions import CreditShock  # noqa: E402
from financeos.engine.run import run  # noqa: E402

OUTCOMES = ("HPI_up", "direct_down", "L_down", "F_down")


def _run(cfg, s, seed):
    return run(cfg, s, lending(s), CreditShock.from_config(cfg), seed)


def _compare(lo, hi, tol: float) -> dict[str, bool]:
    return {"HPI_up": hi.hpi_horizon > lo.hpi_horizon + 1e-15,
            "direct_down": hi.direct_credit_loss < lo.direct_credit_loss - tol,
            "L_down": hi.l_sys < lo.l_sys - tol,
            "F_down": hi.n_failed < lo.n_failed}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trials", type=int, default=300)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    counts = {f"{d}_{o}_{ai}": 0 for d in ("drop", "feedback") for o in OUTCOMES for ai in ("ai", "noai")}
    examples: dict[str, tuple] = {}
    for _ in range(args.trials):
        seed, n = int(rng.integers(0, 10**6)), int(rng.integers(3, 9))
        s = random_state(seed, n, k=1, n_rest=1)
        drop, ddrop = float(rng.uniform(0, 0.5)), float(rng.uniform(0.01, 0.3))
        kw = dict(theta=0.2, alpha=float(rng.uniform(0, 1)), funding_drop=float(rng.uniform(0, 0.2)),
                  size_bp=float(rng.uniform(0, 150)), loss_steps=int(rng.integers(1, 5)), steps=6,
                  shock_type="combined")
        rs = int(rng.integers(0, 100))
        tol = 1e-9 * float(np.abs(s.total_assets).max())
        strong = {"credit_elasticity": 2.0 * TEST_HOUSING["credit_elasticity"],
                  "origination_rate": 2.0 * TEST_HOUSING["origination_rate"]}
        for ai_on in (True, False):
            tag = "ai" if ai_on else "noai"
            lo = _run(housing_config(s, ai_on=ai_on, housing_drop=drop, **kw), s, rs)
            pairs = {"drop": _run(housing_config(s, ai_on=ai_on, housing_drop=drop + ddrop, **kw), s, rs),
                     "feedback": _run(housing_config(s, ai_on=ai_on, housing=strong, housing_drop=drop, **kw),
                                      s, rs)}
            for d, hi in pairs.items():
                for o, bad in _compare(lo, hi, tol).items():
                    if bad:
                        key = f"{d}_{o}_{tag}"
                        counts[key] += 1
                        examples.setdefault(key, (seed, n, drop, ddrop, rs))
    print(f"trials {args.trials}, seed {args.seed} (test values; fire sales and runs on)")
    for k, v in counts.items():
        print(f"  {k}: {v}" + (f"  e.g. (state seed, n, drop, ddrop, run seed) = {examples[k]}" if v else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
