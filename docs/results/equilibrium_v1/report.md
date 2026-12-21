# equilibrium_v1: engine equilibrium, planner and EXT (exploratory, ADR-0095)

**Exploratory, never a P2 decision.** Seeds 9200000..9200199
(registered block `equilibrium_v1`), 30 sample banks, ell rows as in the config. rho_A and theta are
latent mechanism parameters, not measurements of Swiss banks. Aggregates only: no profile, bank label,
per-bank cost or failure probability is written (ADR-0095 pt 7). Scope: the rows of the config only (PD-bias
channel off, the theta and ell values listed); the planner searches the by-size grid only.

## Checks (computed from the outputs)

1. Every start converged: **yes** (368 of 368).
2. Every converged equilibrium has alpha_priv = alpha*: **yes**.
3. EXT = 0 by identity (equilibrium and planner give the same L_sys on every seed) for 368 of 368 converged equilibria; the bootstrap CI is then degenerate and is no test.
4. W falls strictly with alpha on both seed halves for every row and network: **yes**.
5. Smallest mean deviation gain of a bank at a converged equilibrium (CHF mn; > 0 means every bank strictly prefers its choice): 0.675.

## Equilibria by row and start

How to read (spec 3.1):
- `alpha_priv`: share of sample banks adopting at the best-response equilibrium reached from `start`.
- `alpha_star`: planner's share (largest minimiser of W = E[L_sys] on seed half A, by-size assignment).
- `ext`: W(equilibrium) - W(alpha*) on seed half B, CHF mn, with a 95% percentile-bootstrap CI; band
  columns give the extremes over the networks of the converged equilibria and the networks at the ends
  (blank when every network gives the same value).
- `ext_ci_above_zero`: networks where the CI lies above zero; `ext_identity`: networks where EXT = 0 by
  identity; `fragile_max`: most banks on one network whose deviation gain is not distinguishable from zero;
  `dev_gain_min`: smallest mean deviation gain over banks and networks (CHF mn).

| row | start | networks | converged | alpha_priv_min | alpha_priv_max | alpha_star_min | alpha_star_max | ext_min | ext_min_at | ext_max | ext_max_at | ext_ci_above_zero | ext_ci_below_zero | fragile_max | ext_identity | dev_gain_min |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta0 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.731 |
| main_theta0 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.731 |
| main_theta02 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.675 |
| main_theta02 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.675 |
| main_theta0_ell1 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.731 |
| main_theta0_ell1 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.731 |
| main_theta02_ell1 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.675 |
| main_theta02_ell1 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 0.675 |
| corner_theta0 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 3.0 |
| corner_theta0 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 3.0 |
| corner_theta02 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 2.8 |
| corner_theta02 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 2.8 |
| corner_theta0_ell1 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 3.0 |
| corner_theta0_ell1 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 3.0 |
| corner_theta02_ell1 | all_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 2.8 |
| corner_theta02_ell1 | none_adopt | 23 | 23 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |  | 0.0 |  | 0 | 0 | 0 | 23 | 2.8 |

## Planner curve

W = E[L_sys] on seed half B (CHF mn) at each by-size adoption share, min .. max over the networks.

