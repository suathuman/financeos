# ADR-0061 Exploratory PD pilot `pd_pilot_v2`: floors in both views, requirement view, stress rows, Q-C containment rows
Date: 2026-10-07. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Committed and pushed **before** the run; no output of this pilot informed any point. Implements the re-run asked for
after ADR-0057 / ADR-0058 (ADR-0060 implementation) and the Q-C rows of ADR-0059 pt 1 (G131). Exploratory: pilot
seeds, never a P2 decision, a confirmatory claim or a pre-registration input (ADR-0052 pt 14).

## Decision
1. **Model = base.yaml** after ADR-0060 (main failure rule 8%; PD channel main specification with floors in both
   views: mortgage floor 0.60, each bank's applied output floor; requirement view `total_requirement`), with the
   `pd_pilot_v1` settings (ADR-0056 pt 1): n_banks 10, AI-signal off (G83), pilot band (maxent, ACvP, greedy, 20
   ensemble draws, network seed 1000000), scenario `combined`, technology set A (gain 0.3, rho_A 0.8, beta_spread
   0.1), assignment `by_size`.
2. **Sweep in every row** (as ADR-0056 pts 2-3): alpha {0, 0.2, 0.4, 0.6, 0.8, 1} x providers {1, 2, 3} x theta
   {0, 0.037, 0.2}; `off_check` at theta 0.2 only; theta 0 is not run in `trigger_true`, the three reference rows,
   `irb_all` and `stress_corner_true` (their identity with the parent at theta = 0 is exact and tested, and the
   run budget is better spent on seeds, pt 5); it is run in `main`, the stress parents and the systematic-shift
   rows (which hide by design at theta 0).
3. **Rows that run** (one change each against `main`; 504 cells):
   - the `pd_pilot_v1` grid: `main`, `off_check`, `trigger_true`, `reference_none`, `reference_partial`,
     `reference_constant`. The reference rows now carry the floors (ADR-0057 pt 2, ADR-0060 pt 3); their economic
     measure (`_econ`) is the `pd_pilot_v1` floors-null definition, so they stay comparable;
   - `sys_shift_0135`, `sys_shift_0498`: `systematic_shift` 0.135 / 0.498 (Behn et al. Table II rows, ADR-0053 pt 4);
   - `irb_all`: `irb_source: all` (what-if: every sample bank on IRB; banks without book anchors as ADR-0060 pt 3);
   - stress rows (ADR-0038 pt 14 values, the `pilot_v2.yaml` stress tooling): `stress_q9999` (the combined
     scenario's factor at its 99.99% quantile) in the main view; `stress_corner` (every `pilot_v2` stress dimension
     at its most severe level: severity q0.9999, approval share 0.5, illiquid fire-sale depth, 30-day run-off 0.4,
     run trigger 0.128) in the main view and as `stress_corner_true` with the true-view trigger. The corner is the
     most severe pre-specified combination of the existing tooling; it is not calibrated to any outcome.
4. **Q-C containment rows (G131)** as diagnostic variants (ADR-0060 pt 10: computed from the parent's runs, exact
   pairs) of each main-view parent `main`, `stress_q9999`, `stress_corner`, one rule element off or changed each:
   `qc_no_sectoral` (mortgage floor null), `qc_no_output` (output floor null), `qc_req_minimum` (requirement view
   `minimum`: the threshold r_i replaced by the 8% minimum), `floor_065`, `floor_070`, `floor_0725` (mortgage floor
   0.65 / 0.70 / 0.725, CAO Art. 148e / 77), `of_0725` (output floor 0.725 for every bank). 7 x 3 x 54 = 1,134
   diagnostic cells (the parents run every theta, so the diagnostic cells do too). The standardised approach as a rule element is the data (6 SA banks); `irb_all` is its
   what-if counterpart (a full run, not a diagnostic, because it changes the coverage).
5. **Seeds: 100 per cell**, new registered block `pd_pilot_v2` (role exploratory, 4,100,000-4,100,099). Why 100,
   not 200: measured 25-31 ms per run single-process on the 2025 state (`pd_pilot_v1` cells, 2 seeds x 23
   networks) and about 46 ms per run per worker in a 4-worker smoke run of this config (2 seeds, 4 networks,
   every cell); 504 cells x 100 seeds x 23 networks = 1,159,200 runs is therefore about 3-3.5 h on 4 workers,
   and 200 seeds would take 6-7 h. With 100 seeds an upper "p99" is an interpolation between the two largest runs, so the
   report gives **p90 and the sample maximum** (named as such) for the tails and never a p99; means carry the
   bootstrap CIs. **Bootstrap seed 4,190,000**, outside every registered run-seed block (G129: the CLI now refuses
   a PD pilot whose bootstrap seed lies in a registered block, `experiments.registry.check_bootstrap_seed`).
6. **Outputs** (`docs/results/pd_pilot_v2/`, raw arrays in `results/` only). Band = extremes over networks with
   extreme CI bounds (ADR-0041); no bank label; G52 suppression (ADR-0054 pt 7) on both measures and the
   requirement aggregates.
   - Q1 (main, `stress_q9999`, `stress_corner`): regulatory vs economic RG (mean, p90, max, share of RWA);
     Req_uncovered (upward requirement gap) in both measures; TS / HS against 8%; TS_req / HS_req against r_i;
     hidden r_i breaches (true without a reported breach) and the mean lag; HB_min_undetected; the disclosed
     headroom (total capital ratio - r_i) of the bank table as a data fact next to it.
   - Q-C and Q3 (pre-specified measure): for X in {E[Req_uncovered], p90 and max of Req_uncovered, E[HS_req],
     E[DL_req_never_reported], E[HS]}, the share of the effect removed by element e = 1 - X(main) / X(e off), per
     parent x theta x providers x alpha (all cells in `qc_containment.csv`; alpha 0 and 1 in the report), "no effect
     to remove" when X(e off) = 0; the floor-value rows against `qc_no_sectoral` (so 0.60 -> 0.65 -> 0.70 -> 0.725
     is a sequence of shares) and `of_0725` against `qc_no_output`; both floors together against the economic
     measure: 1 - E[Req_uncovered] / E[Req_uncovered_econ]. For the requirement element: the early-warning share
     1 - HB_min_undetected(r_i) / HB_min_undetected(8%) (undefined when no true 8% breach occurs).
   - Q2: PC* by the ADR-0052 pt 14 rule (paired contrast vs alpha = 0, lower 95% bound > 0 in >= 80% of the
     ensemble draws; 999 resamples) for means only: E[HS], E[HS_req], E[DL_req_never_reported] (main and
     `stress_corner`), E[L_sys] (`trigger_true`, `stress_corner_true`, reference rows). Tail contrasts are not
     bootstrapped (a maximum has no meaningful bootstrap).
   - Loss effects of the rows against their main parents (paired); `sys_shift_*` and `irb_all` RG in both measures.
