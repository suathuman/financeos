"""Run the Pillar 3 cross-table checks (ADR-0082) on the committed files and print every result."""

from __future__ import annotations

import sys
from pathlib import Path

from financeos.data import pillar3

BANKS = Path(__file__).resolve().parents[1] / "data" / "external" / "banks"


def main() -> int:
    checks, categories = pillar3.run_checks(BANKS)
    for c in checks:
        print(
            f"{'ok  ' if c.ok else 'FAIL'} {c.check:18} {c.bank_id:15} {c.lhs!s:>12} {c.rhs!s:>12} {c.note}"
        )
    print("categories:", {b: f"{v}({how})" for b, (v, how) in categories.items()})
    failed = sum(not c.ok for c in checks)
    print(f"{len(checks)} checks, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
