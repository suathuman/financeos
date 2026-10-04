# Run `pilot_v1` (pilot, label `main`) - generated, do not edit

Git `ca4ad38`, started 2026-10-04T18:17:51 UTC. Command: `uv run python -m financeos.experiments run experiments/configs/pilot_grid.yaml --workers 4`.
Cells 720, runs 331200, seeds 1000000..1000019 (20), networks 23 (maxent, acvp, greedy, draw_000, ...), network seed 1000000.
Unsourced values in this run: none.
Every value below is exploratory: pilot seeds, never a P2 decision. Pilot tails (VaR / ES at 0.99 with 20 seeds = the sample maximum) are not interpretable (G100). No output names a bank (anonymous network names only, G52).

## Runtime

Machine: Intel(R) Xeon(R) Processor @ 2.10GHz (4 usable CPUs, 16094 MB), Linux-6.18.44-fc-v64-x86_64-with-glibc2.39, Python 3.12.3, numpy 2.5.3; 4 workers.
Wall 828.0 s; run time summed over cells 3137.7 s, summaries 162.8 s; parallel efficiency 0.996; mean 9.474 ms per run.

| shock.type | runs | run_seconds | summary_seconds | seconds_per_run | summary_seconds_per_run |
| --- | --- | --- | --- | --- | --- |
| combined | 82800 | 804.928 | 40.7594 | 0.00972135 | 0.000492263 |
| housing | 82800 | 756.154 | 40.3616 | 0.0091323 | 0.000487459 |
| liquidity | 82800 | 801.147 | 40.4186 | 0.00967569 | 0.000488148 |
| rate | 82800 | 775.515 | 41.2231 | 0.00936613 | 0.000497863 |

Extrapolation (runtime.csv; local columns assume the same per-core speed, measure locally with `python -m financeos.experiments timing`):

| target | note | runs | cpu_hours_runs | cpu_hours_summary_assumed_linear | wall_hours_measuring_machine_4_workers | wall_hours_4_cores_same_per_core_speed_ASSUMED | wall_hours_8_cores_same_per_core_speed_ASSUMED | wall_hours_16_cores_same_per_core_speed_ASSUMED |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rq2 as written | rho 11 x alpha 11 x gain 5 x shock 4; theta 0 only | 11132000 | 29.3 | 1.52 | 7.731 | 7.731 | 3.865 | 1.933 |
| rq2 x theta {0, 0.2} | G110: theta added (ADR-0017 pt 4) | 22264000 | 58.59 | 3.039 | 15.46 | 15.46 | 7.731 | 3.865 |
| rq2 x theta x beta_spread {0, 0.1, 0.2} | G57 sweep added | 66792000 | 175.8 | 9.118 | 46.39 | 46.39 | 23.19 | 11.6 |
| P2 primary cells only | 3 cells x 11 alphas x theta {0, 0.2} | 303600 | 0.7933 | 0.04154 | 0.2094 | 0.2094 | 0.1047 | 0.05236 |

## Warnings stated in advance (ADR-0038 / ADR-0039 / ADR-0040), with pilot numbers

- Approval share 0.97 (ADR-0038 pt 12): relative change of mean direct credit loss from alpha 0 to alpha 1 (rho_A 0, theta 0, beta_spread 0.1), range over networks:
  - gain 0.1, rate: -1.5196% to -1.5196%
  - gain 0.1, housing: -1.6239% to -1.6239%
  - gain 0.1, combined: -0.5669% to -0.5669%
  - gain 0.3, rate: -4.8350% to -4.8350%
  - gain 0.3, housing: -5.1680% to -5.1680%
  - gain 0.3, combined: -1.7440% to -1.7440%
- Housing feedback with o at its lower bound (ADR-0039 pt 5): mean HPI at the horizon over the housing / combined cells and networks 0.849978 to 0.850000; the part beyond the scenario fall (1 - 0.15) is -2.20e-05 to -1.11e-16. With loss_steps 1 only the step-1 index (the scenario fall) reaches losses (ADR-0040 pt 5).
- s_sell = 0 (ADR-0039 pt 10): the AI-signal channel is off in the main pilot; see the unsourced variant's report for what it does with tau_AI swept.

## Failures (counts only, G52)

