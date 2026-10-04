"""Targeted search for non-monotone outcomes with the AI-signal channel (G87, ADR-0035 pt 11; G74).

Draws random states and TEST VALUES (tests/engine_helpers.py; not sourced numbers, not a result) and counts
cases in which, with the same draws (common random numbers):
  (1) a larger rate component of a combined shock (size_bp) lowers L_sys or the number of failures, channel on
      and off;
  (2) a larger securities_sale s_sell lowers L_sys;
  (3) a larger reaction_threshold tau_AI raises L_sys.
(1) is the property G74/G87 leave unproven; (2) and (3) are not expected to hold in general (an earlier sale
can escape later price falls). A count of 0 is not a proof. Usage:
    uv run python scripts/aisignal_monotonicity_search.py [--trials 600] [--seed 0]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from engine_helpers import ai_config, lending, random_state  # noqa: E402

from financeos.credit.decisions import CreditShock  # noqa: E402
from financeos.engine.run import run  # noqa: E402


def _run(cfg, s, seed):
    return run(cfg, s, lending(s), CreditShock.from_config(cfg), seed)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trials", type=int, default=600)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    counts = {"shock_L_on": 0, "shock_L_off": 0, "shock_F_on": 0, "shock_F_off": 0, "s_sell_L": 0, "tau_L": 0}
    examples: dict[str, tuple] = {}
    for _ in range(args.trials):
        seed, n = int(rng.integers(0, 10**6)), int(rng.integers(3, 9))
        s = random_state(seed, n, k=1, n_rest=1)
        bp, dbp = float(rng.uniform(0, 150)), float(rng.uniform(1, 80))
        tau, dtau = float(rng.uniform(0.05, 0.5)), float(rng.uniform(0.01, 0.3))
        sell, dsell = float(rng.uniform(0, 0.6)), float(rng.uniform(0.01, 0.4))
        kw = dict(theta=0.2, alpha=float(rng.uniform(0, 1)), funding_drop=float(rng.uniform(0, 0.2)),
                  housing_drop=0.05, steps=6)
        rs = int(rng.integers(0, 100))
        tol = 1e-9 * float(np.abs(s.total_assets).max())
        ai = {"reaction_threshold": tau, "securities_sale": sell}
        for on in (True, False):
            lo = _run(ai_config(s, on=on, size_bp=bp, ai=ai, **kw), s, rs)
            hi = _run(ai_config(s, on=on, size_bp=bp + dbp, ai=ai, **kw), s, rs)
            tag = "on" if on else "off"
            if hi.l_sys < lo.l_sys - tol:
                counts[f"shock_L_{tag}"] += 1
                examples.setdefault(f"shock_L_{tag}", (seed, n, bp, dbp, rs))
            if hi.n_failed < lo.n_failed:
                counts[f"shock_F_{tag}"] += 1
                examples.setdefault(f"shock_F_{tag}", (seed, n, bp, dbp, rs))
        base = _run(ai_config(s, size_bp=bp, ai=ai, **kw), s, rs)
        more_ai = {**ai, "securities_sale": min(1.0, sell + dsell)}
        more = _run(ai_config(s, size_bp=bp, ai=more_ai, **kw), s, rs)
        if more.l_sys < base.l_sys - tol:
            counts["s_sell_L"] += 1
            examples.setdefault("s_sell_L", (seed, n, sell, dsell, rs))
        high = _run(ai_config(s, size_bp=bp, ai={**ai, "reaction_threshold": tau + dtau}, **kw), s, rs)
        if high.l_sys > base.l_sys + tol:
            counts["tau_L"] += 1
            examples.setdefault("tau_L", (seed, n, tau, dtau, rs))
    print(f"trials {args.trials}, seed {args.seed} (test values; not a result)")
    for key, value in counts.items():
        print(f"  {key}: {value}" + (f"  first example {examples[key]}" if key in examples else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
