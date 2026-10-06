# ADR-0008 P2 inference rule and the welfare weight kappa
Status: ACCEPTED 2026-10-03 (decided by Claude under Suat's delegation; freeze in preregistration
before rq2_confirmatory). Closes G33, G37.
**Amended: pt 3 by ADR-0048 pt 1** (single split instead of cross-fitting: alpha* on half A, the gap on half B
only; the cross-fitted bootstrap was liberal on engine nulls, ADR-0047). The other points are unchanged.

Context. The draft rule ("supported if the CI excludes 0 in at least one of ~2400 grid cells") is
liberal: with that many cells something will look significant by chance. A second, hidden problem:
alpha* = argmin W(alpha) estimated on the same seeds makes W(1) - W(alpha*) biased upward (minimum of
noisy estimates), so the test would favour P2 even with no effect.

Decision.
1. Primary welfare: kappa = 0, i.e. W = E[L_sys]. Mean loss is the least arbitrary weight and the
   hardest for a referee to call "engineered". Tail-weighted W with kappa in {0.5, 1} and p99 L_sys
   are secondary outcomes, always reported.
2. Primary cells: at most 4 cells of (accuracy_gain, rho_A, shock) fixed in the preregistration
   BEFORE the confirmatory run, chosen from the pilot (pilot seeds are never reused in confirmatory).
   All other cells are exploratory and labelled as such (full heatmap still shown).
3. Sample splitting against selection bias: seeds are split in half; alpha* is chosen on half A,
   W(1) - W(alpha*) is estimated on half B (and vice versa, averaged = cross-fitting).
4. Test: one-sided paired bootstrap over seeds, Holm correction across the primary cells,
   family-wise alpha = 0.05.
5. Network robustness: P2 is supported only if the corrected test rejects in >= 80% of network
   ensemble draws for at least one primary cell. Otherwise we report "not supported" plus the
   boundary results (P4) — a negative result is still published (docs/08 section 3).

Consequences. Fewer but credible claims. Results cannot be tuned by picking kappa or cells after
the fact.
