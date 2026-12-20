# Changelog
All notable changes. Semantic versioning. Dates in ISO format.

## [Unreleased]
- Research API (ADR-0092): `financeos.api.run_scenario` (exploratory seeds only, ensemble band per network,
  aggregates and the re-identification rule) and `financeos.api.equilibrium`; the demo explorer calls it (outputs
  unchanged); MkDocs site (`make docs`, strict) with quickstart (executed by a test) and API reference.
- Demo: printable PDF of the static page (`make showcase-pdf`, headless Chrome, A4 print stylesheet); a test
  fails when the committed page is older than the result tables it shows (manifest source hashes).
- Demo and presentation layer (ADR-0091): `financeos.showcase` (committed-result readers, theory lab, labelled live
  engine explorer, plotly figures, static export), Streamlit dashboard `apps/dashboard/app.py` (`make demo`), static
  self-contained page `docs/showcase/index.html` (`make showcase`; `make figures` now builds it); seed block
  `demo_live`; dashboard on `st.navigation` (pages in `apps/dashboard/ui.py`, one URL per page); paired
  adoption-effect chart (alpha vs 0 on the same seeds) as the live research question; labels read from the
  config; `make check` lints `apps/`; 39 new tests incl. the re-identification rule on live runs.
- `pd_pilot_v3` (ADR-0086, 30 banks) results; correction ADR-0089 (early-warning count on one numerator) before the
  re-run; `bank_sample` config key; report extended for the corporate-floor and book-equity rows.
- R2 Arm A (ADR-0090): `financeos.empirics.arm_a`, `scripts/r2a_analysis.py`, canton unemployment data (SECO via
  BFS); result `docs/results/r2a_v1/`: no excess loss comovement in the shared-model group (p 0.60).
- Data: historical credit-loss panel 2015-2024 for the 30 banks (ADR-0088 Arm A, G154), page-checked.
- R2 Arm A test (`financeos.empirics.comovement`) and synthetic power check (`scripts/r2_power.py`,
  `docs/results/r2_power/`), ADR-0088 pt 4.
- Research programme (ADR-0087): R1 data `model_network_2025.yaml` (rating-model sharing per bank, page-checked
  quotes), `scripts/model_network_shares.py`; gaps G153-G156.
- Corporate sectoral-floor row (ADR-0085, G134 partly): bank field `corporate_floor_adj`, config
  `pd_bias.corporate_floor` (main none, row data), `floored_rwa(corporate_floor_adj=)`; spec 2.2.5.
- Requirement-view numerator on regulatory capital (ADR-0084, G136 closed): bank field `regulatory_capital`,
  `IRBCoverage.capital_offset`, config `pd_bias.requirement_numerator`; spec 2.2.5a.
- Rest-node basis by category scope (ADR-0083, G152 closed): `rest_basis: by_scope` in sample 2025_v2; reconciliation
  records `basis` / `snb_used`; v1 unchanged.
- Sample switch (ADR-0081): 20 banks merged into the committed bank files, named samples 2025_v1 (default,
  unchanged) / 2025_v2 (30 banks; rest node "cantonal banks" negative, G152), `build(sample=)`, SNB-list
  `scope_uid`. Data: `regulatory_capital_2025.yaml` (G136), BCV OV1 line 26 (G135 closed).
- Pillar 3 disclosure layer (ADR-0082, G133 partly closed): `financeos.data.pillar3`, `scripts/pillar3_checks.py`,
  `tests/test_pillar3.py`; cross-table checks of KM1 and OV1 totals for sample and staged banks (all pass).
- ADR-0060 (cloud, 2026-10-07): floors in both views (ADR-0057) and the requirement view (ADR-0058) implemented.
  Golden of the 2d3b9ac engine written first (`tests/golden_pr27.py`). `data.floors`: `irb_floor_2025.yaml` and
  `capital_requirements_2025.yaml` into the bank table (`rwa_irb_<s>_prefloor`, `rwa_sa_<s>`, `sectoral_floor_adj`,
  `rwa_pre_output_floor`, `rwa_sa_total`, `output_floor_applied`, `capital_requirement` + `_lower_bound`,
  `total_capital_ratio`), cross-table checks C1-C5 and the theta = 0 reconciliation (report section 8; deviations
  reported, G134). `credit.pdbias`: regulatory measure (delta form, book anchors, both floors) and economic measure
  (`_econ`); `pd_bias.sa_risk_weight` removed; `output_floor: bank`, `output_floor_default`, `mortgage_floor` 0.60,
  `requirement_view`. `engine.run`: breach flags from the recorded net-worth path, `pd_outcomes(views=)`,
  requirement-view outcomes. `experiments.pdpilot`: `diagnostic_of` variants; `experiments.pdreport`. G129
  bootstrap-seed check. Fix: `irb_source: all` built a (n, 1) coverage array (never run before). ADR-0057 pt 5
  qualified at the bank total (ADR-0060 pt 9).
- `pd_pilot_v2` (exploratory, ADR-0061; 3,767,400 runs; `docs/results/pd_pilot_v2/`): main = channel off bit for
  bit; regulatory / economic upward requirement gap 0.15-0.20 (base), 0.74-0.78 (stress corner); no hidden r_i or
  8% breach in the base; sectoral floor removes 70-84% of the expected upward gap in the base and nothing in the
  stress corner; output floors 25-41%; PC* none for every X. G134-G136 opened.
