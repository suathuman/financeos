# ADR-0050 Stress pilot `pilot_v2`, rq2 theta and the G114 label (implements ADR-0048 pts 3-5)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Implements ADR-0048 pt 3 (stress-tier rule, **unchanged here**), pt 4 (rq2 grid) and pt 5 (G114 label). Values:
ADR-0038 rows, derived by `scripts/calibrate_parameters.py` (`stress_rows`, tested in
`tests/test_parameter_mapping.py`). Code: `financeos.config.experiment` (`stress_rows:` section),
`financeos.experiments.stress`, `python -m financeos.experiments run experiments/configs/pilot_v2.yaml`.
**Design written and committed before `pilot_v2` ran.** No choice below looks at a gap W(1) - W(alpha); no run
with alpha != 0 exists in `pilot_v2`.

## Context
ADR-0048 pt 3 fixes the rule: alpha = 0 only, the base technology (gain 0.3, rho_A 0.8, theta 0.2, beta_spread
0.1), credit shocks rate / housing / combined, the product of five ADR-0038 rows, c_dw 0.10, 50 seeds in a new
registered pilot block, the pilot band; for each shock type the row vector with the fewest non-base rows whose
share of runs with at least one solvency failure (median over the ensemble draws) lies in [0.10, 0.90]; ties to
the lexicographically smallest row-index vector in the order severity, approval, depth, run-off, trigger; if
none qualifies, no stress cell and the most severe corner's share is printed. Open for code: the numbers of each
row, how the rows enter a config, how alpha = 0 is guaranteed, what "share" and "median" are exactly, the order
of the levels, the outputs, and the label.

## Decision
1. **Row values (ADR-0038; derived values computed by `calibrate_parameters.stress_rows`).** Levels are listed
   from the base (index 0) to the most severe:
   - severity (pt 14): q = 0.999 (base) and 0.9999; macro_per_bp = Phi^-1(q) / 2 / 200 and
     macro_per_housing_drop = Phi^-1(q) / 2 / 0.15, both segments: q 0.9999 -> 0.009297541214 per bp and
     12.39672162 (combined scenario at M = 3.7190).
   - approval share (pt 12): 0.97 (base), 0.75, 0.5, both segments; the default thresholds d stay at their
     base values (pt 13: d is a property of the borrower population).
   - fire-sale depth (pt 3): 345,808.5619 (base, CFS rule) and the illiquid row 1000 / -ln 0.96 =
     24,496.59826 CHF mn (ADR-0038 prints it rounded as 24,497; the exact mapping is used).
   - deposit run-off (pt 5): 30-day r = 10% (base), 20%, 40%; omega = 1 - (1 - r)^(7/30) = 0.02428439204,
     0.05073457339, 0.112363215 per weekly step.
   - run trigger tau_run (pt 6): 0.08 (base), 0.105, 0.128 of RWA. A higher trigger starts runs at a higher
     capital ratio, so it is the more severe level.
   The "most severe corner" is the last level of every dimension. 2 x 3 x 2 x 3 x 3 = 108 row vectors x 3 shock
   types = 324 cells. c_dw = 0.10 (base) everywhere.
2. **Config (`experiments/configs/pilot_v2.yaml`).** It extends `base.yaml` (not `pilot_grid.yaml`, whose alpha
   grid would be inherited by the merge) and restates the main pilot model of ADR-0045 pt 1: n_banks 10, AI-signal
   channel off, housing on, ensemble band with 20 draws; technology gain 0.3, rho_A 0.8, theta 0.2, beta_spread
   0.1; `adoption.alpha: 0.0`; grid `shock.type: [rate, housing, combined]`; seeds 50. A new `stress_rows:`
   section lists each dimension's levels as {label, set: {key: value}}; a level may set several keys (both
   segments). The loader checks every key, that all levels of a dimension set the same keys, that no key is set
   twice (by two dimensions or by the grid), and that level 0 of every dimension equals the model's own values
   (the base vector is the model as configured). Cells = grid x rows (last dimension fastest); a cell's
   parameters in the tables are the grid values and the level labels.
