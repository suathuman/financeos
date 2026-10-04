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

## Proposed for freeze (NOT frozen; drafts for Suat's decision, 2026-10-04, ADR-0048..0050)
Nothing below is adopted until Suat freezes this file (date + hash). Numbers are copied from the generated reports
named in each item.
- **Test (adopted in the operational rule above, ADR-0048 pt 1 / ADR-0049):** single split; the cross-fitted gap is
  reported only. Size on the engine null (`docs/results/g99_size_v2/report.md`, same pool as `g99_size_v1`): per
  network 0.060 / 0.047 (rate / combined) at 200 seeds x 11 alphas, 0.045 / 0.051 at 20 x 3, 0.037 / 0.036 at
  1,000 x 3, every setting within 0.05 + 2 SE; 1,000 seeds x 11 alphas is not size-checked (pool limit, G115).
- **Seeds:** primary cells 1,000 confirmatory seeds (500 per half); the rest of the rq2 grid 200. Every seed of
  `experiments/seed_registry.yaml` (pilot 1,000,000-1,000,019; G99 pool 2,000,000-2,003,999; `pilot_v2`
  3,000,000-3,000,049) is excluded (the CLI and `p2_decision` refuse an overlap).
- **theta:** each primary cell tested at theta 0.2; theta 0 is the reference in the grid (ADR-0048 pt 2).
- **Base tier (secondary, reported first):** gain 0.3, rho_A 0.8, theta 0.2, beta_spread 0.1, shocks rate, housing,
  combined, sourced base calibration, the 11 alphas of the grid, the same test (`rq2_confirmatory.yaml` variant
  `primary_base_tier`). `pilot_v1` found no credit-driven failure at this calibration (G112).
- **Stress tier (primary, Holm family): EMPTY under the ADR-0048 pt 3 rule.** `pilot_v2` (alpha = 0 only, 50 seeds,
  108 row vectors x 3 shock types, `docs/results/pilot_v2/report.md`) found no row vector whose median
  solvency-failure share lies in [0.10, 0.90] for any shock type: rate has no failure in any run; housing has a
  median of 0 except one row vector (median 1); combined medians are 0 or 1 except one row vector at 0.92. So no
  stress cell is proposed and the Holm family of ADR-0048 pt 3 has no cell. **Decision for Suat before the freeze**
  (G116): (a) freeze with the base tier as the only P2 test (then it is the primary family; a "not supported" is
  the expected and reported outcome); (b) fix a new alpha = 0 selection rule on other sourced dimensions before a
  `pilot_v3` (e.g. capital, the P4 boundary dimension, or a random scenario factor macro_sd > 0, each needing a
  source and an ADR); (c) no confirmatory P2 claim, the rq2 grid reported as exploratory. The pilot's rule is
  not changed after seeing its result.
- **beta_spread:** not crossed with the grid; the primary cells are also run at beta_spread 0 and 0.2 with 1,000
  seeds and reported as a sensitivity, never a P2 decision (variant `sensitivity_beta_spread_base_tier`).
- **Caveat:** every result of a liquidity or combined cell carries "funding_drop unsourced (G114)"; the stress
  selection counted solvency failures only (ADR-0048 pt 5).
- **Runtime:** `docs/results/rq2_runtime_v2/report.md` (rq2 grid with theta and the 1,000-seed variants).
- **To fill at the freeze:** the `experiment:` section of `rq2_confirmatory.yaml` (confirmatory seed block disjoint
  from the registry, a network seed different from 1,000,000, the bootstrap seed), then this file's date and hash.