- Data (local, 2026-10-07, staging, not read by `data.build`): SNB list entries and going-concern requirements / SA-only
  evidence for the 20 banks of ADR-0080 (`data/external/banks/staging/*_additions.yaml`), inputs of the switch ADR.
- Data (local, 2026-10-07): `irb_floor_2025.yaml` (CMS2 IRB vs SA-BIZ RWA and OV1 5a sectoral floor of the three
  IRB banks; ADR-0057: the Swiss mortgage floor binds at all three, floors in both views) and
  `capital_requirements_2025.yaml` (going-concern requirement of 9 of 10 banks; ADR-0058 requirement view as a
  diagnostic). G127 SA part closed; G129, G130 opened (review of PR #26).
- PD-bias channel implemented (ADR-0054) and first exploratory pilot (ADR-0056). Golden outputs of the c60facb engine
  written before any engine change (`tests/golden_pr25.py`). Config: `channels.pd_bias` (base.yaml true) and the
  `pd_bias` section with the ADR-0053 values (scaling 1.0, PD floor 0.0005, M 2.5, floors 0.725, partial_ratio 0.36;
  SA weights and limits null), pinned to assumptions.yml. `data.build` reads `irb_coverage_2025.yaml`: bank-table
  fields `irb_approach`, `irb_share_<s>`, `rwa_irb`, `provision_basis` (report section 7). New `credit.pdbias`
  (closed-form reported / true PDs, IRB risk weight with Basel II Annex 5 golden values, level-draw stream (2,),
  capital views, capital-response rows, provisions, gap bound). `engine.run(..., irb=)`: realization before the t = 0
  clearing, trigger view, breach diagnostics, `RunResult.pd_outcomes()`; channel off and main specification on
  reproduce the golden outputs; theta = 0 nests every row; ADR-0007 neutralities for every new outcome
  (Hypothesis). `metrics.outcomes`: PD columns, `suppressed_outcomes` (G52). `experiments.pdpilot` and
  `pd-pilot run|report` (`make pd-pilot`); runner / size pass the coverage. `scripts/pd_bias_design.py` uses
  `credit.pdbias` and the ADR-0053 readings; tables re-reported in ADR-0055 (Theta_RSV [0.0370, 0.3447]). Cross-check
  MILP reference retries without presolve on a HiGHS solve error (pre-existing, hypothesis seed 4096). G128 opened.
- `pd_pilot_v1` (exploratory, ADR-0056; 331,200 runs; `docs/results/pd_pilot_v1/`): main specification = channel off
  bit for bit; theta = 0 hides nothing; HS = TS^true(T) = 0 and F_n = 0 in every run, PC* none for every X; rows
  change no loss (max |dL_sys| 6.55e-11 CHF mn); mean RG negative, RG p99 rises with one-provider concentration;
  Q3 output floor not computable (G127); gap bound bound in 48 of 2,700 bank x seed-cells at theta 0.2 (G128).
- ADR-0053: PD-bias channel sources verified locally (IRB constants, IRB coverage per bank, output floors,
  readings of Rajan-Seru-Vig and Behn-Haselmann-Vig with a correction, provisions, capital-response rows);
  `data/external/banks/irb_coverage_2025.yaml`; PARAMETER_SOURCES section 8. G127.
- PD-bias channel design (ADR-0052; no engine code): spec 2.2 (error law with a level draw sharing the law of b,
  development-sample reported PD in closed form, IRB risk weight, IRB coverage per bank with missing ->
  standardised, reported-data anchoring, reported trigger, capital-response / true-view / provisions / limits /
  systematic-shift switches, outcomes, invariants), spec 4.2 / 7 / 12 notes, `docs/06_PRODUCTS.md` section 7 (Q1-Q3
  tables and figures), `scripts/pd_bias_design.py` (calibration rule of ADR-0052 pt 15: Theta_RSV, Behn rows,
  second-order size) with `tests/test_pd_bias_design.py` (closed forms vs independent quadrature). G117 narrowed;
  G120-G125 opened.
- ADR-0051 (after the 2026-10-06 audit): main failure rule f_E = regulatory minimum 8% of RWA (row: 0); PD-bias
  channel approved (design next); freeze on hold; G117-G119.
- ADR-0048 implementation (ADR-0049, ADR-0050). P2 test: `metrics.inference` now decides on the single split
  (alpha* on half A, T = W(1) - W(alpha*) on half B, paired bootstrap over half B, B = 9999; `single_split`,
  `P2Test.split`); the cross-fitted gap stays as a reported secondary statistic (`P2Test.cross_fit`). Spec 9 and the
  pre-registration draft's operational rule rewritten; ADR-0008 / ADR-0043 carry amendment notes. Size re-check
  `g99_size_v2` (same pool as v1, plus 1,000 seeds x 3 alphas): size kept in every setting (G99 closed; G115 opened).
  G99 proposal functions removed from `experiments.size`. Config: new `stress_rows:` section (levels set one or more
  keys; level 0 checked against the model; `expand_cells`). New `experiments.stress` (alpha = 0 guard, solvency-
  failure shares, median over the draws, the ADR-0048 pt 3 selection, responsiveness table) and the stress map figure
  / report; `pilot_v2.yaml` (108 ADR-0038 row vectors x 3 credit shocks, alpha 0, 50 seeds, registry block
  `pilot_v2`); `scripts/calibrate_parameters.py` gains `stress_rows` (severity 99.99%, illiquid depth, run-off
  rows; tested). Result: no row vector in the band for any shock type, so the stress tier is empty (G112 closed,
  G116 opened for Suat). `rq2_confirmatory.yaml`: theta {0, 0.2}; primary base-tier and beta_spread-sensitivity
  variants with 1,000 seeds; no experiment section yet. `extrapolate` covers variants (`--out`, `--compare`),
  archived as `docs/results/rq2_runtime_v2/`. G114: `caveats` column "funding_drop unsourced (G114)" on every
  liquidity / combined row of every table, in figure titles and report headers; `CAVEATS.md` next to older
  archives. Pre-registration: "Proposed for freeze" rewritten (not frozen).
- ADR-0044: funding-shock size sourced (CS October 2022, FINMA 2023): `shock.funding_drop` 0.20 -> 0.0625 per
  weekly step, rows 0.075 / 0.2311; derived in `scripts/calibrate_parameters.py`, pinned by a test. G114 closed.
- Review of PR #20: ADR-0048 (decisions after the pilot: single-split P2 test, theta of the primary cells, base
  and stress tiers, rq2 theta; G114 funding shock unsourced). Portable CPU count in the experiment CLI (macOS).
