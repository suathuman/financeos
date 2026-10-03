"""Example: reconstruct the interbank network from the bank table (offline; ADR-0016, spec 03 section 5).

    uv run python scripts/reconstruct_interbank_example.py [--draws K] [--seed S] [--restarts R]

Builds the bank table from committed inputs (`financeos.data.build`, ADR-0014), reconciles interbank
liabilities to total interbank assets (factor printed; G53), and prints link count, density and the
largest single exposure for the max-entropy benchmark, the minimum-density benchmark and K ensemble
draws. Prints only aggregates (no bank-level pair, G52); nothing here is a paper result (no results/
manifest).
"""

from __future__ import annotations

import argparse

from financeos.data.build import DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, build
from financeos.network.reconstruct import (
    density,
    ensemble,
    interbank_marginals,
    maximum_entropy,
    minimum_density,
    n_links,
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--draws", type=int, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--restarts", type=int, default=0, help="stochastic min-density restarts (needs --seed)")
    args = ap.parse_args()

    table = build(DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST).table
    m = interbank_marginals(table)
    a, liab = m.assets, m.liabilities
    print(f"nodes {len(m.labels)}, total interbank assets {a.sum():,.0f} CHF mn, "
          f"liabilities scaled by factor {m.factor:.4f} (reconcile_totals; G53)")

    nets = {"maxent": maximum_entropy(a, liab),
            "min_density": minimum_density(a, liab, n_restarts=args.restarts,
                                           seed=args.seed if args.restarts else None)}
    for k, X in enumerate(ensemble(a, liab, n_draws=args.draws, seed=args.seed)):
        nets[f"draw_{k:03d}"] = X
    print(f"{'network':<12} {'links':>6} {'density':>8} {'max exposure / total':>21}")
    for name, X in nets.items():
        print(f"{name:<12} {n_links(X):>6} {density(X, a, liab):>8.3f} {X.max() / a.sum():>21.3f}")


if __name__ == "__main__":
    main()
