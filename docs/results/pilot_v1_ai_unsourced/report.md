# Run `pilot_v1_ai_unsourced` (exploratory, label `unsourced_ai_signal`) - generated, do not edit

Git `ca4ad38`, started 2026-10-04T18:32:21 UTC. Command: `uv run python -m financeos.experiments run experiments/configs/pilot_ai_unsourced.yaml --workers 4`.
Cells 432, runs 198720, seeds 1000000..1000019 (20), networks 23 (maxent, acvp, greedy, draw_000, ...), network seed 1000000.
Unsourced values in this run: ai_signal.reaction_threshold.
Every value below is exploratory: pilot seeds, never a P2 decision. Pilot tails (VaR / ES at 0.99 with 20 seeds = the sample maximum) are not interpretable (G100). No output names a bank (anonymous network names only, G52).

## Runtime

Machine: Intel(R) Xeon(R) Processor @ 2.10GHz (4 usable CPUs, 16094 MB), Linux-6.18.44-fc-v64-x86_64-with-glibc2.39, Python 3.12.3, numpy 2.5.3; 4 workers.
Wall 515.5 s; run time summed over cells 1952.8 s, summaries 99.4 s; parallel efficiency 0.995; mean 9.827 ms per run.

| shock.type | runs | run_seconds | summary_seconds | seconds_per_run | summary_seconds_per_run |
| --- | --- | --- | --- | --- | --- |
| combined | 49680 | 496.191 | 25.0887 | 0.00998773 | 0.000505006 |
| housing | 49680 | 469.381 | 24.4072 | 0.00944808 | 0.000491289 |
| liquidity | 49680 | 510.41 | 25.3353 | 0.0102739 | 0.00050997 |
| rate | 49680 | 476.801 | 24.52 | 0.00959745 | 0.000493559 |

## Warnings stated in advance (ADR-0038 / ADR-0039 / ADR-0040), with pilot numbers

- Approval share 0.97 (ADR-0038 pt 12): relative change of mean direct credit loss from alpha 0 to alpha 1 (rho_A 0, theta 0, beta_spread 0.1), range over networks:
  - gain 0.1, rate: -1.5196% to -1.5196%
  - gain 0.1, housing: -1.6239% to -1.6239%
  - gain 0.1, combined: -0.5669% to -0.5669%
  - gain 0.3, rate: -4.8350% to -4.8350%
  - gain 0.3, housing: -5.1680% to -5.1680%
  - gain 0.3, combined: -1.7440% to -1.7440%
- Housing feedback with o at its lower bound (ADR-0039 pt 5): mean HPI at the horizon over the housing / combined cells and networks 0.849948 to 0.850000; the part beyond the scenario fall (1 - 0.15) is -5.18e-05 to -1.11e-16. With loss_steps 1 only the step-1 index (the scenario fall) reaches losses (ADR-0040 pt 5).

## Failures (counts only, G52)

- rate: F_n 0 (solvency 0, liquidity 0, first failure step inf): 49680 runs (of 49680)
- housing: F_n 0 (solvency 0, liquidity 0, first failure step inf): 49680 runs (of 49680)
- liquidity: F_n 1 (solvency 0, liquidity 1, first failure step 1): 49680 runs (of 49680)
- combined: F_n 1 (solvency 0, liquidity 1, first failure step 1): 49680 runs (of 49680)

## Prop. 3 check (theta = 0: no rho channel in the large-pool engine)

- theta 0.0: max over cells and networks of |DeltaL vs rho_A = 0| = 0 CHF mn
- theta 0.2: max over cells and networks of |DeltaL vs rho_A = 0| = 35.023 CHF mn

## Pilot P2 table (p2_pilot.csv, p2_pilot_groups.csv)

Status: pilot, exploratory, pilot seeds: not a P2 decision.
Gap = cross-fitted W(1) - W(alpha*) over alpha {0, 0.5, 1}, per network; median over the ensemble draws per group.

| shock.type | theta | groups | median_gap_pos | max_median_gap | min_median_gap | max_share_draws_p05 |
| --- | --- | --- | --- | --- | --- | --- |
| combined | 0 | 18 | 0 | 0 | 0 | 0 |
| combined | 0.2 | 18 | 0 | 0 | 0 | 0 |
| housing | 0 | 18 | 0 | 0 | 0 | 0 |
| housing | 0.2 | 18 | 0 | 0 | 0 | 0 |
| liquidity | 0 | 18 | 0 | 0 | 0 | 0 |
| liquidity | 0.2 | 18 | 0 | 0 | 0 | 0 |
| rate | 0 | 18 | 0 | 0 | 0 | 0 |
| rate | 0.2 | 18 | 0 | 0 | 0 | 0 |

## Unsourced AI-signal variant vs main pilot

- Paired with the main pilot (same seeds, networks): 432 cells; cells where some bank reacted in some run (ABRI at w = T > 0): 144.
- max |L_sys(AI on) - L_sys(main)| over runs: 0 CHF mn; max |mtm loss difference|: 0 CHF mn (s_sell = 0: no AI-driven sale, ADR-0039 pt 10).
- most negative dCredit(AI on) - dCredit(main) over runs: -0.071229 (lending cut k_cut).

## Figures

- `results/pilot_v1_ai_unsourced/figures/unsourced_ai_signal_Lsys_vs_rho_gain0.1_theta0.2.png`
- `results/pilot_v1_ai_unsourced/figures/unsourced_ai_signal_DeltaL_vs_rho_gain0.1_theta0.2.png`
- `results/pilot_v1_ai_unsourced/figures/unsourced_ai_signal_failshare_vs_rho_gain0.1_theta0.2.png`
- `results/pilot_v1_ai_unsourced/figures/unsourced_ai_signal_Lsys_vs_rho_gain0.3_theta0.2.png`
- `results/pilot_v1_ai_unsourced/figures/unsourced_ai_signal_DeltaL_vs_rho_gain0.3_theta0.2.png`
- `results/pilot_v1_ai_unsourced/figures/unsourced_ai_signal_failshare_vs_rho_gain0.3_theta0.2.png`

