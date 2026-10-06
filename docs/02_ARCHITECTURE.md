# 02 — Architecture

Principle: one economic engine in `src/financeos`; every interface (dashboard, simulator, API, paper
figures) calls it. No economic logic outside the package.

## 1. Package map and contracts

| Module | Key objects / functions | Contract |
| --- | --- | --- |
| `config` | `load_config(path) -> ExperimentConfig`, `expand_grid`, `expand_variant`, `resolve_key`, `ConfigError` | Implemented. Spec section 12, ADR-0011: strict schema, no defaults, `extends` deep merge, validated grid cells |
| `theory.one_factor` | `ToyConfig`, `simulate`, `adoption_sweep`, `private_loss` | Implemented. Stylized P1/P2 model. |
| `theory.two_bank` | `TwoBankConfig`, `evaluate_profile`, `analyse`, `analyse_profiles`, `private_cost`, `bvn_cdf` | Implemented. Semi-analytic two-bank P1/P2 + volatility benchmark (ADR-0013). |
| `theory.two_bank_theta` | `ThetaConfig`, `evaluate_profile`, `analyse`, `tech_outcome`, `simulate_mc` | Implemented. Two-bank model with model-level error theta, large-pool limit; explicit-borrower MC check (ADR-0017, ADR-0019). |
| `data.sources` | `fetch_snb(...)`, `load_pillar3(...)`, `Snapshot` | Downloads raw files, writes `data/raw/<source>/<date>/` + `provenance.json` |
| `data.build` | `build(banks_dir, snb_dir, snb_list) -> BankBuild`, `build_bank_table(...) -> pd.DataFrame`, `write_outputs`, `table_digest` | Implemented. Schema `bank` (docs/03_DATA_SPEC.md section 7, ADR-0014): verified extracts + rest-of-system nodes per SNB category; field_status/imputed flags; reconciliation report (G45); intragroup positions per mode checked against the SNB list, interbank marginals main + robustness rows (ADR-0022, ADR-0023) |
| `data.snb` | `verify_snapshot`, `load_cube`, `load_bank_list` (`ListedBank.has_parent`, `parent_group`), `read_xlsx_sheet`, `domestic_shares -> DomesticShares`, `net_intragroup` | Implemented. Offline readers for the committed SNB snapshot; sha256 checked against provenance.json; domestic interbank shares per SNB category (ADR-0018, ADR-0021), netted for intragroup positions (ADR-0022, ADR-0023) |
| `network.reconstruct` | `interbank_marginals(table, shares, method, intragroup=positions) -> InterbankMarginals` (domestic marginals, EXT amounts, removed intragroup positions, `provenance()`), `IntragroupPosition`, `maximum_entropy`, `acvp_sparse` / `acvp_sparse_details` (`ACvPParams`, `ACVP_BASE`), `minimum_density` (greedy), `ensemble`, `band_networks` | Marginals matched, zero diagonal, non-negative; ACvP and ensemble seeded (spec 03 section 5, ADR-0016, ADR-0018, ADR-0020, ADR-0021) |
| `network.graph` | `DependencyGraph(banks, interbank, providers, data_sources)` | Multilayer view; export to dashboard |
| `credit.decisions` | `CreditShock.from_config(config)` (`ShockInput`: `last_step`, `check_run`, `credit_losses(t, state, rng)`, `fingerprint`; `realize(state, rng) -> CreditRealization`, `realization`, `lending`, `mortgage_lgd` for the housing channel), `CreditParams`, `SegmentParams`, `loss_rate`, `expected_loss_rate`, `rank_cutoff`, `bvn_cdf`, `adopter_count`, `CreditConfigError` | Implemented (M3). Spec 2 and 2.1, ADR-0032..0034: books = reported mortgage / corporate books; large-pool loss law with model-level error theta in closed form (Owen's T), equal to `theory.two_bank_theta` (tested); adoption by size or random, providers round robin, rest nodes in-house (mean over b); one realization per run in a fixed draw order (ADR-0007 neutralities bit for bit); shock magnitudes -> factor via config loadings; null segment parameters refused (G76, G77); lending-stop record; `technology_profile()` for the AI-signal channel (ADR-0035 pt 10) |
| `credit.pdbias` | `pool_pd`, `pit_default_rate`, `risk_weight`, `irb_capital`, `corporate_r`, `IRBParams`, `level_draws`, `IRBCoverage` (`from_table`), `PDBiasParams.from_config`, `capital_views -> CapitalViews`, `PDBiasConfigError` | Implemented (M4). Spec 2.2, ADR-0052..0054: reported vs true pool PDs in closed form (level draw y with the law of b, own seed stream (2,)), IRB risk weight (Basel III final constants, Annex 5 golden values), IRB coverage from the bank table (missing -> standardised), reported_data / reference_data anchoring, floors on the reported side under reference_data, gap bound (true IRB RWA >= 0), capital response rows, provisions; null constants refused (G120, G122, G127) |
| `credit.housing` | `HousingParams.from_config` (`shortfall`, `lgd`, `check_anchor`), `update_hpi`, `node_capacity`, `credit_growth`, `collateral_shortfall`, `mortgage_lgd`, `CollateralSource` (protocol), `HousingConfigError`, `HOUSING_TYPES`, `check_housing_values` | Implemented (M3). Spec 5.3.1, ADR-0040: one national house-price index HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t) with the scenario's fall at t = 1 and credit growth g from the lending capacity (lending stop, AI lending cut; rest nodes 1) times an origination rate; collateral LGD(h) = min(1, LGD_m + S(h) - S(1)) over t = 0 LTV buckets with a forced-sale discount; no random input; null parameters refused (G11, G95, G96) |
| `engine.state` | `SystemState` (frozen, read-only arrays; `replace`, `residual_flags`, derived `external_assets`, `p_bar`, `book_equity`), `build_state(table, marginals, X)`, `apply_credit_losses` | Implemented. Spec 4.1, ADR-0025: bank table + marginals + one network -> t = 0 state; book equity = reported equity, no reported line changed; HQLA buffer, one marketable class; report `make state-report` |
| `engine.clearing` | `eisenberg_noe(L, e, external_liabilities=ext)`, `external_payments` | Implemented. Optional external creditor column EXT (ADR-0018, ADR-0021); bit-identical without it; cross-checked (ADR-0024) |
| `engine.crosscheck` | `neva_clearing`, `lp_clearing`, `handmade_cases`, `random_case`, `cases_2025`, `compare`, `CROSSCHECK_RTOL` | Implemented. Independent references for `engine.clearing` (NEVA, optional extra `crosscheck`; LP/MILP); used by tests and `make crosscheck` only, never by the engine |
| `engine.debtrank` | `debtrank(A, E, h0)` | Implemented (diagnostic) |
| `engine.firesale` | `FireSaleParams(impact, depth, enabled)`, `clearing_prices`, `firesale_round(state, sale_value, params, min_fraction=None) -> FireSaleRound` | Implemented. Spec 5.2, ADR-0026: uniform price, vertical slice, greatest-price fixed point, MTM for all holders; switchable; no parameter defaults (G64); optional minimum sale fraction for the AI target sales (ADR-0035 pt 6b) |
| `engine.liquidity` | `RunParams`, `funding_shock_outflow`, `run_outflow` (`signal` mask: public distress signal, ADR-0036), `total_outflow`, `pay_from_buffer`, `meet_outflows(..., min_fraction=None) -> LiquidityStep` (unmet = liquidity shortfall), `lcr_proxy` | Implemented. Spec 5.4, ADR-0027: outflows on customer deposits; buffer -> fire sale -> unmet; run switchable; no parameter defaults (G65) |
| `engine.failure` | `clear(state, enabled) -> ClearingOutcome`, `check_failures`, `apply_failures`, `resolve_solvency_threshold`, `deadweight_costs`, `claimant_losses`, `systemic_loss -> LossBreakdown` | Implemented. Spec 4.2 and 7, ADR-0028: EN clearing with EXT via `engine.clearing`; solvency NW <= f_E RWA, liquidity failure; banks only fail, rest nodes reported; L_sys counted once per claimant (conserves losses) |
| `engine.aisignal` | `public_index`, `TechnologyProfile`, `TechnologySource` (protocol), `SignalParams`, `signal_generator`, `misreading`, `reactions`, `target_fraction`, `lending_capacity`, `d_credit` | Implemented (M3). Spec 5.4, 5.5.1, 7; ADR-0035..0037: public stress index (price drawdown main, failures robustness); sample banks not failed read S_{t-1} through their technology's (sigma, rho) (multiplicative misreading, one draw per run, own seed stream); reaction -> lending cut (dCredit) + target securities sale in the step's fire-sale round; public-signal run link as robustness row; dCredit = change in new-lending capacity vs the no-shock run; null parameters refused (G83-G85) |
| `engine.run` | `run(config, state, network, shock, seed, data_hashes=, irb=) -> RunResult` (`pd_outcomes()`, `PDBiasResult`, `PD_OUTCOMES`), `EngineParams.from_config`, `EngineConfigError`, `ShockInput` (protocol, incl. `check_run`), `DirectLossShock`, `with_network`, `band_for_config`, `run_band -> BandResult` (`OutcomeRange`), `StepRecord`, `SCALAR_OUTCOMES` | Implemented (M2; AI signal + dCredit + housing M3). Spec 6.1 and 7, ADR-0029/0030, ADR-0035..0037, ADR-0040: housing update (channel on) -> credit losses (mortgage LGD from the index) -> AI-signal reactions (channel on) -> valuation clearing -> deposit flows -> buffer -> fire sale (liquidity need + AI target sales) -> clearing -> failure checks -> public stress index per step; dCredit, lending and reaction records, S path, HPI path and outcome `HPI`; AI channel off = PR #13, housing off = PR #15, PD-bias off and main specification on = c60facb (stored outputs, ADR-0054); PD-bias channel: views, trigger RWA, breach diagnostics (spec 2.2); up to T = `time.steps`, exact fixed-point stop; refuses null parameters of switched-on channels and unimplemented channels; outcome components + manifest (git, config, seed, input hashes); band ranges with the networks at the ends; nesting test vs the toy (ADR-0031) |
| `provenance` | `git_hash`, `digest` | Implemented. Manifest helpers (sha256 over dtype, shape, bytes) |
| `metrics.outcomes` | `run_cell(config, state, networks, seeds, shock_factory=, extra=) -> CellRuns`, `outcome_vector`, `estimate`, `contrast`, `delta_l`, `sar`, `tail`, `ttf_summary`, `summarize_cell -> CellSummary`, `check_paired`, `Statistic` (`MEAN`, `var(q)`, `es(q)`), `value_at_risk`, `expected_shortfall`, `mc_standard_error`, `Estimate`, `BandEstimate` | Implemented (M3). Spec 7, 8, 8.1, ADR-0041: seeds x networks table per cell; every statistic per network over seeds (mean, VaR, ES at 0.95 / 0.99) with Monte Carlo SE and percentile-bootstrap CI; band = extremes with the networks at the ends, never averaged; paired contrasts (DeltaL, SAR) with a pairing check (seeds, network digests, state); TTF as failure share + conditional mean; no per-bank output (G52) |
| `metrics.indices` | `provider_concentration` / `pc_from_realization` (PC), `data_concentration` (DC), `ApplicantSet`, `decisions`, `decision_correlation`, `mc_from_realization` (MC), `ascm`, `abri_from_path` / `abri`, `index_metrics` (per-run metrics for `run_cell`) | Implemented (M3). Spec 8.2, ADR-0042: PC = HHI over model sources (providers, in-house banks), asset-weighted over sample banks; DC from an explicit assignment only (G101); MC = mean pairwise phi correlation of rank-rule decisions on a common synthetic applicant set, per segment (ADR-0007 neutralities exact); ASCM with caller weights and its components; ABRI = asset share reacting within w steps of the signal onset x speed 1 / (1 + delay); no risk score, no labels |
| `metrics.inference` | `p2_decision(primary_cells, pilot_seeds=, seed=, kappa=, resamples=) -> P2Decision`, `p2_test`, `cross_fit`, `holm`, `select_alpha`, `halves`, `welfare`, `check_seeds_disjoint`; constants `FWER`, `SUPPORT_SHARE`, `MAX_PRIMARY_CELLS`, `P2_RESAMPLES`, `TIE_RTOL` | Implemented (M3). Spec 9, ADR-0008 as fixed by ADR-0043: contiguous seed halves, cross-fitted alpha*, one-sided paired bootstrap, Holm per network, 80% share over ensemble draws; constants pinned to `docs/preregistration.md` by a test |
| `counterfactual.adoption` | `best_response_equilibrium`, `social_optimum`, `externality` | Spec 3 |
| `counterfactual.shapley` | `channel_shapley(config, channels)` | Exact 2^k, efficiency check |
| `policy.rules` | `Policy` dataclasses -> config overrides | Adoption cap, fallback model, reference portfolio, capital add-on, override |
| `history.cs2023` | `diagnostic_targets()`, `run_diagnostic()` | Targets fixed before fitting |
| `climate.regional` | `hazard_collateral_shock(region, severity)` | One region in MVP |
| `passport.schema` | JSON Schema + `validate`, `generate_synthetic` | No personal data |
| `simulator.game` | `Game`, `Round`, `score()` | Calls engine.run only |
| `api` | `financeos.api.run_scenario(...)`; FastAPI app in v2 | Thin wrapper |
| `experiments` (CLI) | `python -m financeos.experiments run <config>` (`make pilot`), `figures <run_dir>`, `extrapolate <run_dir>`, `timing <config>`, `size-check`, `archive <run_dir>`, `pd-pilot run|report` (`make pd-pilot`; `pdpilot.execute` / `write_raw` / `report`, ADR-0056); `runner.execute(cfg, state, data_hashes=, workers=) -> RunOutput`, `runner.load_state`, `run_metrics`, `summarize`, `contrasts_table`, `manifest`; `registry.load_registry` / `check_seeds`; `pilot.p2_pilot` / `candidates` / `advance_warnings`; `runtime.extrapolate`; `size.check_neutral` / `build_pool` / `run_setting` / `rates`; `figures.pilot_figures` | Implemented (M3). Spec 12 "Experiment section", ADR-0045..0047: config `experiment:` section (run id, role, seeds, network seed, bootstrap, MC applicants, unsourced labels); seed registry (pilot / exploratory seeds in registered blocks, confirmatory seeds disjoint from every block); one band for every cell; `run_cell` per cell in worker processes (worker count does not change any value, tested); summaries per cell (band extremes with the networks at the ends), paired DeltaL vs rho_A = 0, exploratory pilot P2 table (pilot seeds, never a decision), candidate rule; `results/<run_id>/` with manifest (git, config files + sha256, seeds, network / state / data digests, bootstrap and MC settings, ABRI windows 1..T, runtime per cell, machine), CSV tables, report, figures, `runs.npz` (raw, not in git); `archive` copies everything but raw arrays (max 10 MB per file) to `docs/results/<run_id>/`; runtime extrapolation to the confirmatory grid; G99 size / power check on the ADR-0007 neutral null. No node label in any output (G52) |

