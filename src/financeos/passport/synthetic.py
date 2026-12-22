"""Seeded generator of synthetic Decision Passports (ADR-0100), for tests and demos only.

Every record has `synthetic: true`, ids starting with `SYN-`, generic provider / cloud / hardware labels
(`provider-A`, `cloud-A`, `hw-A`, ...) and roles, never names of institutions, firms or people. The draws are
uniform placeholders with no calibration: shares, rates and indicator values in the output describe nothing
real and must never feed a reported result (G101 stays open). Same arguments -> identical records.
"""
from __future__ import annotations

import datetime as dt
import string
from typing import Any

import numpy as np

from financeos.passport.schema import SCHEMA_VERSION, SYNTHETIC_PREFIX, load_schema


def _enum(path: list[str]) -> list[str]:
    node: Any = load_schema()
    for key in path:
        node = node["items"] if key == "[]" else node["properties"][key]
    if "items" in node:
        node = node["items"]
    return list(node["enum"])


def _letters(k: int, kind: str) -> list[str]:
    if not 1 <= k <= 26:
        raise ValueError(f"{kind} count must be 1..26")
    return list(string.ascii_uppercase[:k])


def generate_synthetic(
    n: int, seed: int, as_of: dt.date, institutions: int = 5, providers: int = 3, data_sources: int = 4
) -> list[dict[str, Any]]:
    """`n` valid synthetic passports over `institutions` institutions and `providers` model providers, all
    dates on or before `as_of`."""
    if n < 0:
        raise ValueError("n must be >= 0")
    if institutions < 1:
        raise ValueError("institutions must be >= 1")
    prov = _letters(providers, "provider")
    srcs = _letters(data_sources, "data source")
    rng = np.random.default_rng(seed)

    def pick(options: list[str]) -> str:
        return options[int(rng.integers(len(options)))]

    def subset(options: list[str]) -> list[str]:
        return [o for o in options if rng.random() < 0.5]

    def flag() -> bool:
        return bool(rng.random() < 0.5)

    def date() -> str:
        return (as_of - dt.timedelta(days=int(rng.integers(0, 730)))).isoformat()

    out = []
    for k in range(n):
        inst = int(rng.integers(institutions)) + 1
        outsourced, reviewed, override = flag(), flag(), flag()
        p = pick(prov)
        doc: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "synthetic": True,
            "passport_id": f"{SYNTHETIC_PREFIX}P{k + 1:05d}",
            "institution_id": f"{SYNTHETIC_PREFIX}INST{inst:03d}",
            "application": {
                "ai_id": f"{SYNTHETIC_PREFIX}AI{inst:03d}-{k + 1:05d}",
                "purpose": "synthetic placeholder application",
                "use_area": pick(_enum(["application", "use_area"])),
                "in_production": flag(),
                "externally_purchased": flag(),
                "uses_generative_ai": flag(),
            },
            "materiality": {
                "impact_factors": subset(_enum(["materiality", "impact_factors"])),
                "probability_factors": subset(_enum(["materiality", "probability_factors"])),
            },
            "risk_classification": {
                "institution_class": pick(["low", "medium", "high"]),
                "criteria_ref": "synthetic criteria",
                "justification": "synthetic placeholder",
                "last_review": date(),
            },
            "responsibilities": {"owner_unit": "credit risk", "accountable_role": "head of model risk"},
            "providers": {
                "model_provider": f"provider-{p}",
                "model_family": f"family-{p}{int(rng.integers(2)) + 1}",
                "cloud_provider": f"cloud-{pick(prov)}",
                "hardware_dependency": f"hw-{pick(prov)}",
                "outsourced": outsourced,
            },
            "data": {
                "sources": [
                    {"source_id": f"source-{s}", "origin": pick(_enum(["data", "sources", "[]", "origin"])),
                     "structured": flag()}
                    for s in (subset(srcs) or [pick(srcs)])
                ],
                "quality_requirements_defined": flag(),
                "quality_checks": subset(_enum(["data", "quality_checks"])),
            },
            "testing": {
                "tests": subset(_enum(["testing", "tests"])),
                "indicators": [{"name": "auc", "defined_in_advance": flag(), "threshold": 0.7}],
                "last_validation": date(),
            },
            "monitoring": {
                "output_thresholds": flag(),
                "drift_monitoring": flag(),
                "override_analysis": override,
                "exception_handling": flag(),
            },
            "documentation": {"centralised": flag(), "covers": subset(_enum(["documentation", "covers"]))},
            "fallback": {"mechanism": pick(_enum(["fallback", "mechanism"])), "tested": flag()},
            "explainability": {
                "justified_to": subset(_enum(["explainability", "justified_to"])),
                "drivers_understood": flag(),
            },
            "independent_review": {"performed": reviewed},
            "training": {"measures": flag()},
        }
        if outsourced:
            doc["providers"]["outsourcing_controls"] = subset(_enum(["providers", "outsourcing_controls"]))
        if override:
            doc["monitoring"]["override_rate"] = round(float(rng.random()) * 0.3, 4)
        if reviewed:
            doc["independent_review"].update(
                {"separate_from_development": flag(), "scope": pick(_enum(["independent_review", "scope"])),
                 "date": date(), "findings_used": flag()}
            )
        out.append(doc)
    return out
