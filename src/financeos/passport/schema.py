"""Decision Passport v1: load the JSON Schema and validate records (ADR-0100, products section 4).

`errors(doc)` returns every problem as a readable string (empty list = valid); `validate(doc)` raises
`PassportError` with all of them. Two layers:

1. JSON Schema draft 2020-12 with format checking switched on, so a malformed `date` is an error (jsonschema
   alone only annotates formats).
2. Rules a schema cannot state simply: an override rate only with an override analysis; outsourcing controls
   only when outsourced; a review date and scope only when a review was performed; a synthetic record's ids
   start with `SYN-` and a non-synthetic record's never do; a validation or review date is not in the future
   relative to `as_of` when given.

The schema file is `schemas/decision_passport.schema.json`, read from the checkout or, in an installed wheel,
from the bundled copy (ADR-0094).
"""
from __future__ import annotations

import datetime as dt
import functools
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from financeos.provenance import REPO_ROOT

SCHEMA_PATH = Path("schemas") / "decision_passport.schema.json"
SCHEMA_VERSION = "1.0"
SYNTHETIC_PREFIX = "SYN-"


class PassportError(ValueError):
    """A passport record failed validation; `.problems` lists every reason."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("invalid passport: " + "; ".join(problems))
        self.problems = problems


@functools.cache
def load_schema() -> dict[str, Any]:
    schema: dict[str, Any] = json.loads((REPO_ROOT / SCHEMA_PATH).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


@functools.cache
def _validator() -> Draft202012Validator:
    return Draft202012Validator(load_schema(), format_checker=Draft202012Validator.FORMAT_CHECKER)


def _where(path: Any) -> str:
    return "/".join(str(p) for p in path) or "(root)"


def _rules(doc: dict[str, Any], as_of: dt.date | None) -> list[str]:
    out: list[str] = []
    mon, prov, rev = doc["monitoring"], doc["providers"], doc["independent_review"]
    if "override_rate" in mon and not mon["override_analysis"]:
        out.append("monitoring: override_rate given without override_analysis")
    if prov.get("outsourcing_controls") and not prov["outsourced"]:
        out.append("providers: outsourcing_controls given but outsourced is false")
    details = ("date", "scope", "findings_used", "separate_from_development")
    if not rev["performed"] and any(k in rev for k in details):
        out.append("independent_review: details given but performed is false")
    ids = [doc["passport_id"], doc["institution_id"], doc["application"]["ai_id"]]
    if doc["synthetic"] and not all(i.startswith(SYNTHETIC_PREFIX) for i in ids):
        out.append(
            f"synthetic record: passport_id, institution_id and ai_id must start with {SYNTHETIC_PREFIX}"
        )
    if not doc["synthetic"] and any(i.startswith(SYNTHETIC_PREFIX) for i in ids):
        out.append(f"non-synthetic record uses the {SYNTHETIC_PREFIX} prefix")
    if as_of is not None:
        dates = {
            "risk_classification.last_review": doc["risk_classification"].get("last_review"),
            "testing.last_validation": doc["testing"].get("last_validation"),
            "independent_review.date": rev.get("date"),
        }
        for name, value in dates.items():
            if value is not None and dt.date.fromisoformat(value) > as_of:
                out.append(f"{name}: {value} is after as_of {as_of.isoformat()}")
    return out


def errors(doc: Any, as_of: dt.date | None = None) -> list[str]:
    """Every problem with `doc` (empty list = valid). Rule checks run only when the schema passes."""
    found = [f"{_where(e.absolute_path)}: {e.message}" for e in _validator().iter_errors(doc)]
    found.sort()
    if found:
        return found
    return _rules(doc, as_of)


def validate(doc: Any, as_of: dt.date | None = None) -> None:
    problems = errors(doc, as_of)
    if problems:
        raise PassportError(problems)