- M3 pilot grid run + runtime extrapolation + G99 size check (ADR-0045 pilot grid / experiment CLI / seed registry,
  ADR-0046 unsourced tau_AI sweep, ADR-0047 P2 test size; spec 12 "Experiment section"). New
  `financeos.experiments` CLI: `run <config>` (`make pilot`), `figures`, `extrapolate`, `timing` (`make timing`),
  `size-check` (`make size-check`), `archive`. Config `experiment:` section (run id, role, seed start, network
  seed, bootstrap, MC applicants, unsourced labels); `experiments/seed_registry.yaml` (pilot / exploratory seeds in
  registered blocks; confirmatory seeds may not touch any block). One band for every cell; cells in worker
  processes (worker count changes no value, tested); summaries per cell with band extremes and the networks at the
  ends, paired DeltaL vs rho_A = 0, exploratory pilot P2 table, primary-cell candidate rule fixed before the run,
  failure counts, G52 suppression of re-identifying outcomes in cells with 1-2 failed banks; manifest with git,
  config files + sha256, seeds, network / state / data digests, runtime per cell and machine. Committed outputs in
  `docs/results/{pilot_v1, pilot_v1_ai_unsourced, g99_size_v1}/` (raw `runs.npz` / pools not in git, regenerated
  by the command in each manifest). `pilot_grid.yaml`: 10-bank table, AI-signal channel off, housing on, theta
  {0, 0.2}, beta_spread {0, 0.1, 0.2}, rho_A 5 values, alpha 3, gain 2, 4 shock types, 20 seeds, 23 networks (720
  cells); `pilot_ai_unsourced.yaml`: channel on with tau_AI {0.001, 0.01, 0.1} labelled unsourced (432 cells).
  Findings (exploratory, pilot seeds): see STATUS 2026-10-04 "pilot". Tests: 23 new. G73, G82, G103 closed;
  G110-G113 opened; G52, G83, G99, G100, G102 updated.
