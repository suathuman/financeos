"""Decision Passport v1 (ADR-0100): schema, validator rules, field-to-source map, synthetic generator."""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.passport import PassportError, errors, generate_synthetic, load_schema, validate
from financeos.passport import mapping as M

ROOT = Path(__file__).resolve().parents[1]
AS_OF = dt.date(2026, 12, 22)


def _one(**kw: Any) -> dict[str, Any]:
    return generate_synthetic(1, seed=kw.pop("seed", 1), as_of=AS_OF, **kw)[0]


def test_schema_is_valid_2020_12_and_versioned() -> None:
    s = load_schema()
    assert s["$schema"].endswith("2020-12/schema")
    assert s["properties"]["schema_version"] == {"const": "1.0"}


def test_every_schema_field_is_mapped_and_nothing_else() -> None:
    assert set(M.schema_leaves(load_schema())) == set(M.FIELDS)


def test_mapping_sections_exist_in_the_guidance() -> None:
    sections = {"1", "2", "2.1", "2.2", "2.3", "2.4", "2.5", "2.6", "2.7"}
    for path, ref in M.FIELDS.items():
        if ref.section == M.OWN:
            assert ref.page == "", path
            continue
        for part in ref.section.split(", "):
            assert part.split(" fn ")[0] in sections, path
        assert re.fullmatch(r"[3-7](-[3-7])?", ref.page), path


def test_no_finma_risk_scale_claimed() -> None:
    # FINMA sets no class scale (fn 5): the 1-5 level is FinanceOS's own and labelled so.
    assert M.FIELDS["risk_classification.financeos_level"].section == M.OWN
    desc = load_schema()["properties"]["risk_classification"]["properties"]["financeos_level"]["description"]
    assert "not a FINMA class" in desc


def test_docs_table_matches_the_mapping() -> None:
    page = (ROOT / "docs" / "passport_finma_mapping.md").read_text(encoding="utf-8")
    assert M.table_markdown() in page
    assert M.SOURCE["sha256"] in page and M.SOURCE["accessed"] in page


def test_generated_records_validate_and_are_deterministic() -> None:
    a = generate_synthetic(40, seed=7, as_of=AS_OF)
    assert a == generate_synthetic(40, seed=7, as_of=AS_OF)
    assert a != generate_synthetic(40, seed=8, as_of=AS_OF)
    for doc in a:
        validate(doc, as_of=AS_OF)
        json.dumps(doc)  # plain JSON types only


@settings(max_examples=30, deadline=None)
@given(
    n=st.integers(0, 15), seed=st.integers(0, 2**32 - 1), inst=st.integers(1, 30),
    prov=st.integers(1, 26), src=st.integers(1, 26),
)
def test_generator_output_always_validates(n: int, seed: int, inst: int, prov: int, src: int) -> None:
    docs = generate_synthetic(n, seed, AS_OF, institutions=inst, providers=prov, data_sources=src)
    assert len(docs) == n
    for doc in docs:
        assert errors(doc, as_of=AS_OF) == []
        assert doc["synthetic"] is True


def test_generator_uses_generic_labels_only() -> None:
    for doc in generate_synthetic(60, seed=3, as_of=AS_OF):
        p = doc["providers"]
        assert re.fullmatch(r"provider-[A-Z]", p["model_provider"])
        assert re.fullmatch(r"cloud-[A-Z]", p["cloud_provider"])
        assert re.fullmatch(r"hw-[A-Z]", p["hardware_dependency"])
        assert all(re.fullmatch(r"source-[A-Z]", s["source_id"]) for s in doc["data"]["sources"])
        assert doc["institution_id"].startswith("SYN-INST")


@pytest.mark.parametrize("bad", [0, 27])
def test_generator_rejects_label_counts_out_of_range(bad: int) -> None:
    with pytest.raises(ValueError):
        generate_synthetic(1, 0, AS_OF, providers=bad)


def test_bad_date_is_rejected() -> None:
    doc = _one()
    doc["testing"]["last_validation"] = "2026-13-40"
    assert any("last_validation" in e for e in errors(doc))


def test_unknown_field_and_missing_section_are_rejected() -> None:
    doc = _one()
    doc["confidence"] = 0.9  # dropped from v0: no FINMA basis per decision
    assert any("confidence" in e for e in errors(doc))
    doc = _one()
    del doc["fallback"]
    assert any("fallback" in e for e in errors(doc))


def test_enum_and_range_are_enforced() -> None:
    doc = _one()
    doc["fallback"]["mechanism"] = "hope"
    doc["monitoring"]["override_analysis"] = True
    doc["monitoring"]["override_rate"] = 1.5
    found = errors(doc)
    assert any("mechanism" in e for e in found) and any("override_rate" in e for e in found)


def test_rules_override_outsourcing_review() -> None:
    doc = _one()
    doc["monitoring"]["override_analysis"] = False
    doc["monitoring"]["override_rate"] = 0.1
    doc["providers"]["outsourced"] = False
    doc["providers"]["outsourcing_controls"] = ["additional_tests"]
    doc["independent_review"] = {"performed": False, "date": "2026-01-01"}
    found = errors(doc)
    assert len(found) == 3
    with pytest.raises(PassportError) as e:
        validate(doc)
    assert e.value.problems == found


def test_synthetic_prefix_rule_both_ways() -> None:
    doc = _one()
    doc["institution_id"] = "INST001"
    assert any("must start with SYN-" in e for e in errors(doc))
    doc = _one()
    doc["synthetic"] = False
    assert any("non-synthetic" in e for e in errors(doc))


def test_future_dates_rejected_only_with_as_of() -> None:
    doc = _one()
    doc["testing"]["last_validation"] = "2027-06-01"
    assert errors(doc) == []
    assert any("after as_of" in e for e in errors(doc, as_of=AS_OF))


def test_validate_does_not_mutate() -> None:
    doc = _one()
    before = copy.deepcopy(doc)
    validate(doc, as_of=AS_OF)
    assert doc == before


def test_non_object_is_rejected() -> None:
    assert errors([]) and errors("x")
