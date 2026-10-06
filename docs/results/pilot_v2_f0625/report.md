# Run `pilot_v2_f0625` (pilot, label `stress_alpha0`) - generated, do not edit

Git `3c0ab02`, started 2026-10-06T17:40:46 UTC. Command: `uv run python -m financeos.experiments run experiments/configs/pilot_v2_f0625.yaml --workers 9`.
Cells 324, runs 372600, seeds 3000000..3000049 (50), networks 23 (maxent, acvp, greedy, draw_000, ...), network seed 1000000.
**alpha = 0 in every run** (no bank adopts): no gap W(1) - W(alpha) exists in this run and none is computed (ADR-0048 pt 3, enforced by `experiments.stress.check_alpha_zero`). Exploratory, pilot seeds, never a P2 decision. No output names a bank (G52); shares are counts of runs.
Funding shock: sourced value (ADR-0044); no G114 caveat. The selection counts solvency failures only (ADR-0048 pt 5).
Unsourced values in this run: none.

## Rule (ADR-0048 pt 3, fixed before this run; implementation ADR-0050)

Measure per cell: median over the ensemble draws of the share of runs (seeds) with at least one solvency failure of a sample bank. In band: 0.10 <= median <= 0.90. Per credit shock type the selected row vector is the in-band one with the fewest non-base rows; ties to the lexicographically smallest row-index vector in the order severity, approval_share, firesale_depth, runoff_30d, run_trigger. None in band: no stress cell, and the most severe corner's share is printed.

Rows (level 0 = base; values from ADR-0038 via `scripts/calibrate_parameters.py`):

- severity: [0] q0.999: credit.mortgage.macro_per_bp = 0.007725580765, credit.corporate.macro_per_bp = 0.007725580765, credit.mortgage.macro_per_housing_drop = 10.30077435, credit.corporate.macro_per_housing_drop = 10.30077435; [1] q0.9999: credit.mortgage.macro_per_bp = 0.009297541214, credit.corporate.macro_per_bp = 0.009297541214, credit.mortgage.macro_per_housing_drop = 12.39672162, credit.corporate.macro_per_housing_drop = 12.39672162
- approval_share: [0] 0.97: credit.mortgage.approval_share = 0.97, credit.corporate.approval_share = 0.97; [1] 0.75: credit.mortgage.approval_share = 0.75, credit.corporate.approval_share = 0.75; [2] 0.5: credit.mortgage.approval_share = 0.5, credit.corporate.approval_share = 0.5
- firesale_depth: [0] base: firesale.depth = 345808.5619; [1] illiquid: firesale.depth = 24496.59826
- runoff_30d: [0] 0.1: deposit_run.outflow_share = 0.02428439204; [1] 0.2: deposit_run.outflow_share = 0.05073457339; [2] 0.4: deposit_run.outflow_share = 0.112363215
- run_trigger: [0] 0.08: deposit_run.capital_threshold = 0.08; [1] 0.105: deposit_run.capital_threshold = 0.105; [2] 0.128: deposit_run.capital_threshold = 0.128

## Selection (stress_selection.csv)

| shock.type | selected | in_band_vectors | severity | approval_share | firesale_depth | runoff_30d | run_trigger | row_index | n_nonbase | median_solvency_share_draws | min_solvency_share_draws | max_solvency_share_draws | note | caveats |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rate | False | 0 |  |  |  |  |  |  | nan | nan | nan | nan | no row vector in band; most severe corner (1,2,1,2,2): median 0, draws 0..0 |  |
| housing | False | 0 |  |  |  |  |  |  | nan | nan | nan | nan | no row vector in band; most severe corner (1,2,1,2,2): median 0, draws 0..0 |  |
| combined | True | 3 | q0.9999 | 0.97 | illiquid | 0.1 | 0.128 | 1,0,1,0,2 | 3 | 0.38 | 0.38 | 0.38 |  |  |

