# 00 — Project brief

**Title:** From AI Models to Financial Systems — When Privately Rational AI Adoption Makes Banking Fragile
**Working name:** FinanceOS (working title). Not affiliated with any university.
**Owner:** Suat Human, independent researcher/builder, Zürich area.
**Version:** v3 (supersedes the 30 Sep and 2 Oct 2026 dossiers; their content is preserved in archive).

## 1. The one-sentence finding we aim to test

> Every bank chose the better model; the system became more fragile.

Formally (P2, docs/01_SCIENCE_SPEC.md): when a shared AI credit model is more accurate than in-house
models but makes errors common across adopters, there is a parameter region in which universal adoption
is privately optimal for each bank yet produces higher expected and tail systemic loss than partial
adoption. We characterize that region for a public-data model of the Swiss banking system and test
policies that shrink it.

## 2. Why it matters now (facts with sources in docs/09_RELATED_WORK.md)

- FINMA's 2025 survey (~400 institutions): about half use AI or have first applications in development;
  91% of AI users also use generative AI; most rely on external providers.
- FSB (14 Nov 2024, report p. 1): "The widespread use of common AI models and data sources could lead to
  increased correlations in trading, lending, and pricing." Section 4.2.2 (pp. 20-21): shocks to a segment
  "using the same models and data could affect the segment as if it were a single institution", with
  explicit relevance to "credit decisioning". https://www.fsb.org/uploads/P14112024.pdf (opened 2026-10-03)
- SNB FSR 2026 treats provider concentration as operational/cyber risk only ("The parallel trends of more
  outsourcing and more concentration among third-party providers reinforce systemic risks", p. 37); it
  does not discuss correlated credit-model decisions. That is the gap FinanceOS models.
- Bank of England FPC (9 Apr 2025): "common weaknesses in widely used models cause many firms to
  misestimate certain risks and so misprice and misallocate credit as a result"; later: crystallisation
  "could generate losses for a number of systemic firms, leading to a tightening of credit supply to the
  real economy, or broader financial contagion through a loss of confidence".
- Recent work states the correlation-versus-accuracy threshold for credit supply but leaves open whether
  the net effect is destabilising once fewer defaults are counted (Sahoo and Sahoo, 2026; ADR-0009).
  FinanceOS addresses that open question with balance sheets and contagion. (No novelty claim; G40.)

## 3. What FinanceOS is

One economic engine, many interfaces:

| Layer | Name | Role | Priority |
| --- | --- | --- | --- |
| 0 | Theory module | Stylized model proving P1/P2 mechanism; engine must nest it | CORE |
| 2 | Financial Dependency Graph | Banks, interbank exposures, providers, data sources | CORE |
| 3 | Systemic AI Risk Engine | Credit decisions, clearing, fire sales, housing, AI-signal feedback | CORE |
| 4 | Counterfactual Simulator | Adoption/policy worlds, private vs social optimum, attribution | CORE |
| 1 | AI Decision Passport | Metadata schema for one AI application, each field mapped to a FINMA 08/2024 section or marked own (`docs/passport_finma_mapping.md`) | Extension A |
| 7 | Regulatory Sandbox | Policy rules -> engine parameters | Extension A |
| 8 | Finance Flight Simulator | Teaching game on the engine | Extension B |
| 9 | Research API | `pip install financeos` + documented API | Extension B |
| 5 | Crisis Time Machine | CS 2023 diagnostic counterfactual | Extension C |
| 6 | Climate & Nature layer | Regional collateral shock | Extension C |
| 10 | Zurich Principles | Voluntary, academic principles for measuring AI dependence in finance | Extension C |

## 4. Deliverables by 31 March 2027 ("100%")

1. Theory note (4-6 pages) with P1/P2 and the stylized model.
2. Core engine with all invariants, network ensemble, 25-bank public-data calibration.
3. Confirmatory experiment (pre-registered) and main figures.
4. Working paper (SSRN-ready, ~25 pages) + methods appendix.
5. MVP of every extension layer (see docs/04_BUILD_PLAN.md definitions of MVP).
6. 5-minute offline demo + recorded video.
7. Outreach pack: 2-page memo, 1-page lay summary (EN/DE), 10-slide deck, 12-page proposal,
   Zurich Principles draft (2 pages), Passport schema with FINMA mapping.
8. Clean public repository release v1.0 (only after Suat approves publication).

"100%" means MVP functionality + documentation + reproducibility for every layer and a finished core
paper draft. It does not mean scientific validation of extension layers.

## 5. Success criteria (what an expert must be able to do)

Clone the repo, run one command, reproduce the main figure, open `assumptions.yml`, change rho mapping
or network reconstruction, rerun, and see the conclusion hold or change transparently.
