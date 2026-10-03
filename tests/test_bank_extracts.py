"""Bank extraction files: cell parsing, schema, page check, verified loading (ADR-0010, ADR-0012)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from financeos.data.bank_extracts import (
    FIELDS,
    ExtractError,
    check_page,
    load_extract,
    load_verified,
    parse_cell,
)

SHA = "0" * 64
EXTRACTS = Path(__file__).resolve().parents[1] / "data" / "external" / "banks" / "2025"


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        ("1'234'567", 1234567.0),
        ("1’234’567", 1234567.0),
        ("1 234 567", 1234567.0),
        ("1 234", 1234.0),
        ("1,234,567", 1234567.0),
        ("1,234.5", 1234.5),
        ("14.94%", 14.94),
        ("14,94", 14.94),
        ("(12)", -12.0),
        ("– 12", -12.0),
        ("135.61 %", 135.61),
        ("\u2013", 0.0),
    ],
)
def test_parse_cell(cell: str, expected: float) -> None:
    assert parse_cell(cell) == pytest.approx(expected)


@pytest.mark.parametrize("cell", ["n/a", "12a", "", "1.2.3"])
def test_parse_cell_rejects(cell: str) -> None:
    with pytest.raises(ExtractError):
        parse_cell(cell)


def _bank(**field_overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {n: {"value": None, "reason": "not published"} for n in FIELDS}
    fields["total_assets"] = {
        "value": 212345.612, "doc": "ar", "page": 10, "label": "Total assets",
        "cell": "212'345'612", "cell_unit": "CHF 1000",
    }
    fields["cet1_ratio"] = {
        "value": 0.1494, "doc": "ar", "page": 11, "label": "CET1 ratio", "cell": "14.94%", "cell_unit": "%",
    }
    fields.update(field_overrides)
    return {
        "bank_id": "testbank", "name": "Test Bank", "category": "cantonal", "snapshot_date": "2025-12-31",
        "consolidation": "group",
        "documents": {"ar": {"title": "AR 2025", "url": "https://example.org/ar.pdf", "sha256": SHA,
                             "retrieved": "2026-10-03"}},
        "fields": fields,
    }


def _write(tmp_path: Path, data: dict[str, object]) -> Path:
    path = tmp_path / "testbank.yaml"
    text = yaml.safe_dump(data, sort_keys=False).replace("'2025-12-31'", "2025-12-31")
    path.write_text(text, encoding="utf-8")
    return path


def test_valid_file_loads(tmp_path: Path) -> None:
    ex = load_extract(_write(tmp_path, _bank()))
    assert ex.fields["total_assets"].value == pytest.approx(212345.612)
    assert ex.fields["cet1_ratio"].value == pytest.approx(0.1494)
    assert ex.fields["rwa"].value is None


@pytest.mark.parametrize(
    "override",
    [
        {"total_assets": {"value": 212345.0, "doc": "ar", "page": 10, "label": "Total assets",
                          "cell": "212'345'612", "cell_unit": "CHF 1000"}},  # value != cell x unit
        {"total_assets": {"value": 1.0, "doc": "xx", "page": 10, "label": "a", "cell": "1",
                          "cell_unit": "CHF mn"}},  # unknown doc
        {"total_assets": {"value": 1.0, "doc": "ar", "page": 0, "label": "a", "cell": "1",
                          "cell_unit": "CHF mn"}},  # page index starts at 1
        {"total_assets": {"value": 0.01, "doc": "ar", "page": 1, "label": "a", "cell": "1",
                          "cell_unit": "%"}},  # amount with percent unit
        {"total_assets": {"value": None}},  # missing value without reason
        {"bogus_field": {"value": None, "reason": "x"}},
    ],
)
def test_invalid_field_rejected(tmp_path: Path, override: dict[str, object]) -> None:
    with pytest.raises(ExtractError):
        load_extract(_write(tmp_path, _bank(**override)))


def test_bank_id_must_match_file_name(tmp_path: Path) -> None:
    data = _bank()
    data["bank_id"] = "other"
    with pytest.raises(ExtractError, match="file name"):
        load_extract(_write(tmp_path, data))


def test_check_page_statuses(tmp_path: Path) -> None:
    src = load_extract(_write(tmp_path, _bank())).fields["total_assets"].sources[0]
    row = "Assets\n  Total assets      212\u2019345\u2019612    200'000'000\n"
    assert check_page(row, src) == ("pass", [])
    split = "Total assets\n\nother text 212'345'612\n"
    assert check_page(split, src)[0] == "weak"
    assert check_page("Total assets 999\n", src)[0] == "fail"


def test_check_page_requires_whole_number(tmp_path: Path) -> None:
    src = load_extract(_write(tmp_path, _bank())).fields["total_assets"].sources[0]
    assert check_page("Total assets 1'212'345'612\n", src)[0] == "fail"
    assert check_page("Total assets 212'345'6123\n", src)[0] == "fail"
    assert check_page("Total assets 212'345'612.5\n", src)[0] == "fail"
    assert check_page("Total assets 4 212'345'612 1'000\n", src)[0] == "pass"  # footnote, next column


def test_parts_sum_and_validation(tmp_path: Path) -> None:
    part = {"doc": "ar", "page": 3, "label": "Obligationenanleihen", "cell": "11'891", "cell_unit": "CHF mn"}
    part2 = {"doc": "ar", "page": 3, "label": "Pfandbriefdarlehen", "cell": "12'041", "cell_unit": "CHF mn"}
    ok = {"value": 23932.0, "parts": [part, part2]}
    fv = load_extract(_write(tmp_path, _bank(bonds_and_mortgage_bond_loans=ok))).fields[
        "bonds_and_mortgage_bond_loans"
    ]
    assert fv.value == pytest.approx(23932.0)
    assert [s.label for s in fv.sources] == ["Obligationenanleihen", "Pfandbriefdarlehen"]
    for bad in (
        {"value": 23933.0, "parts": [part, part2]},  # wrong sum
        {"value": 11891.0, "parts": [part]},  # a single part is not a sum
        {"value": 23932.0, "parts": [part, part2], "doc": "ar"},  # both forms
        {"value": None, "reason": "x", "parts": [part, part2]},  # missing value with a source
    ):
        with pytest.raises(ExtractError):
            load_extract(_write(tmp_path, _bank(bonds_and_mortgage_bond_loans=bad)))


def test_load_verified_uses_only_passed_fields_and_hash(tmp_path: Path) -> None:
    path = _write(tmp_path, _bank())
    ex = load_extract(path)
    report = {"banks": {"testbank": {"yaml_sha256": ex.file_sha256(),
                                     "fields": {"total_assets": "pass", "cet1_ratio": "weak"}}}}
    (tmp_path / "verification.json").write_text(json.dumps(report), encoding="utf-8")
    out = load_verified(tmp_path)["testbank"]
    assert out["total_assets"] == pytest.approx(212345.612)
    assert out["cet1_ratio"] is None
    path.write_text(path.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    with pytest.raises(ExtractError, match="changed"):
        load_verified(tmp_path)


@pytest.mark.parametrize("path", sorted(EXTRACTS.glob("*.yaml")), ids=lambda p: p.stem)
def test_committed_extracts_are_valid(path: Path) -> None:
    load_extract(path)
