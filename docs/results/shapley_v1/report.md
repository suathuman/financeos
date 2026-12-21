# shapley_v1: channel attribution, exact Shapley over five channels (exploratory, ADR-0096)

**Exploratory, never a P2 decision.** Seeds 9300000..9300199
(registered block `shapley_v1`), 30 sample banks. rho_A and theta are latent mechanism parameters,
not measurements of Swiss banks. Aggregates only (G52). Players (spec 8.3): ai_correlation (rho_A vs 0,
accuracy unchanged), clearing, firesale, housing, run. Held fixed in every coalition: AI-signal channel
(off), default costs (on), PD-bias channel (off); deadweight losses are attributed to the channels that
cause the failures (G159).

## Checks (computed from the outputs)

1. Efficiency (sum of phi = v(all on) - v(all off)) on every seed, outcome, row, network: largest relative error 3.7e-16 (bound 1e-09).
2. Players null by identity (phi of L_sys is 0 on every seed of every network), by row:
   - `main_theta0_a1`: ai_correlation, clearing, firesale, run.
   - `main_theta02_a1`: clearing, firesale, run.
   - `main_theta02_a05`: clearing, firesale, run.
   - `corner_theta0_a1`: ai_correlation.
   - `corner_theta02_a1`: none.
   - `corner_theta02_a05`: none.
3. Rows where no bank fails in any coalition on any network: `main_theta0_a1`, `main_theta02_a1`, `main_theta02_a05`.

## Shapley values of mean L_sys (CHF mn)

`phi_min` .. `phi_max`: extremes over networks of the per-network Shapley value with the networks at the ends
(blank when every network gives the same value to 1e-9 relative); `ci_lo` / `ci_hi`: lowest and highest
95% percentile-bootstrap bound over networks; shares of the total v(all on) - v(all off), blank when the
total is below epsilon (spec 8); negative values are kept. `null_identity`: networks where phi is 0 on
every seed. Player `total` is the total. Shapley splits an interaction equally between its players: read
the coalition table below.

