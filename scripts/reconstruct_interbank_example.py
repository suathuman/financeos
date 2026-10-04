"""Example: reconstruct the interbank network from the bank table (offline; ADR-0016, ADR-0018, ADR-0020).

    uv run python scripts/reconstruct_interbank_example.py --draws K --seed S [--method M]

Builds the bank table from committed inputs (`financeos.data.build`, ADR-0014), takes the domestic
interbank marginals of ADR-0018 (default `creditor_exact`: network volume T_A = domestic claims, the rest
of every bank's liabilities to banks is owed to the external creditor EXT) and prints link count,
density and the largest single exposure for every network of the band (spec 03 section 5.4): max
entropy, ACvP-prior sparse benchmark, greedy sparse benchmark and K ensemble draws. Prints only
aggregates (no bank-level pair, G52); nothing here is a paper result (no results/ manifest).
"""

from __future__ import annotations

import argparse

import numpy as np

from financeos.data.build import DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, build
from financeos.data.snb import domestic_shares
from financeos.network.reconstruct import (
    ACVP_BASE,
    MARGINALS_METHODS,
    acvp_sparse_details,
    band_networks,
    density,
    interbank_marginals,
    n_links,
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--draws", type=int, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--method", choices=MARGINALS_METHODS, default="creditor_exact")
    args = ap.parse_args()

    table = build(DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST).table
    year = table.snapshot_date.iloc[0].year
    m = interbank_marginals(table, domestic_shares(DEFAULT_SNB_DIR / "babilpobgua.csv", year),
                            method=args.method)
    a, liab = m.assets, m.liabilities
    print(f"nodes {len(m.labels)}, method {m.method}, network volume {a.sum():,.0f} CHF mn, "
          f"factor {m.factor:.4f}, owed to EXT {m.ext_liabilities.sum():,.0f} CHF mn")
    acvp = acvp_sparse_details(a, liab, seed=args.seed, params=ACVP_BASE)
    print(f"acvp: winning trial {acvp.trial} of {ACVP_BASE.trials}, stage 1 stop '{acvp.stop_reason}', "
          f"links at stop {acvp.links_at_stop}, share of volume placed by stage 2 {acvp.completed_share:.3f}")

    total = a.sum()
    print(f"largest node: (claims + liabilities) / network volume = {np.max(a + liab) / total:.3f} "
          "(1 = feasibility bound, ADR-0016 point 3)")

    size = a + liab

    def size_gap(X: np.ndarray) -> float:
        """Exposure-weighted mean |log(size_i / size_j)| over links: high = large-small pairs."""
        i, j = np.nonzero(X)
        return float(np.average(np.abs(np.log(size[i] / size[j])), weights=X[i, j]))

    nets = band_networks(a, liab, n_draws=args.draws, seed=args.seed)
    print(f"{'network':<12} {'links':>6} {'density':>8} {'max exposure / total':>21} {'size gap':>9}")
    for name, X in nets.items():
        print(f"{name:<12} {n_links(X):>6} {density(X, a, liab):>8.3f} {X.max() / total:>21.3f} "
              f"{size_gap(X):>9.3f}")
    shared = int(((nets["acvp"] > 0) & (nets["greedy"] > 0)).sum())
    print(f"links shared by acvp and greedy: {shared}")


if __name__ == "__main__":
    main()
