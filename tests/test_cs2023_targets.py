"""CS 2022-2023 diagnostic targets are frozen before any fitting (ADR-0101, validation section 6, G12).

The targets page (up to its amendment log) and the observables file are pinned by sha256. A change to either
fails here: record it in the page's amendment log with a date and reason, and update the pin in the same
commit, so the history shows what moved after the freeze.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ROOT / "docs" / "cs2023_diagnostic_targets.md"
FACTS = ROOT / "data" / "external" / "history" / "cs2023" / "facts.yaml"
LOG = "## Amendment log"

PIN_TARGETS = "0c18bce6b524dbcb28e6001ca8493acc5cc7f668e5db7d4199e6017beabab35e"
PIN_FACTS = "61332b51b512a67116a402777030a5f8e9056e051ae518d1a53f9cd93a534a7e"


def _frozen_text() -> bytes:
    text = TARGETS.read_text(encoding="utf-8")
    assert text.count(LOG) == 1
    return text.split(LOG)[0].encode("utf-8")


def _facts() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(FACTS.read_text(encoding="utf-8"))
    return data


def test_targets_page_is_frozen() -> None:
    assert hashlib.sha256(_frozen_text()).hexdigest() == PIN_TARGETS


def test_facts_file_is_frozen() -> None:
    assert hashlib.sha256(FACTS.read_bytes()).hexdigest() == PIN_FACTS


def _cited(node: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if "source" in node:
            out.append(node)
        for v in node.values():
            out += _cited(v)
    elif isinstance(node, list):
        for v in node:
            out += _cited(v)
    return out


def test_every_observable_is_cited_to_a_listed_source() -> None:
    f = _facts()
    sources = f["sources"]
    for s in sources.values():
        assert re.fullmatch(r"[0-9a-f]{64}", s["sha256"]) and s["url"].startswith("https://")
    cited = _cited(f["observables"]) + _cited(f["statements"]) + [f["window"]["quote"]]
    assert cited
    for c in cited:
        assert c["source"] in sources, c
        assert re.fullmatch(r"\d+", str(c["page"])), c


def test_values_are_ranges_low_le_high() -> None:
    f = _facts()
    vals = [o["value"] for o in f["observables"].values() if "value" in o]
    vals += [d["value"] for d in f["observables"]["outflow_daily_march_2023"]["days"].values()]
    assert vals
    for lo, hi in vals:
        assert 0 < lo <= hi


def test_window_and_episode_two_dates() -> None:
    f = _facts()
    start, end = f["window"]["start"], f["window"]["end"]
    assert start == dt.date(2022, 10, 1) and end == dt.date(2023, 3, 19)
    days = sorted(f["observables"]["outflow_daily_march_2023"]["days"])
    assert days[0] == dt.date(2023, 3, 13) and days[-1] == dt.date(2023, 3, 17)
    assert all(d.weekday() < 5 for d in days) and len(days) == 5  # one business week = one engine step
    assert all(start <= d <= end for d in days)


def test_quotes_are_short_and_targets_page_names_its_sources() -> None:
    f = _facts()
    page = TARGETS.read_text(encoding="utf-8")
    for c in _cited(f["observables"]) + _cited(f["statements"]):
        if "quote" in c:
            assert len(c["quote"].split()) < 40
    for key in ("FINMA23", "SNBFSR23", "PUK24", "CSER4Q22"):
        assert key in page
    assert "never required to reproduce the crisis" in page