| row | player | networks | phi_min | phi_min_at | phi_max | phi_max_at | ci_lo | ci_hi | share_min | share_max | null_identity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta0_a1 | total | 23 | 4,268.0 |  | 4,268.0 |  | 4,268.0 | 4,268.0 | 1.0 | 1.0 | 0 |
| main_theta0_a1 | ai_correlation | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta0_a1 | clearing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta0_a1 | firesale | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta0_a1 | housing | 23 | 4,268.0 |  | 4,268.0 |  | 4,268.0 | 4,268.0 | 1 | 1 | 0 |
| main_theta0_a1 | run | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta02_a1 | total | 23 | 4,292.8 |  | 4,292.8 |  | 4,236.5 | 4,350.3 | 1.0 | 1.0 | 0 |
| main_theta02_a1 | ai_correlation | 23 | 30.3 |  | 30.3 |  | -20.7 | 81.3 | 0.00705 | 0.00705 | 0 |
| main_theta02_a1 | clearing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta02_a1 | firesale | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta02_a1 | housing | 23 | 4,262.5 |  | 4,262.5 |  | 4,256.5 | 4,268.7 | 0.993 | 0.993 | 0 |
| main_theta02_a1 | run | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta02_a05 | total | 23 | 4,310.8 |  | 4,310.8 |  | 4,261.2 | 4,361.2 | 1.0 | 1.0 | 0 |
| main_theta02_a05 | ai_correlation | 23 | 27.8 |  | 27.8 |  | -17.1 | 72.7 | 0.00645 | 0.00645 | 0 |
| main_theta02_a05 | clearing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta02_a05 | firesale | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| main_theta02_a05 | housing | 23 | 4,283.0 |  | 4,283.0 |  | 4,277.5 | 4,288.6 | 0.994 | 0.994 | 0 |
| main_theta02_a05 | run | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| corner_theta0_a1 | total | 23 | 328,145.5 | draw_010 | 331,965.7 | draw_000 | 328,145.5 | 331,965.7 | 1.0 | 1.0 | 0 |
| corner_theta0_a1 | ai_correlation | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0.0 | 0.0 | 23 |
| corner_theta0_a1 | clearing | 23 | 0.0 | acvp | 1,612.6 | draw_000 | 0.0 | 1,612.6 | 0.0 | 0.00486 | 1 |
| corner_theta0_a1 | firesale | 23 | 136,650.3 | acvp | 138,262.9 | draw_000 | 136,650.3 | 138,262.9 | 0.415 | 0.418 | 0 |
| corner_theta0_a1 | housing | 23 | 1,761.0 | draw_004 | 3,734.2 | draw_005 | 1,761.0 | 3,734.2 | 0.00537 | 0.0113 | 0 |
| corner_theta0_a1 | run | 23 | 188,634.2 | acvp | 190,246.8 | draw_000 | 188,634.2 | 190,246.8 | 0.571 | 0.576 | 0 |
| corner_theta02_a1 | total | 23 | 326,963.4 | acvp | 332,614.4 | draw_000 | 326,371.6 | 332,974.6 | 1.0 | 1.0 | 0 |
| corner_theta02_a1 | ai_correlation | 23 | 866.6 | draw_008 | 944.5 | draw_005 | -311.2 | 2,150.2 | 0.00264 | 0.00287 | 0 |
| corner_theta02_a1 | clearing | 23 | 3.0 | acvp | 1,931.7 | draw_000 | 1.1 | 2,006.8 | 9.11e-06 | 0.00581 | 0 |
| corner_theta02_a1 | firesale | 23 | 133,681.3 | acvp | 135,610.0 | draw_000 | 132,369.6 | 136,811.4 | 0.408 | 0.409 | 0 |
| corner_theta02_a1 | housing | 23 | 8,432.2 | draw_000 | 8,794.4 | draw_004 | 5,546.9 | 12,109.9 | 0.0254 | 0.0267 | 0 |
| corner_theta02_a1 | run | 23 | 183,829.1 | acvp | 185,757.8 | draw_000 | 181,684.9 | 187,665.4 | 0.558 | 0.562 | 0 |
| corner_theta02_a05 | total | 23 | 331,787.7 | acvp | 335,025.9 | draw_000 | 331,263.0 | 335,324.0 | 1.0 | 1.0 | 0 |
| corner_theta02_a05 | ai_correlation | 23 | 875.7 | draw_004 | 926.5 | draw_005 | -274.5 | 2,101.7 | 0.00262 | 0.00278 | 0 |
| corner_theta02_a05 | clearing | 23 | 21.1 | acvp | 1,249.5 | draw_000 | 11.0 | 1,349.3 | 6.35e-05 | 0.00373 | 0 |
| corner_theta02_a05 | firesale | 23 | 135,717.6 | acvp | 136,946.0 | draw_000 | 134,400.3 | 138,148.9 | 0.408 | 0.409 | 0 |
| corner_theta02_a05 | housing | 23 | 8,827.4 | draw_000 | 9,431.9 | draw_006 | 5,917.9 | 12,764.8 | 0.0263 | 0.0283 | 0 |
| corner_theta02_a05 | run | 23 | 185,885.2 | acvp | 187,113.6 | draw_000 | 183,719.4 | 189,026.8 | 0.559 | 0.56 | 0 |

## Shapley values of mean F_n (failed sample banks)