- M3 outcomes and indices (spec 01 section 7 Tail row amended, section 8 rewritten with 8.1 cell aggregation and
  8.2 indices, section 9 P2 operational rule; ADR-0041 aggregation, ADR-0042 indices, ADR-0043 P2 rule in code;
  `docs/preregistration.md` draft gains the operational rule). New `financeos.metrics.outcomes`: `run_cell` runs one
  cell for every seed over every band network (`CellRuns`: seeds x networks table of the spec 7 vector plus
  `any_failure` and optional per-run index metrics, network / state digests, manifest); statistics per network
  over seeds (mean; VaR_q = L_(ceil(n q)); ES_q = integral of the empirical quantile function; q in {0.95, 0.99})
  with Monte Carlo SE (sd / sqrt(n) for means, bootstrap sd otherwise) and 95% percentile-bootstrap CIs (B and seed
  required arguments, one stream per network); band = min / max with the networks at the ends and the extreme CI
  bounds, never a mean over networks (Tail no longer pooled over seeds x networks); paired contrasts with a
  pairing check (DeltaL generalised to any two cells, SAR as a ratio of means with a numerical epsilon); TTF as
  failure share + conditional mean. New `financeos.metrics.indices`: PC (HHI over providers and in-house banks,
  asset-weighted over sample banks), DC (explicit assignment only; no engine input, G101), MC (mean pairwise phi
  correlation of rank-rule decisions on a common synthetic applicant set, per segment), ASCM (caller weights,
  components carried, no float conversion), ABRI (asset share reacting within w steps of the signal onset x
  speed 1 / (1 + delay)), `index_metrics` for `run_cell`. New `financeos.metrics.inference`: ADR-0008 rule
  (contiguous seed halves, largest minimiser with relative ties 1e-12, cross-fitted gap, one-sided paired
  bootstrap p = (1 + #{T* - T >= T}) / (B + 1), B = 9999, Holm per network, 80% share over `draw_*` networks,
  benchmarks reported, pilot seeds refused). Tests (76 new): hand-computed VaR / ES / SE / band / contrasts / SAR /
  TTF / PC / DC / ASCM / ABRI / Holm / cross-fit; SE scales as 1/sqrt(n) (exact identity and in distribution);
  identical cells and the ADR-0007 neutral pairs give DeltaL and every contrast exactly 0 on full engine runs (AI
  signal on, indices included), a non-neutral pair does not; units x1e-3 / x1e4; band names at the ends; no node
  label in any output (G52); MC vs its closed form at theta = 0; cross-fit unbiased under a null where the
  in-sample rule is not; P2 constants pinned to the pre-registration; engine-neutral cell -> gap 0, not supported.
  No pilot grid run; no parameter value added. Gaps G99-G104 opened, G52 updated.
- Parameter mapping for the housing and AI-signal channels (ADR-0039, local session): eta 0.12 (Favara-Imbs),
  o = SNB net mortgage growth 2025 / 52, LTV buckets from the Pfandbriefzentrale cover pool 30.09.2025, sale
  cost 0.28 (Campbell-Giglio-Pathak); kappa from the BCBS RCAP cross-bank dispersion (23%), k_cut 0.082
  (Puri-Rocholl-Steffen), s_sell 0 (no evidence of net bank selling). tau_AI and s_run stay null. Evidence in
  `docs/PARAMETER_SOURCES.md` sections 6-7. G11, G84, G95, G96 closed; G83 narrowed; G91, G92 opened.
- Parameter mapping (ADR-0038, local session): base values for the fire-sale, run, deadweight and credit-segment
  parameters from the checked sources of `docs/PARAMETER_SOURCES.md`. Fire-sale depth 345,809 CHF mn (all
  holdings sold halve the price, Cifuentes-Ferrucci-Shin), theta 1; omega = 1 - 0.9^(7/30) (LiqO Annex 2
  retail less stable), tau_run 0.08 and `regulatory_minimum` 0.08 (CAO Art. 42(1)(b)); c_dw 0.10 (RAMSI);
  beta = 2R (BCBS 2005), LGD 0.21 / 0.309 and PD 0.4% / 1.0% (ZKB CR6 2025), approval share 0.97 (SECO 2021),
  d calibrated to the approved pool's through-the-cycle PD; combined scenario at the IRB 99.9% factor
  quantile. `scripts/calibrate_parameters.py` derives the numbers, `tests/test_parameter_mapping.py` pins them.
  G64-G67, G76, G77 closed; G89, G90 opened. AI-signal and housing parameters stay null.
- M3 `credit.housing` (spec 01 section 5.3.1 added; sections 2.1, 5.3, 5.5.1, 6, 6.1, 7, 12 extended; ADR-0040).
  One national house-price index HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t): the scenario's fall h_1 =
  `shock.housing_drop` for types `housing` / `combined` at step 1, and the deviation of mortgage credit growth
  g_t = - o x (t = 0 mortgage-weighted lending-capacity shortfall) from the lending stop and the AI lending cut
  (rest nodes keep full capacity). Mortgage LGD from collateral: LGD(h) = min(1, LGD_m + S(h) - S(1)), S(h) =
  sum_k w_k max(0, 1 - (1 - c) h / LTV_k) over t = 0 LTV buckets, anchored at the credit layer's LGD_m (LGD(1)
  = LGD_m exactly; S(1) <= LGD_m required). The housing update is now the first operation of a step (spec 6
  order changed, ADR-0040 pt 5); mortgage losses of step t are the credit layer's scheduled losses x LGD(HPI_t) /
  LGD_m (LGD of the booking step, no re-marking). Outputs: `RunResult.hpi_path`, `hpi_horizon` (outcome `HPI`,
  continued to T after an early stop), `StepRecord.hpi` / `mortgage_lgd` / `credit_growth`;
  `CreditShock.mortgage_lgd`. Config: new section `housing` (`credit_elasticity`, `origination_rate`, `ltv`,
  `ltv_weights`, `sale_cost`), required and nullable, null in base.yaml and assumptions.yml (replaces
  `housing.credit_price_elasticity_range`); `engine.run` refuses the channel with a null value (G11, G95, G96),
  with `DirectLossShock`, or with S(1) > LGD_m; the blanket refusal of `channels.housing` is removed. No number
  was added without a source. Tests (34 new, 678 total): channel off = PR #15 outputs (stored from the unchanged
  PR #15 code in a separate commit, `tests/data/golden_pr15.json`, incl. AI-signal cases; 1e-12); inert channel
  on = off bit for bit; no shock -> index unchanged (random states and the 2025 state); run records vs the
  formulas; ADR-0007 neutralities with the channel on (Hypothesis, with AI signal, fire sales, runs); same seed
  bit-identical; scale x1e-3 / x1e6; LGD non-increasing in the index; index non-increasing; with fire sales,
  runs and AI off direct losses / F_n / L_sys monotone in housing_drop, eta and o; conservation; refusals.
  `scripts/housing_monotonicity_search.py` (G98: no counterexample in 300 trials with fire sales and runs on,
  not a proof). Gaps G95-G98 opened; G11, G51, G73, G88 updated. ADR-0038/0039 and G89-G94 are reserved for the
  local parameter-mapping session.