- rate: F_n 0 (solvency 0, liquidity 0, first failure step inf): 82800 runs (of 82800)
- housing: F_n 0 (solvency 0, liquidity 0, first failure step inf): 82800 runs (of 82800)
- liquidity: F_n 1 (solvency 0, liquidity 1, first failure step 1): 82800 runs (of 82800)
- combined: F_n 1 (solvency 0, liquidity 1, first failure step 1): 82800 runs (of 82800)

## Prop. 3 check (theta = 0: no rho channel in the large-pool engine)

- theta 0.0: max over cells and networks of |DeltaL vs rho_A = 0| = 0 CHF mn
- theta 0.2: max over cells and networks of |DeltaL vs rho_A = 0| = 86.2829 CHF mn

## Pilot P2 table (p2_pilot.csv, p2_pilot_groups.csv)

Status: pilot, exploratory, pilot seeds: not a P2 decision.
Gap = cross-fitted W(1) - W(alpha*) over alpha {0, 0.5, 1}, per network; median over the ensemble draws per group.

| shock.type | theta | groups | median_gap_pos | max_median_gap | min_median_gap | max_share_draws_p05 |
| --- | --- | --- | --- | --- | --- | --- |
| combined | 0 | 30 | 0 | 0 | 0 | 0 |
| combined | 0.2 | 30 | 0 | 0 | -392.567 | 0 |
| housing | 0 | 30 | 0 | 0 | 0 | 0 |
| housing | 0.2 | 30 | 0 | 0 | 0 | 0 |
| liquidity | 0 | 30 | 0 | 0 | 0 | 0 |
| liquidity | 0.2 | 30 | 0 | 0 | 0 | 0 |
| rate | 0 | 30 | 0 | 0 | 0 | 0 |
| rate | 0.2 | 30 | 0 | 0 | 0 | 0 |

## Primary-cell candidates (rule ADR-0045 pt 8, fixed before the run; Suat decides at the freeze)

Set B ranks at theta 0.2, beta_spread 0.1, shocks rate, housing, combined; ties to the lower rho_A, then the lower gain.

Set A (outcome-blind):

| shock.type | accuracy_gain | rho_A | theta | beta_spread | median_gap_draws | min_gap_draws | max_gap_draws | share_draws_gap_pos | share_draws_p05 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rate | 0.3 | 0.8 | 0.2 | 0.1 | 0 | 0 | 0 | 0 | 0 |
| housing | 0.3 | 0.8 | 0.2 | 0.1 | 0 | 0 | 0 | 0 | 0 |
| combined | 0.3 | 0.8 | 0.2 | 0.1 | 0 | 0 | 0 | 0 | 0 |

Set B (pilot-ranked):

| shock.type | accuracy_gain | rho_A | theta | beta_spread | median_gap_draws | min_gap_draws | max_gap_draws | share_draws_gap_pos | share_draws_p05 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rate | 0.1 | 0 | 0.2 | 0.1 | 0 | 0 | 0 | 0 | 0 |
| housing | 0.1 | 0 | 0.2 | 0.1 | 0 | 0 | 0 | 0 | 0 |
| combined | 0.1 | 0 | 0.2 | 0.1 | 0 | 0 | 0 | 0 | 0 |

- rate: 10 of 10 ranked groups share the top median gap 0: the choice was made by the tie rule (lower rho_A, then lower gain), not by the gaps.
- housing: 10 of 10 ranked groups share the top median gap 0: the choice was made by the tie rule (lower rho_A, then lower gain), not by the gaps.
- combined: 10 of 10 ranked groups share the top median gap 0: the choice was made by the tie rule (lower rho_A, then lower gain), not by the gaps.

## Figures

- `results/pilot_v1/figures/main_Lsys_vs_rho_gain0.1.png`
- `results/pilot_v1/figures/main_DeltaL_vs_rho_gain0.1.png`
- `results/pilot_v1/figures/main_failshare_vs_rho_gain0.1.png`
- `results/pilot_v1/figures/main_Lsys_vs_rho_gain0.3.png`
- `results/pilot_v1/figures/main_DeltaL_vs_rho_gain0.3.png`
- `results/pilot_v1/figures/main_failshare_vs_rho_gain0.3.png`

