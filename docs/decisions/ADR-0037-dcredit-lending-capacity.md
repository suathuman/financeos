# ADR-0037 dCredit as the change in new-lending capacity of sample banks (G81)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 2.1, 7. Code: `financeos.engine.aisignal.lending_capacity`,
`financeos.engine.run` (`RunResult.d_credit`, outcome `dCredit`). Closes G81. Related: ADR-0032 pt 1 (static
book), ADR-0034 (lending stop), ADR-0035 pt 6(a) (lending cut).

## Context
Spec 7 lists dCredit = "change in new lending vs no-shock baseline (%)". The engine has no loan origination
(static book, ADR-0032 pt 1), so the lending stop (ADR-0034) had no measurable effect and dCredit was
undefined (G81). G81 asks for a definition that needs no unsourced origination rate.

## Decision
1. **Capacity, not volume.** Each sample bank i plans new lending in every step in proportion to its t = 0
   loan book w_i = mortgages_i + corporate_loans_i (CHF mn), with one origination rate g per step that is the
   same for every bank and step [ASSUMPTION; g is unknown and cancels]. Its capacity in step t is
   g w_i l_i(t) (1 - k_cut r_i(t)), with l_i(t) = 1 if i is not failed at the start of step t (lending stop,
   ADR-0034) and r_i(t) the AI-signal reaction (ADR-0035; 0 when the channel is off, k_cut = 0 then).
2. **Definition.** dCredit = [sum_{t=1..T} sum_i w_i l_i(t) (1 - k_cut r_i(t))] / [T sum_i w_i] - 1 over sample
   banks, T = `time.steps` (the horizon). A decimal in [-1, 0] (spec 7 amended from "%"; notation: all rates
   as decimals). Steps after an early stop repeat the last step's flags; that is exact, because the stop is a
   fixed point (no new failure, S unchanged, so the same reactions, ADR-0035 pt 7).
3. **Baseline = the no-shock run.** In the no-shock run (no credit loss, no funding shock) no bank fails
   (CLAUDE.md section 6) and S stays 0, so nobody reacts (ADR-0035 pt 4): its capacity is T g sum_i w_i. The
   ratio above is therefore the change against the no-shock run without running it; tested (the no-shock run
   gives dCredit = 0 exactly). With zero total weight (no sample-bank loans) dCredit = 0 (no capacity in either
   run).
4. **What moves it.** Only failures (lending stop) and AI reactions (k_cut). No capital- or funding-based
   lending constraint is added (each would need an unsourced rule, G88). Weights are t = 0 books, so credit
   losses on the existing book do not by themselves reduce capacity (a loss is not a lending decision)
   [ASSUMPTION, G88]. Rest nodes have no lending decision and are not counted.
5. **No balance-sheet effect** in this version: capacity is not originated, funded or scored. The real effect
   of a credit cut (fewer loans -> house prices, defaults) comes through the housing channel's credit growth
   (spec 5.3) in `credit.housing`.
6. **Outputs.** `RunResult.d_credit` (scalar outcome `dCredit`, also in `run_band` ranges), `RunResult.lending`
   (steps run x nodes, the lending set) and `StepRecord.lending_capacity` (capacity of the step as a share of
   the no-shock capacity). `CreditShock.lending` (ADR-0034) stays; it equals `RunResult.lending` (tested).

## Why
A capacity share needs no origination rate (it cancels), uses only quantities the engine already has, and is
zero by construction in the no-shock run, which is what "vs no-shock baseline" requires. It moves with exactly
the two lending rules the spec names (lending stop, k_cut).

## Consequences
G81 closed. G88 opened (proportional origination, t = 0 weights, no capital/funding constraint, no
balance-sheet effect until origination or the housing channel exists). dCredit is reported with every run;
with the AI channel off it measures the lending stop alone.

## Follow-up 2026-10-04 (ADR-0040)
The housing channel uses the per-bank capacity of point 1 (lending stop and k_cut) as its credit-growth input:
g_t = - o x the t = 0 mortgage-weighted capacity shortfall over all nodes (rest nodes at full capacity), so point 5
("no balance-sheet effect") now holds only with `channels.housing` off. dCredit itself is unchanged.
