# ADR-0047 Size of the P2 test on engine nulls (G99): design
Date: 2026-10-04. Status: ACCEPTED (design; Claude, under Suat's delegation). Suat can reverse.
Code: `financeos.experiments.size` (`python -m financeos.experiments size-check`). Related: ADR-0007, ADR-0008,
ADR-0043 pt 5 (test conditions on the cross-fitted selections), ADR-0045 (seed registry). **Design written and
committed before the simulation ran.** The pre-registration is not changed here (it is not frozen; any change
is proposed to Suat, see "Result").

## Context
`p2_test` resamples seeds within each half with the selections alpha*_A, alpha*_B fixed; the dependence of T_A
and T_B through the selections is not resampled. Its size was checked only on an i.i.d. normal null (300
replications). G99 asks for the size on engine nulls before the freeze.

## Decision
1. **Null with known truth.** The ADR-0007 neutral technology (accuracy_gain 0, rho_A 0): adopters and in-house
   banks have the same error law, so alpha has no effect on any outcome, run by run (tested in
   `test_outcomes.py`; re-checked by the size script on its own runs before it uses them). Every gap W(1) -
   W(alpha) is exactly 0 in expectation: the boundary of H0 (gap <= 0), the least favourable null.
2. **Independent seeds per alpha.** With the same seeds for every alpha the null cells are identical and T = 0, p =
   1 (size 0 trivially). To get a non-degenerate null, each alpha gets its own seeds: per replication the n x
   |alpha grid| seeds are drawn without replacement from a pool of 4,000 registered seeds (2,000,000-2,003,999)
   whose L_sys was run once per network (neutral, so the alpha label is exchangeable). This keeps the engine's
   loss distribution (heavy right tail, atoms at 0) and is conservative for a paired test (no positive
   correlation between the alpha columns to cancel noise).
3. **Settings.** Model = the main pilot model (ADR-0045 pt 1) at theta 0.2, beta_spread 0.1, gain 0, rho_A 0;
   shock types rate and combined (combined has failures and the heaviest tail). Confirmatory shape: 200 seeds,
   alpha grid of rq2 (11 values); pilot shape: 20 seeds, alpha {0, 0.5, 1}. B = 9999 (the pre-registered value),
   1,000 replications per setting; every network of the pilot band (maxent, ACvP, greedy, 20 draws).
4. **Reported.** (a) per-network rejection rate at 0.05 (the Holm threshold for one cell), with its binomial
   Monte Carlo SE; (b) decision-level rate of the full rule for one primary cell (rejection on >= 80% of the 20
   draws) and for the two cells {rate, combined} as one Holm family per network (same seeds for both cells, as in
   a real run); (c) power: the same pool with W(alpha = 0.5) lowered by delta (planted gap delta = W(1) - W(0.5),
   every other alpha equal to W(1)), delta in {0.5, 1, 2, 4} x sd(L_sys) / sqrt(n), per-network rejection rate,
   500 replications on three networks (maxent, greedy, draw_000).
5. **Rule for the follow-up (fixed now).** If the per-network size exceeds 0.05 + 2 SE on any setting, the test
   is called liberal and the proposal is the bootstrap that repeats the selection inside each resample (G99 next
   action), with a pre-registration edit for Suat; otherwise the current rule is kept and the result is recorded
   in the pre-registration draft as a check, not a change.
6. **Added after the first size run (the fixed rule came out liberal, pt 5):** the same pool and replications
   are also run with the proposal `size.p2_test_reselect` (the same cross-fitted T; every bootstrap resample
   repeats both selections; B = 1999 for cost), labelled PROPOSAL in every table, with the same power settings.
   This only informs the proposal to Suat; the pre-registered `metrics.inference` code is unchanged.
   When the reselect proposal also came out liberal, a second proposal was added the same way:
   `size.p2_test_single_split` (alpha* on half A, gap and paired bootstrap on half B only, no cross-fitting
   average; conditionally valid by construction), B = 9999, same settings and power runs.

## Result (run `g99_size_v1`, git b36d73f; numbers copied from `docs/results/g99_size_v1/report.md`)
1000 replications per size setting, pool 4,000 seeds x 23 networks per shock; rejection = p <= 0.05.
- **Pre-registered rule (fixed selections): liberal.** Per-network rejection rate 0.077 (rate) / 0.064 (combined)
  in the confirmatory shape (200 seeds, 11 alphas), 0.074 / 0.082 in the pilot shape; the one-cell decision rule
  (>= 80% of the 20 draws) 0.077 / 0.062 and 0.070 / 0.078; the two-cell Holm family 0.070 / 0.076. The SE of one
  rate is about 0.008, so all but one exceed 0.05 + 2 SE; pt 5 calls the rule liberal. The 80% draw share gives
  little protection: the networks reject almost together (per-network rates within 0.004 of each other).
- **Proposal 1 (selection repeated in every resample, pt 5): also liberal**, 0.083 / 0.071 (confirmatory shape),
  0.066 / 0.074 (pilot shape). Reason (stated as an interpretation, not tested further): under the null every
  alpha has the same W, the argmin sits at a tie of the true values, where bootstrapping a selection is not valid;
  and the cross-fitted average adds two terms whose selections depend on the other half (positive covariance that
  neither bootstrap reproduces).
- **Proposal 2 (single split, pt 6): size kept.** 0.052 / 0.054 per network (confirmatory shape), 0.042 / 0.045
  (pilot shape); one-cell decision 0.051 / 0.053; Holm family 0.041 / 0.036. Cost: power. Planted gap W(1) -
  W(0.5) = k sd(L_sys) / sqrt(n), n = 200: k = 4 is found in 0.58 / 0.59 of tests (fixed rule 0.75 / 0.75, which is
  partly its excess size), k = 2 in 0.14 / 0.14.

## Proposal to Suat (not adopted; the pre-registration is not frozen)
Replace the cross-fitted bootstrap of ADR-0043 pts 2-5 by the single split: alpha* = largest minimiser of W on half
A (first n / 2 seeds, ties to the larger alpha as now), gap T = W(1) - W(alpha*) on half B only, one-sided paired
bootstrap over the seeds of half B with alpha* fixed, p = (1 + #{T* - T >= T}) / (B + 1), B = 9999; Holm, the 80%
share over the draws and the pilot-seed refusal unchanged. To recover power, raise the confirmatory seeds of the
primary cells only (the P2-only plan costs about 0.21 h wall per 200 seeds on the cloud container,
`docs/results/pilot_v1/runtime.csv`). If adopted: a new ADR amending ADR-0043, `metrics.inference` changed with tests
(size check re-run with the new code), and the operational rule in `docs/preregistration.md` edited, all before the
freeze.
