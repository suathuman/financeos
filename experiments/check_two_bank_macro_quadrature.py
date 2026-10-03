"""G55 check: accuracy of two_bank's 48-node Gauss-Hermite average over a random macro shock M.

two_bank averages P(F | M) over M ~ N(mu, s^2) with 48 Gauss-Hermite nodes. When the pool is large,
P(F | M) is close to a step in M and Gauss-Hermite is inaccurate. Reference: the same conditional
probabilities (two_bank with macro_sd = 0 at shock M) integrated by composite Gauss-Legendre
(200 panels x 8 nodes on mu +/- 8 s). Cells: theory_two_bank_v1 base values, rho_A = 0.9.

Usage: uv run python experiments/check_two_bank_macro_quadrature.py   (prints a markdown table, ~2 min)
"""
from __future__ import annotations

import numpy as np

from financeos.theory.one_factor import ToyConfig
from financeos.theory.two_bank import TwoBankConfig, evaluate_profile

MU, SD = 1.0, 0.5


def main() -> None:
    base = TwoBankConfig.from_toy(ToyConfig(n_banks=2), macro_sd=SD, private_failure_cost=0.0)
    g, w = np.polynomial.legendre.leggauss(8)
    edges = np.linspace(MU - 8 * SD, MU + 8 * SD, 201)
    a, b = edges[:-1, None], edges[1:, None]
    nodes = (0.5 * (b - a) * g + 0.5 * (b + a)).ravel()
    dens = np.exp(-0.5 * ((nodes - MU) / SD) ** 2) / (SD * np.sqrt(2 * np.pi))
    wts = (0.5 * (b - a) * w).ravel() * dens
    print("| n_borrowers | capital_ratio | sigma_A | P_A (GH-48) | P_A (fine) | "
          "P12 AA (GH-48) | P12 AA (fine) |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for m in (500, 2000, 8000, 32000):
        for k in (0.035, 0.05, 0.065):
            for sa in (0.5, 0.75):
                cfg = base.with_(n_borrowers=m, capital_ratio=k, sigma_A=sa, rho_A=0.9)
                gh = evaluate_profile(cfg, ("A", "A"))
                cond = [evaluate_profile(cfg.with_(macro_sd=0.0, stress_shock=float(x)), ("A", "A"))
                        for x in nodes]
                pf = float(wts @ np.array([r.p_fail[0] for r in cond]))
                pb = float(wts @ np.array([r.p_both for r in cond]))
                print(f"| {m} | {k} | {sa} | {gh.p_fail[0]:.4f} | {pf:.4f} | {gh.p_both:.4f} | {pb:.4f} |")


if __name__ == "__main__":
    main()
