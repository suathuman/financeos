# ADR-0101: CS 2022-2023 diagnostic targets and event window, frozen before fitting

- Status: accepted (Claude, 2026-12-22; reversible by Suat)
- Validation: `docs/05_VALIDATION_AND_EXPERIMENTS.md` section 6. Targets: `docs/cs2023_diagnostic_targets.md`.
  Observables: `data/external/history/cs2023/facts.yaml`. Freeze test: `tests/test_cs2023_targets.py`.
- Build plan M5: "CS 2023 diagnostic: targets + event window written and frozen BEFORE any fitting". Gap G12.

## Context

Validation section 6 asks for the targets first: event window, observable milestones (outflow phases, liquidity
assistance dates) from public documents, a qualitative pass rule, and then counterfactuals. If targets were
chosen after seeing model output, a pass would mean little. The repository holds 2025 bank data only, so no model
output on the 2022-2023 period exists yet, and none can have shaped this choice.

Sources read on 2026-12-22, each with URL, sha256 and pages in `facts.yaml`: FINMA "Lessons Learned from the CS
Crisis" (19 Dec 2023); the parliamentary investigation committee report (17 Dec 2024, German); the Federal
Council report on banking stability (10 Apr 2024); SNB Financial Stability Report 2023; Credit Suisse Annual
Report 2022 and 4Q22 earnings release (Wayback Machine copies, the original site now redirects); SNB / FINMA
releases of 15 and 19 March 2023.

## Decision

1. **Window and episodes.** 1 October 2022 to 19 March 2023; episode 1 = the Q4 2022 deposit outflow (the
   amount FINMA says the buffer absorbed; October's amount, at FINMA's figure and at PUK's lower bound, over the
   first 4 weekly steps, the rest over 9); episode 2 = 13-17 March 2023 as one weekly step.
2. **Outflows are inputs, not targets** (section 6: "a calibrated outflow shock"), imposed as an exogenous
   per-step outflow path with the bank's capital-based run trigger off; that input gets its own ADR before the
   diagnostic code. Starting buffer = average Q3 2022 HQLA; between the episodes no outflow and no rebuilding
   (neither has a documented size). Ranges are run at both ends.
3. **Targets on engine quantities (spec 5.4).** T1: v_i = 0 and no liquidity failure in every episode-1 step.
   T2: v_i > 0 in the episode-2 step, reported with the break-even buffer. T3 (reported, not scored): v_i next
   to the support inside the window (CHF 48bn on 16 March, 20bn more on 17 March); the CHF 168bn effective by
   end-March includes later draws and is context. Pass = T1 and T2 at every range end.
4. **Expected results, stated before any run.** With one group-level balance sheet and imposed outflows, both
   targets are decided by the arithmetic of the inputs: T1 holds by construction (starting buffer above the
   episode-1 outflow) and T2 misses (the buffer left after episode 1 exceeds the episode-2 week). At group level
   the diagnostic is an accounting check, not evidence of reproduction; it needs a state the arithmetic does not
   settle (G168). The horizon exceeds the default T = 12 steps and is set by the diagnostic. The documents place the March shortfall at legal-entity level and in counterparty and payment-system
   calls the engine does not model. The miss is reported with the break-even buffer; no buffer is chosen to
   repair it.
5. **Stated mismatches.** Confidence run versus the engine's capital trigger (G65); legal entity versus group;
   weekly steps versus daily data; one bank, no regions; no 2022 state in the repository (G168).
6. **No contagion target.** No document read says whether other Swiss banks lost or gained deposits (G169);
   any spread in the model is reported with anonymised labels (Hard Rule 6).
7. **No fitting here.** The outflow figures are candidate sources for G65 / G114; using them so needs its own ADR
   after this freeze, which must say that the diagnostic then reuses the same figures.
8. **Freeze.** The sha256 of the targets page (up to the amendment log) and of `facts.yaml` are pinned in the
   freeze test; later changes go to the dated amendment log with a reason.
9. **Data rule.** Only URLs, hashes, printed page numbers and short quotes are committed; the PDFs stay outside
   git. `scripts/check_cs2023_quotes.py <pdf dir>` checks every quote against its page (22 of 22 on
   2026-12-22; the stripped URLs were re-fetched and give the recorded sha256). Every derived number is
   computed by code from `facts.yaml`.

## Consequences

- G12 closes (targets written and frozen). New gaps: G168 (2022 balance-sheet state for the bank and the system
  around it), G169 (no documented contagion counterpart).
- `history.cs2023` (diagnostic code) comes later and reads `facts.yaml`; it is not part of this ADR.
