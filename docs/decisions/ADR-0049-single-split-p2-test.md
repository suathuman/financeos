# ADR-0049 Single-split P2 test in code and its size re-check (implements ADR-0048 pt 1)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Implements ADR-0048 pt 1 (which amends ADR-0043 pts 2-5 and ADR-0008 pt 3). Spec: `docs/01_SCIENCE_SPEC.md`
section 9 (operational sentence rewritten). Code: `financeos.metrics.inference`, `financeos.experiments.size`,
`python -m financeos.experiments size-check` (run `g99_size_v2`). Pre-registration draft: "Operational rule"
rewritten (not frozen). **Design written and committed before the size re-check ran.**

## Context
ADR-0048 pt 1 adopts the single split of the G99 proposal (ADR-0047 pt 6): alpha* chosen on half A only, the gap
and its paired bootstrap on half B only, B = 9999, everything else of ADR-0043 unchanged, the cross-fitted
statistic kept as a reported secondary statistic, and the size re-run with the new code before the freeze (it
must stay within 0.05 + 2 SE). Open for code: the data structure, what the bootstrap draws exactly, what happens
at alpha* = 1, what the exploratory pilot table reports, and which settings the re-check runs.

## Decision
1. **Statistic (`single_split`).** Contiguous halves as before (A = first n / 2 seeds, n even and >= 4).
   alpha*_A = `select_alpha` on W over half A (largest minimiser, relative ties 1e-12 to the larger alpha).
   T = W(L_1[B]) - W(L_{alpha*_A}[B]). alpha*_A = 1 gives T = 0 exactly.
2. **Test (`p2_test`).** B x (n / 2) seed positions drawn with replacement from half B (one `rng.integers` call,
   shape (B, n / 2)); the same positions for alpha = 1 and alpha*_A (paired); T* = W(1) - W(alpha*_A) on them;
   p = (1 + #{T* - T >= T}) / (B + 1). With alpha*_A = 1 every T* = T = 0, so p = 1 exactly. Half A enters
   only through alpha*_A (tested: shifting half A at fixed choice changes neither T nor p). The draw pattern
   equals the proposal sized in `g99_size_v1`; a test pins that the p-values agree (up to floating ties of a mean
   of differences vs a difference of means). kappa 0.5 / 1 (secondary) use the same steps with W_kappa.
3. **Secondary statistic.** `P2Test.cross_fit` keeps the ADR-0043 cross-fitted gap (alpha*_A, alpha*_B, T_A,
   T_B, their mean) as a reported number. No p-value is attached to it (its bootstrap was liberal) and nothing in
   `p2_decision` reads it. Holm per network, the 80% share over `draw_*`, the benchmark reporting, the pilot-seed
   refusal and the conformity flag (kappa 0, B 9999) are unchanged.
4. **Size re-check `g99_size_v2`.** Same null, pool and settings as `g99_size_v1` (ADR-0047 pts 1-3): neutral
   technology, seeds 2,000,000-2,003,999 (registry block `g99_size_v1`) x 23 pilot-band networks, shocks rate and
   combined, 1,000 replications, B = 9999, disjoint seeds per alpha; settings: confirmatory shape (200 seeds, 11
   alphas) and pilot shape (20 seeds, 3 alphas). New replication streams (setting seeds 2,000,000 + i), so v2 is
   an independent replication, not a copy of the v1 proposal rows. **Added:** the primary-cell seed count of
   ADR-0048 pt 1, 1,000 seeds with 3 alphas {0, 0.5, 1} (11 x 1,000 seeds exceed the pool; 3,000 of 4,000 pool
   seeds per replication, so replications overlap and the Monte Carlo SE is a lower bound, stated in the report).
   Acceptance (ADR-0048 pt 1, fixed here): per-network rejection rate at 0.05 <= 0.05 + 2 SE in **every** setting,
   SE = sqrt(r (1 - r) / replications) as in v1. If any setting exceeds it, the session stops, reports, and does not
   change the test (Suat decides). Power: planted gap W(1) - W(0.5) = k x sd(L_sys) / sqrt(200), k in {0.5, 1, 2,
   4}, at 200 seeds x 11 alphas and at 1,000 seeds x 3 alphas (the same CHF gaps), 500 replications, networks
   maxent, greedy, draw_000. Every combined row is labelled "funding_drop unsourced (G114)" (ADR-0048 pt 5).
5. **Code removed.** The two G99 proposal functions of `experiments.size` (reselect, single split) are removed:
   the single split is now `metrics.inference.p2_test`, the reselect proposal was rejected (liberal). Both are
   reproducible from git b36d73f, the commit of `g99_size_v1`.
6. **Exploratory pilot table.** `pilot.p2_pilot` reports the single-split T and its p (columns `alpha_star`,
   `gap`, `p_value`) and the cross-fitted gap as secondary columns. `pilot_v1` (archived) was made with the
   cross-fitted statistic at git ca4ad38 and is not re-run. Set B of ADR-0045 pt 8 (pilot-ranked) is superseded by
   the stress tier of ADR-0048 pt 3; its code stays only to reproduce `pilot_v1`.

## Why
The rule ADR-0048 fixed is implemented literally; every free point is either forced by "half B only" (what the
bootstrap draws) or keeps the earlier conventions (contiguous halves, ties to the larger alpha, +1 in p). The
re-check uses fresh replication streams on the same pool, so it tests the code, not a copy of the proposal run.

## Result (run `g99_size_v2`, git 8c70533; numbers copied from `docs/results/g99_size_v2/report.md`)
1,000 replications per setting, B = 9999, rejection = p <= 0.05; bound = 0.05 + 2 SE of each rate.
- **Size kept in every setting** (the acceptance rule of pt 4): per-network rate 0.060 (rate) / 0.047 (combined) at
  200 seeds x 11 alphas, bounds 0.065 / 0.063; 0.045 / 0.051 at 20 x 3 (bounds 0.063 / 0.064); 0.037 / 0.036 at
  1,000 x 3 (bounds 0.062 / 0.062). One-cell decision rule (>= 80% of 20 draws): 0.035-0.057; two-cell Holm family
  0.026-0.047. Per-network rates lie within 0.006 of each other (the draws reject almost together, as in v1).
- **Power** (planted gap W(1) - W(0.5) = k sd / sqrt(200), 500 replications, per-network rate): 200 seeds x 11
  alphas: k = 4 found in 0.53 (rate) / 0.58 (combined), k = 2 in 0.14 / 0.14 (v1 single-split proposal: 0.58 /
  0.59 and 0.14 / 0.14); 1,000 seeds x 3 alphas: k = 2 in 0.71 / 0.68, k = 1 in 0.26 / 0.31, k = 4 in 1.00. The
  two shapes differ in alphas as well as seeds (fewer alphas = less selection noise on half A), so the gain is
  not from the seeds alone; 1,000 seeds x 11 alphas does not fit in the 4,000-seed pool (G115).
- G99 closes: the pre-registered test, as amended, holds its size on the engine null.

## Consequences
G99 closes if every setting is within the bound. The pre-registration's operational rule now describes the
single split (draft; the freeze is Suat's decision).