| row | alpha | W_b_min | W_b_max |
| --- | --- | --- | --- |
| main_theta0 | 0.0 | 45,405.6 | 45,405.6 |
| main_theta0 | 0.1 | 44,823.5 | 44,823.5 |
| main_theta0 | 0.2 | 44,735.1 | 44,735.1 |
| main_theta0 | 0.3 | 44,645.3 | 44,645.3 |
| main_theta0 | 0.4 | 44,573.5 | 44,573.5 |
| main_theta0 | 0.5 | 44,511.4 | 44,511.4 |
| main_theta0 | 0.6 | 44,459.2 | 44,459.2 |
| main_theta0 | 0.7 | 44,421.6 | 44,421.6 |
| main_theta0 | 0.8 | 44,400.4 | 44,400.4 |
| main_theta0 | 0.9 | 44,389.3 | 44,389.3 |
| main_theta0 | 1.0 | 44,384.3 | 44,384.3 |
| main_theta02 | 0.0 | 45,312.6 | 45,312.6 |
| main_theta02 | 0.1 | 44,763.0 | 44,763.0 |
| main_theta02 | 0.2 | 44,681.5 | 44,681.5 |
| main_theta02 | 0.3 | 44,598.6 | 44,598.6 |
| main_theta02 | 0.4 | 44,534.9 | 44,534.9 |
| main_theta02 | 0.5 | 44,478.1 | 44,478.1 |
| main_theta02 | 0.6 | 44,427.7 | 44,427.7 |
| main_theta02 | 0.7 | 44,393.3 | 44,393.3 |
| main_theta02 | 0.8 | 44,373.9 | 44,373.9 |
| main_theta02 | 0.9 | 44,363.5 | 44,363.5 |
| main_theta02 | 1.0 | 44,358.9 | 44,358.9 |
| main_theta0_ell1 | 0.0 | 45,405.6 | 45,405.6 |
| main_theta0_ell1 | 0.1 | 44,823.5 | 44,823.5 |
| main_theta0_ell1 | 0.2 | 44,735.1 | 44,735.1 |
| main_theta0_ell1 | 0.3 | 44,645.3 | 44,645.3 |
| main_theta0_ell1 | 0.4 | 44,573.5 | 44,573.5 |
| main_theta0_ell1 | 0.5 | 44,511.4 | 44,511.4 |
| main_theta0_ell1 | 0.6 | 44,459.2 | 44,459.2 |
| main_theta0_ell1 | 0.7 | 44,421.6 | 44,421.6 |
| main_theta0_ell1 | 0.8 | 44,400.4 | 44,400.4 |
| main_theta0_ell1 | 0.9 | 44,389.3 | 44,389.3 |
| main_theta0_ell1 | 1.0 | 44,384.3 | 44,384.3 |
| main_theta02_ell1 | 0.0 | 45,312.6 | 45,312.6 |
| main_theta02_ell1 | 0.1 | 44,763.0 | 44,763.0 |
| main_theta02_ell1 | 0.2 | 44,681.5 | 44,681.5 |
| main_theta02_ell1 | 0.3 | 44,598.6 | 44,598.6 |
| main_theta02_ell1 | 0.4 | 44,534.9 | 44,534.9 |
| main_theta02_ell1 | 0.5 | 44,478.1 | 44,478.1 |
| main_theta02_ell1 | 0.6 | 44,427.7 | 44,427.7 |
| main_theta02_ell1 | 0.7 | 44,393.3 | 44,393.3 |
| main_theta02_ell1 | 0.8 | 44,373.9 | 44,373.9 |
| main_theta02_ell1 | 0.9 | 44,363.5 | 44,363.5 |
| main_theta02_ell1 | 1.0 | 44,358.9 | 44,358.9 |
| corner_theta0 | 0.0 | 360,448.4 | 361,072.2 |
| corner_theta0 | 0.1 | 357,643.9 | 358,267.7 |
| corner_theta0 | 0.2 | 357,195.8 | 357,819.6 |
| corner_theta0 | 0.3 | 355,584.4 | 356,677.6 |
| corner_theta0 | 0.4 | 354,857.6 | 355,950.8 |
| corner_theta0 | 0.5 | 354,580.8 | 355,051.5 |
| corner_theta0 | 0.6 | 350,545.8 | 354,790.0 |
| corner_theta0 | 0.7 | 347,639.5 | 351,930.2 |
| corner_theta0 | 0.8 | 347,546.4 | 351,837.1 |
| corner_theta0 | 0.9 | 347,060.1 | 350,880.3 |
| corner_theta0 | 1.0 | 347,037.7 | 350,857.9 |
| corner_theta02 | 0.0 | 358,445.7 | 359,717.3 |
| corner_theta02 | 0.1 | 355,638.3 | 356,763.3 |
| corner_theta02 | 0.2 | 355,364.3 | 356,553.1 |
| corner_theta02 | 0.3 | 354,085.3 | 355,895.4 |
| corner_theta02 | 0.4 | 351,781.9 | 355,108.8 |
| corner_theta02 | 0.5 | 351,382.4 | 354,507.2 |
| corner_theta02 | 0.6 | 348,558.6 | 354,055.4 |
| corner_theta02 | 0.7 | 346,850.7 | 352,489.1 |
| corner_theta02 | 0.8 | 346,761.1 | 352,399.4 |
| corner_theta02 | 0.9 | 346,333.6 | 351,754.9 |
| corner_theta02 | 1.0 | 346,101.3 | 351,708.9 |
| corner_theta0_ell1 | 0.0 | 360,448.4 | 361,072.2 |
| corner_theta0_ell1 | 0.1 | 357,643.9 | 358,267.7 |
| corner_theta0_ell1 | 0.2 | 357,195.8 | 357,819.6 |
| corner_theta0_ell1 | 0.3 | 355,584.4 | 356,677.6 |
| corner_theta0_ell1 | 0.4 | 354,857.6 | 355,950.8 |
| corner_theta0_ell1 | 0.5 | 354,580.8 | 355,051.5 |
| corner_theta0_ell1 | 0.6 | 350,545.8 | 354,790.0 |
| corner_theta0_ell1 | 0.7 | 347,639.5 | 351,930.2 |
| corner_theta0_ell1 | 0.8 | 347,546.4 | 351,837.1 |
| corner_theta0_ell1 | 0.9 | 347,060.1 | 350,880.3 |
| corner_theta0_ell1 | 1.0 | 347,037.7 | 350,857.9 |
| corner_theta02_ell1 | 0.0 | 358,445.7 | 359,717.3 |
| corner_theta02_ell1 | 0.1 | 355,638.3 | 356,763.3 |
| corner_theta02_ell1 | 0.2 | 355,364.3 | 356,553.1 |
| corner_theta02_ell1 | 0.3 | 354,085.3 | 355,895.4 |
| corner_theta02_ell1 | 0.4 | 351,781.9 | 355,108.8 |
| corner_theta02_ell1 | 0.5 | 351,382.4 | 354,507.2 |
| corner_theta02_ell1 | 0.6 | 348,558.6 | 354,055.4 |
| corner_theta02_ell1 | 0.7 | 346,850.7 | 352,489.1 |
| corner_theta02_ell1 | 0.8 | 346,761.1 | 352,399.4 |
| corner_theta02_ell1 | 0.9 | 346,333.6 | 351,754.9 |
| corner_theta02_ell1 | 1.0 | 346,101.3 | 351,708.9 |

Per-network lines: `summary.csv`, `planner.csv`. Run settings and hashes: `manifest.json`.