- M3 `engine.aisignal` (spec 01 section 5.5.1 added; sections 2.1, 5.4, 6.1, 7, 12 extended; ADR-0035 AI-signal
  channel, ADR-0036 public distress signal (closes G71), ADR-0037 dCredit (closes G81); follow-up notes in
  ADR-0026, -0027, -0029, -0030, -0034). Public stress index S_t (`public_signal.observable`: `price` = drawdown
  of the t = 0 securities portfolio, main; `failures` = failed asset share, robustness). Sample banks not
  failed at the start of a step read S_{t-1} through their technology: reading = S exp(kappa sigma_i e_i),
  e_i = sqrt(rho_i) Cbar_g + sqrt(1 - rho_i) U_i, one draw per run from its own seed stream (the credit
  realization is unchanged by the channel); r_i = 1[reading > tau_AI]; a reacting bank cuts its new-lending
  capacity by k_cut and sells down to (1 - s_sell) of its t = 0 marketable units in the step's single fire-sale
  round (seller fraction = max(target, liquidity need), uniform price; `firesale_round` / `meet_outflows` gain
  an optional `min_fraction`). Rest nodes and failed banks do not react; no reaction at step 1 (one-step lag).
  Runs are not linked to the public signal in the main specification; `deposit_run.on_public_signal` with
  `signal_threshold` is the robustness row (every sample bank flagged when S_{t-1} > s_run). dCredit = change in
  new-lending capacity of sample banks vs the no-shock run (planned lending proportional to the t = 0 book, rate
  cancels; lending stop and k_cut move it): `RunResult.d_credit`, outcome `dCredit`, plus lending / reaction
  records, the S path and the misreadings. `CreditShock.technology_profile()`. Config: sections `public_signal`
  (`observable`), `ai_signal` (`reaction_threshold`, `noise_scale`, `lending_cut`, `securities_sale`) and
  `deposit_run.on_public_signal` / `signal_threshold`: numeric keys required and nullable, null in base.yaml and
  assumptions.yml; `engine.run` refuses the channel with a null value (G83, G84) or with `DirectLossShock`, and
  the run link with a null threshold (G85). robustness.yaml: `public_signal_runs`, `signal_observable_failures`.
  No number was added without a source. Tests (57 new, 644 total): channel off = PR #13 outputs bit for bit (stored from
  the unchanged PR #13 code in `tests/data/golden_pr13.json` before the change, platform recorded); inert
  parameters = channel off; ADR-0007 neutralities with the channel on (Hypothesis, with a non-triviality check:
  at theta = 0 the shared misreading alone makes rho_A matter); alpha = 0 uses no shared draw (in-house banks
  still react, ADR-0035 pt 8); same seed bit-identical; scale x1e-3 / x1e6; reactions monotone in S, direct
  losses independent of the channel, dCredit non-increasing in k_cut; conservation; no shock -> no reaction,
  no failure, dCredit 0; target-sale rule; dCredit hand case and early-stop extension; public-signal run row;
  refusals; fire-sale floor (greatest fixed point); 2025-state smoke run. Scale test found a rounding residue
  sale that blocked exact fixed points: target fractions below 1e-12 count as 0. `scripts/aisignal_monotonicity_search.py`
  (seed 0, 600 trials, test values): cases where a larger s_sell lowers L_sys and a higher tau_AI raises it; none
  for the rate shock (G87). G83-G88 opened.
- M3 `credit.decisions` (spec 01 section 2.1 added, sections 4.2, 6.1, 7, 12 extended; ADR-0032 credit layer,
  ADR-0033 adoption, ADR-0034 lending stop + shock-input check). `CreditShock.from_config(config)` implements
  `engine.run.ShockInput`: loan books = reported `mortgages` / `corporate_loans` (static book), large-pool loss
  rate with the model-level error theta in closed form (bivariate normal via Owen's T; equal to
  `theory.two_bank_theta.loss_curve` to 1e-9), separate model draws per segment, adopters by size (largest first)
  or random, providers round robin, rest-of-system nodes in-house with the mean over b; one realization per run
  in a fixed draw order (common random numbers); scenario factor = config loadings x shock magnitudes (linear,
  additive; `liquidity` books no credit loss); loss booked in equal parts over `credit.loss_steps`; lending-stop
  record per step. `ShockInput` gains `check_run(config, state)` (called by `engine.run` before step 1;
  `DirectLossShock` checks the node count). Config: `credit.theta` (base 0), `beta_spread` (0.1), `macro_sd`
  (0), `loss_steps` (1, <= `time.steps`) and per segment `approval_share`, `macro_loading`,
  `default_threshold`, `lgd`, `macro_per_bp`, `macro_per_housing_drop` (required, nullable; null in base.yaml
  and assumptions.yml, refused by `CreditShock.from_config` with the gap named). No number was added without a
  source. Tests (69 new, 587 total): loss law vs theory (theta 0-0.5, spread 0-0.2), Owen bvn vs the theory's
  bvn, rank cut-off, rest-node mean vs theory; ADR-0007 neutralities as Hypothesis properties on full engine runs
  with channels on/off (alpha = 0 -> rho_A irrelevant; sigma_A = sigma_H, rho_A = 0 -> alpha, assignment and
  providers irrelevant; non-triviality check), theta = 0 -> rho_A and seed irrelevant (Prop. 3), bit-identity,
  monotonicity in the shock magnitudes, scale x1e-3 / x1e6, timing, lending stop, adoption rules, refusals,
  2025-state smoke run; nesting test second path (the toy cell through `credit.decisions`: draw-by-draw loss law
  and failures, moments and W at gamma = 1 within 4 SE of `two_bank_theta`, Prop. 1, Prop. 4(b): rho_A raises
  only joint failure; theta = 0 exact). G76-G82 opened.
