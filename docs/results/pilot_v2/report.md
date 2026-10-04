# Run `pilot_v2` (pilot, label `stress_alpha0`) - generated, do not edit

Git `b6f13cc`, started 2026-10-04T20:49:28 UTC. Command: `uv run python -m financeos.experiments run experiments/configs/pilot_v2.yaml --workers 4`.
Cells 324, runs 372600, seeds 3000000..3000049 (50), networks 23 (maxent, acvp, greedy, draw_000, ...), network seed 1000000.
**alpha = 0 in every run** (no bank adopts): no gap W(1) - W(alpha) exists in this run and none is computed (ADR-0048 pt 3, enforced by `experiments.stress.check_alpha_zero`). Exploratory, pilot seeds, never a P2 decision. No output names a bank (G52); shares are counts of runs.
Caveat: every `combined` row: funding_drop unsourced (G114). The selection counts solvency failures only, so the unsourced funding shock cannot pick a cell (ADR-0048 pt 5).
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
| combined | False | 0 |  |  |  |  |  |  | nan | nan | nan | nan | no row vector in band; most severe corner (1,2,1,2,2): median 1, draws 1..1 | funding_drop unsourced (G114) |

- rate: no stress cell. no row vector in band; most severe corner (1,2,1,2,2): median 0, draws 0..0.
- housing: no stress cell. no row vector in band; most severe corner (1,2,1,2,2): median 0, draws 0..0.
- combined: no stress cell. no row vector in band; most severe corner (1,2,1,2,2): median 1, draws 1..1.

Corner = the last level of every dimension as listed (ADR-0050 pt 1). Note (added after the first run, ADR-0050 pt 11): a lower approval share is not a more severe level; the rank rule then approves only the applicants with the lowest estimates (ADR-0038 pt 12), so failures can fall as the approval share falls. The highest median per shock type is in the next table.

## Response to the credit draws (stress_responsiveness.csv; reported, not part of the rule)

A cell whose share is 0 or 1 on every network fails in all or in none of the 50 seeds: its failures do not respond to the credit draws.

| shock.type | cells | cells_share_0_or_1_on_every_network | cells_median_strictly_between_0_and_1 | cells_median_1 | max_median | row_vectors_at_max | caveats |
| --- | --- | --- | --- | --- | --- | --- | --- |
| rate | 108 | 108 | 0 | 0 | 0 | 0,0,0,0,0;0,0,0,0,1;0,0,0,0,2;0,0,0,1,0;0,0,0,1,1;0,0,0,1,2;... (108 vectors) |  |
| housing | 108 | 108 | 0 | 1 | 1 | 1,0,1,2,2 |  |
| combined | 108 | 107 | 1 | 57 | 1 | 0,0,0,2,2;0,0,1,0,0;0,0,1,0,1;0,0,1,0,2;0,0,1,1,0;0,0,1,1,1;... (57 vectors) | funding_drop unsourced (G114) |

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

## Failure-share map: combined (funding_drop unsourced (G114))

Median over the draws of the solvency-failure share; * = in band. Rows: severity / approval_share / firesale_depth; columns: runoff_30d / run_trigger.

| severity / approval_share / firesale_depth | 0.1 / 0.08 | 0.1 / 0.105 | 0.1 / 0.128 | 0.2 / 0.08 | 0.2 / 0.105 | 0.2 / 0.128 | 0.4 / 0.08 | 0.4 / 0.105 | 0.4 / 0.128 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| q0.999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| q0.999 / 0.97 / illiquid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| q0.999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.75 / illiquid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| q0.999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.999 / 0.5 / illiquid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| q0.9999 / 0.97 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 |
| q0.9999 / 0.97 / illiquid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| q0.9999 / 0.75 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.920 |
| q0.9999 / 0.75 / illiquid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| q0.9999 / 0.5 / base | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| q0.9999 / 0.5 / illiquid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

## Failures (counts only, G52)

