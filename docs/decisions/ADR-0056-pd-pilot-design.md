# ADR-0056 Exploratory pilot of the PD-bias channel (`pd_pilot_v1`): grid, rows, third theta, seeds, outputs, statements in advance
Date: 2026-10-06. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Committed and pushed **before** the pilot runs; no pilot output informed any point. Exploratory: pilot seeds, never a P2
decision, a confirmatory claim or a pre-registration input (ADR-0052 pt 14).

## Decision
1. **Model = base.yaml** (main failure rule `regulatory_minimum`, ADR-0051 pt 1; ADR-0038 / ADR-0039 / ADR-0044 /
   ADR-0053 values; PD-bias channel main specification, ADR-0054) with the settings every pilot uses: n_banks 10
   (verified 2025 table, G43), AI-signal channel off (tau_AI has no source, G83), the pilot band (maxent, ACvP, greedy,
   20 ensemble draws; network seed 1000000 as `pilot_v1`). Scenario: `combined` (the base scenario of
   `docs/06_PRODUCTS.md` section 7; sourced funding shock, ADR-0044). Technology set A of ADR-0045 pt 8 (base.yaml):
   accuracy_gain 0.3, rho_A 0.8, beta_spread 0.1, assignment `by_size`. The `rate` scenario of the STATUS estimate is
   not run (Suat's task names the combined scenario only).
2. **Sweep in every row:** alpha {0, 0.2, 0.4, 0.6, 0.8, 1.0} (0 to 10 adopters of 10) x providers {1, 2, 3} x theta.
   alpha = 0 is run for every provider count because the provider count sets the shape of the 2.1 draw Bbar, which
   precedes Btilde (ADR-0033 pt 4): the paired alpha = 0 reference of a cell has the same provider count.
3. **theta {0, 0.037, 0.2}.** 0 and 0.2 are the primary values (ADR-0017 pt 4). The third value is the Rajan, Seru &
   Vig reading R-a root at q = 0.999 and sigma_H, 0.03704 (ADR-0055 C1), rounded to 0.037. Why this point of
   Theta_RSV = [0.0370, 0.3447]: q = 0.999 is the project's severity convention (the base combined scenario sits at
   the 99.9% factor quantile, ADR-0038 pt 14), so the moment and the scenario use one convention; it is also the
   smallest root, i.e. the least amplifying reading of the evidence (every root is a mild upper bound, ADR-0053 pt 4).
   The interval's other end (0.3447, a one-standard-deviation reading) is above the primary 0.2 and is not run.
4. **Rows (variants), one change each against `main`:** `main` (reported_data, reported trigger, no capital
   response); `off_check` (channel off, theta 0.2 only: the stated identity, pt 9.1); `trigger_true` (ADR-0052 pt 7
   row); `reference_none`, `reference_partial` (0.36), `reference_constant` (ADR-0052 pt 6 anchoring with the
   ADR-0053 pt 6 capital rows). Reference rows run with both floors null because the SA-BIZ weights are not read
   (G127, ADR-0054 pt 4) and are labelled upper bounds of the capital released by a lower model RWA.
   `reference_none` separates the anchoring from the capital response. Not run: level-link rows, systematic shift
   rows, `irb_source` rows, provisions (every bank `incurred`, G127) and limits (G122): later tasks.
5. **Seeds:** 50 per cell from the new registered block `pd_pilot_v1` (role exploratory, 4,000,000-4,000,049,
   `experiments/seed_registry.yaml`); 288 cells x 50 seeds x 23 networks = 331,200 runs (about 17 ms per run measured
   on the 2025 state in the cloud container; about 25 minutes on 4 workers).
6. **Outputs** (`python -m financeos.experiments pd-pilot report`, `docs/results/pd_pilot_v1/`): the Q1 table (RG,
   RG share, TS^rep / TS^true at t = 0 and T, HS mean / p95 / p99, CR) and detection table (F_n, F_n_true, HF,
   never-reported share, mean lag, adopter / in-house RG) of the main row per theta x providers x alpha with PC;
   the Q2 PC* table by the ADR-0052 pt 14 rule (paired contrast vs alpha = 0 with the same providers, theta and row;
   lower 95% bootstrap bound > 0 in >= 80% of the ensemble draws; 999 resamples, seed 4000000) for X in {p99 HS,
   E[TS^true(T)] (main), E[L_sys] (trigger_true, constant_ratio, partial_ratio, reference_none)}, with every contrast
   in `q2_contrasts.csv`; the rows' paired loss effects against `main`; figures Q1 (p99 HS vs PC) and Q2 (contrasts vs
   PC). Band = extremes over networks with extreme CI bounds (ADR-0041). Raw arrays stay in `results/` (git-ignored);
   the manifest records git, config sha256, seeds, network digests, data hashes.
7. **Q3** is the output floor only (Suat's task) and is **not computable** in this pilot: under `reported_data` the
   floor cannot move any output (the data contain it, ADR-0054 pt 4); under `reference_data` it needs the SA-BIZ
   weights (G127). The report says so; no number is produced for it.
8. **G52.** IRB banks are ranks 2, 3 and 7 by total assets, so with `by_size` the adopters hold 0, 1, 2, 2, 3, 3 of them
   at alpha 0, 0.2, ..., 1 and the in-house group 3, 2, 1, 1, 0, 0: adopter / in-house aggregates are suppressed where
   1 or 2 IRB banks stand behind them (`metrics.outcomes.suppressed_outcomes`); system aggregates have 3. No bank
   label in any output.
9. **Stated in advance** (checked by the report on the raw arrays):
   1. Main row vs channel off: every existing outcome bit for bit equal (ADR-0052 pt 7, tested).
   2. theta = 0: every row equals the main row bit for bit and RG, HS, HF, dE are exactly 0 (ADR-0054, tested).
   3. RG does not depend on the network (a t = 0 quantity).
   4. alpha = 0, theta > 0: the mean RG of a cell is expected negative (the symmetric law overstates PDs on average,
      ADR-0052 Computation reading 2); with adoption the dispersion of RG grows with concentration (one shared draw
      per provider), the mean need not.
   5. Expected, not guaranteed: HS and TS^true(T) stay 0 in almost every run at theta <= 0.2. The three IRB banks
      report equity / RWA of 0.203-0.244 against the 8% minimum, so a true breach needs a true RWA of about 2.5 times
      the reported one before scenario losses. Hence PC* for
      p99 HS and E[TS^true(T)] is expected to be "none" at theta <= 0.2, which would say that, with this sample and
      calibration, the channel's hidden shortfall does not reach the minimum in the combined scenario: a statement
      about the sample (3 IRB banks, all well capitalised), not about shared models in general.
   6. trigger_true: L_sys differs from main only in runs where a bank sits between the two minima; expected rare for
      the same reason. Reference rows: on average RWA^rep rises (overstated PDs), so `constant_ratio` adds equity on
      average (less amplifying); in the tail of a shared draw the adopters' equity falls together.
   7. Q3: no output (pt 7).

## Why
The grid answers Q1 and an exploratory Q2 with the sample that exists (3 IRB banks); the third theta uses the same
severity convention as the scenario and is the least amplifying evidence point; every row changes one thing against
the main specification, so each loss effect is attributable; statements in advance are written down so that the
report can be read against them, whatever it shows.

## Consequences
- `experiments/configs/pd_pilot_v1.yaml`, seed block `pd_pilot_v1`, `make pd-pilot`; outputs in
  `docs/results/pd_pilot_v1/`. Results are reported in STATUS with these statements next to them.
