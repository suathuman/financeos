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

## Operational rule (ADR-0043, test statistic ADR-0048 pt 1 / ADR-0049; code `financeos.metrics.inference.p2_decision`)
The decision is computed only by that function; `tests/test_inference.py` checks that its constants match
this section.
- Input per primary cell: one cell per alpha of the grid, paired by seed, network (names and digests) and
  t = 0 state; alpha = 1 and at least one alpha < 1 required; each alpha key equals its cell's config and
  the cells differ only in alpha. Outcome L_sys.
  W_kappa = mean + kappa x VaR_0.99, VaR_q = lower empirical quantile L_(ceil(n q)) (ADR-0041).
- Seeds: n even and >= 4, split into two contiguous halves A (first n/2 seeds) and B.
- Test statistic (single split, ADR-0048 pt 1): alpha*_A = largest alpha minimising W on half A (relative
  ties 1e-12 count for the larger alpha); T = W(1) - W(alpha*_A) on half B only. alpha*_A = 1 gives T = 0.
- Test: one-sided (H0: gap <= 0), paired bootstrap of the seed indices of half B only, alpha*_A fixed (the
  same resampled indices for alpha = 1 and alpha*_A), B = 9999 resamples, p = (1 + #{T* - T >= T}) / (B + 1).
  Bootstrap seed: — (fill on freeze).
- Holm across the primary cells within each network, FWER 0.05.
- Supported iff for at least one primary cell the Holm-corrected test rejects in >= 80% of the ensemble
  draws (`draw_*`); the benchmark networks (maxent, ACvP, greedy) are tested and reported, not counted.
- Pilot seeds: the function refuses any confirmatory seed that was a pilot seed.
- Secondary (kappa 0.5 and 1): same rule, labelled secondary; not a P2 decision.
- Reported, never decisive: the cross-fitted gap of ADR-0043 ((T_A + T_B) / 2, both directions) is a
  secondary statistic, reported next to T and never the decision (its bootstrap was liberal on engine
  nulls, `g99_size_v1`).
- Size on engine nulls: `docs/results/g99_size_v2/report.md` (this rule, the code above).

## Proposed before freeze (NOT adopted; drafts for Suat, 2026-10-04)
- G99 (ADR-0047 "Result"): the operational rule above was liberal on engine nulls (per-network size 0.064-0.082,
  one-cell decision 0.062-0.078 at level 0.05). Proposal: single split (alpha* on half A, gap and paired bootstrap on
  half B only), size 0.042-0.054 on the same nulls, lower power; more seeds for the primary cells only.
- Pilot seeds: every seed of `experiments/seed_registry.yaml` (pilot block 1,000,000-1,000,019 and the G99 pool
  2,000,000-2,003,999) is excluded from the confirmatory run (ADR-0045 pt 4; the CLI refuses an overlap).
- Primary cells: candidate sets A and B in `docs/results/pilot_v1/report.md`; at the base calibration no failure
  responds to the credit draws and set B was decided by ties (G112), theta of the primary cells open (G111), rq2
  grid without theta (G110). Suat decides.
