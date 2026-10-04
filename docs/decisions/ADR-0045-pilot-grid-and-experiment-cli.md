# ADR-0045 Pilot grid, seed registry and experiment CLI (closes G73, G82 for the pilot)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` section 12 ("Experiment section" added). Code: `financeos.experiments`.
Related: ADR-0008 / ADR-0043 (P2 rule, pilot seeds), ADR-0017 pt 4 (theta values), ADR-0019 (beta_spread grid),
ADR-0038 / ADR-0039 (parameter values), ADR-0041 (cell aggregation, one band per network seed), ADR-0042 (indices).
**Written and committed before the pilot was run**; no choice below was made by looking at an engine result with
these settings (the unrecorded smoke check of ADR-0038 had AI signal and housing off and reported nothing).

## Context
The last M3 task is the pilot grid run and a runtime extrapolation (build plan; Gate G2: rho-outcome pilot curves
for 3 shocks with network bands). `base.yaml` is refused by `engine.run` (G73: n_banks 25 vs the 10-bank 2025
table; tau_AI null, G83). `pilot_grid.yaml` had no theta, so at the base theta = 0 the rho_A sweep is flat by
construction in the large-pool engine (Prop. 3, G82). The ADR-0041 consequences ask the CLI to record the
bootstrap resamples and seed, the MC applicant count and seed, the ABRI windows w = 1..T (G102), and to build one
band per network seed shared by every cell it compares. The pre-registration says "pilot seeds never reused".

## Decision
1. **Pilot model (`experiments/configs/pilot_grid.yaml`).** `n_banks: 10` = the verified 2025 table (G43: the
   extension to 20-30 banks runs in a local session; the pilot does not wait for it, stated in the config header).
   Every channel of base.yaml stays on with its ADR-0038 / ADR-0039 values except `channels.ai_signal: false`
   (tau_AI has no source, G83); housing on with the ADR-0039 values; `deposit_run.on_public_signal` false (main
   specification, s_run null, G85). Network: ensemble band, `draws: 20` (the confirmatory structure: maxent, ACvP,
   greedy + 20 draws; the old pilot value 3 would make the 80% share meaningless). No number is new.
2. **Pilot grid.** rho_A {0, 0.2, 0.5, 0.8, 1} (subset of the rq2 grid incl. the base 0.8), alpha {0, 0.5, 1},
   accuracy_gain {0.1, 0.3} (rq2 values; 0.3 = base), shock.type {rate, housing, liquidity, combined} (all four
   spec types; Gate G2 asks for three, the fourth costs little and liquidity is the no-credit-loss reference),
   theta {0, 0.2} (ADR-0017 pt 4 primary values), beta_spread {0, 0.1, 0.2} (the ADR-0019 grid; 0.1 = base,
   G57). 720 cells, 20 seeds, 23 networks. Grid values are chosen to be cells of the confirmatory grid (rho_A,
   gain), so a pilot cell can become a primary cell.
3. **Experiment section.** Configs that the CLI runs carry an `experiment:` mapping (strict schema, no defaults):
   `run_id`, `role` (pilot / confirmatory / exploratory), `label`, `seed_start` (seeds = seed_start ...
   seed_start + seeds - 1), `network_seed` (one band for every cell of the run), `bootstrap` {resamples, seed}
   (ADR-0041 pt 4), `mc_applicants` {m, seed} (ADR-0042 pt 4, G103), `unsourced` (keys whose values have no
   source; every output row and figure of the run carries them as a label). ABRI is recorded for every w = 1..T
   (G102), never one chosen window. Pilot: bootstrap B = 999 (summaries, exploratory), m = 10,000 applicants (SE of
   one pairwise correlation about 1 / sqrt(m) = 0.01, G103), all seeds as listed in the config.
4. **Seed registry (`experiments/seed_registry.yaml`).** Every seed block used outside a confirmatory run is
   registered (name, role, start, count). Pilot seeds 1,000,000-1,000,019 (pilot network seed 1,000,000); G99 size
   check pool 2,000,000-2,003,999 (ADR-0047). The CLI refuses (a) a pilot or exploratory run whose seeds are not
   inside a registered block of its role, (b) a confirmatory run whose seeds overlap any registered block; the
   confirmatory P2 call passes every registered pilot seed to `p2_decision` (ADR-0043 pt 8). Blocks far from 0
   make an accidental overlap with a confirmatory seed list starting at 0 visible. The confirmatory network seed
   is to be fixed at the freeze and should differ from the pilot's (the primary cells are then tested on
   networks they were not selected on); not enforced, recorded in the manifest.
