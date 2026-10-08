# ADR-0090 R2 Arm A specification: outcome, controls, membership, main run and robustness rows
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8; refines ADR-0088 pt 1).
Suat can reverse any point. Written after the loss panel was extracted and checked cell by cell, before any loss rate
was computed, plotted or correlated; the only statistic seen so far is the synthetic power table.

## Decision
1. **Outcome.** y_bt = - loss_change_bt / (due_from_customers + mortgage_loans)_{b,t-1}, in percent: the credit-loss
   charge (net of releases) per franc of customer loans at the start of the year. Years 2016-2024 (2015 is the first
   denominator). Missing numerator or denominator -> missing cell; no interpolation.
2. **Control.** The SECO annual-average registered unemployment rate of the bank's home canton (SECO
   unemployment statistics as published by BFS table T 3.3.2.3, `data/external/seco/canton_unemployment_2015_2024.yaml`,
   unrounded values; the original December reports are no longer downloadable), as the change
   x_bt = u_ct - u_c,t-1 (percentage points): head-office canton for cantonal and regional banks; the Swiss rate for
   the banks active nationwide (big bank, Raiffeisen, PostFinance, Migros Bank and the other non-cantonal groups as
   listed in `financeos.empirics.arm_a.NATIONWIDE`); home canton from the SNB bank list. Cantonal GDP (BFS) ends in 2022 and is not used in the main run.
3. **Residuals.** y and x are two-way demeaned (bank and year effects, `comovement.residuals`); y is then
   regressed on x without constant over all observed cells (one common slope, FWL) and the residual of that
   regression enters the pairwise correlations. Pairs need at least 5 common years.
4. **Membership (main).** m_b = 1 for the 13 banks that state the shared provider in their 2025 report
   (`model_network_2025.yaml`), applied to all years: membership history is not yet read (G153), so a bank that
   joined late dilutes the group and biases Delta towards 0. Categories for the permutation: cantonal vs all others.
5. **Main run.** Delta and its one-sided permutation p (9,999 draws, seed 8900000), own-report cells only.
6. **Robustness rows (all reported):** (a) without the canton control; (b) adding the bank with an unnamed shared
   vendor to the group; (c) cells of the 5-year overview included (sgkb 2015-2017); (d) dropping the years before the
   two scope breaks (blkb, zugerkb); (e) cantonal banks only (permutation within one category); (f) leave-one-out over
   group banks (range of Delta).
7. **Reading.** p <= 0.05 in the main run: "credit-loss comovement within the shared-model group exceeds that between
   groups, after year effects and home-canton unemployment"; never "the model causes". p > 0.05: "no excess
   comovement detected at this power" with the power table (ADR-0088 pt 4) quoted. Both reported in STATUS and in a
   generated report with manifest; no bank or provider named in results (group statistics only).