- rate: no stress cell. no row vector in band; most severe corner (1,2,1,2,2): median 0, draws 0..0.
- housing: no stress cell. no row vector in band; most severe corner (1,2,1,2,2): median 0, draws 0..0.
- combined: selected row vector (1,0,1,0,2) = severity q0.9999, approval_share 0.97, firesale_depth illiquid, runoff_30d 0.1, run_trigger 0.128; 3 of 108 row vectors in band.

Corner = the last level of every dimension as listed (ADR-0050 pt 1). Note (added after the first run, ADR-0050 pt 11): a lower approval share is not a more severe level; the rank rule then approves only the applicants with the lowest estimates (ADR-0038 pt 12), so failures can fall as the approval share falls. The highest median per shock type is in the next table.

## Response to the credit draws (stress_responsiveness.csv; reported, not part of the rule)

A cell whose share is 0 or 1 on every network fails in all or in none of the 50 seeds: its failures do not respond to the credit draws.

| shock.type | cells | cells_share_0_or_1_on_every_network | cells_median_strictly_between_0_and_1 | cells_median_1 | max_median | row_vectors_at_max | caveats |
| --- | --- | --- | --- | --- | --- | --- | --- |
| rate | 108 | 108 | 0 | 0 | 0 | 0,0,0,0,0;0,0,0,0,1;0,0,0,0,2;0,0,0,1,0;0,0,0,1,1;0,0,0,1,2;... (108 vectors) |  |
| housing | 108 | 108 | 0 | 1 | 1 | 1,0,1,2,2 |  |
| combined | 108 | 102 | 6 | 13 | 1 | 0,0,1,1,2;0,0,1,2,1;0,0,1,2,2;0,1,1,2,2;1,0,1,1,1;1,0,1,1,2;... (13 vectors) |  |

## Failure-share map: rate

Median over the draws of the solvency-failure share; * = in band. Rows: severity / approval_share / firesale_depth; columns: runoff_30d / run_trigger.

| severity / approval_share / firesale_depth | 0.1 / 0.08 | 0.1 / 0.105 | 0.1 / 0.128 | 0.2 / 0.08 | 0.2 / 0.105 | 0.2 / 0.128 | 0.4 / 0.08 | 0.4 / 0.105 | 0.4 / 0.128 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| q0.999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.97 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.75 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.5 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.97 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.75 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.5 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

## Failure-share map: housing

Median over the draws of the solvency-failure share; * = in band. Rows: severity / approval_share / firesale_depth; columns: runoff_30d / run_trigger.

| severity / approval_share / firesale_depth | 0.1 / 0.08 | 0.1 / 0.105 | 0.1 / 0.128 | 0.2 / 0.08 | 0.2 / 0.105 | 0.2 / 0.128 | 0.4 / 0.08 | 0.4 / 0.105 | 0.4 / 0.128 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| q0.999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.97 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.75 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.5 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.97 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| q0.9999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.75 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.5 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

## Failure-share map: combined

Median over the draws of the solvency-failure share; * = in band. Rows: severity / approval_share / firesale_depth; columns: runoff_30d / run_trigger.

| severity / approval_share / firesale_depth | 0.1 / 0.08 | 0.1 / 0.105 | 0.1 / 0.128 | 0.2 / 0.08 | 0.2 / 0.105 | 0.2 / 0.128 | 0.4 / 0.08 | 0.4 / 0.105 | 0.4 / 0.128 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| q0.999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.97 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 |
| q0.999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.75 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.020 | 0.000 | 0.000 | 1.000 |
| q0.999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.5 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.200* |
| q0.9999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.97 / illiquid | 0.000 | 0.000 | 0.380* | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| q0.9999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.75 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.020 | 1.000 | 0.000 | 1.000 | 1.000 |
| q0.9999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.5 / illiquid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.140* | 0.000 | 0.040 | 1.000 |

## Failures (counts only, G52)

