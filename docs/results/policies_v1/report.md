# policies_v1: policy contrasts (exploratory, ADR-0097)

**Exploratory, never a P3 decision.** P3 is not tested here: these rows have no P2 region (equilibrium_v1: the private equilibrium is alpha 1 and the planner's W falls with adoption, so EXT = 0), so this measures what each policy costs where there is no wedge. Seeds
9400000..9400199 (registered block `policies_v1`), 30 sample banks.
rho_A and theta are latent mechanism parameters, not measurements of Swiss banks. Policy levels are unsourced
sweeps (G164): `cap_0.25` = adoption_cap(max_provider_share 0.25); `cap_0.50` = adoption_cap(max_provider_share 0.5); `cap_0.75` = adoption_cap(max_provider_share 0.75); `split_0.10` = fallback_model(crosscheck_share 0.1, disagreement_threshold 0.0); `split_0.25` = fallback_model(crosscheck_share 0.25, disagreement_threshold 0.0); `split_0.50` = fallback_model(crosscheck_share 0.5, disagreement_threshold 0.0). The fallback is a within-bank book split, not a two-model approval rule (G161); the
override equals the split and is not run separately (G162). Aggregates only (G52).

How to read: `change` = mean over seeds of (policy minus `policy: none`) on the same seeds and network;
`ci_lo` / `ci_hi`: lowest / highest 95% paired percentile-bootstrap bound over networks; `ci_above_zero` /
`ci_below_zero`: networks whose CI lies entirely above / below zero; `reference_*`: the no-policy value;
`adopters`, `count_share` / `asset_share`: realised number and share of sample banks on the shared model
(count / t = 0 assets) under the policy (the cap stops adoption at the first bank that would breach it,
spec 2.3). Band = extremes over networks with the networks at the ends (spec 8.1). The direct credit loss
books mortgage losses at the house-price-dependent LGD (spec 6.1 step a), so the "accuracy cost" carries the
housing feedback on credit losses. ES_0.95 is reported as a descriptive difference; its percentile-bootstrap
CI over 200 seeds rests on 10 tail seeds and is not a test.

## Checks (computed from the outputs)

- `main_theta02_a1` / `cap_0.25`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `main_theta02_a1` / `cap_0.50`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `main_theta02_a1` / `cap_0.75`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `main_theta02_a1` / `split_0.10`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `main_theta02_a1` / `split_0.25`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `main_theta02_a1` / `split_0.50`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `corner_theta02_a1` / `cap_0.25`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `corner_theta02_a1` / `cap_0.50`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `corner_theta02_a1` / `cap_0.75`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `corner_theta02_a1` / `split_0.10`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `corner_theta02_a1` / `split_0.25`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `corner_theta02_a1` / `split_0.50`: E[L_sys] lower on 0 of 23 networks, higher on 23 of 23 (share rule 80%: raises).
- `main_theta02_a1`: no sample bank fails with or without any policy on any network; the change in L_sys equals the change in direct credit loss (largest difference 7.1e-12 CHF mn).
- `main_theta02_a1`: direct-loss change of the book split divided by s is the same for every s (largest relative spread 7.9e-15): linear in s by construction (spec 2.3).
- `corner_theta02_a1`: direct-loss change of the book split divided by s is the same for every s (largest relative spread 5.4e-16): linear in s by construction (spec 2.3).
- The largest sample bank holds 26.8% of sample-bank assets, so cap 0.25 admits no bank under by-size order (adoption stops at the first bank that would breach the cap): it equals alpha 0.

## Change in mean systemic loss L_sys (CHF mn)

| row | level | adopters | count_share | asset_share | networks | change_min | change_min_at | change_max | change_max_at | ci_lo | ci_hi | ci_above_zero | ci_below_zero | reference_min | reference_max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 1,032.2 |  | 1,032.2 |  | 975.5 | 1,086.6 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 541.9 |  | 541.9 |  | 512.4 | 571.0 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 292.5 |  | 292.5 |  | 276.1 | 308.3 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 103.2 |  | 103.2 |  | 97.5 | 108.7 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 258.0 |  | 258.0 |  | 243.9 | 271.6 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 516.1 |  | 516.1 |  | 487.7 | 543.3 | 23 | 0 | 44,284.3 | 44,284.3 |
| corner_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 8,341.7 | draw_000 | 14,092.1 | greedy | 7,908.8 | 15,288.9 | 23 | 0 | 345,379.5 | 351,190.4 |
| corner_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 5,871.0 | draw_000 | 10,673.1 | draw_003 | 5,528.8 | 11,231.2 | 23 | 0 | 345,379.5 | 351,190.4 |
| corner_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 4,670.5 | draw_000 | 9,427.8 | draw_003 | 4,391.5 | 9,939.0 | 23 | 0 | 345,379.5 | 351,190.4 |
| corner_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 740.2 | draw_000 | 1,979.3 | draw_004 | 667.5 | 2,283.3 | 23 | 0 | 345,379.5 | 351,190.4 |
| corner_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 2,012.6 | draw_000 | 4,726.6 | draw_005 | 1,880.5 | 5,170.5 | 23 | 0 | 345,379.5 | 351,190.4 |
| corner_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 4,392.9 | draw_000 | 7,748.3 | draw_005 | 4,162.2 | 8,301.4 | 23 | 0 | 345,379.5 | 351,190.4 |
## Change in ES_0.95 of L_sys, the mean of the worst 5% of seeds (CHF mn)

| row | level | adopters | count_share | asset_share | networks | change_min | change_min_at | change_max | change_max_at | ci_lo | ci_hi | ci_above_zero | ci_below_zero | reference_min | reference_max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 396.4 |  | 396.4 |  | 176.6 | 681.1 | 23 | 0 | 45,337.9 | 45,337.9 |
| main_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 30.8 |  | 30.8 |  | -97.9 | 206.9 | 0 | 0 | 45,337.9 | 45,337.9 |
| main_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | -1.1 |  | -1.1 |  | -70.8 | 94.2 | 0 | 0 | 45,337.9 | 45,337.9 |
| main_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 6.1 |  | 6.1 |  | -21.0 | 40.3 | 0 | 0 | 45,337.9 | 45,337.9 |
| main_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 18.9 |  | 18.9 |  | -51.1 | 106.7 | 0 | 0 | 45,337.9 | 45,337.9 |
| main_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 61.2 |  | 61.2 |  | -87.5 | 232.7 | 0 | 0 | 45,337.9 | 45,337.9 |
| corner_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 4,956.9 | draw_000 | 28,576.7 | greedy | 2,377.0 | 40,202.9 | 23 | 0 | 356,425.3 | 358,450.3 |
| corner_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 2,229.0 | draw_000 | 4,246.1 | draw_002 | -286.9 | 7,831.6 | 18 | 0 | 356,425.3 | 358,450.3 |
| corner_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 1,228.6 | draw_004 | 3,444.7 | draw_002 | -650.2 | 6,657.7 | 3 | 0 | 356,425.3 | 358,450.3 |
| corner_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | -179.0 | draw_004 | 511.1 | draw_002 | -916.0 | 1,519.1 | 5 | 0 | 356,425.3 | 358,450.3 |
| corner_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 313.6 | draw_004 | 1,089.8 | draw_012 | -887.5 | 2,443.3 | 2 | 0 | 356,425.3 | 358,450.3 |
| corner_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 1,233.8 | draw_009 | 3,097.8 | acvp | -440.9 | 5,541.5 | 14 | 0 | 356,425.3 | 358,450.3 |
## Change in mean failed sample banks F_n

| row | level | adopters | count_share | asset_share | networks | change_min | change_min_at | change_max | change_max_at | ci_lo | ci_hi | ci_above_zero | ci_below_zero | reference_min | reference_max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| corner_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 2.4 | draw_000 | 4.1 | draw_002 | 2.2 | 4.4 | 23 | 0 | 17.1 | 19.6 |
| corner_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 2.4 | draw_000 | 4.1 | draw_002 | 2.2 | 4.4 | 23 | 0 | 17.1 | 19.6 |
| corner_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 2.3 | draw_000 | 4.0 | draw_002 | 2.2 | 4.2 | 23 | 0 | 17.1 | 19.6 |
| corner_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 0.195 | draw_000 | 0.525 | draw_008 | 0.135 | 0.615 | 23 | 0 | 17.1 | 19.6 |
| corner_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 0.405 | draw_006 | 1.3 | draw_005 | 0.325 | 1.5 | 23 | 0 | 17.1 | 19.6 |
| corner_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 1.2 | draw_006 | 2.1 | draw_008 | 1.1 | 2.2 | 23 | 0 | 17.1 | 19.6 |
## Accuracy cost: change in mean direct credit loss (CHF mn)

| row | level | adopters | count_share | asset_share | networks | change_min | change_min_at | change_max | change_max_at | ci_lo | ci_hi | ci_above_zero | ci_below_zero | reference_min | reference_max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 1,032.2 |  | 1,032.2 |  | 975.5 | 1,086.6 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 541.9 |  | 541.9 |  | 512.4 | 571.0 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 292.5 |  | 292.5 |  | 276.1 | 308.3 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 103.2 |  | 103.2 |  | 97.5 | 108.7 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 258.0 |  | 258.0 |  | 243.9 | 271.6 | 23 | 0 | 44,284.3 | 44,284.3 |
| main_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 516.1 |  | 516.1 |  | 487.7 | 543.3 | 23 | 0 | 44,284.3 | 44,284.3 |
| corner_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 5,085.2 |  | 5,085.2 |  | 4,842.8 | 5,321.8 | 23 | 0 | 20,172.9 | 20,172.9 |
| corner_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 2,614.5 |  | 2,614.5 |  | 2,491.0 | 2,734.4 | 23 | 0 | 20,172.9 | 20,172.9 |
| corner_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 1,384.1 |  | 1,384.1 |  | 1,315.7 | 1,449.1 | 23 | 0 | 20,172.9 | 20,172.9 |
| corner_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 508.5 |  | 508.5 |  | 484.3 | 532.2 | 23 | 0 | 20,172.9 | 20,172.9 |
| corner_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 1,271.3 |  | 1,271.3 |  | 1,210.7 | 1,330.5 | 23 | 0 | 20,172.9 | 20,172.9 |
| corner_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 2,542.6 |  | 2,542.6 |  | 2,421.4 | 2,660.9 | 23 | 0 | 20,172.9 | 20,172.9 |
## Credit-supply cost: change in mean dCredit (decimal share of new-lending capacity, -0.01 = one point less; spec 7)

| row | level | adopters | count_share | asset_share | networks | change_min | change_min_at | change_max | change_max_at | ci_lo | ci_hi | ci_above_zero | ci_below_zero | reference_min | reference_max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| main_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | 0.0 |  | 0.0 |  | 0.0 | 0.0 | 0 | 0 | 0.0 | 0.0 |
| corner_theta02_a1 | cap_0.25 | 0 | 0.0 | 0.0 | 23 | -0.0147 | draw_001 | -0.0109 | draw_000 | -0.0164 | -0.00914 | 0 | 23 | -0.294 | -0.29 |
| corner_theta02_a1 | cap_0.50 | 2 | 0.0667 | 0.441 | 23 | -0.0147 | draw_001 | -0.0109 | draw_000 | -0.0164 | -0.00914 | 0 | 23 | -0.294 | -0.29 |
| corner_theta02_a1 | cap_0.75 | 8 | 0.267 | 0.738 | 23 | -0.0099 | draw_001 | -0.00597 | draw_000 | -0.0106 | -0.0053 | 0 | 23 | -0.294 | -0.29 |
| corner_theta02_a1 | split_0.10 | 30 | 1.0 | 1.0 | 23 | -0.000589 | draw_001 | -6.27e-05 | greedy | -0.000715 | -4.85e-07 | 0 | 23 | -0.294 | -0.29 |
| corner_theta02_a1 | split_0.25 | 30 | 1.0 | 1.0 | 23 | -0.00174 | draw_001 | -0.00045 | draw_000 | -0.00195 | -0.000304 | 0 | 23 | -0.294 | -0.29 |
| corner_theta02_a1 | split_0.50 | 30 | 1.0 | 1.0 | 23 | -0.00441 | draw_001 | -0.00189 | draw_000 | -0.00505 | -0.00115 | 0 | 23 | -0.294 | -0.29 |

Per-network lines: `summary.csv`. Settings and hashes: `manifest.json`.
