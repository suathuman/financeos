# G99 size re-check `g99_size_v2` - generated, do not edit

Git `8c70533`, started 2026-10-04T19:52:09 UTC. Design: ADR-0047, re-check ADR-0049 of the pre-registered test as amended by ADR-0048 pt 1 (single split: alpha* on half A, T = W(1) - W(alpha*) on half B, paired bootstrap over half B, `metrics.inference.p2_test`). Null: ADR-0007 neutral technology (gain 0, rho_A 0), theta 0.2, beta_spread 0.1, main pilot model; pool = seeds 2000000..2003999 (4000, the `g99_size_v1` pool) x 23 networks (pilot band, network seed 1000000); alpha neutrality checked bit for bit on 3 seeds before use. Each replication draws disjoint seeds per alpha without replacement; B = 9999; 1000 replications per size setting. Rejection = p <= 0.05 (one-cell Holm threshold). The per-network SE treats networks as independent (they share seeds, so it is a lower bound); at 1,000 seeds x 3 alphas a replication uses 3,000 of the 4,000 pool seeds, so replications overlap strongly and that SE is a lower bound too.
Labels: every `combined` row: funding_drop unsourced (G114).

## Acceptance (ADR-0048 pt 1: per-network rate <= 0.05 + 2 SE in every setting)

Result: every setting within the bound.

| setting | cell | rejection_rate_per_network | mc_se_if_independent | bound_level_plus_2se | within_bound | labels |
| --- | --- | --- | --- | --- | --- | --- |
| confirmatory shape: 200 seeds, 11 alphas | rate | 0.06 | 0.00751 | 0.06502 | True |  |
| confirmatory shape: 200 seeds, 11 alphas | combined | 0.04743 | 0.006722 | 0.06344 | True | funding_drop unsourced (G114) |
| pilot shape: 20 seeds, 3 alphas | rate | 0.04461 | 0.006528 | 0.06306 | True |  |
| pilot shape: 20 seeds, 3 alphas | combined | 0.05074 | 0.00694 | 0.06388 | True | funding_drop unsourced (G114) |
| primary seed count: 1000 seeds, 3 alphas (pool limit) | rate | 0.03674 | 0.005949 | 0.0619 | True |  |
| primary seed count: 1000 seeds, 3 alphas (pool limit) | combined | 0.03557 | 0.005857 | 0.06171 | True | funding_drop unsourced (G114) |

## Size

| setting | cell | replications | tests | rejection_rate_per_network | mc_se_if_independent | min_network_rate | argmin | max_network_rate | argmax | decision_rate_one_cell | decision_rate_holm_family | labels |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| confirmatory shape: 200 seeds, 11 alphas | rate | 1000 | 2.3e+04 | 0.06 | 0.00751 | 0.056 | draw_005 | 0.062 | draw_001 | 0.057 | nan |  |
| confirmatory shape: 200 seeds, 11 alphas | combined | 1000 | 2.3e+04 | 0.04743 | 0.006722 | 0.045 | draw_008 | 0.049 | draw_014 | 0.045 | nan | funding_drop unsourced (G114) |
| pilot shape: 20 seeds, 3 alphas | rate | 1000 | 2.3e+04 | 0.04461 | 0.006528 | 0.042 | draw_007 | 0.047 | acvp | 0.042 | nan |  |
| pilot shape: 20 seeds, 3 alphas | combined | 1000 | 2.3e+04 | 0.05074 | 0.00694 | 0.048 | draw_008 | 0.053 | greedy | 0.049 | nan | funding_drop unsourced (G114) |
| primary seed count: 1000 seeds, 3 alphas (pool limit) | rate | 1000 | 2.3e+04 | 0.03674 | 0.005949 | 0.035 | draw_009 | 0.039 | draw_001 | 0.035 | nan |  |
| primary seed count: 1000 seeds, 3 alphas (pool limit) | combined | 1000 | 2.3e+04 | 0.03557 | 0.005857 | 0.034 | draw_000 | 0.037 | draw_002 | 0.035 | nan | funding_drop unsourced (G114) |
| confirmatory shape: 200 seeds, 11 alphas | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.04 | funding_drop unsourced (G114) |
| pilot shape: 20 seeds, 3 alphas | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.047 | funding_drop unsourced (G114) |
| primary seed count: 1000 seeds, 3 alphas (pool limit) | rate+combined | 1000 | nan | nan | nan | nan | nan | nan | nan | nan | 0.026 | funding_drop unsourced (G114) |

## Power (planted gap at alpha 0.5; k x sd(L_sys) / sqrt(200) for both seed counts)

| seeds | alphas | shock | k | planted_gap_chf_mn | replications | rejection_rate_per_network | min_network_rate | max_network_rate | labels |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 200 | 11 | rate | 0.5 | 1.549 | 500 | 0.04133 | 0.04 | 0.042 |  |
| 200 | 11 | rate | 1 | 3.097 | 500 | 0.07467 | 0.072 | 0.078 |  |
| 200 | 11 | rate | 2 | 6.195 | 500 | 0.1373 | 0.136 | 0.138 |  |
| 200 | 11 | rate | 4 | 12.39 | 500 | 0.5313 | 0.53 | 0.532 |  |
| 200 | 11 | combined | 0.5 | 6.385 | 500 | 0.03333 | 0.032 | 0.034 | funding_drop unsourced (G114) |
| 200 | 11 | combined | 1 | 12.77 | 500 | 0.068 | 0.068 | 0.068 | funding_drop unsourced (G114) |
| 200 | 11 | combined | 2 | 25.54 | 500 | 0.1427 | 0.14 | 0.144 | funding_drop unsourced (G114) |
| 200 | 11 | combined | 4 | 51.08 | 500 | 0.58 | 0.576 | 0.584 | funding_drop unsourced (G114) |
| 1000 | 3 | rate | 0.5 | 1.549 | 500 | 0.074 | 0.072 | 0.076 |  |
| 1000 | 3 | rate | 1 | 3.097 | 500 | 0.2647 | 0.264 | 0.266 |  |
| 1000 | 3 | rate | 2 | 6.195 | 500 | 0.7127 | 0.712 | 0.714 |  |
| 1000 | 3 | rate | 4 | 12.39 | 500 | 1 | 1 | 1 |  |
| 1000 | 3 | combined | 0.5 | 6.385 | 500 | 0.07 | 0.07 | 0.07 | funding_drop unsourced (G114) |
| 1000 | 3 | combined | 1 | 12.77 | 500 | 0.306 | 0.304 | 0.308 | funding_drop unsourced (G114) |
| 1000 | 3 | combined | 2 | 25.54 | 500 | 0.68 | 0.678 | 0.684 | funding_drop unsourced (G114) |
| 1000 | 3 | combined | 4 | 51.08 | 500 | 1 | 1 | 1 | funding_drop unsourced (G114) |

## Timing (s)

- pool_rate: 222
- pool_combined: 244
- confirmatory shape: 200 seeds, 11 alphas: 147
- pilot shape: 20 seeds, 3 alphas: 25
- primary seed count: 1000 seeds, 3 alphas (pool limit): 1028

