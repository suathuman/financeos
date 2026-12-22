# ADR-0100: Decision Passport v1 mapped to the FINMA 08/2024 original

- Status: accepted (Claude, 2026-12-22; reversible by Suat)
- Products: `docs/06_PRODUCTS.md` section 4. Code: `financeos.passport` (`schema`, `mapping`, `synthetic`),
  `schemas/decision_passport.schema.json`. Docs: `docs/passport_finma_mapping.md`.
- Build plan M5: "Passport JSON Schema + validator + synthetic generator; FINMA mapping table in docs".

## Context

The M0 draft schema claimed a field-by-field mapping to FINMA Guidance 08/2024. That claim rested on a law
firm's summary (`09_RELATED_WORK.md` asked for the original before the mapping table). The original (7 pages,
read in full 2026-12-22, sha256 in `financeos.passport.mapping.SOURCE`) differs from the draft's reading:

- FINMA sets no risk-class scale. Footnote 5: "The criteria for classification should be defined by the
  supervised institutions." The draft's `risk_class` 1-5 "FINMA: risk classification" was FinanceOS's own scale
  presented as FINMA's.
- The guidance works at the level of AI applications and the inventory, not single decisions. Per-decision
  fields (`confidence`, `uncertainty`, per-decision `human_override`) and `explainability_score`,
  `regulatory_constraints` have no basis in it.
- It names topics the draft lacked: fallback solutions (2.5; footnote 9), training (2.1), outsourcing controls
  and externally purchased applications (2.1, 2.3), the justification and review of the risk category (2.5),
  the analysis of outputs ignored or changed by users (2.4), exception handling (2.4).
- It describes what FINMA observed and assessed ("FINMA assessed whether ..."), not requirements.

Nothing consumed the draft schema (no code, no data), so it can change without a migration.

## Decision

1. **One passport = one AI application of one institution**, schema version "1.0" (`const`), sections
   following the guidance: application, materiality (footnote 2 factors), risk classification, responsibilities,
   providers, data, testing, monitoring, documentation, fallback, explainability, independent review, training,
   plus an optional `performance` block (AUC, Gini) marked as FinanceOS research fields.
2. **Risk class.** `institution_class` is free text on the institution's own scale with `criteria_ref` and
   `justification`. FinanceOS's 1-5 level is a separate optional `financeos_level`, described in the schema
   as "not a FINMA class".
3. **The mapping is data.** `financeos.passport.mapping.FIELDS` gives every schema leaf a FINMA section and
   page or the `own` marker. Tests: the leaf set equals the mapped set (no unmapped field, no stale entry);
   every section exists in the guidance; the docs table equals `table_markdown()`. 13 of 61 fields are own.
4. **Validation in two layers.** JSON Schema 2020-12 with format checking on (a bad `date` fails; plain
   jsonschema only annotates formats), then rules a schema states badly: override rate only with override
   analysis, outsourcing controls only when outsourced, review details only when a review was performed, the
   `SYN-` prefix exactly on synthetic records, and (with `as_of`) no validation or review date after `as_of`.
   `errors()` lists every problem; `validate()` raises `PassportError` carrying them. Dates are `date`, not
   `date-time`, so no extra format package is needed.
5. **Synthetic generator.** `generate_synthetic(n, seed, as_of, ...)` is seeded and deterministic, marks every
   record synthetic, uses generic labels (`provider-A`, `cloud-A`, `hw-A`, `source-A`, `SYN-INST001`) and roles,
   never names. Its draws are uniform placeholders with no calibration. A property test checks that its output
   always validates.
6. **No result use.** Synthetic passports feed no PC, DC or rho value in any reported result. G101 (DC has no
   input) stays open until real or RQ1-derived inventories exist and an ADR fixes how a passport inventory
   becomes a bank x source weight matrix (for example, by the credit volume each application decides).
7. **Dependency and packaging.** `jsonschema>=4.18` becomes a core dependency (it was only transitive through
   the viz extra). `schemas/` is bundled in the wheel and the sdist, read through `provenance.REPO_ROOT` as the
   other inputs (ADR-0094); the wheel test checks it.

## Consequences

- `00_PROJECT_BRIEF.md` and `06_PRODUCTS.md` no longer say "1:1" or "field by field to FINMA expectations";
  they point to the map, which states what is own.
- The Zurich Principles draft (M5) keeps its five levels as FinanceOS's own measurement levels.
- Open: the weight rule from passports to PC/DC inputs (pt 6); whether a per-decision log is needed at all
  (the guidance asks about override analysis, which an aggregate rate records).
