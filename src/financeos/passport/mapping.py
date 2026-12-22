"""Field-to-source map of the Decision Passport (ADR-0100): which part of FINMA Guidance 08/2024 each schema
field records, or that the field is FinanceOS's own.

Source: FINMA Guidance 08/2024 "Governance and risk management when using artificial intelligence",
18 December 2024, English PDF (7 pages), read in full on 2026-12-22 from `SOURCE["url"]`, sha256 in
`SOURCE["sha256"]`. Pages are the PDF's printed page numbers. The guidance reports what FINMA observed and
what it assessed in ongoing supervision; it sets no risk-class scale (footnote 5 leaves the criteria to the
institutions) and is not a requirement list. A mapped field records the topic FINMA looked at; a filled
passport is not evidence of compliance with anything.

`OWN` marks fields with no FINMA basis: bookkeeping (version, ids, the synthetic flag), FinanceOS's own
taxonomy, and research fields that are intended inputs to the model (provider concentration, data
concentration, the error-dispersion calibration). Nothing here feeds a reported result yet (G101 stays open).
"""
from __future__ import annotations

from dataclasses import dataclass

SOURCE = {
    "title": "FINMA Guidance 08/2024: Governance and risk management when using artificial intelligence",
    "date": "2024-12-18",
    "url": (
        "https://www.finma.ch/en/~/media/finma/dokumente/dokumentencenter/myfinma/4dokumentation/"
        "finma-aufsichtsmitteilungen/20241218-finma-aufsichtsmitteilung-08-2024.pdf"
    ),
    "accessed": "2026-12-22",
    "sha256": "d54ff3065c3be1418bf8941fc67fffd876d3e14f0247d99758e80dcbb8c3dd97",
    "pages": "7",
}

OWN = "own"


@dataclass(frozen=True)
class Ref:
    """Where a field comes from: a FINMA section (with page) or `OWN`, plus what it records."""

    section: str
    page: str
    records: str


def _f(section: str, page: str, records: str) -> Ref:
    return Ref(section, page, records)


def _own(records: str) -> Ref:
    return Ref(OWN, "", records)


