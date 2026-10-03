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
Mapped field by field to FINMA guidance 08/2024 expectations: inventory, risk classification,
responsibilities, data quality, testing and monitoring, documentation, explainability, independent
review, dependence on model/cloud/hardware providers, human override. Performance fields feed sigma
estimates; provider/data fields feed PC, DC and rho intervals. No personal data, ever.

## 5. Research API
`financeos.api.run_scenario(shock, rho, alpha, policy, seed, network="ensemble") -> dict`;
`financeos.api.equilibrium(...)`; documented in MkDocs with a 10-line quickstart.

## 6. Zurich Principles for Measuring AI Dependence in Finance (draft, voluntary, academic)
Not a regulatory standard. Five measurement levels mirror the Passport risk classes (1 low-risk
service AI ... 5 systemically relevant AI dependence). Principles: inventory; dependence disclosure
(provider/model/data); correlation testing on reference portfolios; fallback capability; systemic
stress testing for level 5. Review with legal scholars before any circulation.
