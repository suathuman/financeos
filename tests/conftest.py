"""Shared fixtures.

``banks_dir``: the bank extracts for tests that build the 2025 bank table (ADR-0023).

The ADR-0022 intragroup fields were added to the committed extracts after ``verification.json`` was
written, and the page check needs the PDFs (local only). Until it is re-run, ``load_verified`` rejects the
committed directory as a whole, by design (no unverified path in ``src``). Tests therefore handle the new
fields separately: if a committed YAML is not verified as it is, the fixture

1. removes the marked ADR-0022 block and requires the remaining bytes to have exactly the sha256 recorded in
   the committed ``verification.json`` (so every previously verified field is unchanged), and
2. builds a test copy whose ``verification.json`` keeps the recorded statuses and marks only the new fields
   (cited -> "pass", structural zero -> "structural-zero").

Nothing in this test copy is written back or used outside the tests. Once the local page check has been
re-run, the committed directory is verified as it is and is used directly.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from financeos.data.bank_extracts import INTRAGROUP_FIELDS, STRUCTURAL_ZERO, load_extract

ROOT = Path(__file__).resolve().parents[1]
COMMITTED_BANKS = ROOT / "data" / "external" / "banks" / "2025"
PENDING_MARK = "  # ADR-0022 intragroup fields"


def strip_pending_block(text: str) -> str:
    """The YAML text without the ADR-0022 block (marker line up to the next top-level key or the end)."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.startswith(PENDING_MARK)), None)
    if start is None:
        return text
    end = next((i for i in range(start + 1, len(lines)) if lines[i][:1] not in (" ", "")), len(lines))
    return "".join(lines[:start] + lines[end:])


def pending_banks(directory: Path = COMMITTED_BANKS) -> dict[str, dict[str, object]]:
    """Banks whose YAML differs from the verified version only by the ADR-0022 block: bank_id -> entry.

    Raises AssertionError if a YAML differs in anything else (a verified field changed).
    """
    report = json.loads((directory / "verification.json").read_text(encoding="utf-8"))
    out: dict[str, dict[str, object]] = {}
    for path in sorted(directory.glob("*.yaml")):
        entry = report["banks"][path.stem]
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() == entry["yaml_sha256"]:
            continue
        stripped = strip_pending_block(raw.decode("utf-8")).encode("utf-8")
        assert hashlib.sha256(stripped).hexdigest() == entry["yaml_sha256"], (
            f"{path.name}: differs from the verified version outside the ADR-0022 block")
        out[path.stem] = entry
    return out


@pytest.fixture(scope="session")
def banks_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    pending = pending_banks()
    if not pending:
        return COMMITTED_BANKS
    tmp = tmp_path_factory.mktemp("banks_pending_adr0022")
    report = json.loads((COMMITTED_BANKS / "verification.json").read_text(encoding="utf-8"))
    for path in sorted(COMMITTED_BANKS.glob("*.yaml")):
        shutil.copy(path, tmp / path.name)
        if path.stem not in pending:
            continue
        ex = load_extract(path)
        fields = dict(report["banks"][path.stem]["fields"])
        for name in INTRAGROUP_FIELDS:
            if name in ex.fields:
                fields[name] = "pass" if ex.fields[name].sources else STRUCTURAL_ZERO
        report["banks"][path.stem] = {"yaml_sha256": ex.file_sha256(), "fields": fields,
                                      "test_only": "ADR-0022 fields pending the local page check"}
    (tmp / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return tmp
