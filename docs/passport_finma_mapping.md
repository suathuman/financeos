# AI Decision Passport: field map to FINMA Guidance 08/2024

The Decision Passport (`schemas/decision_passport.schema.json`, schema version 1.0, ADR-0100) records one AI
application of one institution. This page says, field by field, which part of FINMA Guidance 08/2024 the
field records, or that the field is FinanceOS's own. The table is generated from
`financeos.passport.mapping` and a test keeps this page equal to it.

## Source

- FINMA Guidance 08/2024, "Governance and risk management when using artificial intelligence",
  18 December 2024, English PDF, 7 pages:
  <https://www.finma.ch/en/~/media/finma/dokumente/dokumentencenter/myfinma/4dokumentation/finma-aufsichtsmitteilungen/20241218-finma-aufsichtsmitteilung-08-2024.pdf>
- Read in full on 2026-12-22; sha256 of the file read:
  `d54ff3065c3be1418bf8941fc67fffd876d3e14f0247d99758e80dcbb8c3dd97`.
- Page numbers below are the PDF's printed page numbers ("3/7" = page 3).

## What the mapping does and does not say

- The guidance describes what FINMA observed in supervision and what it assessed. It is not a list of
  requirements, and a filled passport is not evidence of compliance with anything.
- FINMA sets no risk-class scale. Footnote 5 (page 4) says the classification criteria "should be defined by
  the supervised institutions". The passport therefore stores the institution's own class with its criteria
  and justification. The 1-5 `financeos_level` is FinanceOS's own (Zurich Principles draft), marked as such.
- Dependence on providers of hardware, models and cloud services is named in the introduction to section 2
  (page 3), not in a numbered subsection.
- Fields marked "FinanceOS own" have no FINMA basis: bookkeeping, a FinanceOS taxonomy, and research fields
  meant as later inputs to the model (provider concentration PC, data concentration DC, the error-dispersion
  calibration). No passport data feeds any reported result yet; gap G101 stays open.
- The MVP holds synthetic records only (`financeos.passport.generate_synthetic`): `synthetic: true`, ids
  starting with `SYN-`, generic labels, never personal data or names.

## Changes from the v0 draft schema

The v0 draft (M0) mixed per-decision and per-application fields and claimed a 1:1 FINMA mapping before the
original was read. Version 1.0 removes the per-decision fields with no FINMA basis (`confidence`,
`uncertainty`, `explainability_score`, `regulatory_constraints`, per-decision `human_override`), turns the 1-5
`risk_class` into the institution's own class plus the labelled `financeos_level`, and adds the topics the
guidance names that v0 lacked: fallback solutions, training, outsourcing controls, externally purchased
applications, risk-class justification and review, override analysis, exception handling. See ADR-0100.

## Field map

