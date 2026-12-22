# ablation_v1: channel ablations, leave-one-out and add-one (exploratory, ADR-0099)

**Exploratory, never a P2 decision.** Rows, network band and seeds 9300000..9300199 are those of the reference run `docs/results/shapley_v1` (fixed by ADR-0096 before either run), 30
sample banks. rho_A and theta are latent mechanism parameters, not measurements of Swiss banks. Aggregates
only (G52). Leave-one-out = v(all on) - v(all on but k): what switching k off removes from the full
model. Add-one = v(k alone) - v(all off): what k does on its own. Shapley phi (from the reference run) is a
weighted average of all marginals of k and need not lie between them. The AI-signal channel is off in every
row and is not ablated (its effect: the unsourced sweep `pilot_ai_unsourced`). The section 5 expectation
"EXT shrinks when the convex channels are off" is not tested: EXT = 0 in every row of `equilibrium_v1`
(ADR-0095).

## Checks (computed from the outputs)

1. Reference check: all 8280 coalition means (row x network x coalition x component) equal the reference run's within relative 1e-09 / absolute 1e-06.
2. Switches that do nothing (L_sys difference 0 on every seed of every network), by row:
   - `main_theta0_a1`: ai_correlation (loo), ai_correlation (add), clearing (loo), clearing (add), firesale (loo), firesale (add), run (loo), run (add).
   - `main_theta02_a1`: clearing (loo), clearing (add), firesale (loo), firesale (add), run (loo), run (add).
   - `main_theta02_a05`: clearing (loo), clearing (add), firesale (loo), firesale (add), run (loo), run (add).
   - `corner_theta0_a1`: ai_correlation (loo), ai_correlation (add), clearing (add), firesale (add).
   - `corner_theta02_a1`: clearing (add), firesale (add).
   - `corner_theta02_a05`: clearing (add), firesale (add).

## L_sys (CHF mn): ablations next to Shapley

Values: min .. max over networks of the per-network mean (one value when every network agrees to 1e-9
relative); CI: lowest and highest 95% percentile-bootstrap bound over networks, per comparison and descriptive
(no multiple-comparison correction, no test). `null`: 0 on every seed of every network (the switch does
nothing in that row), not a precise estimate.

| row | player | leave-one-out | leave-one-out CI | add-one | add-one CI | Shapley phi |
| --- | --- | --- | --- | --- | --- | --- |
| main_theta0_a1 | ai_correlation | null |  | null |  | null |
| main_theta0_a1 | clearing | null |  | null |  | null |
| main_theta0_a1 | firesale | null |  | null |  | null |
| main_theta0_a1 | housing | 4,268.0 | [4,268.0, 4,268.0] | 4,268.0 | [4,268.0, 4,268.0] | 4,268.0 |
| main_theta0_a1 | run | null |  | null |  | null |
| main_theta02_a1 | ai_correlation | 33.2 | [-25.0, 91.9] | 27.3 | [-18.0, 73.5] | 30.3 |
| main_theta02_a1 | clearing | null |  | null |  | null |
| main_theta02_a1 | firesale | null |  | null |  | null |
| main_theta02_a1 | housing | 4,265.5 | [4,254.7, 4,276.8] | 4,259.6 | [4,255.5, 4,263.6] | 4,262.5 |
| main_theta02_a1 | run | null |  | null |  | null |
| main_theta02_a05 | ai_correlation | 30.5 | [-20.7, 82.0] | 25.0 | [-14.8, 65.4] | 27.8 |
| main_theta02_a05 | clearing | null |  | null |  | null |
| main_theta02_a05 | firesale | null |  | null |  | null |
| main_theta02_a05 | housing | 4,285.7 | [4,276.3, 4,295.6] | 4,280.2 | [4,276.2, 4,284.3] | 4,283.0 |
| main_theta02_a05 | run | null |  | null |  | null |
| corner_theta0_a1 | ai_correlation | null |  | null |  | null |
| corner_theta0_a1 | clearing | -0.52 .. 3,819.7 | [-0.52, 3,819.7] | null |  | 0.0 .. 1,612.6 |
| corner_theta0_a1 | firesale | 274,767.6 .. 278,587.8 | [274,767.6, 278,587.8] | null |  | 136,650.3 .. 138,262.9 |
| corner_theta0_a1 | housing | 1,394.1 .. 9,286.9 | [1,394.1, 9,286.9] | 1,394.1 | [1,394.1, 1,394.1] | 1,761.0 .. 3,734.2 |
| corner_theta0_a1 | run | 326,751.4 .. 330,571.6 | [326,751.4, 330,571.6] | 51,983.8 | [51,983.8, 51,983.8] | 188,634.2 .. 190,246.8 |
| corner_theta02_a1 | ai_correlation | -17.4 .. 355.1 | [-708.7, 1,099.6] | 94.1 | [-86.7, 279.6] | 866.6 .. 944.5 |
| corner_theta02_a1 | clearing | 11.8 .. 5,662.8 | [2.4, 5,966.6] | null |  | 3.0 .. 1,931.7 |
| corner_theta02_a1 | firesale | 273,478.5 .. 279,129.5 | [273,079.3, 279,272.4] | null |  | 133,681.3 .. 135,610.0 |
| corner_theta02_a1 | housing | 18,556.5 .. 19,981.7 | [9,681.7, 29,903.5] | 1,387.5 | [1,373.5, 1,401.7] | 8,432.2 .. 8,794.4 |
| corner_theta02_a1 | run | 325,462.3 .. 331,113.4 | [325,061.6, 331,259.7] | 47,977.9 | [45,974.9, 49,730.5] | 183,829.1 .. 185,757.8 |
| corner_theta02_a05 | ai_correlation | 17.0 .. 260.9 | [-431.1, 773.7] | 85.4 | [-73.6, 249.1] | 875.7 .. 926.5 |
| corner_theta02_a05 | clearing | 73.9 .. 3,312.1 | [33.7, 3,685.3] | null |  | 21.1 .. 1,249.5 |
| corner_theta02_a05 | firesale | 278,186.3 .. 281,424.6 | [277,788.1, 281,613.4] | null |  | 135,717.6 .. 136,946.0 |
| corner_theta02_a05 | housing | 19,247.3 .. 21,634.7 | [10,315.4, 31,720.1] | 1,474.5 | [1,460.3, 1,489.0] | 8,827.4 .. 9,431.9 |
| corner_theta02_a05 | run | 330,209.8 .. 333,448.0 | [329,805.8, 333,629.7] | 47,977.9 | [45,974.9, 49,730.5] | 185,885.2 .. 187,113.6 |

