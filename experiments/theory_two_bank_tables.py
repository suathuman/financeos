"""Location of the P2 region in the (accuracy_gain, rho_A) grid, from a finished two-bank scan.

Usage: uv run python experiments/theory_two_bank_tables.py [results/theory_two_bank_v1]
Reads cells.csv (written by experiments/theory_two_bank.py) and writes region_location.md next to it.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str]) -> int:
    run = Path(argv[1]) if len(argv) > 1 else ROOT / "results" / "theory_two_bank_v1"
    cells = pd.read_csv(run / "cells.csv")
    p2 = cells[cells["in_p2"]]
    lines = [f"P2 cells: {len(p2)} of {len(cells)}.", ""]
    lines += ["| accuracy_gain | P2 cells | min rho_A | max EXT |", "| --- | --- | --- | --- |"]
    for g, grp in p2.groupby("accuracy_gain"):
        lines.append(f"| {g:.2f} | {len(grp)} | {grp['rho_A'].min():.2f} | {grp['ext'].max():.4f} |")
    lines += ["", "| rho_A | P2 cells |", "| --- | --- |"]
    for r, grp in p2.groupby("rho_A"):
        lines.append(f"| {r:.2f} | {len(grp)} |")
    text = "\n".join(lines) + "\n"
    (run / "region_location.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
