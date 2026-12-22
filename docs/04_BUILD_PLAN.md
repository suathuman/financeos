# 04 — Build plan (2 Oct 2026 -> 31 Mar 2027)

Rules: one task per PR; tests first; gate must pass before the next milestone's core tasks; extension
tasks may slip, core tasks may not. Tags: [CLOUD] = code/tests/experiments (cloud credit);
[LOCAL] = needs web or data downloads (cloud egress is blocked, G39) -> run in a local session. Cloud-session credits (250 USD) expire 5 Nov 2026 08:59 CET -> front-load heavy work
(M0-M2) into cloud sessions. Weekly hours budget: Oct-Jan ~20 h, Feb-Mar ~12 h, Apr-Jun <= 4 h (exam).

## M0 — Bootstrap (2-9 Oct)
- [x] Repo kit, CLAUDE.md, specs, ADRs, gap register
- [x] Theory toy model + tests; EN clearing; linear DebtRank; maxent reconstruction
- [x] CI (GitHub Actions: ruff, mypy, pytest) on a private repo
- [x] `uv` lockfile; `make check` green in CI
- [x] `docs/related_work_search.md` first search pass + URL verification (G34 closed; database searches moved to G40)
Acceptance: CI green on a clean clone. **DONE 2026-10-03.**

## M1 — Theory note + data v0 (10-23 Oct)
- [x] [CLOUD] `financeos.config` loader + schema tests (G35) — needed by every later task
- [x] [CLOUD] Two-bank closed-form/semi-analytic P1/P2 in `theory/two_bank.py` (count accuracy benefit in default losses; compare with Sahoo & Sahoo threshold, ADR-0009) + derivation in `docs/outputs/theory_note.md`
- [x] [CLOUD] Toy figure: alpha x accuracy-gain heatmap with private-equilibrium and optimum lines (2026-10-03: drawn over accuracy gain x rho_A with alpha_priv / alpha* boundaries, ADR-0015; theory note Figure 1)
- [x] [LOCAL] SNB fields audit: which items are bank-level (G10 closed, ADR-0010)
- [~] [LOCAL] download raw files + provenance (SNB snapshot done 2026-10-03; 10-bank 2025 extraction done 2026-10-03, ADR-0012, 170/170 values verified); [x] [CLOUD] `data.build` for 10 banks from committed provenance (2026-10-03, ADR-0014, `make data`); `data.sources` downloads stay [LOCAL]
Gate G0: toy shows (or fails to show) an interior optimum; result recorded either way.
(2026-10-03: recorded in theory note section 6.1. Interior optimum alpha* = 1/2 in the 138 P2 cells only, all at small accuracy gain and rho_A >= 0.75 in pools m <= 2000; alpha* = 1 everywhere else.)

## M2 — Network + engine core (24 Oct - 4 Nov, cloud deadline)
- [x] Minimum-density reconstruction + ensemble generator + tests (2026-10-03, ADR-0016, spec 03 section 5; ACvP fidelity [VERIFY] G54, totals mismatch G53)
- [x] [CLOUD] Theory: extend `theory/two_bank.py` with the model-level error theta (ADR-0017), large-pool limit; theta* boundary over a pre-fixed grid; tests incl. theta = 0 nesting and ADR-0007 invariants (2026-10-03: `theory/two_bank_theta.py`, ADR-0019, theory note section 7, Prop. 4 draft; run theory_two_bank_theta_v1)
- [x] [CLOUD] Reconstruction follow-up: ACvP selection prior variant as main sparse benchmark (ADR-0016 amendment); domestic interbank marginals + external creditor node EXT in `interbank_marginals` and clearing (ADR-0018) (2026-10-04: ADR-0020, ADR-0021; G53 closed, G58-G59 opened)
- [x] [CLOUD] Intragroup netting (ADR-0022): parent-bank positions removed from the network; robustness rows (a) kept, (b) subsidiaries/affiliates removed (2026-10-04: ADR-0023; T_A / T_L as expected; row (b) refused on 2025 data, G61; local page check of the new fields pending, G63)
- [x] Cross-check `engine.clearing` against NEVA (Barucca et al. 2020, open code) on shared test networks (docs/11 C1) (2026-10-04: ADR-0024, NEVA pinned + LP/MILP reference, max difference 1.1e-14, docs/reports/clearing_crosscheck.md)
- [x] `SystemState`, fire-sale round, liquidity/deposit module, failure rules (2026-10-04: ADR-0025..0028, spec 4.1, 4.2, 5.2, 5.4, 7; G64-G70; `make state-report`)
- [x] `engine.run` deterministic loop; all invariants as property tests (2026-10-04: ADR-0029..0031, spec 6.1; `run`, `run_band`, config keys with null = channel refused; nesting test vs the toy passes; G71-G75)
- [ ] Bank table extended to 20-30 banks + rest-of-system node; reconciliation report
Gate G1: invariants pass; reconciliation within tolerance; nesting test vs toy model passes.