## F_n (failed sample banks)

| row | player | leave-one-out | leave-one-out CI | add-one | add-one CI |
| --- | --- | --- | --- | --- | --- |
| main_theta0_a1 | ai_correlation | null |  | null |  |
| main_theta0_a1 | clearing | null |  | null |  |
| main_theta0_a1 | firesale | null |  | null |  |
| main_theta0_a1 | housing | null |  | null |  |
| main_theta0_a1 | run | null |  | null |  |
| main_theta02_a1 | ai_correlation | null |  | null |  |
| main_theta02_a1 | clearing | null |  | null |  |
| main_theta02_a1 | firesale | null |  | null |  |
| main_theta02_a1 | housing | null |  | null |  |
| main_theta02_a1 | run | null |  | null |  |
| main_theta02_a05 | ai_correlation | null |  | null |  |
| main_theta02_a05 | clearing | null |  | null |  |
| main_theta02_a05 | firesale | null |  | null |  |
| main_theta02_a05 | housing | null |  | null |  |
| main_theta02_a05 | run | null |  | null |  |
| corner_theta0_a1 | ai_correlation | null |  | null |  |
| corner_theta0_a1 | clearing | 0.0 .. 1.0 | [0.0, 1.0] | null |  |
| corner_theta0_a1 | firesale | 15.0 .. 16.0 | [15.0, 16.0] | null |  |
| corner_theta0_a1 | housing | 0.0 .. 3.0 | [0.0, 3.0] | null |  |
| corner_theta0_a1 | run | 18.0 .. 19.0 | [18.0, 19.0] | 3.0 | [3.0, 3.0] |
| corner_theta02_a1 | ai_correlation | -0.045 .. 0.08 | [-0.245, 0.305] | null |  |
| corner_theta02_a1 | clearing | 0.025 .. 2.5 | [0.005, 2.6] | null |  |
| corner_theta02_a1 | firesale | 14.3 .. 16.7 | [14.1, 16.8] | null |  |
| corner_theta02_a1 | housing | 1.4 .. 1.8 | [0.915, 2.2] | null |  |
| corner_theta02_a1 | run | 17.3 .. 19.7 | [17.1, 19.8] | 2.9 | [2.9, 3.0] |
| corner_theta02_a05 | ai_correlation | -0.02 .. 0.05 | [-0.105, 0.145] | null |  |
| corner_theta02_a05 | clearing | 0.09 .. 1.9 | [0.05, 2.0] | null |  |
| corner_theta02_a05 | firesale | 16.9 .. 18.7 | [16.8, 18.8] | null |  |
| corner_theta02_a05 | housing | 1.7 .. 2.6 | [1.2, 3.2] | null |  |
| corner_theta02_a05 | run | 20.0 .. 21.8 | [19.8, 21.8] | 2.9 | [2.9, 3.0] |

Per-network lines: `summary.csv`, `coalitions.csv`; network extremes: `band.csv`; reference check:
`reference.csv`. Settings and hashes: `manifest.json`.