3. **Seeds and band.** New registry block `pilot_v2` (role pilot, 3,000,000-3,000,049): disjoint from every
   block, so these seeds are refused in the confirmatory run. Network seed 1,000,000 (the pilot band of
   `pilot_v1`), bootstrap B = 999 (seed 3,000,000) for the summaries, MC applicants as `pilot_v1`.
4. **alpha = 0 only, enforced.** `stress.check_alpha_zero` refuses a stress-row config with alpha in the grid, a
   row that sets `adoption.alpha`, or any cell whose config has alpha != 0; the CLI calls it before anything
   runs. The stress path never calls `metrics.inference` and computes no difference between alphas (tested: the
   run passes with every inference function replaced by one that raises, and a config with alpha 0.5 is refused).
5. **Measure.** Per cell and network: solvency-failure share = share of the 50 seeds with F_solvency >= 1
   (sample banks failing by solvency, any step; spec 4.2). Liquidity failures are not counted (ADR-0048 pt 5);
   the any-failure and liquidity-failure shares are reported next to it. Per cell: median over the 20 ensemble
   draws (`np.median`, the mean of the 10th and 11th values), min and max over the draws, the three benchmarks'
   shares. In band = 0.10 <= median <= 0.90 (closed).
6. **Selection (the ADR-0048 pt 3 rule, implemented literally).** Per credit shock type: among in-band row
   vectors, sort by (number of dimensions not at level 0, row-index vector in the order severity, approval,
   depth, run-off, trigger) ascending and take the first. If none is in band: "no stress cell", with the corner's
   median, min and max printed.
7. **Outputs.** `results/pilot_v2/`: the runner tables (cells, summary, per_network; contrasts empty), `stress_
   shares.csv` (cell x network), `stress_map.csv` (cell: medians, band flag, number of non-base rows, index vector),
   `stress_selection.csv`, the figure `figures/stress_solvency_share_map.png` (per shock type a 12 x 9 grid of the
   median share, (severity, approval, depth) x (run-off, trigger), in-band cells and the selected cell marked) with
   its data CSV, `report.md` (rule verbatim, selection, map tables, failure counts, runtime), manifest. Archived
   to `docs/results/pilot_v2/`; `runs.npz` not in git.
8. **G114 label (ADR-0048 pt 5).** Every row of every runner table gets a `caveats` column; for liquidity and
   combined cells it reads "funding_drop unsourced (G114)". The same text is in every stress table row of a
   combined cell, in the panel titles of liquidity / combined figures, in the reports' headers, and in the size
   re-check's combined rows (ADR-0049). The archived `pilot_v1`, `pilot_v1_ai_unsourced` and `g99_size_v1`
   outputs predate the label; a `CAVEATS.md` next to them states it (outside their manifests, which stay valid).
9. **rq2 grid (ADR-0048 pt 4).** `rq2_confirmatory.yaml` gets `theta: [0.0, 0.2]` in the grid (200 seeds as
   before). The primary cells become `variants:` with 1,000 seeds (ADR-0048 pt 1): `primary_base_tier` (base
   technology, theta 0.2, beta_spread 0.1, shocks rate / housing / combined, the 11 alphas) and one
   `primary_stress_<shock>` per shock type with a selected row vector (its row values as overrides). beta_spread
   sensitivity (not crossed with the grid): `sensitivity_beta_spread_<tier>` variants with beta_spread {0, 0.2}
   on the same cells and seeds (1,000, the same precision as the test they qualify). No `experiment:` section
   (added at the freeze). Every variant is a proposal for Suat's freeze, labelled so in the file.
10. **Runtime extrapolation.** `extrapolate` gains targets for variants and `--out`; it uses the per-shock
    seconds per run of `pilot_v1` (base calibration, `docs/results/pilot_v1`), and the report states the ratio
    of `pilot_v2`'s measured seconds per run in the selected stress cells to `pilot_v1`'s for the same shock.
    Written to `results/rq2_runtime_v2/` (archived).