- rate: F_n 0 (solvency 0, liquidity 0, first failure step inf): 124200 runs (of 124200)
- housing: F_n 0 (solvency 0, liquidity 0, first failure step inf): 119600 runs; F_n 1 (solvency 0, liquidity 1, first failure step 4): 1150 runs; F_n 1 (solvency 0, liquidity 1, first failure step 8): 2300 runs; F_n 5 (solvency 2, liquidity 4, first failure step 4): 862 runs; F_n 5 (solvency 2, liquidity 5, first failure step 4): 288 runs (of 124200)
- combined: F_n 0 (solvency 0, liquidity 0, first failure step inf): 81259 runs; F_n 1 (solvency 0, liquidity 1, first failure step 3): 5704 runs; F_n 1 (solvency 0, liquidity 1, first failure step 7): 11638 runs; F_n 1 (solvency 1, liquidity 0, first failure step 12): 437 runs; F_n 2 (solvency 0, liquidity 2, first failure step 3): 1058 runs; F_n 2 (solvency 0, liquidity 2, first failure step 7): 2852 runs; F_n 3 (solvency 0, liquidity 3, first failure step 3): 2714 runs; F_n 3 (solvency 0, liquidity 3, first failure step 7): 805 runs; F_n 3 (solvency 1, liquidity 2, first failure step 7): 2852 runs; F_n 4 (solvency 0, liquidity 4, first failure step 7): 506 runs; F_n 4 (solvency 1, liquidity 3, first failure step 7): 782 runs; F_n 5 (solvency 0, liquidity 5, first failure step 3): 1150 runs; F_n 5 (solvency 0, liquidity 5, first failure step 7): 644 runs; F_n 5 (solvency 1, liquidity 4, first failure step 7): 23 runs; F_n 6 (solvency 1, liquidity 5, first failure step 6): 491 runs; F_n 6 (solvency 1, liquidity 5, first failure step 7): 523 runs; F_n 6 (solvency 2, liquidity 6, first failure step 3): 100 runs; F_n 6 (solvency 3, liquidity 6, first failure step 3): 23 runs; F_n 6 (solvency 4, liquidity 6, first failure step 3): 232 runs; F_n 7 (solvency 1, liquidity 6, first failure step 6): 130 runs; F_n 7 (solvency 1, liquidity 6, first failure step 7): 6 runs; F_n 7 (solvency 1, liquidity 7, first failure step 3): 2339 runs; F_n 7 (solvency 2, liquidity 7, first failure step 3): 2309 runs; F_n 7 (solvency 3, liquidity 7, first failure step 3): 194 runs; F_n 7 (solvency 4, liquidity 7, first failure step 3): 2996 runs; F_n 8 (solvency 1, liquidity 8, first failure step 3): 523 runs; F_n 8 (solvency 2, liquidity 8, first failure step 3): 1085 runs; F_n 8 (solvency 3, liquidity 8, first failure step 3): 7 runs; F_n 9 (solvency 1, liquidity 9, first failure step 3): 418 runs; F_n 9 (solvency 2, liquidity 9, first failure step 3): 398 runs; F_n 9 (solvency 3, liquidity 9, first failure step 3): 2 runs (of 124200)

## Runtime

Machine: arm (10 usable CPUs, None MB), macOS-26.6.2-arm64-arm-64bit, Python 3.12.13, numpy 2.5.3; 9 workers.
Wall 571.7 s; run time summed over cells 4914.3 s, summaries 139.3 s; parallel efficiency 0.982; mean 13.189 ms per run.

| shock.type | runs | run_seconds | summary_seconds | seconds_per_run | summary_seconds_per_run |
| --- | --- | --- | --- | --- | --- |
| combined | 124200 | 2583.83 | 52.9519 | 0.0208038 | 0.000426344 |
| housing | 124200 | 1423.64 | 50.7929 | 0.0114625 | 0.00040896 |
| rate | 124200 | 906.863 | 35.5916 | 0.00730163 | 0.000286567 |

## Figures

- `results/pilot_v2_f0625/figures/stress_solvency_share_map.png`

