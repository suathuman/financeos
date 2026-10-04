# Pre-registration (DRAFT — freeze before rq2_confirmatory)
Frozen: NO · Date: — · SHA256: —
Hypotheses: P1-P4, H1, H2, H4 as in docs/01_SCIENCE_SPEC.md section 9 (copy text verbatim on freeze).
Primary outcome: W(alpha) = E[L_sys] (kappa = 0, ADR-0008). Secondary: W with kappa in {0.5, 1},
L_sys p99, F_a, dCredit, TTF.
Primary cells: <= 4 (accuracy_gain, rho_A, shock) cells — fill from the pilot before freezing.
Inference (ADR-0008): seed split / cross-fitting for alpha*; one-sided paired bootstrap; Holm across
primary cells, FWER 0.05; supported if rejected in >= 80% of network draws for >= 1 primary cell.
Grid: experiments/configs/rq2_confirmatory.yaml (hash on freeze). Pilot seeds never reused.
Exclusions: runs that fail invariants are reported, not dropped.

## Operational rule (ADR-0043; code `financeos.metrics.inference.p2_decision`)
The decision is computed only by that function; `tests/test_inference.py` checks that its constants match
this section.
- Input per primary cell: one cell per alpha of the grid, paired by seed, network (names and digests) and
  t = 0 state; alpha = 1 and at least one alpha < 1 required; each alpha key equals its cell's config and
  the cells differ only in alpha. Outcome L_sys.
  W_kappa = mean + kappa x VaR_0.99, VaR_q = lower empirical quantile L_(ceil(n q)) (ADR-0041).
- Seeds: n even and >= 4, split into two contiguous halves A (first n/2 seeds) and B.
- alpha*_A = largest alpha minimising W on half A (relative ties 1e-12 count for the larger alpha); likewise
  alpha*_B. Statistic T = (T_A + T_B) / 2, T_B = W(1) - W(alpha*_A) on half B, T_A = W(1) - W(alpha*_B) on
  half A.
- Test: one-sided (H0: gap <= 0), paired bootstrap of seed indices within each half, selections fixed,
  B = 9999 resamples, p = (1 + #{T* - T >= T}) / (B + 1). Bootstrap seed: — (fill on freeze).
- Holm across the primary cells within each network, FWER 0.05.
- Supported iff for at least one primary cell the Holm-corrected test rejects in >= 80% of the ensemble
  draws (`draw_*`); the benchmark networks (maxent, ACvP, greedy) are tested and reported, not counted.
- Pilot seeds: the function refuses any confirmatory seed that was a pilot seed.
- Secondary (kappa 0.5 and 1): same rule, labelled secondary; not a P2 decision.