# Keys are schema leaf paths: dotted object keys, "[]" for array items (see `schema_leaves`).
FIELDS: dict[str, Ref] = {
    "schema_version": _own("version of this schema"),
    "synthetic": _own("generated record, not an institution's data"),
    "passport_id": _own("identifier of this record"),
    "institution_id": _own("identifier of the institution (never a name)"),
    "application.ai_id": _f("2.1, 2.2", "4", "entry in a centrally managed AI inventory"),
    "application.purpose": _f("2.5", "6", "purpose of the application (documentation)"),
    "application.use_area": _own("FinanceOS taxonomy of the business use (credit, pricing, ...)"),
    "application.in_production": _f("2.4 fn 9", "6", "productive use versus development"),
    "application.externally_purchased": _f("2.1", "4", "externally purchased applications and services"),
    "application.uses_generative_ai": _f("2.2", "4", "generative AI widens access and inventory scope"),
    "application.ai_definition_ref": _f("2.2 fn 6", "4", "a sufficiently broad definition of AI"),
    "materiality.impact_factors[]": _f("1 fn 2", "3", "factors that influence materiality"),
    "materiality.probability_factors[]": _f("1 fn 2", "3", "factors that influence probability"),
    "risk_classification.institution_class": _f(
        "2.2 fn 5", "4", "risk classification; criteria set by the institution"
    ),
    "risk_classification.criteria_ref": _f(
        "2.2", "4", "consistent criteria for applications needing attention"
    ),
    "risk_classification.justification": _f("2.5", "6", "risk category with its justification"),
    "risk_classification.last_review": _f("2.5", "6", "review of the risk categorisation"),
    "risk_classification.financeos_level": _own("Zurich Principles draft level 1-5; not a FINMA class"),
    "responsibilities.owner_unit": _f("2.1", "4", "responsibilities and accountabilities"),
    "responsibilities.accountable_role": _f("2.1", "4", "responsibilities and accountabilities (a role)"),
    "responsibilities.development_role": _f("2.1", "4", "responsibility for development"),
    "responsibilities.monitoring_role": _f("2.1", "4", "responsibility for monitoring"),
    "providers.model_provider": _f("2", "3", "dependence on providers of models; intended input to PC"),
    "providers.model_family": _f("2", "3", "dependence on providers of models"),
    "providers.cloud_provider": _f("2", "3", "dependence on providers of cloud services"),
    "providers.hardware_dependency": _f("2", "3", "dependence on providers of hardware solutions"),
    "providers.outsourced": _f("2.1", "4", "outsourcing"),
    "providers.outsourcing_controls[]": _f(
        "2.1", "4", "added tests, controls, contract clauses, provider skills"
    ),
    "data.sources[].source_id": _f("2.5", "6", "data sources; intended input to DC (G101)"),
    "data.sources[].origin": _f("2.3", "5", "purchased solutions: no knowledge of the underlying data"),
    "data.sources[].structured": _f("2.3", "5", "unstructured data make quality harder to assess"),
    "data.quality_requirements_defined": _f("2.3", "5", "requirements in internal rules and directives"),
    "data.quality_checks[]": _f("2.3, 2.5", "5-6", "data quality checks (integrity, correctness, bias, ...)"),
    "data.data_version": _own("snapshot identifier for reproducibility"),
    "testing.tests[]": _f("2.4 fn 8", "5", "types of tests (backtesting, stress, adversarial, ...)"),
    "testing.indicators[].name": _f("2.4", "5", "performance indicators"),
    "testing.indicators[].defined_in_advance": _f("2.4", "5", "indicators defined in advance"),
    "testing.indicators[].threshold": _f("2.4", "6", "defined thresholds"),
    "testing.indicators[].value": _own("last measured value of the indicator"),
    "testing.last_validation": _f("2.4", "5-6", "tests before productive use and on an ongoing basis"),
    "monitoring.output_thresholds": _f("2.4", "6", "thresholds or validation methods for outputs"),
    "monitoring.drift_monitoring": _f("2.4", "6", "recognition and treatment of data drift"),
    "monitoring.override_analysis": _f("2.4", "6", "analysis of outputs ignored or changed by users"),
    "monitoring.override_rate": _own("share of overridden outputs (FINMA names the analysis, not a rate)"),
    "monitoring.exception_handling": _f("2.4", "6", "recognising and handling exceptions"),
    "documentation.centralised": _f("2.5", "6", "centralised documentation requirements"),
    "documentation.covers[]": _f("2.5", "6", "topics the documentation addresses"),
    "documentation.model_card_ref": _f("2.5", "6", "where the documentation is kept"),
    "fallback.mechanism": _f("2.5, 2.4 fn 9", "6", "fallback solutions / mechanisms"),
    "fallback.tested": _own("whether the fallback was exercised"),
    "explainability.justified_to[]": _f("2.6", "6", "to whom decisions had to be justified"),
    "explainability.method": _f("2.6", "6", "how drivers and behaviour are understood"),
    "explainability.drivers_understood": _f("2.6", "6", "understanding the drivers of the application"),
    "independent_review.performed": _f("2.7", "7", "independent review"),
    "independent_review.separate_from_development": _f(
        "2.7", "7", "distinction between development and review"
    ),
    "independent_review.scope": _f("2.7", "7", "review of the entire model development process"),
    "independent_review.date": _own("date of the last review"),
    "independent_review.findings_used": _f("2.7", "7", "review results taken into account in development"),
    "training.measures": _f("2.1", "4", "broad training measures"),
    "performance.auc": _own("research field: intended input to the error-dispersion calibration"),
    "performance.gini": _own("research field: intended input to the error-dispersion calibration"),
}


def schema_leaves(node: dict, prefix: str = "") -> list[str]:
    """Leaf paths of a JSON Schema object node: dotted keys, "[]" for array items; `$ref` and enum/const
    nodes are leaves."""
    out: list[str] = []
    for key, sub in node.get("properties", {}).items():
        path = f"{prefix}.{key}" if prefix else key
        if sub.get("type") == "object" and "properties" in sub:
            out += schema_leaves(sub, path)
        elif sub.get("type") == "array":
            items = sub.get("items", {})
            if items.get("type") == "object" and "properties" in items:
                out += schema_leaves(items, path + "[]")
            else:
                out.append(path + "[]")
        else:
            out.append(path)
    return out


def table_markdown() -> str:
    """The mapping as a Markdown table (the docs page embeds exactly this, tested)."""
    lines = ["| Field | FINMA 08/2024 section | Page | Records |", "| --- | --- | --- | --- |"]
    for path, r in FIELDS.items():
        sec = "FinanceOS own" if r.section == OWN else r.section
        lines.append(f"| `{path}` | {sec} | {r.page or '-'} | {r.records} |")
    return "\n".join(lines) + "\n"