- M2 `engine.run` (spec 01 section 6.1 added, sections 4.2, 7, 10, 12 extended; ADR-0029 loop, ADR-0030 config
  keys, ADR-0031 nesting test). `engine.run.run(config, state, network, shock, seed)`: per step credit losses ->
  valuation clearing (run trigger) -> deposit flows (funding shock at step 1 for `liquidity`/`combined`, runs)
  -> buffer -> fire-sale round -> clearing -> failure checks + deadweight; up to T = `time.steps`, stops at an
  exact fixed point (`time.convergence_tol` 0); failed banks keep clearing and stay subject to the rules (no
  resolution regime); no public distress signal yet. `RunResult` with L_sys components, direct and MTM losses,
  F_n, F_a, failures by trigger and step, TTF, LiqShort, unmet need per step, price path, clearing shortfall,
  `ros_insolvent`, step records, final state, manifest (git hash, config, seed, parameters, sha256 of state /
  network / shock, caller data hashes). `ShockInput` protocol + `DirectLossShock` (direct credit losses per
  node and step; M3's credit layer implements the same protocol). `band_for_config` + `run_band` (ranges with
  the networks at the ends). `financeos.provenance` (`git_hash`, `digest`). Config: new keys
  `firesale.impact/depth`, section `deposit_run` (`capital_threshold`, `outflow_share`),
  `failure.deadweight_cost_rate`, `time.convergence_tol`; required but nullable (`_required_nullable` in the
  schema builder); base.yaml writes null for every unsourced value; `engine.run` refuses switched-on channels
  with null parameters (G64/G65/G67), housing/AI-signal on (M3), debtrank, linear fire-sale form,
  `regulatory_minimum` (G66), n_banks or rest-node mismatch (G73). **base.yaml is not runnable by design** until
  those are resolved. Tests (83 new, 518 total): every CLAUDE.md section 6 invariant as a Hypothesis property on
  multi-step runs (no shock, clearing fixed point every step, band networks match marginals, bit-identity,
  channels off -> L_sys = direct, ADR-0007 neutrality on the run interface, monotonicity of direct losses, one
  step, and multi-step without fire sales and runs), conservation L_sys = direct + MTM, scale invariance
  (CHF x 1e-3 and x 1e6), T = 1 equals the reviewed one-step chain, exact early stop = run to the horizon, all
  16 channel combinations, refusals, 2025 no-shock band (main marginals, 6 networks), and the nesting test
  (draw-by-draw identity with `one_factor`, agreement with `two_bank` within 4 SE, Prop. 1 reproduced). G71-G75
  opened.
- M2 engine core pieces (spec 01 sections 4.1, 4.2, 5.2, 5.4 added, section 7 L_sys accounting clarified;
  ADR-0025..0028). `engine.state`: `SystemState` (frozen dataclass, read-only arrays, CHF mn, source per
  field), `build_state(table, marginals, X)` (residual lines keep book equity = reported equity; HQLA buffer;
  one class of non-HQLA marketable securities), `apply_credit_losses`. `engine.firesale`: `FireSaleParams`,
  `clearing_prices`, `firesale_round` (P = exp(-theta sold / depth), uniform price, vertical slice, greatest
  fixed point, mark-to-market for all holders; `enabled=False` = no price impact). `engine.liquidity`:
  `RunParams`, `funding_shock_outflow`, `run_outflow`, `total_outflow`, `pay_from_buffer`, `meet_outflows`,
  `lcr_proxy`. `engine.failure`: `clear` (EN with EXT or full payment), `check_failures` (solvency NW <= f_E
  RWA, liquidity unmet > 1e-9 need; absorbing; banks only, `ros_insolvent` reported), `deadweight_costs`
  (c_dw x t = 0 assets, not propagated), `systemic_loss` (shareholders + EXT + senior creditors +
  deadweight). `regulatory_minimum` refused (G66). No parameter defaults; assumptions.yml gains null keys
  for fire-sale impact, run threshold/share and deadweight rate. Tests (56 new, 435 total): 2025 mapping on
  all marginals methods, no-shock invariant on band networks, Hypothesis properties (fixed point, Lambert-W
  reference, accounting, conservation L_sys = direct + MTM, channels off -> L_sys = direct, monotonicity in
  credit and funding shocks), scale invariance (CHF x 1e-3 and x 1e6), determinism. `make state-report` ->
  docs/reports/system_state_2025.md. G64-G70 opened, G50 partly closed.
