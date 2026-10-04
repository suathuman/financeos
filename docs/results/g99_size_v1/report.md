# G99 size check `g99_size_v1` - generated, do not edit

Git `b36d73f`, started 2026-10-04T18:41:54 UTC. Design: ADR-0047. Null: ADR-0007 neutral technology (gain 0, rho_A 0), theta 0.2, beta_spread 0.1, main pilot model; pool = seeds 2000000..2003999 (4000) x 23 networks (pilot band, network seed 1000000); alpha neutrality checked bit for bit on 3 seeds before use. Each replication draws disjoint seeds per alpha without replacement; B = 9999; 1000 replications per size setting. Rejection = p <= 0.05 (one-cell Holm threshold). The per-network SE treats networks as independent (they share seeds, so it is a lower bound). Settings named PROPOSAL are G99 alternatives, not the pre-registered rule: reselect = selection repeated inside every resample (B = 1999); single split = alpha* on half A, gap and paired bootstrap on half B only (B = 9999).

## Size

| setting | cell | replications | tests | rejection_rate_per_network | mc_se_if_independent | min_network_rate | argmin | max_network_rate | argmax | decision_rate_one_cell | decision_rate_holm_family |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| confirmatory shape: 200 seeds, 11 alphas | rate | 1000 | 2.3e+04 | 0.07748 | 0.008454 | 0.075 | draw_007 | 0.079 | draw_006 | 0.077 | nan |
| confirmatory shape: 200 seeds, 11 alphas | combined | 1000 | 2.3e+04 | 0.064 | 0.00774 | 0.062 | draw_017 | 0.066 | draw_005 | 0.062 | nan |
| pilot shape: 20 seeds, 3 alphas | rate | 1000 | 2.3e+04 | 0.07361 | 0.008258 | 0.07 | draw_007 | 0.076 | acvp | 0.07 | nan |
| pilot shape: 20 seeds, 3 alphas | combined | 1000 | 2.3e+04 | 0.08178 | 0.008666 | 0.08 | draw_004 | 0.085 | acvp | 0.078 | nan |
| PROPOSAL reselect, confirmatory shape | rate | 1000 | 2.3e+04 | 0.08343 | 0.008745 | 0.08 | draw_010 | 0.086 | acvp | 0.079 | nan |
| PROPOSAL reselect, confirmatory shape | combined | 1000 | 2.3e+04 | 0.07096 | 0.008119 | 0.067 | draw_010 | 0.074 | draw_014 | 0.069 | nan |
| PROPOSAL reselect, pilot shape | rate | 1000 | 2.3e+04 | 0.06622 | 0.007863 | 0.063 | draw_002 | 0.07 | draw_017 | 0.062 | nan |
| PROPOSAL reselect, pilot shape | combined | 1000 | 2.3e+04 | 0.07409 | 0.008282 | 0.07 | acvp | 0.077 | draw_018 | 0.072 | nan |
| PROPOSAL single split, confirmatory shape | rate | 1000 | 2.3e+04 | 0.052 | 0.007021 | 0.05 | draw_002 | 0.053 | draw_004 | 0.051 | nan |
| PROPOSAL single split, confirmatory shape | combined | 1000 | 2.3e+04 | 0.05422 | 0.007161 | 0.052 | draw_008 | 0.057 | draw_012 | 0.053 | nan |
| PROPOSAL single split, pilot shape | rate | 1000 | 2.3e+04 | 0.04243 | 0.006374 | 0.041 | draw_007 | 0.045 | draw_001 | 0.041 | nan |
| PROPOSAL single split, pilot shape | combined | 1000 | 2.3e+04 | 0.04548 | 0.006589 | 0.044 | acvp | 0.047 | draw_003 | 0.044 | nan |
| confirmatory shape: 200 seeds, 11 alphas | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.07 |
| pilot shape: 20 seeds, 3 alphas | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.076 |
| PROPOSAL reselect, confirmatory shape | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.077 |
| PROPOSAL reselect, pilot shape | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.066 |
| PROPOSAL single split, confirmatory shape | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.041 |
| PROPOSAL single split, pilot shape | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.036 |

## Power (planted gap at alpha 0.5)

| method | shock | k | planted_gap_chf_mn | replications | rejection_rate_per_network | min_network_rate | max_network_rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fixed | rate | 0.5 | 1.549 | 500 | 0.08333 | 0.082 | 0.084 |
| fixed | rate | 1 | 3.097 | 500 | 0.09667 | 0.094 | 0.098 |
| fixed | rate | 2 | 6.195 | 500 | 0.222 | 0.222 | 0.222 |
| fixed | rate | 4 | 12.39 | 500 | 0.75 | 0.75 | 0.75 |
| fixed | combined | 0.5 | 6.385 | 500 | 0.08467 | 0.082 | 0.086 |
| fixed | combined | 1 | 12.77 | 500 | 0.084 | 0.084 | 0.084 |
| fixed | combined | 2 | 25.54 | 500 | 0.2013 | 0.2 | 0.202 |
| fixed | combined | 4 | 51.08 | 500 | 0.7547 | 0.752 | 0.758 |
| reselect | rate | 0.5 | 1.549 | 500 | 0.08 | 0.078 | 0.082 |
| reselect | rate | 1 | 3.097 | 500 | 0.08933 | 0.088 | 0.092 |
| reselect | rate | 2 | 6.195 | 500 | 0.216 | 0.216 | 0.216 |
| reselect | rate | 4 | 12.39 | 500 | 0.7447 | 0.742 | 0.746 |
| reselect | combined | 0.5 | 6.385 | 500 | 0.078 | 0.076 | 0.08 |
| reselect | combined | 1 | 12.77 | 500 | 0.08 | 0.08 | 0.08 |
| reselect | combined | 2 | 25.54 | 500 | 0.2047 | 0.204 | 0.206 |
| reselect | combined | 4 | 51.08 | 500 | 0.748 | 0.748 | 0.748 |
| single_split | rate | 0.5 | 1.549 | 500 | 0.056 | 0.056 | 0.056 |
| single_split | rate | 1 | 3.097 | 500 | 0.05867 | 0.058 | 0.06 |
| single_split | rate | 2 | 6.195 | 500 | 0.1447 | 0.144 | 0.146 |
| single_split | rate | 4 | 12.39 | 500 | 0.5773 | 0.574 | 0.58 |
| single_split | combined | 0.5 | 6.385 | 500 | 0.04733 | 0.046 | 0.048 |
| single_split | combined | 1 | 12.77 | 500 | 0.062 | 0.062 | 0.062 |
| single_split | combined | 2 | 25.54 | 500 | 0.14 | 0.138 | 0.142 |
| single_split | combined | 4 | 51.08 | 500 | 0.59 | 0.588 | 0.592 |

## Timing (s)

- pool_rate: 217
- pool_combined: 214
- confirmatory shape: 200 seeds, 11 alphas: 243
- pilot shape: 20 seeds, 3 alphas: 32
- PROPOSAL reselect, confirmatory shape: 219
- PROPOSAL reselect, pilot shape: 27
- PROPOSAL single split, confirmatory shape: 80
- PROPOSAL single split, pilot shape: 8

