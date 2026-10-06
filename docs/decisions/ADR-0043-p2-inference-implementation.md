# ADR-0043 P2 inference rule in code: seed split, selection, bootstrap test, Holm, network share
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
**Amended: pts 2-5 replaced by ADR-0048 pt 1 (single split; implemented in ADR-0049).** Half A only chooses
alpha*, T = W(1) - W(alpha*_A) on half B only, bootstrap over the seeds of half B. The cross-fitted statistic of
pt 4 stays in the code as a reported secondary statistic, never the decision. Pts 1 and 6-9 are unchanged.
Implements ADR-0008 (unchanged). Spec: `docs/01_SCIENCE_SPEC.md` section 9 (P2 decision rule, operational
sentence added). Code: `financeos.metrics.inference`. Pre-registration: `docs/preregistration.md` (draft,
operational rule copied verbatim; a test pins the constants to that file). Written before any engine P2 result
exists (no pilot run).

## Context
ADR-0008 fixes the rule: primary W = E[L_sys] (kappa = 0), kappa in {0.5, 1} secondary; at most 4 primary cells
fixed before the confirmatory run; seeds split in half, alpha* chosen on half A, W(1) - W(alpha*) estimated on half
B and vice versa, averaged (cross-fitting); one-sided paired bootstrap over seeds; Holm across the primary cells,
FWER 0.05; supported if rejected in >= 80% of network ensemble draws for at least one primary cell. Open for code:
which seeds form the halves, ties in the argmin, the bootstrap test statistic and p-value, B, whether Holm runs
per network, which networks count in the 80% share, and how pilot seeds are kept out.

## Decision
1. **Input.** Per primary cell (label = its (accuracy_gain, rho_A, shock) coordinates) a set of `CellRuns`, one per
   alpha of the grid, paired (ADR-0041 pt 5 checks: seeds, networks and digests, state). alpha = 1 and at least
   one alpha < 1 are required; for cells built by `run_cell` the alpha key must equal the config's alpha and the
   cells may differ in nothing else (a mislabelled alpha would invert the test). At most 4 cells (`MAX_PRIMARY_CELLS`). kappa must be 0 (primary) or in {0.5, 1}
   (secondary, labelled so). Outcome L_sys. W_kappa(sample) = mean + kappa VaR_0.99 (ADR-0041 pt 3).
2. **Halves.** The seed list (in the cell's order) is split into two contiguous halves A (first n/2) and B; n must
   be even and >= 4. Seeds are i.i.d. streams, so contiguous and interleaved splits are exchangeable; contiguous is
   the simplest to state.
3. **Selection.** alpha*_A = the largest alpha minimising W on half A; values within 1e-12 x max(1, max |W|) of
   the minimum count as ties (relative numerical tie, as the theory's 1e-9 tie rule, ADR-0013: ties count for
   adoption, against P2). Same for B.
4. **Statistic.** T = (T_B + T_A) / 2, T_B = W(L_1[B]) - W(L_{alpha*_A}[B]), T_A = W(L_1[A]) - W(L_{alpha*_B}[A]).
   If alpha* = 1 on a half, its term is exactly 0.
5. **Test.** One-sided, H0: gap <= 0. Paired bootstrap with the selections fixed: resample seed indices within A
   and within B independently (B_res = 9999 resamples each, `P2_RESAMPLES`), the same indices for every alpha
   (paired), recompute T*. p = (1 + #{T* - T >= T}) / (B_res + 1) (bootstrap of the centred statistic; the +1 keeps
   p > 0). Exactly equal alphas give T* = T = 0 and p = 1. The bootstrap seed is a required argument, recorded in
   the pre-registration on freeze; cell c (in label order) and network k use SeedSequence(seed, spawn_key=(c, k)).
   Conditioning on the selection is the standard sample-splitting argument (given half A, half B is independent of
   the choice); the dependence between T_A and T_B through the two selections is not resampled (G99: size check
   by simulation before the freeze).
6. **Holm.** Within each network separately, across the primary cells, FWER 0.05 (`FWER`): p-values sorted
   ascending (ties in label order), the i-th rejected while p_(j) <= 0.05 / (m - j + 1) for all j <= i (Holm 1979,
   Scand. J. Statist. 6, 65-70 [VERIFY]).
7. **Network share.** For each cell, share = number of ensemble draws (band names `draw_*`, the random sample of
   networks, ADR-0020) with a Holm rejection / number of draws. Supported iff some cell has share >= 0.8
   (`SUPPORT_SHARE`). The designed benchmarks (maxent, ACvP, greedy) are tested and reported per network next to
   the share but do not enter it: a share over a designed set mixed with a random sample has no probability
   meaning (same reason as ADR-0041 pt 2). A band without draws is refused (ADR-0008 pt 5 needs the ensemble).
   Not supported -> the boundary results (P4) are reported (ADR-0008 pt 5, docs/08 section 3).
8. **Pilot seeds.** `p2_decision` requires the pilot seeds and refuses any overlap with the cells' seeds (prereg
   "Pilot seeds never reused").
9. **Conformity flag.** The decision records kappa, B, the bootstrap seed, the cell labels, the draws and the
   benchmarks; `conforms_to_preregistration` is true only for kappa = 0 and B = 9999 (tests may use fewer
   resamples; such a result is not a P2 decision).

## Why
Every free element of ADR-0008 is fixed in the direction that cannot favour P2 (ties count for adoption, the
centred bootstrap with +1, benchmarks not allowed to lift the share) or is a neutral convention (contiguous
halves). The constants live in one module and in the pre-registration, and a test checks they agree.

## Consequences
Pre-registration draft extended with the operational rule. G99 opened (selection dependence and test size).
P1 (alpha = 1 is a private equilibrium) is not part of this rule; it comes with the M4 equilibrium task.