- M2 intragroup netting (ADR-0022 implemented by ADR-0023; spec 03 section 5.0). Extract schema: optional
  pairs `parent_bank_due_*`, `subsidiary_due_*`, `affiliated_due_*` (CHF mn, related-party note) with
  structural zeros (value 0 + reason, status `structural-zero` in the page check); `ubs_ch` values from
  ADR-0022, the nine other banks parent pair 0 ("no parent bank in Switzerland"). **Pending local page
  check (G63):** the committed extracts no longer match verification.json, so `make data` stops until
  `make verify-banks` is re-run; no unverified path in `src`, tests use a test-only copy after proving the
  170 verified values unchanged (`tests/conftest.py`). `data.snb`: `ListedBank.has_parent`, `parent_group`
  (verzbankenkonzern "highest group entity" columns), `net_intragroup`. `interbank_marginals(...,
  intragroup=)` with `IntragroupPosition`: bank side + mirror in the parent category's rest node, netted
  category values and shares, removed liabilities to EXT, removed claims external at book; negative values
  raise. `data.build`: positions per mode checked against the SNB list, main marginals with parent
  positions removed, rows `intragroup_kept` (a, bit-identical to PR #9) and `intragroup_group_removed`
  (b), manifest `intragroup`, report section 6.1-6.3. Config: required `network.intragroup`; robustness rows
  `network_intragroup_kept`, `network_intragroup_group_removed`; proportional needs `kept`. 2025 (test
  copy): T_A 36,588, T_L 86,809 CHF mn as ADR-0022 expected; row (b) refused (G61). G61-G63 opened.
- M2 clearing cross-check (ADR-0024, docs/11 C1): `engine.crosscheck` with NEVA (github.com/marcobardoscia/neva,
  pinned commit 6ced7f7, optional extra `crosscheck`, LGPLv3, tests/scripts only) in two EXT mappings and an
  LP/MILP reference (greatest clearing vector = max sum(p) over post-fixed points); shared networks
  (hand-made with hand-derived answers, random, 2025 band networks + uncalibrated shock scenarios);
  `tests/test_clearing_crosscheck.py`, `scripts/clearing_crosscheck.py` (`make crosscheck`) ->
  `docs/reports/clearing_crosscheck.md`. Tolerance 1e-9 x max pbar; max difference 1.1e-14. 36 new tests
  over both items (379 total).
- M2 reconstruction follow-up (ADR-0020, ADR-0021; spec 03 sections 5.0, 5.2a, 5.4). Domestic interbank
  marginals of ADR-0018: `data.snb.domestic_shares` reads FBA/VBA domestic and total values per SNB category
  from the committed babilpobgua cube (checks I + A = T, categories = A30); `interbank_marginals(table,
  shares, method)` with `creditor_exact` (main: network = domestic claims T_A, the rest of every bank's
  liabilities to banks owed to the external creditor EXT), `debtor_exact` and `proportional` (old
  placeholder) as robustness; `InterbankMarginals.provenance()`. **Behaviour change:** the default is no
  longer the proportional rescaling (factor 0.5186 on 2025 data); the main network volume is 114'150 CHF
  mn and 275'067 CHF mn are owed to EXT. `engine.clearing`: optional `external_liabilities` (EXT column,
  never defaults) and `external_payments`; bit-identical without EXT. `data.build` builds all three
  marginals and writes them to `manifest.json["interbank"]` and report section 6 (regenerated).
  ACvP-prior sparse benchmark `acvp_sparse` / `acvp_sparse_details` (`ACvPParams`, `ACVP_BASE` fixed in
  ADR-0020; Metropolis, deletions and partial loading implemented and tested, inactive in the base set),
  `_sparse_fill(start=...)` exact completion, `band_networks` (maxent, ACvP, greedy, draws). Config:
  required `network.marginals`, method `acvp`; robustness rows `network_acvp_only`,
  `network_marginals_debtor_exact`, `network_marginals_proportional`. Example script prints the band with
  stage-2 share, dominant-node share and a size-gap measure. 27 new tests (343 total). G53 closed; G58-G60
  opened.
- M2 theory (ADR-0019, spec section 10): `theory/two_bank_theta.py`, the two-bank model with the
  model-level error theta of ADR-0017 in the large-pool limit (exact failure sets in the coefficient error
  b for fixed M, exact thresholds M*(b) for random M, Mehler expansion for loss moments, explicit-borrower
  Monte Carlo). `two_bank.analyse` split into `analyse` + `analyse_profiles` (no output change).
  Scan `experiments/theory_two_bank_theta.py` (grid committed with ADR-0019 before the run) and
  `experiments/theory_two_bank_theta_tables.py`; theory note section 7 (Prop. 4 draft, tables from run
  `theory_two_bank_theta_v1`); old sections 7-9 renumbered 8-10. `experiments/check_two_bank_macro_quadrature.py`
  documents G55. 60 new tests (nesting with `two_bank` at theta = 0, ADR-0007 invariants, Prop. 4
  identities, MC cross-check, scan schema). G55-G57 opened.
- ADR-0018 (domestic interbank marginals + external creditor node, G53 decided); ADR-0016 amended after
  reading ACvP (G54 closed); M2 follow-up task.
- M2 network reconstruction (ADR-0016, spec 03 section 5): `network.reconstruct.minimum_density` (largest-
  exposure-first fill with exact marginals, diagonal repair, optional seeded restarts; Anand, Craig &
  von Peter 2015 style, fidelity [VERIFY] G54), `ensemble` (stratified link-count targets between the
  benchmarks; union of random sparse fills rescaled by RAS; seeded, bit-identical), `interbank_marginals`
  (bank table -> reconciled marginals + factor; errors on missing values), `admissible_pairs`, `n_links`,
  `density`. `maximum_entropy` max_iter 10,000 -> 100,000 (near-bound marginals; converged results
  unchanged). Spec 5.3 band rule: range over benchmarks and draws, extremes reported not assumed.
  Example `scripts/reconstruct_interbank_example.py`. 20 new tests (hypothesis property tests for
  marginals, zero diagonal, non-negativity, link bounds, determinism). G53, G54 opened.
- Spec section 2: model-level error (ADR-0017, closes G46); build plan M2 theory task (two-bank with theta).
- M1 toy figure (ADR-0015): `experiments/theory_two_bank_figure.py` + `experiments/configs/theory/two_bank_figure.yaml`
  re-plot `theory_two_bank_v1` as EXT heatmaps over (accuracy gain, rho_A) for gamma in {2, 3} x m in
  {500, 8000} (base scenario, fixed by config) plus per-cell P2 counts over the other 18 scenarios;
  step boundaries for alpha*, alpha_priv and the N = 2 volatility region; outputs and manifest in
  `results/theory_two_bank_fig_v1/`, PNG copy in `docs/outputs/figures/`. Theory note section 6.1.
  Scan re-run on a clean tree (git c30ab95), tables unchanged. matplotlib added to the `viz` extra.
  8 new tests.