## M3 — AI channel + outcomes (5-20 Nov)
- [x] `credit.decisions` (spec 2) with provider groups (2026-10-04: spec 2.1, ADR-0032..0034; `CreditShock` as engine shock input, large-pool theta law, ADR-0007 neutralities as Hypothesis properties, nesting test second path; segment parameters null until sourced, G76-G82)
- [x] `credit.housing` (spec 5.3: HPI update, mortgage LGD from collateral) (2026-10-04: spec 5.3.1, ADR-0040; national index with the scenario fall and credit growth from the lending capacity, collateral LGD anchored at the observed LGD, LGD of the booking step; channel off = PR #15 (stored outputs); parameters null until sourced, G95-G98)
- [x] `engine.aisignal` (spec 5.5) (2026-10-04: spec 5.5.1, ADR-0035..0037; public stress index, AI reactions with lending cut + target sales, public-signal run link as robustness row (G71 closed), dCredit as lending-capacity change (G81 closed); channel off = PR #13 bit for bit; parameters null until sourced, G83-G88)
- [x] Outcome vector, DeltaL/SAR/tail, indices PC/MC/DC/ASCM/ABRI (2026-10-04: spec 8.1, 8.2, ADR-0041..0043; `metrics.outcomes` (cells over seeds x band, per-network statistics, band extremes, paired contrasts), `metrics.indices`, `metrics.inference` (P2 rule = preregistration, constants pinned); DC has no engine input (G101); G99-G104)
- [x] Pilot grid run + runtime extrapolation (2026-10-04: ADR-0045..0047, `financeos.experiments` CLI, `make pilot`; runs `pilot_v1` (720 cells), `pilot_v1_ai_unsourced` (432 cells, tau_AI labelled unsourced), `g99_size_v1`; outputs in `docs/results/`; G110-G113)
Gate G2: rho-outcome pilot curves for 3 shocks with network bands.
(2026-10-04: curves for all 4 shock types with network bands and the networks at the band ends in
`docs/results/pilot_v1/figures/`, drawn from the committed tables. Recorded with the findings that matter for the
freeze: no failure responds to the credit draws at the base calibration (G112), the P2 test is liberal on engine
nulls (G99), the AI-signal sweep changes no L_sys (G113). Suat to sign off.)

## M4 — Counterfactuals, policies, attribution, demo v0 (21 Nov - 11 Dec)
- [x] ADR-0048 implementation before the freeze (2026-10-04: ADR-0049 single-split P2 test, size re-check `g99_size_v2` within bound in every setting; ADR-0050 `pilot_v2` at alpha = 0: no stress row vector in band, stress tier empty (G116, Suat decides); rq2 theta + 1,000-seed primary variants; G114 caveats; G99, G112 closed, G110 narrowed, G115-G116 opened)
- [x] PD-bias channel design (2026-10-06: spec 2.2, ADR-0052, products section 7, design script and tests; G117 narrowed, G120-G125)
- [x] PD-bias channel implementation + exploratory pilot (2026-10-06: ADR-0054 implementation, ADR-0055 design computation re-run, ADR-0056 pilot `pd_pilot_v1` in `docs/results/`; G128 opened; Q3 output floor not computable until G127)
- [x] Floors in both views + requirement view + PD pilot re-run (2026-10-07: ADR-0060 implementation of ADR-0057 / ADR-0058, data.floors cross-table checks, ADR-0061 `pd_pilot_v2` with stress, systematic-shift, irb_source all and Q-C rows in `docs/results/`; G129 closed for new runs; G134-G136 opened)
- [x] Best-response equilibrium + social optimum + EXT with bootstrap CIs (2026-12-21: ADR-0095, spec 3.1, exploratory `equilibrium_v1` in `docs/results/`: full adoption is the equilibrium and the by-size optimum in every row, EXT = 0)
- [x] Exact Shapley over 5 channels with efficiency check (2026-12-21: ADR-0096, spec 8.3, exploratory `shapley_v1` in `docs/results/`: main rows housing only; corner run x fire-sale interaction; AI correlation < 1%, CI covers zero)
- [ ] Policies: adoption cap, fallback model, reference portfolio, capital add-on, override (2026-12-21, ADR-0097:
  cap, fallback book split and override (= split) implemented, exploratory run `policies_v1`; capital add-on
  implemented 2026-12-22, ADR-0098, no run yet (G166); reference portfolio refused for a static book, G163,
  Suat decides)
- [x] Ablation suite (2026-12-22: ADR-0099, spec 8.3 "Ablations", exploratory `ablation_v1` in `docs/results/`: leave-one-out and add-one next to Shapley for ρ_A, housing, fire sale, clearing, run; reference check against `shapley_v1` exact. Not done, with reasons in ADR-0099: AI-signal channel (off in the base) and the EXT expectation (EXT = 0))
- [x] Streamlit demo v0 (2026-12-20, ADR-0091: dashboard + static showcase; adoption worlds as live exploratory runs; equilibrium and Shapley screens added 2026-12-21; policy / Time Machine screens wait for results)
Gate G3: main heatmap with equilibrium/optimum lines reproducible by one command.

## M5 — Extension A + C foundations (12 Dec - 8 Jan)
- [x] Passport JSON Schema + validator + synthetic generator; FINMA mapping table in docs (2026-12-22: ADR-0100,
  schema 1.0 against the FINMA original (no risk-class scale in it; per-decision v0 fields dropped),
  `financeos.passport`, `docs/passport_finma_mapping.md`; synthetic only, feeds no result, G101 open)
- [ ] RQ1 pipeline v0 on 10 annual reports with human review queue
- [x] CS 2023 diagnostic: targets + event window written and frozen BEFORE any fitting (2026-12-22: ADR-0101,
  `docs/cs2023_diagnostic_targets.md` + `facts.yaml` pinned by sha256; T2 expected to miss at group level, stated
  before any run; G12 closed, G168 (2022 state), G169 (no contagion source))
- [ ] Climate layer: one regional collateral scenario
- [ ] Zurich Principles draft v0 (2 pages, voluntary, academic)

## M6 — Extension B + confirmatory run (9-29 Jan)
- [ ] Flight Simulator MVP (single player, 6 rounds, component scores shown)
- [x] `pip install financeos` + API docs (MkDocs) — API and MkDocs site 2026-12-20 (ADR-0092); package 2026-12-21
  (ADR-0094, installs from GitHub; PyPI upload is Suat's decision)
- [ ] Freeze `docs/preregistration.md` (date + hash), optionally post to OSF (Suat decides)
- [ ] Confirmatory run + all figures
Gate G4: every layer has a working MVP; confirmatory results archived with manifests.

## M7 — Writing + outreach pack (30 Jan - 14 Feb)
- [ ] Working paper v1; theory note final; methods appendix
- [ ] 2-page memo, 1-page lay summary EN + DE, 10-slide deck, 12-page proposal
- [ ] External proofreading (EN, DE); release checklist (`/release`)
Gate G5: outreach pack v1 frozen 14 Feb (first feedback meetings start 15 Feb).

## M8 — Feedback cycle + v1.0 (15 Feb - 31 Mar)
- [ ] Apply feedback from each meeting (log in STATUS)
- [ ] Zurich Principles v1 with legal review input
- [ ] 15 Mar code freeze; 31 Mar release v1.0 (public only if Suat approves); SSRN posting decision
Gate G6 ("100%"): section 4 of docs/00_PROJECT_BRIEF.md satisfied.

## After March
Apr-Jun maintenance only (exam). Jul-Sep: education study design, journal submission prep,
RQ1 expansion, v2 features (multi-player simulator, hosted API, more institutions).