5. **CLI.** `python -m financeos.experiments run <config> [--workers N]` (and `make pilot`): load and validate the
   config, build the 2025 t = 0 state (main marginals), build the band once from `network_seed`, run every cell
   with `metrics.outcomes.run_cell` (same seeds, same networks: every pair of cells is paired by construction),
   in parallel processes (results do not depend on the worker count; tested), and write `results/<run_id>/`:
   `manifest.json` (git hash, config files with sha256, merged config, seed list, network digests, state digest,
   data input hashes, bootstrap / MC / ABRI settings, runtime per cell and total, machine: platform, CPU, cores,
   Python and library versions, workers; sha256 of every written file), `cells.csv`, `summary.csv` (band per
   cell, outcome and statistic: min / max with the networks at the ends, CI extremes), `per_network.csv`,
   `contrasts.csv` (DeltaL and Delta F_n vs rho_A = 0, paired), `p2_pilot.csv` (exploratory cross-fit, below),
   `report.md`, `figures/`, and `runs.npz` (every run's outcome vector; not in git, size printed, regenerated by
   the same command). `figures <run_dir>` redraws the figures from the CSV tables; `extrapolate` computes the
   runtime of a target config from the measured per-cell times; `size-check` is ADR-0047.
6. **What is committed.** `results/` stays git-ignored (CI guard). `archive <run_dir>` copies the manifest, CSV
   tables, report and figures byte for byte to `docs/results/<run_id>/` (so the manifest's sha256 values still
   apply) and refuses any file above 10 MB; `runs.npz` (raw outcome arrays) and the G99 pools are never copied and
   are regenerated by the run command printed in the manifest. Numbers in docs are copied from `report.md` with
   the run id.
7. **Pilot P2 table (exploratory, never a P2 decision).** For every (gain, rho_A, shock, theta, beta_spread)
   group and network: `metrics.inference.cross_fit` and `p2_test` (B = 9999, bootstrap seed from the config) over
   alpha {0, 0.5, 1} on the 20 pilot seeds. Labelled "pilot, exploratory, pilot seeds": `p2_decision` would refuse
   these seeds by design.
8. **Primary-cell candidates (rule fixed here, before the run).** The pilot proposes, Suat decides at the freeze:
   - Set A (outcome-blind): the base technology (gain 0.3, rho_A 0.8) for each credit shock type (rate, housing,
     combined).
   - Set B (pilot-ranked): restricted to beta_spread 0.1 (base; the other spreads are the G57 sensitivity),
     theta 0.2 (ADR-0017 pt 4; at theta 0 the large-pool engine has no rho channel, Prop. 3) and the credit shock
     types (liquidity has no credit loss, so with the AI channel off alpha has no effect: gap 0 by construction).
     For each of the three shock types, the (gain, rho_A) with the highest median over the ensemble draws of the
     pilot cross-fit gap T; ties go to the lower rho_A, then the lower gain (against P2).
   Both sets have 3 cells (ADR-0008 pt 2 allows 4; fewer cells give Holm more power, the 4th slot stays free).
   Ranking on pilot gaps raises power, not size: the confirmatory seeds are fresh and disjoint (pt 4). The
   report shows every cell, so a reader sees what was not chosen. Open for the freeze (G111): whether each primary
   cell is tested at theta 0.2 only (theta 0 as reference) or at both thetas (two cells each, at most 2 + 2).
9. **Warnings stated in advance, reported with the results** (ADR-0038 pt 12, ADR-0039 pts 5 and 10, ADR-0040
   pt 5): approval share 0.97 (screening acts on the worst 3% only: small sigma effects expected, not evidence
   either way); house-price credit feedback tiny with o at its lower bound, and with loss_steps 1 the housing
   channel is the scenario's LGD effect; s_sell = 0 (the AI channel sells nothing; in the unsourced sweep it acts
   through k_cut on lending capacity only). The report prints the pilot numbers that show each of them.

10. **Re-identification rule (G52; added after the first pilot run, presentation only).** The first run showed
    cells where exactly one sample bank fails in every run. Then F_a is that bank's asset share and the deadweight
    cost is c_dw x its total assets (also recoverable as L_sys - direct - mtm), which identifies the bank from the
    public table. In every cell where some run has 0 < F_n < 3, the committed tables suppress F_a, L_deadweight,
    mtm_loss and direct_credit_loss (value NaN, note "suppressed (G52 ...)"); counts (F_n, failure type, first
    failure step) stay. No number changes; `runs.npz` (not committed) keeps every value. This rule moves no result.

## Why
The pilot must be runnable with sourced numbers only, so the one unsourced channel is off in the main pilot and
gets its own labelled run (ADR-0046). Seeds, band and bootstrap settings are written in the config and the
manifest before anything runs, so nothing can be re-drawn after looking. The candidate rule is fixed now and
comes with an outcome-blind alternative.

## Consequences
G73 closed for the pilot (main pilot runs on the 10-bank table; base.yaml stays refused by design). G82 closed
(theta and beta_spread in the pilot grid; rq2 still lacks theta: G110). New: G110 (rq2 grid without theta and
beta_spread), G111 (primary cells at one or two thetas).
