"""Extra tables from a finished theta scan (experiments/theory_two_bank_theta.py, ADR-0019).

Usage: uv run python experiments/theory_two_bank_theta_tables.py [results/theory_two_bank_theta_v1]
Reads cells.csv.gz and writes extra.md next to it: volatility-region overlap, equilibria, the Lemma 1
check (mean loss of A below H) and the P2 range in (accuracy gain, rho_A) by theta.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def tables(cells: pd.DataFrame) -> str:
    eq = cells["equilibria"].astype(str).value_counts()
    lines = [f"Cells: {len(cells)}. Private equilibria (alpha_priv): "
             + ", ".join(f"{k}: {v}" for k, v in eq.items()) + ".",
             f"Cells with mean_loss_A >= mean_loss_H (Lemma 1 fails): "
             f"{int((cells['mean_loss_A'] >= cells['mean_loss_H']).sum())}.", ""]
    lines += ["| theta | cells | vol-region cells (N=2) | P2 cells | P2 inside vol region | "
              "max accuracy gain in P2 | min rho_A in P2 |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for th, g in cells.groupby("theta", sort=True):
        p2 = g[g["in_p2"]]
        gmax = f"{p2['accuracy_gain'].max():.2f}" if len(p2) else "-"
        rmin = f"{p2['rho_A'].min():.2f}" if len(p2) else "-"
        lines.append(f"| {th:g} | {len(g)} | {int(g['in_vol'].sum())} | {len(p2)} | "
                     f"{int(p2['in_vol'].sum())} | {gmax} | {rmin} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    run = Path(argv[1]) if len(argv) > 1 else ROOT / "results" / "theory_two_bank_theta_v1"
    text = tables(pd.read_csv(run / "cells.csv.gz"))
    (run / "extra.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