- rate: F_n 0 (solvency 0, liquidity 0, first failure step inf): 124200 runs (of 124200)
- housing: F_n 0 (solvency 0, liquidity 0, first failure step inf): 119600 runs; F_n 1 (solvency 0, liquidity 1, first failure step 4): 1150 runs; F_n 1 (solvency 0, liquidity 1, first failure step 8): 2300 runs; F_n 5 (solvency 2, liquidity 4, first failure step 4): 862 runs; F_n 5 (solvency 2, liquidity 5, first failure step 4): 288 runs (of 124200)
- combined: F_n 1 (solvency 0, liquidity 1, first failure step 1): 29969 runs; F_n 2 (solvency 0, liquidity 2, first failure step 1): 13616 runs; F_n 3 (solvency 0, liquidity 3, first failure step 1): 8027 runs; F_n 4 (solvency 0, liquidity 4, first failure step 1): 4761 runs; F_n 5 (solvency 0, liquidity 5, first failure step 1): 69 runs; F_n 5 (solvency 1, liquidity 4, first failure step 1): 276 runs; F_n 6 (solvency 0, liquidity 6, first failure step 1): 1150 runs; F_n 6 (solvency 1, liquidity 5, first failure step 1): 1610 runs; F_n 6 (solvency 3, liquidity 5, first failure step 1): 3295 runs; F_n 6 (solvency 3, liquidity 6, first failure step 1): 6568 runs; F_n 6 (solvency 4, liquidity 5, first failure step 1): 1014 runs; F_n 6 (solvency 4, liquidity 6, first failure step 1): 2022 runs; F_n 6 (solvency 5, liquidity 5, first failure step 1): 252 runs; F_n 6 (solvency 5, liquidity 6, first failure step 1): 526 runs; F_n 7 (solvency 1, liquidity 6, first failure step 1): 2593 runs; F_n 7 (solvency 3, liquidity 6, first failure step 1): 822 runs; F_n 7 (solvency 3, liquidity 7, first failure step 1): 1616 runs; F_n 7 (solvency 4, liquidity 6, first failure step 1): 920 runs; F_n 7 (solvency 4, liquidity 7, first failure step 1): 1826 runs; F_n 7 (solvency 5, liquidity 6, first failure step 1): 2526 runs; F_n 7 (solvency 5, liquidity 7, first failure step 1): 5070 runs; F_n 8 (solvency 1, liquidity 7, first failure step 1): 29 runs; F_n 8 (solvency 3, liquidity 7, first failure step 1): 2429 runs; F_n 8 (solvency 3, liquidity 8, first failure step 1): 4849 runs; F_n 8 (solvency 4, liquidity 7, first failure step 1): 1104 runs; F_n 8 (solvency 4, liquidity 8, first failure step 1): 2215 runs; F_n 8 (solvency 5, liquidity 7, first failure step 1): 5101 runs; F_n 8 (solvency 5, liquidity 8, first failure step 1): 10158 runs; F_n 9 (solvency 5, liquidity 8, first failure step 1): 3237 runs; F_n 9 (solvency 5, liquidity 9, first failure step 1): 6550 runs (of 124200)

## Runtime

Machine: Intel(R) Xeon(R) Processor @ 2.10GHz (4 usable CPUs, 16094 MB), Linux-6.18.44-fc-v64-x86_64-with-glibc2.39, Python 3.12.3, numpy 2.5.3; 4 workers.
Wall 1355.1 s; run time summed over cells 5249.1 s, summaries 127.4 s; parallel efficiency 0.992; mean 14.088 ms per run.

| shock.type | runs | run_seconds | summary_seconds | seconds_per_run | summary_seconds_per_run |
| --- | --- | --- | --- | --- | --- |
| combined | 124200 | 2772.34 | 43.2698 | 0.0223215 | 0.000348388 |
| housing | 124200 | 1282.08 | 41.7383 | 0.0103227 | 0.000336058 |
| rate | 124200 | 1194.73 | 42.4166 | 0.00961944 | 0.000341519 |

## Figures

- `results/pilot_v2/figures/stress_solvency_share_map.png`

