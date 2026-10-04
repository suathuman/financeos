"""Shared fixtures.

``banks_dir``: the committed, verified bank extracts for tests that build the 2025 bank table (ADR-0023).
The ADR-0022 intragroup fields were page-checked locally on 2026-10-04, so no test-only copy is needed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMITTED_BANKS = ROOT / "data" / "external" / "banks" / "2025"


@pytest.fixture(scope="session")
def banks_dir() -> Path:
    return COMMITTED_BANKS