| Field | FINMA 08/2024 section | Page | Records |
| --- | --- | --- | --- |
| `schema_version` | FinanceOS own | - | version of this schema |
| `synthetic` | FinanceOS own | - | generated record, not an institution's data |
| `passport_id` | FinanceOS own | - | identifier of this record |
| `institution_id` | FinanceOS own | - | identifier of the institution (never a name) |
| `application.ai_id` | 2.1, 2.2 | 4 | entry in a centrally managed AI inventory |
| `application.purpose` | 2.5 | 6 | purpose of the application (documentation) |
| `application.use_area` | FinanceOS own | - | FinanceOS taxonomy of the business use (credit, pricing, ...) |
| `application.in_production` | 2.4 fn 9 | 6 | productive use versus development |
| `application.externally_purchased` | 2.1 | 4 | externally purchased applications and services |
| `application.uses_generative_ai` | 2.2 | 4 | generative AI widens access and inventory scope |
| `application.ai_definition_ref` | 2.2 fn 6 | 4 | a sufficiently broad definition of AI |
| `materiality.impact_factors[]` | 1 fn 2 | 3 | factors that influence materiality |
| `materiality.probability_factors[]` | 1 fn 2 | 3 | factors that influence probability |
| `risk_classification.institution_class` | 2.2 fn 5 | 4 | risk classification; criteria set by the institution |
| `risk_classification.criteria_ref` | 2.2 | 4 | consistent criteria for applications needing attention |
| `risk_classification.justification` | 2.5 | 6 | risk category with its justification |
| `risk_classification.last_review` | 2.5 | 6 | review of the risk categorisation |
| `risk_classification.financeos_level` | FinanceOS own | - | Zurich Principles draft level 1-5; not a FINMA class |
| `responsibilities.owner_unit` | 2.1 | 4 | responsibilities and accountabilities |
| `responsibilities.accountable_role` | 2.1 | 4 | responsibilities and accountabilities (a role) |
| `responsibilities.development_role` | 2.1 | 4 | responsibility for development |
| `responsibilities.monitoring_role` | 2.1 | 4 | responsibility for monitoring |
| `providers.model_provider` | 2 | 3 | dependence on providers of models; intended input to PC |
| `providers.model_family` | 2 | 3 | dependence on providers of models |
| `providers.cloud_provider` | 2 | 3 | dependence on providers of cloud services |
| `providers.hardware_dependency` | 2 | 3 | dependence on providers of hardware solutions |
| `providers.outsourced` | 2.1 | 4 | outsourcing |
| `providers.outsourcing_controls[]` | 2.1 | 4 | added tests, controls, contract clauses, provider skills |
| `data.sources[].source_id` | 2.5 | 6 | data sources; intended input to DC (G101) |
| `data.sources[].origin` | 2.3 | 5 | purchased solutions: no knowledge of the underlying data |
| `data.sources[].structured` | 2.3 | 5 | unstructured data make quality harder to assess |
| `data.quality_requirements_defined` | 2.3 | 5 | requirements in internal rules and directives |
| `data.quality_checks[]` | 2.3, 2.5 | 5-6 | data quality checks (integrity, correctness, bias, ...) |
| `data.data_version` | FinanceOS own | - | snapshot identifier for reproducibility |
| `testing.tests[]` | 2.4 fn 8 | 5 | types of tests (backtesting, stress, adversarial, ...) |
| `testing.indicators[].name` | 2.4 | 5 | performance indicators |
| `testing.indicators[].defined_in_advance` | 2.4 | 5 | indicators defined in advance |
| `testing.indicators[].threshold` | 2.4 | 6 | defined thresholds |
| `testing.indicators[].value` | FinanceOS own | - | last measured value of the indicator |
| `testing.last_validation` | 2.4 | 5-6 | tests before productive use and on an ongoing basis |
| `monitoring.output_thresholds` | 2.4 | 6 | thresholds or validation methods for outputs |
| `monitoring.drift_monitoring` | 2.4 | 6 | recognition and treatment of data drift |
| `monitoring.override_analysis` | 2.4 | 6 | analysis of outputs ignored or changed by users |
| `monitoring.override_rate` | FinanceOS own | - | share of overridden outputs (FINMA names the analysis, not a rate) |
| `monitoring.exception_handling` | 2.4 | 6 | recognising and handling exceptions |
| `documentation.centralised` | 2.5 | 6 | centralised documentation requirements |
| `documentation.covers[]` | 2.5 | 6 | topics the documentation addresses |
| `documentation.model_card_ref` | 2.5 | 6 | where the documentation is kept |
| `fallback.mechanism` | 2.5, 2.4 fn 9 | 6 | fallback solutions / mechanisms |
| `fallback.tested` | FinanceOS own | - | whether the fallback was exercised |
| `explainability.justified_to[]` | 2.6 | 6 | to whom decisions had to be justified |
| `explainability.method` | 2.6 | 6 | how drivers and behaviour are understood |
| `explainability.drivers_understood` | 2.6 | 6 | understanding the drivers of the application |
| `independent_review.performed` | 2.7 | 7 | independent review |
| `independent_review.separate_from_development` | 2.7 | 7 | distinction between development and review |
| `independent_review.scope` | 2.7 | 7 | review of the entire model development process |
| `independent_review.date` | FinanceOS own | - | date of the last review |
| `independent_review.findings_used` | 2.7 | 7 | review results taken into account in development |
| `training.measures` | 2.1 | 4 | broad training measures |
| `performance.auc` | FinanceOS own | - | research field: intended input to the error-dispersion calibration |
| `performance.gini` | FinanceOS own | - | research field: intended input to the error-dispersion calibration |