| row | player | networks | phi_min | phi_min_at | phi_max | phi_max_at | ci_lo | ci_hi | null_identity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta0_a1 | total | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 |
| main_theta0_a1 | ai_correlation | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta0_a1 | clearing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta0_a1 | firesale | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta0_a1 | housing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta0_a1 | run | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a1 | total | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 |
| main_theta02_a1 | ai_correlation | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a1 | clearing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a1 | firesale | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a1 | housing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a1 | run | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a05 | total | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 |
| main_theta02_a05 | ai_correlation | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a05 | clearing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a05 | firesale | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a05 | housing | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| main_theta02_a05 | run | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| corner_theta0_a1 | total | 23 | 18.0 | maxent | 19.0 | greedy | 18.0 | 19.0 | 0 |
| corner_theta0_a1 | ai_correlation | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 23 |
| corner_theta0_a1 | clearing | 23 | 0.0 | acvp | 0.5 | draw_000 | 0.0 | 0.5 | 2 |
| corner_theta0_a1 | firesale | 23 | 7.2 | acvp | 7.7 | draw_000 | 7.2 | 7.7 | 0 |
| corner_theta0_a1 | housing | 23 | 0.167 | draw_000 | 0.917 | draw_005 | 0.167 | 0.917 | 0 |
| corner_theta0_a1 | run | 23 | 10.2 | acvp | 10.7 | draw_000 | 10.2 | 10.7 | 0 |
| corner_theta02_a1 | total | 23 | 17.3 | acvp | 19.7 | draw_000 | 17.1 | 19.8 | 0 |
| corner_theta02_a1 | ai_correlation | 23 | 0.0318 | draw_002 | 0.0558 | draw_005 | -0.0506 | 0.143 | 0 |
| corner_theta02_a1 | clearing | 23 | 0.00633 | acvp | 0.816 | draw_000 | 0.00225 | 0.844 | 0 |
| corner_theta02_a1 | firesale | 23 | 6.9 | acvp | 7.7 | draw_000 | 6.8 | 7.8 | 0 |
| corner_theta02_a1 | housing | 23 | 0.506 | draw_003 | 0.606 | draw_001 | 0.362 | 0.755 | 0 |
| corner_theta02_a1 | run | 23 | 9.8 | acvp | 10.6 | draw_000 | 9.7 | 10.7 | 0 |
| corner_theta02_a05 | total | 23 | 20.0 | acvp | 21.8 | draw_000 | 19.8 | 21.8 | 0 |
| corner_theta02_a05 | ai_correlation | 23 | 0.0368 | draw_004 | 0.0513 | draw_005 | -0.0219 | 0.114 | 0 |
| corner_theta02_a05 | clearing | 23 | 0.0266 | acvp | 0.678 | draw_000 | 0.0168 | 0.714 | 0 |
| corner_theta02_a05 | firesale | 23 | 8.0 | acvp | 8.7 | draw_000 | 7.9 | 8.8 | 0 |
| corner_theta02_a05 | housing | 23 | 0.675 | draw_000 | 0.902 | draw_006 | 0.509 | 1.1 | 0 |
| corner_theta02_a05 | run | 23 | 11.0 | acvp | 11.7 | draw_000 | 10.9 | 11.8 | 0 |

## Coalition table (mean over seeds, min .. max over networks; CHF mn, F_n in banks)