- Docs: `docs/11_RESEARCH_STANDARDS.md` (milestone research standards check), related work pass 3 (9 new
  references with Crossref/PDF status), G52, NEVA cross-check task in M2.
- Data (M1 `data.build`, ADR-0014, spec 03 section 7): `financeos.data.build` builds the `bank` table
  (CHF mn) from verified extracts only (`load_verified`) plus one rest-of-system node per SNB category
  (parent cube minus sample; totals over all nodes equal SNB A30 within rtol 1e-9). `field_status` /
  `imputed_fields` per node (observed, proxy, assumption, derived, missing); anonymous `label_public`;
  canton split of mortgages (home canton first, capped; 2022 category shares); reconciliation report
  `docs/reports/bank_reconciliation_2025.md` (G45: scope mix, cross-category subsidiaries, negative
  residuals). `financeos.data.snb`: offline SNB readers with sha256 provenance check, stdlib xlsx reader.
  `scripts/build_bank_table.py`, `make data`. GAPs G49-G51 opened. 16 new tests.
- `theory.two_bank` (M1, ADR-0013, spec section 10): semi-analytic two-bank version of the one-factor
  model. Exact x-integrals (composite Gauss-Legendre), finite-pool covariance of the rank rule via the
  quantile influence function, bivariate-normal failure probabilities (deterministic Plackett/Gauss-Legendre
  `bvn_cdf`), Gauss-Hermite over a random macro shock. Private cost J_i = E[L_i] + lambda P(F_i), pure-Nash
  enumeration, social optimum, EXT, three-term welfare decomposition, volatility benchmark (ADR-0009).
  Cross-checked against `one_factor` Monte Carlo; ADR-0007 invariants; lemmas/propositions as tests
  (67 new tests). Region scan `experiments/theory_two_bank.py` + `experiments/configs/theory/two_bank.yaml`.
  Theory note draft v0 in `docs/outputs/theory_note.md`. G36 closed; G46-G48 opened.
- Two-bank scan run theory_two_bank_v1 (clean tree) and theory note section 6 filled from its outputs;
  `experiments/theory_two_bank_tables.py` (P2 location table). Theory note section 5 checked against the
  Sahoo & Sahoo PDF (G47 closed).
- Data (G43, ADR-0012): per-bank 31.12.2025 extraction files for 10 banks in `data/external/banks/2025/`
  (UBS Switzerland AG, ZKB, Raiffeisen Group, PostFinance, BCV, LUKB, BEKB, SGKB, BKB, Migros Bank), 17
  fields each with PDF page, row label and verbatim cell. `financeos.data.bank_extracts` (schema, cell
  parser, whole-number page check, `parts` sums, `load_verified`), `scripts/verify_bank_extracts.py`
  (page check + CET1 consistency, writes verification.json), `scripts/bank_extract_columns.py` (column
  review), `make verify-banks`. 170/170 values verified.
- `financeos.config` (G35, spec section 12, ADR-0011): strict frozen-dataclass schema without defaults,
  `extends` chains with deep merge (lists replace), duplicate-YAML-key and cycle detection, domain checks
  (incl. accuracy_gain XOR sigma_A, sigma_A > 0), grid-key resolution (dotted or unique bare name), Cartesian
  cell expansion with every cell validated, robustness variants with `sweep`, typed policies and ablation
  sections. base.yaml now states contagion/failure/firesale/time and all shock magnitudes explicitly (values
  from assumptions.yml, pinned by a test). 81 new tests.
- Docs: related-work pass 1 (G34). All URLs in 09 tagged [UNVERIFIED] (WebFetch blocked by egress proxy);
  WebSearch existence checks and new candidates logged in `related_work_search.md`; Sahoo & Sahoo title
  corrected note; gaps G38 (closest-related positioning) and G39 (egress) added.

- Docs: verification pass 2 (local): 09 rebuilt with OPENED / DOI-VERIFIED / EXISTS status; ADR-0009
  positioning vs Sahoo & Sahoo (2026); new contribution sentence; G34/G38/G39 closed, G40/G41 opened.

## [0.0.2] - 2026-10-03
- Tooling: uv lockfile, Python 3.12 pin, ruff/mypy/pytest config (strict markers, warnings as errors),
  GitHub Actions CI with private-data guard, cloud SessionStart setup hook.
- engine.clearing: scale-free active-set Eisenberg-Noe solver + `picard_clearing` reference; tests.
- network.reconstruct: `reconcile_totals`, `check_feasible`; no silent rescaling; property tests.
- ADR-0007: corrected neutrality invariants; `accuracy_gain` = sigma_H - sigma_A; L_sys default costs
  switchable. Theory invariant tests added.
- ADR-0004 accepted (Apache-2.0 / CC-BY-4.0, repo private); ADR-0008 P2 inference rule (kappa=0 primary,
  cross-fitting for alpha*, Holm over <=4 primary cells); CLAUDE.md section 8 decision authority.
- Docs: personal items moved to private/; new gaps G32-G37; skeleton ablations/robustness configs.

## [0.0.1] - 2026-10-02
- Project kit: CLAUDE.md, specs, build plan, gap register, ADRs.
- Working code: theory toy model (one-factor shared-AI credit errors), Eisenberg-Noe clearing,
  linear DebtRank (diagnostic), maximum-entropy network reconstruction; 10 tests green.
