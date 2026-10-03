"""Build the bank table from committed inputs (offline; spec docs/03_DATA_SPEC.md section 7, ADR-0014).

    uv run python scripts/build_bank_table.py

Writes data/processed/bank/<year>/{bank.parquet, reconciliation.csv, manifest.json} (git-ignored, tracked
by the digest in the manifest) and docs/reports/bank_reconciliation_<year>.md (committed).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from financeos.data.build import DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, build, write_outputs

ROOT = Path(__file__).resolve().parents[1]


def git_hash() -> str:
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "data/external"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.strip()
    return head + ("-dirty" if dirty else "")


def main() -> None:
    bb = build(DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST)
    year = str(bb.table.snapshot_date.iloc[0].year)
    manifest = write_outputs(bb, ROOT / "data" / "processed" / "bank" / year,
                             ROOT / "docs" / "reports" / f"bank_reconciliation_{year}.md", git_hash())
    print(f"bank table: {manifest['rows']} rows, digest {manifest['table_digest'][:16]}")


if __name__ == "__main__":
    main()