| row | coalition | L_sys_min | L_sys_max | mtm_loss_max | L_deadweight_max | F_n_max |
| --- | --- | --- | --- | --- | --- | --- |
| main_theta0_a1 | none | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | firesale | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+firesale | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing+firesale | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing+housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing+run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | firesale+housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | firesale+run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing+firesale | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing+housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing+run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+firesale+housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+firesale+run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing+firesale+housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing+firesale+run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing+housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | firesale+housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing+firesale+housing | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing+firesale+run | 40,116.3 | 40,116.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing+housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+firesale+housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | clearing+firesale+housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta0_a1 | ai_correlation+clearing+firesale+housing+run | 44,384.3 | 44,384.3 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | none | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | firesale | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | housing | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | run | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+firesale | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+housing | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+run | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing+firesale | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing+housing | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing+run | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | firesale+housing | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | firesale+run | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | housing+run | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing+firesale | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing+housing | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing+run | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+firesale+housing | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+firesale+run | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+housing+run | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing+firesale+housing | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing+firesale+run | 40,052.2 | 40,052.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing+housing+run | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | firesale+housing+run | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing+firesale+housing | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing+firesale+run | 40,079.5 | 40,079.5 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing+housing+run | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+firesale+housing+run | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | clearing+firesale+housing+run | 44,311.8 | 44,311.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a1 | ai_correlation+clearing+firesale+housing+run | 44,345.0 | 44,345.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | none | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | firesale | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | housing | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | run | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+firesale | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+housing | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+run | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing+firesale | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing+housing | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing+run | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | firesale+housing | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | firesale+run | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | housing+run | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing+firesale | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing+housing | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing+run | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+firesale+housing | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+firesale+run | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+housing+run | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing+firesale+housing | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing+firesale+run | 40,153.0 | 40,153.0 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing+housing+run | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | firesale+housing+run | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing+firesale+housing | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing+firesale+run | 40,178.1 | 40,178.1 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing+housing+run | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+firesale+housing+run | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | clearing+firesale+housing+run | 44,433.2 | 44,433.2 | 0.0 | 0.0 | 0.0 |
| main_theta02_a05 | ai_correlation+clearing+firesale+housing+run | 44,463.8 | 44,463.8 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | none | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | clearing | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | firesale | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | run | 70,876.0 | 70,876.0 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | ai_correlation+clearing | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation+firesale | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation+housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation+run | 70,876.0 | 70,876.0 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | clearing+firesale | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | clearing+housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | clearing+run | 70,876.0 | 70,876.0 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | firesale+housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | firesale+run | 341,241.8 | 341,241.8 | 211,341.0 | 111,008.6 | 16.0 |
| corner_theta0_a1 | housing+run | 72,270.1 | 72,270.1 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | ai_correlation+clearing+firesale | 18,892.2 | 18,892.2 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation+clearing+housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation+clearing+run | 70,876.0 | 70,876.0 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | ai_correlation+firesale+housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation+firesale+run | 341,241.8 | 341,241.8 | 211,341.0 | 111,008.6 | 16.0 |
| corner_theta0_a1 | ai_correlation+housing+run | 72,270.1 | 72,270.1 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | clearing+firesale+housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | clearing+firesale+run | 341,241.8 | 349,134.1 | 211,588.4 | 118,653.5 | 19.0 |
| corner_theta0_a1 | clearing+housing+run | 72,270.1 | 72,270.1 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | firesale+housing+run | 347,038.2 | 347,038.2 | 211,588.9 | 115,163.0 | 18.0 |
| corner_theta0_a1 | ai_correlation+clearing+firesale+housing | 20,286.3 | 20,286.3 | 0.0 | 0.0 | 0.0 |
| corner_theta0_a1 | ai_correlation+clearing+firesale+run | 341,241.8 | 349,134.1 | 211,588.4 | 118,653.5 | 19.0 |
| corner_theta0_a1 | ai_correlation+clearing+housing+run | 72,270.1 | 72,270.1 | 0.0 | 51,983.8 | 3.0 |
| corner_theta0_a1 | ai_correlation+firesale+housing+run | 347,038.2 | 347,038.2 | 211,588.9 | 115,163.0 | 18.0 |
| corner_theta0_a1 | clearing+firesale+housing+run | 347,037.7 | 350,857.9 | 212,409.4 | 118,653.5 | 19.0 |
| corner_theta0_a1 | ai_correlation+clearing+firesale+housing+run | 347,037.7 | 350,857.9 | 212,409.4 | 118,653.5 | 19.0 |
| corner_theta02_a1 | none | 18,869.7 | 18,869.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation | 18,963.8 | 18,963.8 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | clearing | 18,869.7 | 18,869.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | firesale | 18,869.7 | 18,869.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | housing | 20,257.1 | 20,257.1 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | run | 66,847.5 | 66,847.5 | 0.0 | 47,977.9 | 2.9 |
| corner_theta02_a1 | ai_correlation+clearing | 18,963.8 | 18,963.8 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation+firesale | 18,963.8 | 18,963.8 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation+housing | 20,370.7 | 20,370.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation+run | 67,943.1 | 67,943.1 | 0.0 | 48,979.4 | 2.9 |
| corner_theta02_a1 | clearing+firesale | 18,869.7 | 18,869.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | clearing+housing | 20,257.1 | 20,257.1 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | clearing+run | 66,847.5 | 66,847.5 | 0.0 | 47,977.9 | 2.9 |
| corner_theta02_a1 | firesale+housing | 20,257.1 | 20,257.1 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | firesale+run | 318,354.2 | 318,354.2 | 195,510.1 | 103,974.5 | 15.4 |
| corner_theta02_a1 | housing+run | 72,241.0 | 72,241.0 | 0.0 | 51,983.8 | 3.0 |
| corner_theta02_a1 | ai_correlation+clearing+firesale | 18,963.8 | 18,963.8 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation+clearing+housing | 20,370.7 | 20,370.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation+clearing+run | 67,943.1 | 67,943.1 | 0.0 | 48,979.4 | 2.9 |
| corner_theta02_a1 | ai_correlation+firesale+housing | 20,370.7 | 20,370.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation+firesale+run | 326,811.1 | 326,811.1 | 200,931.5 | 106,915.8 | 15.8 |
| corner_theta02_a1 | ai_correlation+housing+run | 72,354.6 | 72,354.6 | 0.0 | 51,983.8 | 3.0 |
| corner_theta02_a1 | clearing+firesale+housing | 20,257.1 | 20,257.1 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | clearing+firesale+run | 318,358.9 | 324,449.9 | 195,772.4 | 109,807.8 | 17.9 |
| corner_theta02_a1 | clearing+housing+run | 72,241.0 | 72,241.0 | 0.0 | 51,983.8 | 3.0 |
| corner_theta02_a1 | firesale+housing+run | 345,606.6 | 345,606.6 | 211,907.7 | 113,441.7 | 17.2 |
| corner_theta02_a1 | ai_correlation+clearing+firesale+housing | 20,370.7 | 20,370.7 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a1 | ai_correlation+clearing+firesale+run | 326,813.5 | 332,927.6 | 201,202.7 | 112,761.1 | 18.3 |
| corner_theta02_a1 | ai_correlation+clearing+housing+run | 72,354.6 | 72,354.6 | 0.0 | 51,983.8 | 3.0 |
| corner_theta02_a1 | ai_correlation+firesale+housing+run | 345,821.3 | 345,821.3 | 211,812.1 | 113,638.4 | 17.2 |
| corner_theta02_a1 | clearing+firesale+housing+run | 345,613.6 | 351,408.6 | 212,203.2 | 118,948.3 | 19.7 |
| corner_theta02_a1 | ai_correlation+clearing+firesale+housing+run | 345,833.0 | 351,484.1 | 212,117.4 | 118,996.0 | 19.7 |
| corner_theta02_a05 | none | 19,388.0 | 19,388.0 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation | 19,473.4 | 19,473.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | clearing | 19,388.0 | 19,388.0 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | firesale | 19,388.0 | 19,388.0 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | housing | 20,862.4 | 20,862.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | run | 67,365.8 | 67,365.8 | 0.0 | 47,977.9 | 2.9 |
| corner_theta02_a05 | ai_correlation+clearing | 19,473.4 | 19,473.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation+firesale | 19,473.4 | 19,473.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation+housing | 20,965.9 | 20,965.9 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation+run | 68,452.7 | 68,452.7 | 0.0 | 48,979.4 | 2.9 |
| corner_theta02_a05 | clearing+firesale | 19,388.0 | 19,388.0 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | clearing+housing | 20,862.4 | 20,862.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | clearing+run | 67,365.8 | 67,365.8 | 0.0 | 47,977.9 | 2.9 |
| corner_theta02_a05 | firesale+housing | 20,862.4 | 20,862.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | firesale+run | 321,648.5 | 321,648.5 | 195,963.5 | 106,297.0 | 17.1 |
| corner_theta02_a05 | housing+run | 72,885.9 | 72,885.9 | 0.0 | 52,023.4 | 3.0 |
| corner_theta02_a05 | ai_correlation+clearing+firesale | 19,473.4 | 19,473.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation+clearing+housing | 20,965.9 | 20,965.9 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation+clearing+run | 68,452.7 | 68,452.7 | 0.0 | 48,979.4 | 2.9 |
| corner_theta02_a05 | ai_correlation+firesale+housing | 20,965.9 | 20,965.9 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation+firesale+run | 330,212.5 | 330,212.5 | 201,461.1 | 109,278.1 | 17.6 |
| corner_theta02_a05 | ai_correlation+housing+run | 72,989.3 | 72,989.3 | 0.0 | 52,023.4 | 3.0 |
| corner_theta02_a05 | clearing+firesale+housing | 20,862.4 | 20,862.4 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | clearing+firesale+run | 321,675.3 | 326,675.3 | 196,286.0 | 111,001.3 | 19.6 |
| corner_theta02_a05 | clearing+housing+run | 72,885.9 | 72,885.9 | 0.0 | 52,023.4 | 3.0 |
| corner_theta02_a05 | firesale+housing+run | 350,864.9 | 350,864.9 | 212,401.2 | 117,601.2 | 19.8 |
| corner_theta02_a05 | ai_correlation+clearing+firesale+housing | 20,965.9 | 20,965.9 | 0.0 | 0.0 | 0.0 |
| corner_theta02_a05 | ai_correlation+clearing+firesale+run | 330,244.0 | 335,166.6 | 201,769.6 | 113,923.6 | 20.0 |
| corner_theta02_a05 | ai_correlation+clearing+housing+run | 72,989.3 | 72,989.3 | 0.0 | 52,023.4 | 3.0 |
| corner_theta02_a05 | ai_correlation+firesale+housing+run | 351,101.8 | 351,101.8 | 212,415.7 | 117,720.2 | 19.9 |
| corner_theta02_a05 | clearing+firesale+housing+run | 350,941.2 | 354,300.3 | 212,643.0 | 120,794.9 | 21.7 |
| corner_theta02_a05 | ai_correlation+clearing+firesale+housing+run | 351,175.6 | 354,413.9 | 212,631.1 | 120,816.9 | 21.8 |

Per-network lines: `summary.csv`, `coalitions.csv`; all components: `coalition_band.csv`. Settings and hashes:
`manifest.json`.
