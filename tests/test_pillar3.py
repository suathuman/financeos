"""Pillar 3 disclosure layer (ADR-0082): units, cross-table checks on committed files, error detection."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from financeos.data import pillar3

BANKS = Path(__file__).resolve().parents[1] / "data" / "external" / "banks"


def _req_file(tmp_path: Path, banks: dict[str, dict[str, object]], name: str = "req.yaml") -> Path:
    p = tmp_path / name
    p.write_text(yaml.safe_dump({"banks": banks}), encoding="utf-8")
    return p


def _bank(
    a: float, b: float, e: float, cat: int | None = None, rwa: float = 1000.0, unit: str = "CHF mn"
) -> dict[str, object]:
    entries = [
        {"field": "rwa", "value": rwa, "unit": unit},
        {"field": "annex8_buffer_12a", "value": a, "unit": "pct"},
        {"field": "ccyb_44_44a_12b", "value": b, "unit": "pct"},
        {"field": "total_target_12e", "value": e, "unit": "pct"},
    ]
    return {"entries": entries, "finma_category": {"value": cat}}


def test_committed_files_pass_every_check() -> None:
    checks, categories = pillar3.run_checks(BANKS)
    failed = [c for c in checks if not c.ok]
    assert not failed, failed
    names = {c.check for c in checks}
    assert {"km1_target_sum", "category_from_12a", "rwa_km1_ov1", "rwa_km1_extract"} <= names
    # every bank that states a category keeps it; the map never overrides a stated value
    assert categories["zlb"] == (5, "stated")


def test_units_are_normalised(tmp_path: Path) -> None:
    km1 = pillar3.load_km1(
        [_req_file(tmp_path, {"x": _bank(4.0, 1.46, 13.46, rwa=16159205, unit="CHF thousand")})]
    )
    v = km1["x"].values
    assert v["rwa"] == pytest.approx(16159.205)
    assert v["total_target_12e"] == pytest.approx(0.1346)


def test_unknown_unit_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(pillar3.Pillar3Error):
        pillar3.load_km1([_req_file(tmp_path, {"x": _bank(4.0, 1.0, 13.0, unit="EUR")})])


def test_bank_in_two_files_is_rejected(tmp_path: Path) -> None:
    f1 = _req_file(tmp_path, {"x": _bank(4.0, 1.0, 13.0)}, "a.yaml")
    f2 = _req_file(tmp_path, {"x": _bank(4.0, 1.0, 13.0)}, "b.yaml")
    with pytest.raises(pillar3.Pillar3Error):
        pillar3.load_km1([f1, f2])


def test_target_sum_detects_a_misread_cell(tmp_path: Path) -> None:
    km1 = pillar3.load_km1([_req_file(tmp_path, {"ok": _bank(4.0, 1.0, 13.0), "bad": _bank(4.0, 1.0, 13.1)})])
    result = {c.bank_id: c.ok for c in pillar3.check_km1_targets(km1)}
    assert result == {"bad": False, "ok": True}


def test_category_map_is_built_from_stated_categories(tmp_path: Path) -> None:
    km1 = pillar3.load_km1(
        [
            _req_file(
                tmp_path,
                {
                    "s3": _bank(4.0, 1.0, 13.0, cat=3),
                    "s4": _bank(3.2, 1.0, 12.2, cat=4),
                    "n": _bank(3.2, 1.2, 12.4),
                    "u": _bank(2.5, 1.0, 11.5),
                },
            )
        ]
    )
    checks, cats = pillar3.check_categories(km1)
    assert all(c.ok for c in checks)
    assert cats == {"s3": (3, "stated"), "s4": (4, "stated"), "n": (4, "inferred"), "u": (None, "unknown")}


def test_conflicting_stated_categories_fail(tmp_path: Path) -> None:
    km1 = pillar3.load_km1(
        [_req_file(tmp_path, {"a": _bank(4.0, 1.0, 13.0, cat=3), "b": _bank(4.0, 1.0, 13.0, cat=4)})]
    )
    checks, cats = pillar3.check_categories(km1)
    assert [c.ok for c in checks] == [False]
    assert cats["a"] == (3, "stated")


def test_rwa_check_detects_a_mismatch(tmp_path: Path) -> None:
    km1 = pillar3.load_km1([_req_file(tmp_path, {"x": _bank(4.0, 1.0, 13.0, rwa=1000.0)})])
    checks = pillar3.check_rwa(km1, {"x": 1000.4}, {"x": 1010.0})
    assert {c.check: c.ok for c in checks} == {"rwa_km1_ov1": True, "rwa_km1_extract": False}