11. **Added after the first `pilot_v2` run (presentation only; the selection and its result are unchanged).**
    (a) The approval-share levels are not ordered by severity: a lower share makes the rank rule approve only the
    applicants with the lowest estimates (ADR-0038 pt 12), and in the run failures fall as the share falls. The
    "corner" of pt 1 (last level of every dimension) is therefore printed as defined, and the report adds, per
    shock type, the highest median share and its row vector(s). (b) The report adds a responsiveness table: the
    number of cells whose solvency-failure share is 0 or 1 on every network (failing in all or none of the seeds,
    so not responding to the credit draws). (c) The colour bar of the map no longer covers the last column. The
    run was repeated with the same config and seeds (`--force`); its runs are the same computation.

## Why
The stress-tier rule is ADR-0048's; this ADR only fixes its arithmetic and plumbing, each choice either forced by
the rule's text or the conservative one (exact mapped values, closed band, medians over draws only, benchmarks
reported). Enforcing alpha = 0 in code makes "the rule cannot see a gap" checkable rather than promised.

## Result (run `pilot_v2`, git c8c0589 for the first run, b6f13cc for the archived repeat; numbers copied from
`docs/results/pilot_v2/report.md`)
324 cells, 372,600 runs, alpha = 0 in every run; the repeat with the pt 11 report reproduces every raw outcome array
of the first run bit for bit.
- **No row vector qualifies for any shock type: the stress tier is empty.** rate: no failure of any kind in any of
  the 124,200 runs, every median 0. housing: median 0 in 107 of 108 row vectors and 1 in one (severity 99.99%,
  approval 0.97, illiquid depth, run-off 40%, trigger 0.128). combined (funding_drop unsourced, G114): median 0 in 50
  row vectors, 1 in 57, and 0.92 in one (99.99%, approval 0.75, base depth, run-off 40%, trigger 0.128), just above
  the band. The last-level corner (1,2,1,2,2) has median 0 for rate and housing and 1 for combined.
- **Failures do not respond to the credit draws** at these rows: in 108 / 108 (rate), 108 / 108 (housing) and 107 /
  108 (combined) cells the solvency-failure share is 0 or 1 on every network (all or none of the 50 seeds fail).
  Every combined run with a solvency failure also has liquidity failures, and its first failure is at step 1;
  every illiquid-depth combined row vector has median 1 (54 of the 57), every base-depth one 0 except four cells at
  run-off 40% with trigger 0.105 or 0.128 (three at 1, one at 0.92). So in combined the funding shock, through runs
  and the fire sale, appears to decide the failures: solvency failures are counted, but they come with the
  unsourced funding shock (G114).
- Lower approval shares lower failures (housing fails only at 0.97; combined at base depth only at 0.97 and 0.75),
  as stated in pt 11.
- Interpretation (not tested here): with the fixed scenario (macro_sd = 0, ADR-0032 pt 4) and large-pool loss rates,
  seed-to-seed variation of credit losses at alpha = 0 is small, so a cell fails in all or none of the seeds and a
  share in [0.10, 0.90] can only occur at a knife edge. The rule is not changed after its result (ADR-0048 pt 3);
  the consequence for the freeze is G116 (Suat decides).
- Cost: 9.4 ms (rate), 10.2 ms (housing), 21.9 ms (combined) per run on the cloud container, against 9.4, 9.1 and 9.7
  ms in `pilot_v1`; the rq2 extrapolation (`docs/results/rq2_runtime_v2/`) uses the `pilot_v1` rates and has no
  stress variant.

## Consequences
G112 closes when `pilot_v2` has run (whatever it selects). The selected cells enter the pre-registration draft's
"Proposed for freeze" section and `rq2_confirmatory.yaml` variants; the freeze stays Suat's decision.
