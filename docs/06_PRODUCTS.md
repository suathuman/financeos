# 06 — Products: demo, dashboard, Flight Simulator, Passport, API, Zurich Principles

## 1. Five-minute demo (offline, numbers only from results/)
| Time | Screen | Story |
| --- | --- | --- |
| 0:00-0:45 | System map | 25 anonymized banks, exposures, provider layer |
| 0:45-1:30 | Shock | +200 bp; propagation; outcome vector with bands |
| 1:30-2:30 | Four worlds | independent models / shared better model / shared + fallback / social optimum |
| 2:30-3:15 | Why banks choose it | private loss per bank falls (P1) while system tail rises (P2) |
| 3:15-4:00 | Attribution | Shapley channel shares |
| 4:00-4:30 | Policy frontier | risk reduction vs accuracy/credit cost |
| 4:30-5:00 | Time Machine | CS 2023 diagnostic, labelled counterfactual |
Closing line on screen: "Every bank chose the better model; the system became more fragile." Show only
if the confirmatory results support it; otherwise state what the results show.

## 2. Dashboard screens (Streamlit MVP)
System map; Scenario builder (shock, rho, alpha, policy, network draw, seeds); Contagion view;
Outcome panel; Equilibrium vs optimum; Attribution; Indices (PC, MC, DC, ASCM, ABRI); Policy sandbox;
Passport explorer; Time Machine; Simulator entry. Each screen shows data-as-of and provenance.

## 3. Finance Flight Simulator (MVP)
Role: member of a 2030 Swiss financial-stability board. 6 quarterly rounds. Decisions: rate (±25/50/100
bp), CET1 buffer (+0-2 pp), liquidity threshold, AI policy (adoption cap / fallback / override), bank-
specific liquidity line, nothing. Feedback: outcome components shown separately; composite score only as
a teaching aid with weights visible. Output: 1-page policy memo template. Build on the department's
open-source game-based-learning stack only if its license and architecture allow (check `uzh-bf`
repositories); otherwise standalone. v2: 4-player board.

## 4. AI Decision Passport (schema in `schemas/decision_passport.schema.json`)
Schema version 1.0 (ADR-0100): one passport per AI application of one institution. Every field is mapped to
the section and page of FINMA Guidance 08/2024 it records, or marked FinanceOS's own
(`docs/passport_finma_mapping.md`, generated from `financeos.passport.mapping`): inventory, risk
classification (on the institution's own scale; FINMA sets none), responsibilities, data quality, tests and
ongoing monitoring (including override analysis), documentation, fallback, explainability, independent
review, training, dependence on model/cloud/hardware providers. The guidance describes supervisory
observations, so a filled passport is not evidence of compliance. Performance fields are intended inputs to
sigma estimates and provider/data fields to PC, DC and rho intervals; none feeds a result yet (G101).
`financeos.passport.validate` checks records; `generate_synthetic` makes seeded synthetic ones. No personal
data, ever.

## 5. Research API
`financeos.api.run_scenario(shock, rho, alpha, policy, seed, network="ensemble") -> dict`;
`financeos.api.equilibrium(...)`; documented in MkDocs with a 10-line quickstart.

## 6. Zurich Principles for Measuring AI Dependence in Finance (draft, voluntary, academic)
Not a regulatory standard. Five measurement levels, FinanceOS's own (1 low-risk service AI ... 5 systemically
relevant AI dependence), stored as the Passport's `financeos_level`; FINMA 08/2024 sets no scale (ADR-0100). Principles: inventory; dependence disclosure
(provider/model/data); correlation testing on reference portfolios; fallback capability; systemic
stress testing for level 5. Review with legal scholars before any circulation.

## 7. Bank and supervisor outputs from the PD-bias channel (ADR-0052; implemented ADR-0054; first exploratory run `docs/results/pd_pilot_v1/`, ADR-0056)
Purpose: answer the questions of ADR-0051 pt 2f with engine numbers only. Every table and figure is produced by
code from an experiment config in `experiments/configs/` with a `manifest.json` (git hash, config, seeds, data
snapshot); nothing is typed by hand (Hard Rule 2). No output carries a bank name or a per-bank value: banks
appear only as groups (adopters / in-house, provider index) with at least 3 banks per group, otherwise the cell
is suppressed (Hard Rule 6, G52). rho_A and theta are latent mechanism parameters: every table states them and
never reads as a measurement of Swiss banks (Hard Rule 3). Base scenario: combined (ADR-0038 pt 14); every
table also at theta = 0 (where every hidden quantity is 0 by construction) and with theta's position relative
to the evidence interval Theta_RSV (ADR-0052 pt 15; values ADR-0055: [0.0370, 0.3447] at sigma_H).

| Q | Output | Content | Rows / columns |
| --- | --- | --- | --- |
| Q1 | Table "Hidden capital and provision gap by provider concentration" | requirement gap RG (CHF mn and % of the reported minimum), TS^rep and TS^true at t = 0 and at the horizon, hidden shortfall HS, provision gap PG (provisions use on): mean, p95, p99 as the band over networks with CIs (8.1) | rows: alpha x providers G (with PC and its components); columns: outcomes; one table per theta |
| Q1 | Figure "Hidden shortfall vs concentration" | p99 HS against PC, one line per G, band over networks; dashed: theta = 0 reference | panels: theta values |
| Q1 | Table "How late the reported view sees it" | hidden failures HF, share of true breaches never reported within the horizon, mean detection lag | as the Q1 table |
| Q2 | Table "Concentration threshold PC*" | PC*_X by the ADR-0052 pt 14 rule for X in {p99 HS, E[TS^true(T)], E[L_sys] with the true-view trigger, E[L_sys] with `constant_ratio`}; "none" where the rule never holds; non-monotone points listed | rows: theta x beta_spread; columns: X |
| Q2 | Figure "Where systemic loss starts to rise" | paired contrast vs alpha = 0 of each X against PC with its CI band, PC* marked | panels: X |
| Q3 | Table "Policy effects" | per policy (providers G, adoption cap, concentration add-on, output floor): change in p99 HS, E[TS^true], requirement coverage CR, E[L_sys] in the two loss rows, and the accuracy cost (paired change in E[direct credit loss]) | rows: policy x level; unsourced levels labelled |
| all | Caveat block | main specification (reported data, reported trigger, no capital response) changes no existing loss by construction; loss effects are rows; IRB coverage from verified Pillar 3 values only (missing -> standardised); unverified constants listed (G118-G122) | printed under every table and figure |

Demo and dashboard (sections 1-2) show these outputs only after a run with a manifest exists, with the caveat
block on screen. Closing statements follow the numbers, whatever they show.