## 2. Data flow

```
raw public data -> data.build -> bank table + domestic marginals (intragroup netted) + EXT (manifest) -> network.reconstruct (band)
      -> DependencyGraph (+ provider/data layer from Passport or RQ1 proxies)
      -> engine.run(config, state, network, shock, seed) [run_band over the band]  <- shock input: direct
         credit losses (tests) or credit.decisions.CreditShock (M3); credit.housing inside the loop (M3)
      -> metrics (run_cell over seeds x band, outcomes, indices, P2 rule) + counterfactual (equilibrium,
         optimum, Shapley)
      -> results/<run_id>/ (CSV tables + runs.npz + manifest.json; `archive` -> docs/results/<run_id>/, committed)
      -> figures / dashboard / simulator / API
```

## 3. Repository layout

```
financeos/
  CLAUDE.md  README.md  CHANGELOG.md  Makefile  pyproject.toml  assumptions.yml
  .claude/commands/        next, audit, review, experiment, release
  src/financeos/           package (see map)
  tests/                   unit + property + invariant tests
  experiments/configs/     base, pilot_grid, rq2_confirmatory, policies, ablations
  schemas/                 decision_passport.schema.json
  data/{raw,processed,synthetic}/   raw not in git; processed via DVC or hashes
  results/                 not in git (raw runs); docs/results/<run_id>/ holds the committed manifest, tables, figures
  apps/dashboard/          Streamlit (MVP)
  notebooks/               exploration only; nothing in the paper comes from a notebook
  docs/                    specs, plans, ADRs, outputs/
  private/                 never in git
```

## 4. Performance budget

Target < 50 ms per run for N = 25, T = 12 (vectorized NumPy, Numba for the step loop if needed).
Before any large grid: time 1% sample, extrapolate, report. Use common random numbers across cells.