7. **Stated in advance** (checked or reported next to the results):
   1. Main vs channel off: every existing outcome bit for bit equal; every diagnostic row equals its parent in every
      existing outcome (by construction); theta = 0: every row except `sys_shift_*` equals its parent bit for bit
      and RG, HS, HF, dE, HS_req and the hidden counts are 0 (the systematic-shift rows hide by design).
   2. ADR-0057 pt 6: the regulatory RG from mortgages is exactly 0 in every run in which a bank's true IRB mortgage
      RWA stays below f_m S_m; the regulatory channel runs through the corporate books and the output floor, so the
      regulatory RG (and Req_uncovered) is expected well below the economic one of the same runs.
   3. ADR-0058 pt 4: a breach of r_i that the reported view misses needs a true corporate requirement increase larger
      than the bank's headroom; expected rare at theta <= 0.2 in the base combined scenario, more likely in the
      stress rows. Whatever the result, it is reported with this statement.
   4. One IRB bank's applied output floor (0.80) binds at the data (ADR-0060 R1b): part of a true increase is
      absorbed there in the main specification; `of_0725` lets more of it through for that bank.
   5. The `sys_shift` rows hide a requirement at theta = 0 by construction (every IRB bank under-reports); how much
      survives the floors is the result.
   6. If no bank comes near 8% or r_i, PC* "none" and Q-C "no effect to remove" say that, with this sample (3 IRB
      banks, the headroom of the bank table) and calibration, nothing approaches the thresholds; they do **not** say
      that provider concentration or the rules are unimportant (the regulatory RG distribution is reported in CHF
      either way).

## Why
The grid repeats `pd_pilot_v1` so the floors' effect is read on the same design, adds the pre-specified rows that
were not run (systematic shift, `irb_source: all`) and the stress rows where the channel can bind, and makes every
Q-C rule element an exact pair of the main specification at no engine cost (diagnostic rows). 100 seeds with p90 /
max keeps the run inside one session without overstating tail precision.

## Consequences
- `experiments/configs/pd_pilot_v2.yaml`, seed block `pd_pilot_v2`, bootstrap-seed check (G129 closed for new
  runs; archived runs unchanged); results in `docs/results/pd_pilot_v2/` with these statements next to them.
