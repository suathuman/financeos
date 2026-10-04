"""Column review for bank extraction files (ADR-0012 point 5). LOCAL ONLY: needs the bank PDFs.

    uv run python scripts/bank_extract_columns.py [data/external/banks/2025]

For every cited cell, prints the numbers that follow the label on its row and the first header-like
line of the page, so a reviewer can confirm by eye that the value sits in the 31.12.2025 column (the
page check alone cannot tell the 2025 column from the 2024 column on the same row).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from financeos.data.bank_extracts import load_extract, normalise

ROOT = Path(__file__).resolve().parents[1]
HEADER = re.compile(r"20(25|24)|\.25\b|\.24\b|Quartal")


def main(argv: list[str]) -> int:
    directory = Path(argv[1]) if len(argv) > 1 else ROOT / "data" / "external" / "banks" / "2025"
    for path in sorted(directory.glob("*.yaml")):
        ex = load_extract(path)
        print(f"=== {ex.bank_id} ({ex.consolidation})")
        for name, fv in ex.fields.items():
            if fv.value is None:
                print(f"  {name:30s} missing: {fv.reason}")
            elif not fv.sources:  # intragroup structural zero (ADR-0023); checked against the SNB list
                print(f"  {name:30s} structural zero: {fv.reason}")
            for src in fv.sources:
                pdf = ROOT / "data" / "raw" / "banks" / directory.name / ex.bank_id / f"{src.doc}.pdf"
                text = subprocess.run(
                    ["pdftotext", "-layout", "-f", str(src.page), "-l", str(src.page), str(pdf), "-"],
                    capture_output=True, text=True, check=True,
                ).stdout
                lines = [normalise(line) for line in text.splitlines()]
                header = next((line for line in lines if HEADER.search(line)), "?")[:70]
                label, cell = normalise(src.label), normalise(src.cell)
                row = next((line for line in lines if label in line and cell in line), None)
                shown = row[row.index(label) + len(label):].strip()[:60] if row else "[not on one line]"
                print(f"  {name:30s} {src.cell:>14s} p{src.page:<4d}| {shown} | header: {header}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
