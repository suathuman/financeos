# STATUS (update at the end of every session)

**Date:** 2026-12-22 · **Milestone:** M5 started (Decision Passport v1, ADR-0100) while M4 stays open (Policies box: reference portfolio
G163 and an add-on run wait on Suat; gate G3 waits on the freeze and G116; the end-of-milestone audit loop is owed); M4; engine equilibrium `equilibrium_v1` (ADR-0095); channel Shapley `shapley_v1` (ADR-0096); demo v0 built (ADR-0091); PD-bias channel with floors in both views and requirement view (ADR-0060), exploratory pilots `pd_pilot_v1` (ADR-0056) and `pd_pilot_v2` (ADR-0061); freeze and G116 on hold (ADR-0051 pt 3); Gate G1/G2 sign-off open · **Version:** 0.0.2 (+ unreleased)

## Done
- 2026-10-02: kit, specs, ADR-0001..0006, theory toy, EN clearing, linear DebtRank, maxent RAS.
- 2026-10-03 bootstrap audit (local session, no cloud credit used):
  - Environment: uv + `uv.lock`, Python pinned to 3.12, `make setup` = `uv sync --all-extras`.
  - `make check` was actually red before (ruff E741/E702); now green: 23 tests (ruff, mypy, pytest).
  - Clearing: scale-free active-set solver with Picard fallback (the old absolute tolerance 1e-12 could
    fail at CHF-mn scale); property test vs Picard reference; scale-invariance regression test.
  - Maxent: no more silent rescaling of totals (`reconcile_totals` returns the factor for provenance);
    zero-diagonal feasibility check with a clear error.
  - Spec fix ADR-0007: the old invariant "rho=0 and alpha=0 identical" was wrong; replaced by two
    correct neutrality invariants (tested). `accuracy_gain` defined as sigma_H - sigma_A.
  - CI workflow (ruff/mypy/pytest + private-data guard). Private repo github.com/suathuman/financeos;
    first CI run green on a clean clone (run 37117715368) -> M0 acceptance met for CI/lockfile.
  - Cloud SessionStart hook installs the environment automatically in cloud sessions.
  - Skeleton configs: ablations.yaml, robustness.yaml. Personal items moved to private/.
- Smoke check (not a result): toy sweep shows an interior adoption optimum only for gamma = 3 with the
  smaller accuracy gain; linear and quadratic costs give argmin alpha = 1. Re-derive in M1.
- 2026-10-03 cloud session: `make check` green (23 tests), SessionStart hook environment OK. Related-work pass 1
  (branch m0-related-work): WebFetch blocked by egress proxy for all 19 URLs -> all tagged [UNVERIFIED];
  WebSearch confirmed existence/metadata only; searches logged. Database-specific queries not run.

- 2026-10-03 local session (no credit): verification pass 2. Sahoo & Sahoo full PDF read -> ADR-0009
  positioning; journal references DOI-verified via Crossref; FINMA/BoE/FSB/SNB/BIS pages opened and
  claims corrected (FSB lending claim and BIS herding passage not found -> [VERIFY]); new refs Wagner
  2010/2011, Ibragimov et al. 2011, Bommasani et al. 2022, Rhee & Dogra 2024, Hedden & Raghavan 2026.
  G34, G38, G39 closed; G40, G41 opened.

- 2026-10-03 local: G41 closed. FSB report confirms "increased correlations in trading, lending, and
  pricing" (p. 1). SNB FSR 2026 has no numeric stress parameters, so shock sizes are explicit assumptions
  (G42); SNB calibration targets (loan/mortgage shares, CET1) added to assumptions.yml.

- 2026-10-03 local: G10 closed. SNB publishes bank-group data only; per-bank data come from annual reports
  + Pillar 3 (ADR-0010). SNB snapshot (4 cubes + bank lists, sha256 provenance) committed to
  data/external/snb/2026-10-03 so cloud sessions can build the rest-of-system node offline.

- 2026-10-03 local (no credit): G43 first batch. 10 banks x 17 fields (31.12.2025) extracted from annual
  reports + Pillar 3 into data/external/banks/2025 (ADR-0012); all 170 values pass the page check (label
  and whole-number cell on one row, CET1/RWA consistency) and a column review (2025 column confirmed by
  header order and change column). BEKB liquidity switched to LIQ1 Q4 average. Next: `data.build` (cloud).

- 2026-10-03 cloud: M1 task 1 done, G35 closed (branch m1-config-loader). `financeos.config` loads and
  validates all 6 configs (pilot 36 cells, rq2 2420 cells, robustness 7 variants + 9-cell shock sweep).
  Spec section 12 + ADR-0011 (no hidden defaults; sigma_A > 0 strictly; all shock magnitudes required).
  base.yaml gained explicit contagion/failure/firesale/time sections copied from assumptions.yml (no new
  numbers). `make check` green: 104 tests.

- 2026-10-03 cloud: M1 `data.build` done (branch m1-data-build, ADR-0014, spec 03 section 7). Bank table
  = 10 verified banks + 9 rest-of-system nodes (one per SNB category); totals reconcile with SNB A30.
  Reconciliation report `docs/reports/bank_reconciliation_2025.md`. Findings: (1) SNB canton x category
  mortgage data end in 2022, so the regional split uses 2022 shares; (2) "100% home canton" (ADR-0010 pt 5)
  gave negative cantons for the rest node, so home allocation is capped at the category's canton amount
  (3 banks capped); (3) two group-scope cantonal banks consolidate SNB-listed banks of other categories;
  (4) Raiffeisen group equals the SNB G25 aggregate, so ROS-G25 is empty with a small negative equity
  residual. Deposit split not published (G49). `make check` green: 161 tests.

- 2026-10-03 local: data.build merged (PR #5; data gaps renumbered G49-G51). Research-fit review of the
  closest research groups: docs/11_RESEARCH_STANDARDS.md (checked every milestone, hooked into CLAUDE.md
  section 5); 9 references added to 09 (pass 3), incl. Fuster et al. (2022, ML credit), Huang, Menkveld &
  Yu (2026, AI outputs less dispersed and systematically shifted: external evidence for G46), NEVA
  (Barucca et al. 2020, clearing cross-check task added to M2). G52 opened (re-identification).

- 2026-10-03 local: G46 closed by ADR-0017. Derivation: under the rank rule only a shared coefficient
  error survives diversification; its strongest form is a shared misestimation of cyclical sensitivity
  (BoE/FSB/Huang et al. evidence). theta = model-level error share, reported as threshold theta*, same
  for in-house models, nested at theta = 0. Next theory step: two-bank model with theta (M2).

- 2026-10-03 local review of PR #7 (reconstruction): ACvP paper read (G54 closed). Our greedy favours
  large-large pairs; ACvP's prior favours large-small pairs; ADR-0016 amended, ACvP-prior variant added
  as M2 task. G53 decided by ADR-0018: SNB shows domestic interbank claims 114,150 vs liabilities 164,371
  (CHF mn, 2025, all banks), so network = domestic claims, excess and foreign liabilities owed to an
  external creditor node EXT; no balance-sheet number changed.

- 2026-10-03 cloud + local review: two-bank theory (`theory/two_bank.py`, ADR-0013, theory note v0, 67
  tests). Props 1-3: no wedge without convex failure costs; necessary condition (3); the rho channel
  vanishes in large pools (borrower-level common error averages out). Scan theory_two_bank_v1 (clean,
  git f588445): P2 in 138 / 90,720 cells (0.15%), only gamma >= 2, m <= 2000, accuracy gain <= 0.15 and
  rho_A >= 0.75; the volatility benchmark flags 95% of cells. MC check confirms 20/22. Local review:
  Sahoo mapping checked against the PDF (G47 closed), Prop. 2 algebra re-derived, theory ADR renumbered
  to 0013.

- 2026-10-03 cloud: M1 toy figure done (branch m1-toy-figure, ADR-0015). Theory note Figure 1: EXT over
  (accuracy gain, rho_A), gamma 2/3 x m 500/8000, base scenario + P2 counts over the other 18 scenarios.
  P2 sits in the small-gain / high-rho corner (at most 8 of 315 cells per panel), empty at m = 8000, always
  inside the volatility region. Gate G0 recorded: interior optimum (alpha* = 1/2) only in the 138 P2 cells.
  Scan re-run on a clean tree, tables unchanged (runtime 1090 s in the cloud container). `make check` green:
  236 tests.

- 2026-10-03 cloud: M2 task 1 done (branch m2-reconstruction, ADR-0016, spec 03 section 5).
  `minimum_density` (exact marginals, largest exposure first, diagonal repair, optional seeded restarts),
  `ensemble` (K draws between the benchmarks: random sparse patterns + RAS, stratified density targets,
  seeded), `interbank_marginals` from the bank table (liabilities rescaled, factor returned; G53).
  Example: `uv run python scripts/reconstruct_interbank_example.py --draws 5 --seed 0`. Spec band rule
  amended: range over benchmarks and draws (extremes reported, not assumed). `make check` green: 256 tests.

- 2026-10-03 cloud: M2 theory task done (branch m2-theory-theta, ADR-0019, theory note section 7).
  `theory/two_bank_theta.py`: two-bank model with the model-level error theta of ADR-0017, large-pool limit.
  Grid and rules (theta* = smallest grid theta with P2, MC cell selection) committed before the run.
  Run theory_two_bank_theta_v1 (git 71124ef, clean, 1269 s), 408,240 cells: theta = 0 -> P2 empty in large
  pools (Prop. 4a); P2 cells 26 / 146 / 456 / 817 / 1547 at theta = 0.05 / 0.1 / 0.2 / 0.3 / 0.5 (of 68,040
  each), monotone in theta, only gamma > 1, accuracy gain <= 0.15 and rho_A >= 0.35 at theta = 0.2; all P2
  cells inside the volatility region. Most of the region exists already with beta_spread = 0 (shared
  realized accuracy, no cyclical tilt). MC check (explicit borrowers, m = 20,000): 21/21 within 3 SE.
  Found G55 (`two_bank` Gauss-Hermite over M imprecise for m >= 8000; v1 conclusions unaffected), G56
  (Lemma 1 unproven for theta > 0, holds in every cell), G57 (beta spread assumption). `make check` green:
  316 tests.

- 2026-10-04 local review of PR #8 (no credit): independent re-implementation (different numerics:
  quantile grid in b, brentq cut-off, fine x-grid) reproduces W(1) - W(1/2) and P_A at theta = 0.1 / 0.2 /
  0.5 of the MC rule-b cells (0.0014 / 0.0118 / 0.0324 vs 0.0015 / 0.0118 / 0.0325). Local re-run of the
  full scan: every line of summary.md and extra.md identical to theory note 7.3. Grid unchanged since
  e1cc4f0. ADR-0017 amended: the shared realized-accuracy channel, not the cyclical tilt, carries most of
  the theta region (no decision changed). Merged.

- 2026-10-04 cloud: M2 reconstruction follow-up done (branch m2-reconstruction-ext, ADR-0020, ADR-0021).
  ADR-0018 coded: domestic shares read from babilpobgua per category; network volume = domestic claims
  T_A = 114'150 CHF mn, T_L = 164'371, so 275'067 CHF mn of liabilities to banks are owed to the external
  creditor EXT (domestic excess + foreign); no balance-sheet number changes (tested). `engine.clearing`
  takes EXT as a creditor column (= augmented matrix, tested; bit-identical without EXT). Provenance in the
  bank-table manifest and report section 6. ACvP-prior sparse benchmark added as main sparse benchmark;
  base parameters fixed in ADR-0020 as the exact-marginal limit (c = 0, epsilon = 0; Metropolis/deletion
  implemented but inactive); published values [VERIFY] G58. 2025 table: ACvP and greedy both 35 links,
  24 shared, ACvP links more dissimilar sizes. Finding G59: one rest node (big-bank category) holds 0.987
  of the network volume, so all reconstructions are near-stars and the band is narrow; likely intragroup
  positions [VERIFY]. `make check` green: 343 tests.

- 2026-10-04 local review of PR #9 (no credit): G58 closed by reading the DP (pages 4, 5, 13-15; no
  published values for c, alpha_i, delta_i, theta, epsilon; Q on current volumes confirmed; ADR-0020
  section "G58 verification"). G59 cause verified in UBS Switzerland AG Note 28 (printed p. 33): 76,119 of
  its 82,622 CHF mn due to banks are owed to the parent bank; with the mirror position the pair is 94% of
  the big-bank category's domestic claims. ADR-0022: parent-bank positions are removed from the network
  (kept on balance sheets via EXT / external assets); expected T_A 36,588, T_L 86,809. Merged.

- 2026-10-04 cloud (branch m2-intragroup-neva): ADR-0022 coded (ADR-0023) and clearing cross-check done
  (ADR-0024). Intragroup: extract fields (parent / subsidiary / affiliated pairs, structural zeros), parent
  link and category from the SNB list (verzbankenkonzern; the column is not in verzbanken.en.xlsx), netted
  category values and shares, removed liabilities to EXT, robustness rows. 2025 main (test-only copy of the
  pending fields): T_A 36,588, T_L 86,809 CHF mn = ADR-0022 expectation; largest node share 0.218 / 0.441
  (was 0.987); max single exposure 0.099-0.218 of the volume over the band (row (a): 0.39-0.40). Row (b)
  refused: big-bank domestic claims would be -1,383 (G61). Cross-check: NEVA installed from GitHub (pinned)
  + LP/MILP reference; hand-made, random and 2025 networks with shock scenarios; max difference 1.1e-14 vs
  tolerance 1e-9 (docs/reports/clearing_crosscheck.md). `make check` green: 379 tests.

- 2026-10-04 local review of PR #10 (no credit): G63 done: `make verify-banks` passes all ADR-0022
  cells (ubs_ch 23/23; nine banks 17 + 2 structural zeros), column review confirms the 31.12.25 columns;
  the test-only copy path (conftest, `without_adr0022_block`, cross-check fallback) removed; reports
  regenerated on a clean tree (main-spec networks; cross-check max difference 1.6e-14). G61 decided from
  the SNB list (ADR-0022 amendment): row (b) dropped; G62 not needed. Merged.

- 2026-10-04 cloud (branch m2-system-state): M2 engine core pieces, spec first (4.1, 4.2, 5.2, 5.4, 7
  clarified) with ADR-0025..0028. `engine.state` (`SystemState` frozen, `build_state` from bank table +
  marginals + network: book equity = reported equity, no reported line changed; buffer = HQLA for sample
  banks, liquid assets for rest nodes; one class of non-HQLA marketable securities), `engine.firesale`
  (uniform price, vertical slice, greatest-price fixed point; checked against an independent Lambert-W
  solution), `engine.liquidity` (funding shock and run on customer deposits; buffer -> fire sale -> unmet),
  `engine.failure` (EN clearing with EXT; solvency NW <= f_E RWA, liquidity failure; only sample banks fail,
  rest nodes reported; deadweight costs; L_sys counted once per claimant). Spec 7 clarified (ADR-0028): with
  limited liability "equity loss across banks" alone breaks the "channels off -> L_sys = direct losses"
  invariant, so losses beyond equity are counted at EXT / senior creditors; L_sys = direct + mark-to-market
  (+ deadweight) is now a tested conservation property. Every channel switchable; no fire-sale, run or
  deadweight parameter has a source (G64, G65, G67: required inputs, no defaults, null in assumptions.yml).
  `make state-report` -> docs/reports/system_state_2025.md: t = 0 main spec has no negative residual, zero
  clearing shortfall and no failure on all 23 band networks. Findings: HQLA vs balance-sheet basis (G69),
  debtor_exact row negative residual for one rest node (G70). `make check` green: 435 tests.

- 2026-10-04 local review of PR #11 (no credit): ADR-0025..0028 read; L_sys accounting (losses counted
  once at whoever bears them) checked against the conservation test; liquidity-only fire-sale motive and
  f_E = 0 kept as conservative main choices. Fixed 7 ruff E501 lines in `scripts/system_state_report.py`
  (CI was red; report output unchanged), report regenerated on a clean tree. Merged.

- 2026-10-04 cloud (branch m2-engine-run): `engine.run` done, spec first (6.1 added; 4.2, 7, 10, 12 extended)
  with ADR-0029 (loop), ADR-0030 (config keys), ADR-0031 (nesting test). Per step: credit losses -> valuation
  clearing (run trigger) -> deposit flows (funding shock at step 1 for liquidity/combined; runs) -> buffer ->
  fire sale -> clearing -> failure checks + deadweight; up to T = `time.steps` ("max rounds"; no second key),
  exact fixed-point stop (`time.convergence_tol` 0). Choices: one pass per step (reaction lag = one step), failed
  banks keep clearing and stay under the rules (no resolution regime, G72), no public distress signal (G71).
  Shock input = protocol; M2 gives direct credit losses (`DirectLossShock`), M3 `credit.decisions` plugs in.
  New config keys are required but nullable; base.yaml keeps every unsourced value null, so **engine.run
  refuses base.yaml as is** (G64/G65/G67, housing/AI on, n_banks 25 vs 10: G73). `run_band` reports ranges with
  the networks at the ends. All CLAUDE.md section 6 invariants are Hypothesis properties on multi-step runs;
  scale test x1e6; nesting test vs the toy passes (draw-by-draw identity with `one_factor`, `two_bank` within 4
  SE, Prop. 1 reproduced). Findings: multi-step L_sys monotonicity with fire sales is not guaranteed (G74);
  maxent RAS fails when marginals force a zero pair (G75, random states only). `make check` green: 518 tests.

- 2026-10-04 local review of PR #12 (no credit): ADR-0029..0031 and the loop in `engine/run.py` read; order of
  a step, stop rule (exact fixed point, non-negative losses so the change term cannot cancel), refusal of null
  parameters and the gamma = 1 nesting mapping (phi = c A0 / Lb, no convexity added to the engine) checked.
  `make check` green locally (518). Merged.

- 2026-10-04 cloud (branch m3-credit-decisions): M3 `credit.decisions` done, spec first (2.1 added; 4.2, 6.1, 7,
  12 extended) with ADR-0032 (books, loss law, factor mapping, timing, config keys), ADR-0033 (adoption,
  providers, rest nodes, draw order), ADR-0034 (lending stop, `check_run`). `CreditShock` is the engine's shock
  input: books = reported mortgage / corporate books (static, no origination), large-pool loss law with theta in
  closed form (= `two_bank_theta` to 1e-9), shock magnitudes -> factor through per-segment loadings, rest nodes
  in-house (mean over b), one realization per run in a fixed draw order. Every segment parameter (approval
  share, macro loading, default threshold, LGD, two loadings) has no source: null in base.yaml, refused with the
  gap named (G76, G77). ADR-0007 neutralities are now non-trivial Hypothesis properties on full runs; theta = 0
  -> rho_A irrelevant at every alpha (Prop. 3 in the engine); nesting test second path passes (draw by draw and
  within 4 SE of `two_bank_theta`; rho_A raises only joint failure, Prop. 4(b)). Lending stop recorded; no
  balance-sheet effect while the book is static (G81). Findings: one rest node has a corporate book of -2e-10
  CHF mn (state tolerance; treated as empty, no value changed); the pilot grid has no theta, so its rho_A sweep
  would be flat by construction (G82). `make check` green: 587 tests.

- 2026-10-04 local review of PR #13 (no credit): ADR-0032..0034 and `credit/decisions.py` read. Closed-form
  loss rate checked against an independent borrower-level Monte Carlo (own code, 4e6 borrowers, theta 0.2,
  spread 0.1, b in {-0.7, 0, 1.3}): agreement within sampling error. Null segment parameters (G76, G77) and
  the theta-free pilot grid (G82) confirmed as blockers for the pilot, not for this merge. Merged.

- 2026-10-04 cloud (branch m3-aisignal): M3 `engine.aisignal` done, spec first (5.5.1 added; 2.1, 5.4, 6.1, 7, 12
  extended) with ADR-0035 (AI-signal channel), ADR-0036 (public distress signal, G71 closed), ADR-0037 (dCredit,
  G81 closed). Public stress index S_t = drawdown of the t = 0 securities portfolio (failed asset share as
  robustness row). Sample banks not failed read S_{t-1} through their own technology (multiplicative misreading
  kappa sigma_i e_i with the spec 2 (sigma, rho), one draw per run, own seed stream, so the credit draws do not
  change); reaction -> lending capacity x (1 - k_cut) and a sale down to (1 - s_sell) of t = 0 holdings in the
  step's single fire-sale round. Runs stay capital-triggered in the main specification; the public-signal link is
  an implemented robustness row. dCredit = change in new-lending capacity vs the no-shock run (no origination
  rate needed); in `RunResult`. All four AI parameters and s_run have no source: null in base.yaml, refused
  (G83-G85). Channel off reproduces the PR #13 outputs (stored from the unchanged code before the change; 1e-12
  in the test, bit for bit checked locally in review). ADR-0007 neutralities hold with the channel on (Hypothesis); alpha = 0 does NOT switch the channel off
  (in-house banks react to their own reading) - see decision below. Monotonicity: reactions in S, direct losses,
  dCredit in k_cut guaranteed and tested; a larger s_sell can lower L_sys and a higher threshold can raise it
  (engine cases, search script), none found for the shock (G87). Design rows G86, dCredit assumptions G88.
  `make check` green: 644 tests.

- 2026-10-04 local (no credit): published values collected for the null engine parameters (G64-G67, G76, G77)
  in `docs/PARAMETER_SOURCES.md`; key quotes re-checked in the downloaded documents (BCBS 2005, ZKB CR6,
  FINMA CS report, LiqO Annex 2, CAO Art. 42/42c and Annex 7, Bennett-Unal, RAMSI, Greenwood et al.,
  Cont-Schaanning). Findings: no source for a capital-ratio run trigger (CS ran at CET1 14.1%); no CHF fire-sale
  depth; no Swiss shock-to-PD sensitivity (G77 stays a labelled sweep); insurer loss rates include transfers.
  G76 mapping corrected to beta = 2R. Parameters stay null until the mapping ADR.

- 2026-10-04 local review of PR #15 (no credit): ADR-0035..0037 read. CI was red: the stored PR #13 reference
  (cloud Linux) and CI Linux differed in the last bit of one credit loss, so "same OS/arch -> bit for bit" was
  not a valid key. The golden test now compares to 1e-12 everywhere; bit identity of the channel-off path vs
  the PR #13 code was checked locally (reference regenerated from commit 85c8566 on this machine, exact
  comparison passed). ADR-0035 pt 8 decided (see decisions). Merged with main (STATUS conflict only).

- 2026-10-04 cloud (branch m3-housing): M3 `credit.housing` done, spec first (5.3.1 added; 2.1, 5.3, 5.5.1, 6, 6.1, 7,
  12 extended) with ADR-0040 (numbers: ADR-0038/0039 and G89-G94 are reserved for the local parameter-mapping
  session). One national house-price index, HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t): scenario fall h at step 1
  (types housing / combined), credit growth g = - o x mortgage-weighted lending-capacity shortfall (lending stop and
  AI lending cut of ADR-0037; rest nodes full capacity). Mortgage LGD from collateral over t = 0 LTV buckets with a
  forced-sale discount, anchored at the credit layer's LGD: LGD(h) = min(1, LGD_m + S(h) - S(1)). The housing update
  is now the first operation of a step (otherwise a loss_steps = 1 run never sees the scenario fall); losses use the
  LGD of the booking step (no re-marking, less amplifying). Consequence to keep in mind: with loss_steps = 1 (base)
  only the scenario fall reaches losses; the credit-growth feedback needs loss_steps > 1. All five parameters
  (eta, o, LTV buckets, weights, sale cost) have no source in PARAMETER_SOURCES.md: null in base.yaml, refused
  (G11, G95, G96). Golden reference of the PR #15 outputs committed separately before the change (37fb6cf); channel
  off reproduces it (1e-12), inert channel on = off bit for bit, no shock -> index unchanged, ADR-0007 neutralities
  with the channel on, same seed bit-identical, scale x1e-3 / x1e6. Monotonicity guaranteed and tested without fire
  sales, runs and AI signal; with them not guaranteed (G98; `scripts/housing_monotonicity_search.py`, 300 trials,
  no counterexample, not a proof). Design rows G97. Pilot grid not run. `make check` green: 678 tests.

- 2026-10-04 local review of PR #16 (no credit): ADR-0040 read. Collateral LGD formula (shortfall share
  max(0, 1 - (1 - c) h / LTV)) and additive anchoring at the observed LGD checked; housing_drop acting on both
  PD (factor loading) and LGD (collateral) is intended, not double counting. `make check` green locally (678).
  Merged.

- 2026-10-04 local (no credit): ADR-0038 parameter mapping. Remaining quotes checked (BoE SWP 793 p. 23, BCBS
  99.9% p. 15, SECO 97% p. 43, LiqO Annex 2 wholesale rows). Base values set in assumptions.yml / base.yaml with
  `scripts/calibrate_parameters.py` and a pinning test; `regulatory_minimum` = 0.08. Unrecorded smoke check on
  the 2025 state (AI-signal and housing off, 10 banks, 20 seeds): the engine runs end to end with these values;
  no number from it is reported. Stated in advance: at approval share 0.97 screening matters little (G90).
  G64-G67, G76, G77 closed; G89, G90 opened. `make check` green: 680 tests.

- 2026-10-04 cloud (branch m3-outcomes): M3 outcome vector and indices done, spec first (7 Tail row amended; 8
  rewritten with 8.1 cell aggregation and 8.2 indices; 9 P2 operational sentence) with ADR-0041 (aggregation),
  ADR-0042 (indices), ADR-0043 (P2 rule in code); `docs/preregistration.md` draft gains the operational rule (a test
  pins the code constants to it). `metrics.outcomes`: `run_cell` = one cell over seeds x band networks; every
  statistic per network over seeds (mean, VaR / ES at 0.95 and 0.99) with Monte Carlo SE and bootstrap CI; band =
  extremes with the networks at the ends, never a mean (so spec 7's "Tail over seeds x network draws" is no longer
  pooled: the benchmarks would get an arbitrary weight); DeltaL generalised to a paired contrast between any two
  cells (pairing checked: seeds, network digests, state); SAR with a numerical epsilon only; TTF as failure share +
  conditional mean. `metrics.indices`: PC, DC (explicit assignment only, no engine input: G101), MC (rank-rule
  decisions on a common synthetic applicant set, per segment), ASCM (caller weights, components always carried),
  ABRI (asset share reacting within w steps x speed). `metrics.inference`: the ADR-0008 rule (contiguous halves,
  cross-fit, one-sided paired bootstrap B = 9999, Holm per network, 80% of `draw_*` networks; benchmarks reported,
  not counted; pilot seeds refused). Identical cells and the ADR-0007 neutral pairs give every contrast exactly 0 on
  full engine runs; the engine-neutral P2 cell gives gap 0, not supported. No index is a risk score; no output
  carries a node label (G52). No pilot run, no parameter value added. Gaps G99-G104. `make check` green: 756 tests.

- 2026-10-04 local (no credit): ADR-0039 housing and AI-signal parameters from a second source round (quotes
  checked in the downloaded documents, SNB mortgage cube fetched). Stated in advance: with o at its lower bound
  the credit-growth feedback on house prices is tiny, and with s_sell = 0 the AI-signal channel sells nothing
  at the base; Swiss evidence (SNB FSR 2009, 2020) shows almost no lending cut in 2008 and 2020. tau_AI has no
  source (G83): runs with the AI channel need a labelled sweep. `make check` green: 681 tests.

- 2026-10-04 local review of PR #19 (no credit): ADR-0041..0043 read; ADR-0043 checked against ADR-0008 point by
  point (kappa 0 primary, at most 4 cells, contiguous halves with cross-fitting, one-sided paired bootstrap, Holm,
  80% of ensemble draws; ties against P2). Merged main (ADR-0038/0039, STATUS/GAP/CHANGELOG conflicts only);
  `make check` green (757). Holm (1979) and Acerbi-Tasche (2002) still [VERIFY] in docs/09.

- 2026-10-04 cloud (branch m3-pilot): M3 pilot grid run + runtime extrapolation + G99 (ADR-0045..0047, spec 12
  "Experiment section"). Design (grid, seeds, candidate rule, tau_AI values, size-check design) committed and pushed
  before any run (e0ebf4b). `financeos.experiments` CLI (`make pilot`, `make size-check`, `make timing`); seed
  registry; outputs archived in `docs/results/` (raw arrays not in git). Runs on the 10-bank table, 20 pilot seeds
  (1,000,000-1,000,019), band of 23 networks. Numbers below are copied from the generated reports
  (`docs/results/*/report.md`); all exploratory, pilot seeds, never a P2 decision:
  - `pilot_v1` (720 cells, AI-signal off): no failure in any rate / housing run; in every liquidity / combined
    run exactly one sample bank fails, by liquidity at step 1 (funding shock), never by solvency. So the convex
    failure costs P2 needs never respond to the credit draws at the base calibration (G112). The cross-fitted gap
    W(1) - W(alpha*) is <= 0 in all 5,520 group x network tests (alpha* = 1 on half A in 5,451); candidate set B
    was therefore decided by the tie rule only. Prop. 3 holds in the engine: DeltaL vs rho_A = 0 is exactly 0 at
    theta 0; at theta 0.2 |DeltaL| <= 86.3 CHF mn (20 seeds; CI extremes in `contrasts.csv`). Stated in advance and
    confirmed: alpha 0 -> 1 lowers mean direct credit loss by 0.6-5.2% only (approval share 0.97); the house-price
    index moves beyond the scenario fall by at most 2.2e-05 (o at its lower bound).
  - `pilot_v1_ai_unsourced` (432 cells, tau_AI {0.001, 0.01, 0.1} labelled unsourced): L_sys identical to the
    main pilot in every paired run (s_sell = 0, loss_steps 1); banks react only where a fire sale moves the index
    (144 of 432 cells); dCredit falls by at most 0.071 (G113).
  - Runtime: 9.5 ms per run on the cloud container (4 Xeon vCPUs @ 2.10 GHz, parallel efficiency 0.996; the dry run
    of the same grid measured 10.0 ms, so about +-5% between runs). rq2 as written 11.1 M runs = 7.7 h wall here;
    with theta {0, 0.2} (G110) 15.5 h; with theta x beta_spread 46.4 h; P2 primary cells only (3 cells x 11 alphas
    x 2 thetas x 200 seeds) 0.21 h (`docs/results/pilot_v1/runtime.csv`). Local: the same per-core speed is
    ASSUMED there (8 cores: rq2 x theta 7.7 h); measure with `make timing` (about 1 minute).
  - Reproducibility: the final runs reproduce a dry run of the same configs bit for bit (every raw outcome array);
    the pilot processes started from 726b662 and their manifests name ca4ad38 (the hash was read at the end; the
    only src change in between is the size check, so ca4ad38 reproduces them; fixed in b36d73f: the hash is now read
    at the start). Figures were redrawn at 16ff148 (panel titles), recorded in each manifest.
  - G99 (`g99_size_v1`, ADR-0047): on the ADR-0007 neutral null with independent seeds per alpha the pre-registered
    test rejects in 6.4-8.2% per network (1,000 replications, B 9999; > 0.05 + 2 SE) and the one-cell decision rule
    in 6.2-7.8%: liberal. The ADR-0047 proposal (selection repeated in every resample) is liberal too
    (0.066-0.083). A second proposal, the single split (alpha* on half A, gap and bootstrap on half B only), keeps
    the size (0.042-0.054; one-cell decision 0.051-0.053) at a power cost (planted gap 4 sd / sqrt(n): 0.58-0.59
    vs 0.75). Proposed change in `docs/preregistration.md` ("Proposed before freeze"); not adopted.
  - Figures (Gate G2): E[L_sys], DeltaL and failure share over rho_A for the 4 shock types x theta, band = min /
    max over networks with the extreme networks named, dashed = extreme CI bounds.
  Re-identification: one failed bank's asset share would show in F_a and the deadweight cost; these outcomes are
  suppressed in committed tables of such cells (ADR-0045 pt 10, G52). `make check` green: 780 tests.
- 2026-10-04 local review of PR #20 (no credit): ADR-0045..0047, pilot and size reports read; the pilot's single
  failure traced locally to `shock.funding_drop` 0.20 per week exceeding one sample bank's buffer plus holdings
  (unsourced, G114; the bank is not named anywhere). mypy fix: `os.sched_getaffinity` is Linux-only
  (`runner.usable_cpus`). ADR-0048 decides G99 (single split; 1,000 seeds for primary cells), G111 (theta 0.2),
  G112 (base tier reported + stress tier chosen at alpha = 0 only by `pilot_v2`), G110 (theta in rq2) and opens
  G114. `make check` green (780).
- 2026-10-04 cloud (branch m4-p2-design): ADR-0048 implemented (ADR-0049, ADR-0050). Designs committed and pushed
  before each run (8c70533, c8c0589). Numbers copied from the generated reports:
  - P2 test: `metrics.inference` decides on the single split (alpha* on half A, T and its paired bootstrap on half
    B, B = 9999); the cross-fitted gap is a reported secondary statistic. Spec 9 and the pre-registration draft's
    operational rule rewritten; ADR-0008 / ADR-0043 carry amendment notes.
  - `g99_size_v2` (same pool as v1, fresh replication streams, 1,000 replications): per-network size 0.060 / 0.047
    (rate / combined) at 200 seeds x 11 alphas, 0.045 / 0.051 at 20 x 3, 0.037 / 0.036 at 1,000 x 3; every setting
    within 0.05 + 2 SE, so the run continued (G99 closed). Power at a planted gap of 2 sd / sqrt(200): 0.14 at 200
    x 11, 0.68-0.71 at 1,000 x 3 (also fewer alphas). 1,000 x 11 not size-checked (pool limit, G115).
  - `pilot_v2` (alpha = 0 only, enforced in code and tested; 108 ADR-0038 row vectors x rate / housing / combined,
    50 seeds, pilot band; 372,600 runs; a repeat reproduced every raw array bit for bit): **no row vector has a median
    solvency-failure share in [0.10, 0.90] for any shock type, so the stress tier is empty.** rate: no failure in
    any run; housing: median 0 in 107 row vectors, 1 in one; combined (G114): 0 in 50, 1 in 57, 0.92 in one. In
    323 of 324 cells all or none of the 50 seeds fail on every network: failures do not respond to the credit
    draws. Combined solvency failures always come with liquidity failures from the unsourced funding shock. Lower
    approval shares lower failures (screening), so the approval rows are not "more severe" (ADR-0050 pt 11).
  - rq2: theta {0, 0.2} in the grid; primary base tier and beta_spread {0, 0.2} sensitivity as 1,000-seed variants;
    no experiment section (freeze). Runtime (`docs/results/rq2_runtime_v2/`): grid 15.5 h, variants 1.6 h, total
    17.0 h wall on the 4-core container (pilot_v1 rates; combined stress cells cost 2.2x the pilot_v1 rate).
  - G114 label `caveats` on every liquidity / combined row, figure title and report header; `CAVEATS.md` next to
    the older archives. Pre-registration "Proposed for freeze" rewritten; nothing frozen.
  - Gaps: G99, G112 closed; G110 narrowed; G114 labelling done (source still open); G115, G116 opened.
    `make check` green: 801 tests.
- 2026-10-04 local (no credit): G114 closed by ADR-0044. Funding shock sourced: FINMA CS report (p. 34 base CHF
  370bn, p. 63 October 2022 outflow CHF 92bn), CS 1Q23 release, SVB 10-K and Fed review, all CHECKED on the page.
  Base `funding_drop` 0.0625 per week (was 0.20, unsourced); rows 0.075 and 0.2311. With the base no node fails at
  step 1 (checked on one liquidity run). `pilot_v1` outputs keep the label "funding_drop unsourced".

- 2026-10-06 local audit (no credit), `docs/AUDIT_2026-10-06.md`: no code error; base calibration consistent
  with the SNB's qualitative stress results for large banks; the pilot's "no credit-driven failure, small AI
  effect" follows from three modelling choices (AI acts only on accept / reject at a = 0.97; failure at zero net
  worth; only the 10 largest banks). With f_E = 8% of RWA failures start at factor 3.4 instead of 4.5
  (`scripts/audit_2026_10_06.py`). The PD-bias channel (shared model understates PDs, so capital, provisions and
  limits of all adopters together) is missing; sources checked. `pilot_v2_f0625` (pilot_v2 with the ADR-0044
  funding shock, rule unchanged): stress tier selects one combined row vector (q 0.9999, approval 0.97, illiquid
  depth, run-off 10%, trigger 0.128; median share 0.38); rate and housing none. G114 caveat now only for an
  unsourced funding_drop. Freeze and G116 on hold until Suat decides the audit's next steps.

- 2026-10-06 ADR-0051 (local): main failure rule f_E = 8% of RWA (zero-equity rule now a robustness row); PD-bias
  channel approved as a scope addition by Suat (design session next); freeze and G116 on hold; G117-G119 opened.
  Suat's direction (2026-10-06): FinanceOS must end up answering what banks and supervisors need; the plan is a
  base that is improved after every step ("Opportunities" below).

- 2026-10-06 cloud (branch m4-pd-channel-design): **PD-bias channel designed, no engine code** (spec 2.2, ADR-0052,
  `docs/06_PRODUCTS.md` section 7). Error law: the coefficient draw b alone gives no first-order PD error (shown in
  closed form), so a level (calibration) draw y with the law of b (scale sigma_i sqrt(theta), provider-shared with
  rho) is added: no new scale parameter. Reported PD = the model's development-sample calibration (pool average,
  closed form; checked against direct quadrature). Capital use: IRB risk weights (BCBS 2005; constants beyond the
  checked ones [VERIFY], G120) on verified IRB coverage only (missing -> standardised); the data are the reported
  RWA, the truth is data + gap; failure and run triggers on the reported ratio (ADR-0051 pt 2d), the true ratio a
  diagnostic. **Consequence stated in advance: the main specification changes no existing outcome**; it adds
  requirement gap, hidden shortfall, hidden failures and detection lag (Q1); loss effects are rows (true-view
  trigger, `constant_ratio` capital response, unsourced). Provisions use designed (diagnostic under the gross loss
  basis; moves net worth only with the G78 provision-netted basis), limits use a slot (no data, G122).
  Calculations (`scripts/pd_bias_design.py`, numbers in ADR-0052 "Computation", copied from the output): b alone
  makes a model overstate its PD (+4% at |b| = 1, theta 0.2); with y the in-house mean reported PD is above the true
  one (+37% mortgage, +28% corporate), so the law cannot produce Behn et al.'s systematic understatement, which
  becomes a separate AI-independent row (g_sys 0.1429 / 0.55); Rajan, Seru & Vig give Theta_RSV = [0.0176, 0.4886]
  at sigma_H (upper bounds, readings [VERIFY] G121), which contains the primary 0.2; Behn's 76% capital gap is not
  reproduced at pool level (4.5%-29.3%). G117 narrowed; G120-G125 opened. `make check` green: 819 tests.

- 2026-10-06 local review of PR #24 (PD-bias design, no credit): ADR-0052 and spec 2.2 read; design accepted as
  written. Noted: the main specification changes no loss by construction (reported-data anchoring, reported
  trigger, no capital response): the channel's main answer is Q1 (hidden shortfall, detection lag); loss effects
  come from the true-view and `constant_ratio` rows, so the capital response is the decisive source gap (G126).
  The in-house mean PD overstatement (+37% / +28%) comes from the index-median-unbiased level draw; the
  mean-unbiased centring stays an alternative row. Local before implementation: G118, G119, G120, G121, G126.
  `make check` green (819).

- 2026-10-06 local (no credit): ADR-0053 closes G118, G119, G120, G126 and narrows G121: IRB constants (Swiss
  Basel III final: scaling 1.0, PD floor 0.05%), IRB coverage of the 10 banks (`irb_coverage_2025.yaml`: 3 IRB, 6 SA
  only, 1 unknown -> SA), output and Swiss mortgage floors 72.5% with phase-in, provision mapping, capital-response
  rows sourced as bounds. Correction: Behn et al.'s PD gap is 0.31-1.52 pp (Table II) and mainly attributed to
  under-reporting; the earlier "0.5-1.1 pp" reading in the audit and ADR-0051 was wrong. G127 opened.

- 2026-10-06 cloud (branch m4-pd-channel): **PD-bias channel implemented (ADR-0054) and first exploratory pilot
  `pd_pilot_v1` (ADR-0056)**, in the order of ADR-0052 pt 17. (1) Golden outputs of the c60facb engine committed
  before any engine change (`tests/golden_pr25.py`, 23 cases incl. regulatory_minimum runs and the 2025 state);
  channel off and main specification on reproduce them (1e-12) and each other bit for bit. (2) Config `pd_bias`
  with the ADR-0053 values, SA weights and limits null, pinned to assumptions.yml; `channels.pd_bias: true` in
  base.yaml. (3) `data.build` reads `irb_coverage_2025.yaml` (3 IRB, 6 SA only, 1 unknown -> standardised; two
  corporate shares clipped to 1; provision basis `incurred` for all, G127). (4) `credit.pdbias`: closed forms
  (checked against Gauss-Hermite and direct quadrature), IRB risk weight reproducing the Basel II Annex 5 values,
  stream (2,). (5) `engine.run`: realization before the t = 0 clearing (same generator use), trigger view, breach
  diagnostics, capital rows coded additively, gap bound (true IRB RWA >= 0, G128); Hypothesis: theta = 0 nests
  every anchor x trigger x response row bit for bit, ADR-0007 (a), (b) for every new outcome. (6) Outcome columns +
  G52 suppression. (7) `scripts/pd_bias_design.py` on `credit.pdbias` with ADR-0053 readings; ADR-0055 re-reports:
  **Theta_RSV = [0.0370, 0.3447]** at sigma_H (R-a, one-year target 0.0721, ratio 0.45; M_RSV 3.20 at theta 0.2),
  q = 0.999 root 0.0370; Behn rows 0.1348 / 0.4984; pool-level capital gap 4.1%-21.5% (76% not reproduced, G121).
  (8) Pilot design committed and pushed before the run (ADR-0056, e73e2f5); 288 cells x 50 seeds (block
  `pd_pilot_v1`) x 23 networks = 331,200 runs, 1,756 s on 4 workers. Numbers copied from
  `docs/results/pd_pilot_v1/report.md` (exploratory, pilot seeds, never a P2 decision):
  - Stated in advance and confirmed: main row = channel off bit for bit in all 18 paired cells; theta = 0: every row
    = main bit for bit and RG, HS, HF, dE exactly 0; mean RG < 0 at alpha = 0, theta > 0 (6 of 6 cells); RG does
    not depend on the network; **HS = 0 and TS^true(T) = 0 in every run**, so **PC* = "none" for every X and theta**;
    no row changes a loss: max |L_sys(row) - L_sys(main)| = 6.55e-11 CHF mn (rounding), F_n = 0 in every run of
    the pilot (no failure, no breach in either view in the combined scenario at the base calibration).
  - Q1 (main, theta 0.2): mean RG -389.5 to -127.1 CHF mn (RG share of reported RWA -0.98% to -0.32%); the
    upper tail grows with concentration for one provider: RG p99 1'292.4 at alpha 0 to 2'346.5 at alpha 0.8-1.0 (50
    seeds: p99 rests on one run; CIs in the table); requirement coverage CR 0.963-0.978. theta 0.037: mean RG -5.1 to
    -36.7, p99 522.4-1'183.6, CR 0.981-0.989. Adopter / in-house splits mostly suppressed (1-2 IRB banks, G52).
  - Q2: PC* none (HS, TS^true never positive; no loss effect in the true-view and capital rows). Q3 (output floor):
    not computable (data contain the floor under reported_data; SA weights null, G127).
  - Rows: constant_ratio adds equity on average (mean dE 591.4-1'495.3 CHF mn at theta 0.2, 54.8-143.0 at
    0.037; partial_ratio 212.9-538.3 and 19.7-51.5), as stated; no loss effect because no bank comes near a failure or run threshold.
  - Not as noted before the run: the gap bound bound in 48 of 2,700 bank x seed-cells at theta 0.2 (reported_data
    rows), more often than the pre-run check of RWA <= 0 suggested (ADR-0054 observation, G128).
  Reading: with this sample (3 IRB banks with equity / RWA 0.203-0.244) and the base combined scenario, a
  shared model's PD error moves the true minimum by at most about 1% of RWA on average (RG share -0.32% to
  -0.98% at theta 0.2) and the requirement by up to 2'346.5 CHF mn in the 1-in-50 tail, but never enough to
  hide a breach of the 8% minimum; this is a statement about the sample and calibration, not about shared
  models in general (ADR-0056 pt 9.5). Also: cross-check MILP reference made robust to a HiGHS solve error
  (pre-existing, seed 4096). G128 opened. `make check` green (876 tests).

- 2026-10-07 local review of PR #26 (no credit): ADR-0054..0056, `credit.pdbias`, the `engine.run` diff and the
  report read; independent adversarial code review; `make check` green locally (876). Design followed; IRB formula,
  Annex 5 golden values (atol 0.006 pp), theta = 0 nesting, golden file (committed alone on c60facb, overwrite
  refused) and the main-view code path (state untouched, same first generator use) confirmed; ADR-0056 committed
  before the run (git times). Five report numbers spot-checked against the CSVs. Notes, no result changed:
  (a) the pilot has no discriminating power for Q2: no breach in either view in any run, so PC* "none" says that
  nothing breaches 8%, not that concentration does not matter; (b) "p99" over 50 seeds is the sample maximum (one
  run); (c) the golden comparison against the pre-change engine is allclose 1e-12 (as specified), bit for bit only
  on vs off; (d) the gap bound is one-sided and raises the most negative RG values: biased toward the null, and
  report check 4 counts it; (e) stream-key collision bootstrap (k,) vs level draws (2,) at seed 4,000,000 (G129);
  (f) G52: system RG is a sum over exactly 3 IRB banks and neighbouring alpha cells differ by one bank's switch, so
  differencing approximates one bank's simulated adopter effect; it is a latent model draw, not a statement about the
  bank, so kept, but the 3-bank system aggregate is the floor of what may be shown; (g) LGDs 0.21 / 0.309 are one
  bank's CR6 averages used for all IRB banks (caveat, with G128). New: G129, G130 (requirement view beyond 8%).

- 2026-10-07 local (no credit): **the Swiss sectoral mortgage floor binds at all three IRB banks** (ADR-0057). Each
  bank's Pillar 3 CMS2 table gives the SA-BIZ recalculation of its IRB books and OV1 line 5a the floor adjustment
  (ZKB 10,153; Raiffeisen 28,516; BCV 1,685 CHF mn; `irb_floor_2025.yaml`). Mortgage IRB RWA are 0.42 / 0.32 / 0.26 of
  SA-BIZ against a floor of 0.60 (CAO Art. 77 para 2, Art. 148e, 2025), so an IRB mortgage risk weight would have to
  rise 1.4-2.3 times before the floor stops binding. Decision: floors in both views (regulatory true requirement);
  unfloored kept as the `economic` diagnostic; `pd_pilot_v1`'s RG is economic and its no-breach result unchanged.
  Q3 gets a data answer without an engine run: at these banks the floor already neutralises the mortgage part of a
  shared PD model's capital channel; the channel runs through the corporate books (IRB / SA 0.53-0.66). G127 SA part
  closed for the IRB banks. Also G130 data (ADR-0058): each bank's disclosed going-concern requirement, 13.0-15.26%
  of RWA (9 of 10 banks; IRB banks zkb 13.84, raiffeisen 14.602, bcv 14.0 incl. Pillar 2 add-on), as a diagnostic
  threshold next to the 8% failure rule.

- 2026-10-07 cloud (`claude/epic-euler-qboldi`; Suat asked for branch `m4-pd-floors`, the session's designated branch
  was used, see PR): **ADR-0057 / ADR-0058 implemented (ADR-0060) and the PD pilot re-run (`pd_pilot_v2`, ADR-0061).**
  - Order kept: golden of the unchanged engine first (`tests/golden_pr27.py`, 56 cases, own commit df9b57f, pushed);
    spec 2.2.5 / 2.2.5a / 2.2.10 / 2.2.11 and ADR-0060 before the code; ADR-0061 + config committed and pushed
    (ea8bcc4) before the run; report code written during the run.
  - Data: `data.floors` reads `irb_floor_2025.yaml` and `capital_requirements_2025.yaml` into the bank table (book
    anchors P / S per segment, OV1 5a, KM1 4a, output-floor base, applied output floor, r_i with lower-bound flag,
    total capital ratio). Cross-table checks C1-C5 pass (CMS2 total a = OV1 3 + 5 + slotting + 5a within 1; CMS2
    c - a = d - b within 1; ZKB's class differences CMS2 a - CR6 sum to OV1 5a exactly). Reported: one IRB bank's
    KM1 4 - 4a (1,849) differs from OV1 line 28 (1,842) by 7 CHF mn. **The theta = 0 reconciliation does not hold
    within rounding** (reconciliation report section 8): the floor at 0.60 x CMS2 b gives a mortgage floor
    adjustment of 4,589 vs OV1 5a 10,153 at B-EA72 (its mortgage part of 5a is 4,696: the rest sits on corporate
    classes), 20,962 vs 28,516 at B-6064 (its output floor binds, total within -5.2), 2,477 vs 1,685 at B-E708
    (+792, +4.0% of RWA). Not hidden, not recalibrated: G134.
  - Engine: regulatory measure (floors in both views, delta form against the data, book-level bound) under the
    existing names, economic measure (`_econ`, the pd_pilot_v1 definition), requirement view (TS_req, HS_req,
    hidden r_i breaches, lag, HB_min_undetected); losses of channel-off and main runs equal the 2d3b9ac golden
    (1e-12), every `_econ` outcome equals the 2d3b9ac PD outcome. **ADR-0057 pt 5 qualified** (ADR-0060 pt 9): the
    inequality holds per floored book, at the bank total only when the books' changes share a sign. Diagnostic
    rows (`diagnostic_of`) give the Q-C rows as exact pairs of the main runs (tested bit for bit against full runs).
    G129: bootstrap-seed check. Bug fixed: `irb_source: all` built a (n, 1) coverage (never exercised before).
  - `pd_pilot_v2` (3,767,400 runs, 504 cells + 1,134 diagnostic cells, 100 seeds, 23 networks, 10,457 s on 4
    workers; `docs/results/pd_pilot_v2/`). Read against ADR-0061 pt 7:
    1. Main = channel off bit for bit; theta = 0 hides nothing in any non-shift row (checked on the raw arrays).
    2. ADR-0057 pt 6 held: summed upward requirement gap regulatory / economic = 0.150 (theta 0.037) and 0.197
       (theta 0.2) in the main and q0.9999 rows; mean Req_unc 29-129 CHF mn (regulatory) vs 187-570 (economic);
       the largest single run 487 vs 2,130 CHF mn. In the stress corner (approval share 0.5) the ratio is 0.74-0.78.
    3. ADR-0058 pt 4 held in the base: no true r_i breach that the reported view misses (main, q0.9999); in the
       stress corner 12 of 745,621 true r_i bank-run breaches were never reported; no true 8% breach was ever
       missed by the reported view in any row. In q0.9999 the hidden shortfall at r_i is small (mean 2.1-4.4 CHF mn,
       largest run 251.5 CHF mn) at banks that breach r_i in both views.
    4. Q-C (main and q0.9999, all cells): the sectoral mortgage floor (0.60) removes 70-84% of the expected upward
       gap; raising it to 0.65 / 0.70 / 0.725 adds at most 4 points; the applied output floors remove 25-41%; 0.725
       for every bank removes 0% (it binds for no bank in any run); both floors together 75-88% of the economic gap.
       **Stress corner: the sectoral floor removes nothing (share -0.24 to 0: with mortgage and corporate changes of
       opposite sign the floor keeps the corporate increase, ADR-0060 pt 9), the output floor 10-47%.**
       Requirement element: where true 8% breaches occur (stress corner), a reported r_i breach flags every one at
       or before its step (early-warning share 1.0).
    5. Q2: PC* "none" for every X. **This says nothing approaches 8% or r_i in a way the reported view misses with
       this sample (3 IRB banks, headroom 4.1-12.1 pp) and calibration; it does not say provider concentration is
       unimportant.** In the main row the mean upward gap falls with concentration (alpha 1 vs 0).
    6. What-if rows (theta 0 to 0.2, alpha 0 and 1): Behn's 0.498 understatement leaves 232-361 CHF mn of upward
       requirement gap in expectation after the floors (economic 1,416-1,699); `irb_source: all` gives 422-1,143
       CHF mn (largest run 5,377) and most of the base-scenario hidden r_i breaches (0.01-0.13 per run at theta
       0.2; Behn 0.498 up to 0.04).
    Not as expected: the book-level non-negativity bound binds in 7.3% of IRB bank x seed-cells at theta 0.2 (main;
    0 at 0.037): the pool-PD scale of a book exceeds the bank's book RWA (G128 at book level); it raises only the
    most negative RG values. One standardised bank's book equity / RWA (0.143) is below its r_i (0.153) at the data
    (disclosed ratio 17.79%): the book-equity proxy (G136), so TS_req in the main row is about 10.8 bn CHF in both
    views and is not a PD-channel quantity. `make check` green (899 tests).
- 2026-10-08 local review of PR #30 (no credit): merged main (STATUS / CHANGELOG / GAP entries of PR #28 / #29 kept
  side by side). On macOS arm `tests/test_engine_floors.py::test_golden27_rows_with_floors_null` failed by 2.3e-11
  CHF mn on an `_econ` RG (a difference of RWA sums; golden written on Linux): the tolerance of that comparison is
  now abs 1e-9 CHF mn, as other RG comparisons in the suite; no engine change. ADR-0060 read against ADR-0057 /
  ADR-0058: delta form, nesting, the pt 9 qualification of ADR-0057 pt 5 (correct: my pt 5 argument held per book,
  not at the total) and G134-G136 accepted. Follow-ups done locally after the merge so that the `pd_pilot_v2`
  manifest hashes stay valid: G135 (BCV OV1 line 26 reads 72.5%, PDF page 10; same value as the text), G134 (where
  each IRB bank books its floor), G136 (KM1 rows 1-3), and the G133 module (PR #31) aligned with `data.floors`.
- 2026-10-07 local (no credit): **bank table extension staged (G43, ADR-0080)**: selection rule written before any
  extraction (SNB categories cantonal / regional; the 15 largest not in the sample + 5 category 4-5 banks below CHF 5 bn
  that publish RWA). 20 banks extracted, 17/17 cited fields page-checked for each (three wrapped labels re-read by
  hand), all on SA or the small-bank regime (IRB count stays 3). Staged outside the sample until the cloud PD session
  is merged; the switch (SNB list, IRB coverage, requirements, rest-node reconciliation) gets its own ADR. G150, G151.
- 2026-10-07 local (no credit): **switch inputs staged for the 20 banks**: `staging/snb_list_2025_additions.yaml`
  (UID, SNB name and category match the build's own check for all 20; valiant = Valiant Bank AG under a non-bank
  holding; cross-category banks inside blkb, gkb, bancastato listed for the report) and
  `staging/capital_requirements_2025_additions.yaml` (KM1 12a-12e, total capital ratio, FINMA category where stated,
  SA-only evidence and OV1 total per bank; every cell found on its page by script except bcge's image OV1). Observed:
  12e from 11.91 (category 5) to 13.68; no Pillar 2 add-on stated at any of the 20; all SA only. What remains for the
  switch ADR: merge, rest-node reconciliation, tests.
- 2026-10-08 local (no credit): **Pillar 3 disclosure layer (G133, ADR-0082)**: `financeos.data.pillar3` (one loader,
  units normalised) and cross-table checks run in the test suite on the committed files: KM1 12e = 8% + 12a + 12b,
  12a -> FINMA category built from the banks that state it (a 12a value never maps to two categories; banks that do
  not state it get an `inferred` label), KM1 row 4 = OV1 total = extract rwa (the CMS2 / OV1 identities stay in
  `data.floors` C1-C5). All checks pass on the 10 sample + 20 staged banks; `scripts/pillar3_checks.py` prints them.
- 2026-10-08 local (no credit): **sample switch built (ADR-0081)**: the 20 extracts and their SNB, IRB-coverage and
  requirement entries merged into the committed files; named samples `samples/2025_v1.yaml` (10 banks, default,
  bank-table digest unchanged and pinned) and `2025_v2.yaml` (30 banks); `scope_uid` in the SNB list for Valiant
  (group head = extract scope). **v2 builds but its rest node "cantonal banks" is negative** (group-scope banks vs
  the parent-company SNB aggregate; G152), so no v2 run until the scope ADR. G135 closed (BCV OV1 line 26 = 72.5%,
  page 10). G136 data: `regulatory_capital_2025.yaml` (KM1 rows 1-3 for 30 banks, SIB going-concern capital; every
  cell page-checked; total capital / RWA = KM1 row 7 within 0.05 pp everywhere).
  G134 data: `sectoral_floor_scope_2025.yaml`: ZKB books 54% of its sectoral floor adjustment on corporate classes
  (CMS2 a - CR6 per class sums to OV1 5a exactly); Raiffeisen states the floor also offsets corporate F-IRB; BCV
  gives no split. Reading for Q-C: the floor reaches corporate mortgage-backed exposures, which `pd_pilot_v2` keeps
  unfloored, so its regulatory corporate pass-through is an upper bound at ZKB (ADR before a corporate-floor row).
- 2026-10-08 local (no credit): **G152 closed (ADR-0083)**: v2 rest nodes use the SNB group-basis aggregate in
  categories with a group-scope sample bank (cantonal, regional, Raiffeisen), the parent basis elsewhere (big banks:
  the group basis would give -52 bn interbank liabilities). No negative rest node in v2 except the v1 Raiffeisen
  equity residual (-94.8); v1 unchanged (parent basis, digest pinned). v2 is usable; the first v2 pilot needs its
  design ADR and a sample config key.
- 2026-10-08 local (no credit): **G136 closed (ADR-0084)**: requirement view on regulatory capital (book net worth
  plus each bank's disclosed capital minus book equity; KM1 row 3, going-concern capital for SIBs), config
  `pd_bias.requirement_numerator` (main `regulatory_capital`, row `book_equity` = pd_pilot_v2, pinned in its
  config). Build check row 3 / row 4 = row 7 passes for all 30 banks; at the data no bank is below r_i any more
  (book equity: one); losses unchanged (tested).
- 2026-10-08 local (no credit): **research programme (ADR-0087) and R1 model-sharing map (G153)**. Suat's goal:
  researchers should want to take the project up and develop it. Found in the banks' own 2025 reports: 13 of the 30
  sample banks state one shared provider (RSN Risk Solution Network AG) as their corporate / SME rating system or PD
  data source, several with a common default-data pool; 3 IRB banks state own models; no bank states AI / ML in
  rating or PD models. `model_network_2025.yaml` (179 quote fragments page-checked); shares by
  `scripts/model_network_shares.py` (13 banks: 20.2% of sample total assets, 38.3% of the cantonal and regional
  sample banks' due-from-customers). Lines R1-R4 (map, model-error comovement from CR9 / EBA Pillar 3 Data Hub,
  engine on the observed network, research platform): G153-G156.
- 2026-10-08 local (no credit): **R2 design (ADR-0088) and synthetic power check**: `financeos.empirics.comovement`
  (two-way residuals, excess within-group correlation, within-category permutation test) and `scripts/r2_power.py`
  (`docs/results/r2_power/`): on panels of the Arm A size the test holds its level (0.045) and detects an extra
  group factor of 0.15 / 0.20 of the variance with probability 0.72 / 0.93 (10% missing cells: 0.68 / 0.85), before
  regional confounding. Historical annual reports 2015-2024 located and checked for 278 of 300 bank-years (PDFs in
  the git-ignored raw folder).
- 2026-10-08 local (no credit): **R2 Arm A loss panel** `data/external/banks/history/loss_panel_2015_2024.yaml`: credit-loss
  line, due from customers and mortgage loans for 30 banks x 2015-2024 from each year's annual report (url + sha256,
  page, verbatim cell); 843 cells found on their pages by an independent script; 281 of 300 bank-years with a loss
  value; scope breaks (2 banks) and restatements noted. Not analysed: the canton x year controls of ADR-0088 come
  first.
- 2026-10-08 local (no credit): **R2 Arm A result (ADR-0090, run once; `docs/results/r2a_v1/`)**: no excess
  credit-loss comovement within the 13 banks that state the shared rating-model provider, relative to the other 17,
  after year and bank effects and home-canton unemployment (SECO via BFS): main Delta -0.016, one-sided p 0.60;
  rows (a)-(e) Delta -0.026 .. 0.008, p 0.37 .. 0.65; leave-one-out -0.041 .. 0.015. Reading (ADR-0090 pt 7): no excess
  comovement detected at the power of `docs/results/r2_power/` (synthetic: about 0.6 at 0.10 of the variance). Caveats:
  2016-2024 was a decade of very low credit losses; membership is the 2025 statement applied backwards (dilutes
  towards 0). For the research question this is evidence that, in Swiss data so far, sharing a rating model has not
  shown up as correlated losses; whether it would in a credit downturn is what the engine (R3) is for.
- 2026-10-08 local (no credit): **`pd_pilot_v3` (30 banks, ADR-0086; 4,512,600 runs; `docs/results/pd_pilot_v3/`)**.
  First run (3f180b2) failed the stated check "theta = 0 hides nothing" through `HB_min_undetected` (8% part on book
  NW, r_i part on regulatory capital): corrected in ADR-0089 with a test that fails on the old definition; re-run
  unchanged in design and seeds (26820fc). Read against ADR-0086 pt 6:
  1. Main = channel off bit for bit; theta = 0 hides nothing in any row: **yes**.
  2. The 20 added banks (SA) carry no hidden quantity; regulatory upward gap of the same order as v2 (main mean
     Req_unc 22.8-115.8 CHF mn vs v2 29-129).
  3. TS_req at t = 0 is 0 in every main run (regulatory capital); the book-equity row shows the v2-type artefact
     (1,621 CHF mn at t = 0).
  4. No true 8% or r_i breach missed by the reported view in any row, base or stress.
  5. Corporate floor row (ADR-0085, upper bound at the one bank where it is identified): removes 46-68% of the
     remaining expected upward gap in the base and 68-75% in the stress corner, where the sectoral mortgage floor
     removes nothing (-0.16..0, as in v2). The sectoral floor removes 77-85% in the base; applied output floors
     25-44%.
  6. Stress corner (every stress dimension at its most severe level): up to 24 of 30 sample banks fail in a run
     (mean over cells 20.4), through credit and liquidity losses; hidden PD gaps add no failure.
  Reading: on 30 banks the shared-model PD channel stays contained by the Swiss floors in the base; in the stress
  corner containment depends on whether the sectoral floor reaches corporate mortgage-backed exposures, which only
  one bank's disclosure lets us identify (G134).
- 2026-10-08 local (no credit): **corporate floor row (ADR-0085, G134 partly)**: field `corporate_floor_adj` (ZKB
  5,457 = CMS2 a - CR6 over corporate classes; Raiffeisen / BCV not identified: Raiffeisen's 5a fits an
  all-mortgage floor at an effective 70% within 8 CHF mn) and Q-C row `pd_bias.corporate_floor: data` (floor binds
  at the data, absorbs the first a_c of an increase; with the main form it brackets the corporate containment).
- 2026-12-20 local (no credit): **demo and presentation layer (ADR-0091)**. `financeos.showcase` + Streamlit
  dashboard (`make demo`: Overview, Data layer, Theory lab, Live engine, Results, Reproducibility) + static one-file
  page `docs/showcase/index.html` (`make showcase`, also `make figures`). Numbers only from committed files or live
  code; live engine runs labelled exploratory, seeds `demo_live` 9,100,000+; no per-bank outcome; bank groups with
  fewer than 3 banks merged (a test caught the single-bank group labels). Live exploratory reading at severity 1.4,
  theta 0.2, 50 seeds: L_sys about 1.65x the direct credit loss, the three adoption worlds within about 1% of each
  other; failures rise from 0 to 30 between severity 1.0 and 2.0. `make check` green: 983 tests. Theme pinned light (`.streamlit/config.toml`).
  Follow-ups the same day (PRs #43-#45): dashboard on `st.navigation` (pages in `apps/dashboard/ui.py`, one URL
  each); live page shows the paired adoption effect L_sys(alpha) - L_sys(0) on the same seeds with a 95% interval
  (severity sweeps capped at 20 seeds); at the base model the interval lies below zero at every severity (the more
  accurate shared model lowers loss; no fragility wedge at this calibration). Printable PDF (`make showcase-pdf`,
  A4 pages, charts redrawn at print height). Manifest records the code tree id (survives squash merges), input
  hashes (configs, bank and SNB data) and the repository counts; a test fails when the committed page is stale.
  Research API (ADR-0092): `financeos.api.run_scenario` / `equilibrium` per docs/06 section 5; seeds only in
  registered exploratory blocks; ensemble band reported per network; the demo explorer delegates to it (outputs
  identical on 12 scenarios x 6 seeds). MkDocs site `make docs` (strict) with quickstart and API pages.
  Design system (ADR-0093): one token set (`showcase/theme.py`) for the static page/PDF (12 A4 pages), dashboard
  and docs; self-hosted OFL fonts (no remote request); redesigned static page and dashboard overview; desktop
  and 390 px checked with no overflow or clipped chart text.
  Packaging (ADR-0094): version 0.1.0 installs with pip from GitHub. The API inputs are bundled at their
  repository paths. In CI the installed wheel gives outputs identical to the checkout under locked dependency
  versions. Locally: Python 3.11 agreed to 2.1e-12 relative (older numpy), and the documented `git+` install ran
  the quickstart. Not on PyPI (Suat decides).
- 2026-12-21 local (no credit): **engine equilibrium, planner and EXT (ADR-0095, spec 3.1)**.
  `financeos.counterfactual.adoption`: explicit adoption profiles (`adoption.assignment: profile`; the by-size
  profile reproduces the by-size run bit for bit), private cost CL_i + ell E0_i F_i per seed, Gauss-Seidel best
  responses from all-adopt and none-adopt, planner alpha* on seed half A (by-size grid), EXT on half B with a
  percentile-bootstrap CI; aggregates only. Exploratory run `equilibrium_v1` (`docs/results/equilibrium_v1`, git
  `01ced99`, 200 seeds, 23 networks, 8 rows: main and stress corner, theta 0 / 0.2, ell 0 / 1; PD-bias channel
  off; 6,265 s on 9 workers; an earlier run from a dirty tree gave identical per-network lines). Result, stated
  with its scope: every start converged to full adoption, the planner's alpha* is 1 on every network, so EXT = 0
  by identity (368 of 368 equilibria); W falls strictly with alpha on both seed halves in every row and network;
  every bank strictly prefers adopting at the equilibrium (smallest mean deviation gain 0.675 CHF mn). No
  adoption externality appears in this specification. A red-team review found no correctness bug; its two
  findings (non-converged starts in band extremes; runtime estimate) are fixed / noted.
- 2026-12-21 local (no credit): **exact Shapley attribution over five channels (ADR-0096, spec 8.3)**.
  `financeos.counterfactual.shapley`: players ai_correlation (rho_A vs 0, accuracy unchanged), clearing, fire sale,
  housing, run; AI-signal off, default costs on and PD-bias off in every coalition (G159); per-seed exact Shapley over
  the 2^5 coalitions with an efficiency check, paired bootstrap, band over networks and the full coalition table.
  Exploratory run `shapley_v1` (`docs/results/shapley_v1`, git `6df2dc1`, 200 seeds, 23 networks, 6 rows, 1,545 s;
  largest efficiency error 3.7e-16). Reading from the report: in the main rows no bank fails in any coalition, the
  housing channel carries 99% or more of the total (total = loss the channels add, v(all on) - v(all off), about
  4,270-4,290 on a no-channel loss of about 40,100 CHF mn; not a share of L_sys) and clearing, fire sale and run are null by identity;
  ai_correlation is null by identity at theta 0 and its CI covers zero at theta 0.2 (share about 0.7%). In the
  stress corner run and fire sale carry about 56% and 41% of a total of about 330,000 CHF mn, mostly through their
  interaction (run alone 66,848, fire sale alone 18,870 = no amplification, both 318,354 on every network at
  theta 0.2, alpha 1), housing about 1-3%, clearing below 1%, ai_correlation about 0.3% with a CI covering zero.
  A red-team review found no correctness bug; its findings (non-finite values pass the efficiency check, tolerance
  scale, total share below epsilon, bootstrap streams, custom player sets) are fixed.
- 2026-12-21 local (no credit): **demo screens for the equilibrium and Shapley runs (ADR-0091 pt 8)**. Static page:
  two new sections ("Does private adoption match the planner?", "Which channel carries the loss?") with the
  planner's curve W(alpha) per row and the private equilibrium marked, a Shapley forest per row (range over networks,
  extreme bootstrap bounds, players zero by identity marked), the sorted 32-coalition dot plot with the fire-sale x
  run interaction highlighted, and two evidence lines; every sentence is formatted from the committed tables
  (`sources.shapley_reading`, `interaction_reading`, `equilibrium_reading`; row names from `row_title`). Shares are
  labelled as shares of the loss the channels add, never of L_sys. Dashboard: tabs "Equilibrium vs planner" and
  "Channel attribution (Shapley)" with scenario and outcome selectors; Shapley removed from "Planned". Provenance of
  runs without a run count now reads "23 networks x 200 seeds per row" (it read "runtime measurement").

- 2026-12-21 policy layer (ADR-0097, spec 2.3; branch `m4-policies`): adoption cap (longest prefix of the
  adoption order within the cap, so levels are nested) and fallback as a within-bank book split (override = split
  alias) in `credit.decisions`; paired policy-vs-none contrasts with ES_0.95 tail in `counterfactual.policy`;
  run command `python -m financeos.experiments policies`; config `policies_v1.yaml` (exploratory, seed block
  policies_v1; P3 not tested: no P2 region in its rows). Concentration add-on deferred to its own ADR;
  reference portfolio refused (G163). Gaps G160-G164. Clearing (G165): Hypothesis found a closed two-bank cycle
  where the Picard fallback needed more than 10,000 steps; cap raised, regression test pinned.
- 2026-12-21 `policies_v1` run (exploratory, git 2d9741f, 2 rows x 23 networks x 200 seeds x 7 configs, 859 s;
  `docs/results/policies_v1/report.md`; report re-rendered post run, CAVEATS.md, no value changed). Reading
  (numbers from the report tables): in both rows (theta 0.2, all banks adopt, no P2 region) every one of the 6
  levels raises E[L_sys] with the CI above zero on all 23 networks; none lowers it. Main row: no bank fails with
  or without a policy, so the change equals the direct credit loss and is the same on every network (CHF
  103 mn .. 1.0 bn); the split's cost is linear in s by construction. Corner: CHF 740 mn .. 14.1 bn over levels
  and networks, with 0.2 .. 4.1 more failed banks. Cap 0.25 admits no bank (largest bank 26.8% of sample
  assets), i.e. alpha 0: its corner cost (CHF 8.3..14.1 bn) can be set beside the planner gap W(0) - W(1) of
  `equilibrium_v1` (CHF 7.8..13.3 bn on seed half B, other seeds). ES_0.95 differences are descriptive only (10 tail seeds). P3 not tested.
- 2026-12-22 concentration capital add-on (ADR-0098; branch `m4-concentration-addon`): implemented in the PD-bias
  capital views (addon = c x PC for adopters; coverage and capital-response equity only). No run: under the main
  view it moves only the coverage diagnostic by construction, and c has no source (G166). A run needs its own
  ADR with the capital-response rows.
- 2026-12-22 ablation suite (ADR-0099, spec 8.3 "Ablations"; branch `m4-ablation-suite`): leave-one-out
  v(all) - v(all but k) and add-one v(k) - v(none) per channel from the channel game (12 coalitions, same switches
  as Shapley, no second code path); run `ablation_v1` (exploratory, git c0b5b58, shapley_v1 rows / band / seeds by
  design, 1,441 s; `docs/results/ablation_v1/report.md`). Reference check: all 8,280 coalition means equal the
  archived `shapley_v1` within 1e-9 relative. Reading (numbers from the report tables): main rows: housing only
  (leave-one-out and add-one both about CHF 4.26-4.29 bn); clearing, fire sale and run do nothing; ai_correlation
  at theta 0.2 has a CI covering zero. Stress corner: fire sale alone does nothing (add-one null) and run alone adds
  about CHF 48-52 bn, but switching either off from the full model removes about CHF 273-281 bn (fire sale) or
  325-333 bn (run): the loss is their interaction, and switching either off removes about 14-22 failed banks (means over seeds). AI-signal channel not ablated
  (off in the base); the EXT expectation of validation section 5 is not testable while EXT = 0.
- 2026-12-22 Decision Passport v1 (ADR-0100; branch `m5-passport`; first M5 task): FINMA Guidance 08/2024 read in
  the original (7 pp., sha256 in `financeos.passport.mapping.SOURCE`). It sets no risk-class scale (fn 5: criteria
  defined by the institutions) and works per AI application, so the M0 draft's "1:1" claim and its FINMA-labelled
  1-5 class were wrong; schema 1.0 rebuilt (institution class + labelled own `financeos_level`; fallback, training,
  outsourcing controls, override analysis added; per-decision fields without a basis removed). Validator (JSON
  Schema 2020-12 with format checks + cross-field rules), field map (61 fields, 13 own) with a generated docs
  table, seeded synthetic generator (property-tested). Synthetic only; feeds no result; G101 open.
- 2026-12-22 CS 2022-2023 diagnostic targets frozen (ADR-0101; branch `m5-cs2023-targets`): primary documents
  read (FINMA lessons-learned report, PUK report, Federal Council report, SNB FSR 2023, CS AR 2022 / 4Q22 release,
  SNB release); 22 quotes checked against their pages by script; targets on engine quantities (buffer, fire-sale
  demand v_i). Stated before any run: at group level the inputs alone leave enough buffer for the March week, so
  T2 is expected to miss; the documents place the shortfall at legal-entity level. No contagion target (G169);
  no 2022 state yet (G168). Source PDFs kept outside git.
## Next
- Policies follow-up (ADR first, post hoc, labelled as chosen after `equilibrium_v1` / `policies_v1`): rows
  where W can rise with adoption (P2 region in the engine), the concentration add-on (PD-bias channel), and a
  tail statistic with a test that holds at 200 seeds.
- Demo: regenerate `docs/showcase/index.html` (`make showcase`) after any new result; add policy screens only once
  policy results exist (ADR-0091 pt 8).
- Suat: review PR (ADR-0060 / ADR-0061, `pd_pilot_v2`); branch name differs from the asked `m4-pd-floors`.
- Local: G134 (where each IRB bank books its OV1 5a: per-class floor split, Swiss / non-Swiss mortgages), G135
  (BCV OV1 line 26 cell), G136 (regulatory capital per bank for the requirement view), postfinance requirement.
- Cloud (ADR first): G128 at book level (per-bank scaling of the pool risk weight to the book RWA as a row); the
  stress-corner result (sectoral floor contains nothing when book changes have opposite signs) with corporate
  floor data; the bank-table extension (G43) where SA banks dominate.
- Local: UBS CH approach (largest domestic book, output-floor add-on in KM1, approach not disclosed); postfinance
  systemic-relevance disclosure (G130); per-bank provision basis (G127).
- Local (no credit): G127 (SA-BIZ risk weights of the two books from the CAO annexes; per-bank provision basis from
  the provisioning notes) to make Q3 (output floor) and the provisions use computable; G121 (Behn Table V buckets).
- Next PD-channel step (cloud, ADR first): a severity / sample where the channel can bind: the stress scenario rows
  (ADR-0038 pt 14 q 0.9999, approval rows) and the bank-table extension (G43, small banks are SA, so the IRB count
  stays small unless the table grows); loan-level PD buckets or a per-bank RW scaling row (G128, Opportunities 5);
  rows not run yet: level_link, systematic_shift 0.135 / 0.498, irb_source all.
- Suat: G116 (stress tier empty) and the freeze options in `docs/preregistration.md` "Proposed for freeze";
  optionally G115 (size at 1,000 x 11, about 1-2 h cloud).
- Then (M4): Shapley and policies; a post hoc equilibrium_v2 (new ADR, labelled as chosen after v1) only on
  rows where W(alpha) can rise (severity, approval share, fire-sale rows); extend the cross-check when default costs propagate (ADR-0024, G67).
- Gate G1: open item is the bank-table extension (20-30 banks, G43, local, ADR-0044 and G105-G109 reserved).
- Local: G89 / G91 (CHF depth, Swiss LTV and forced-sale data); G90 (mortgage
  approval share); G60; G69; G85 (public-signal run threshold); G83 (tau_AI).
- Open from M3: G74 (monotonicity), G75 (RAS forced zeros).
- Prop. 4 [VERIFY] items (parts b, d) and G56 (Lemma 1 for theta > 0) before any paper draft.
- Local: verify Holm 1979 and Acerbi & Tasche 2002 (UNVERIFIED in docs/09).
- G55 fix can ride with a later theory change.

## Opportunities (updated after every review; additions that move results need an ADR first)
Ranked by impact on the questions of banks and supervisors (ADR-0051 pt 2f) and on the core paper.
0. (2026-10-07, ADR-0059) Direction: containment by regulation (Q-C, G131) next to P2; a second jurisdiction without
   (first Q-C answer, `pd_pilot_v2`: the sectoral floor removes 70-84% of the expected upward requirement gap in the
   base, nothing in the stress corner; output floors 25-41% / 10-47%; 0.60 -> 0.725 adds at most 4 points)
   the Swiss mortgage floor (G132); a reusable Pillar 3 disclosure layer (G133) that also carries G43.
1. (Done 2026-10-07: floors, requirement view, stress / systematic-shift / irb_source-all rows in `pd_pilot_v2`.)
   Earlier next steps, now run: run the PD channel where it can bind: stress rows of
   ADR-0038 pt 14 and a larger bank table (G43); `systematic_shift` rows (Behn) and `irb_source: all` (one unknown
   bank shows model use in KM1) as the pre-specified rows not yet run.
2. Capital response to RWA: rows sourced as bounds (ADR-0053 pt 6, `partial_ratio` 0.36, `constant_ratio`); a
   causal Swiss estimate would let one row become the main specification.
3. G78 provision-netted loss basis: the gross basis books the provisioned expected loss again; it is also the
   prerequisite for the provisions use to move net worth (ADR-0052 pt 10).
4. Small banks in the table (G43): the SNB expects losses below the minima at "a few smaller banks"; small banks
   are mostly on the standardised approach, so the PD channel's reach must be read with the sample.
5. Loan-level PD buckets per segment instead of one pool PD: Behn et al.'s 76% capital gap is not reproduced with
   one pool PD (ADR-0055, G121), and the pool-PD IRB RWA is 0.6-1.2 times the reported IRB RWA (G128); the gap bound
   bound in 1.8% of bank x seed-cells at theta 0.2.
6. In-house common component (rho_H > 0 row, G123): conservative for adoption; Behn's aggregate gap points to it if
   it is a model error.
7. Accuracy-capital relief in the private cost J_i (G124): makes P1 realistic (IRB rewards a more accurate model).
8. Mean-unbiased centring of the level draw as a row (ADR-0052 Computation reading 2), if the review prefers
   mean- over median-unbiased PDs.
9. Supervisor benchmark: the existing `reference_portfolio` policy (detection lag) maps onto the channel's
   detection-lag output as a Q3 lever; forward-looking provision build-up (G125).
10. Granular portfolios (finite borrower count per bank) as a row: the large-pool limit removes the granularity
    channel of the theory (spec 2.1).
11. Net interest income and banking-book interest-rate risk (present in the SNB stress tests, absent here).
12. Product: a stress-test report per scenario and provider concentration (docs/06_PRODUCTS.md section 7).
13. (Done 2026-10-07, ADR-0060: diagnostic r_i view; base: no hidden r_i breach.) (Review PR #26) Requirement view
    beyond the 8% minimum (G130): banks and FINMA act on the total requirement incl.
    buffers; the channel's tail (RG p99 up to 2'346.5 CHF mn at theta 0.2, one provider) is reported in CHF but
    never compared with the buffer a bank actually holds. A diagnostic, not a failure-rule change.
14. (Review PR #26) The largest domestic book (UBS CH) is `unknown` and so standardised: the IRB count of 3 is a
    lower bound of the channel's reach; the `irb_source: all` row and a sourced proxy (group-level IRB shares, ADR
    first) bound it from above.
15. (Review PR #26) A finding in its own right for supervisors: in Switzerland the IRB capital channel reaches few
    banks (6 of 10 sample banks SA only) and is capped by the 72.5% output floor; quantifying how much of system RWA
    a shared PD model can move at all is a Q3-type answer that does not need a breach.

16. (pd_pilot_v2) G128 at book level: the pool-PD book change exceeds a bank's pre-floor book RWA in 7.3% of IRB
    bank x seed-cells at theta 0.2; a per-bank scaling of the pool risk weight to the book RWA (ADR first) would
    remove the bound and make the regulatory RG distribution comparable across banks.
17. (pd_pilot_v2) Opposite-sign book changes defeat the mortgage floor (stress corner): the floor keeps a corporate
    increase while removing a mortgage decrease (ADR-0060 pt 9). Floor data on corporate mortgage-backed exposures
    (part of OV1 5a at one bank, G134) and a corporate-book anchor per class would show how common this is.
18. (pd_pilot_v2) The requirement view needs regulatory capital per bank (KM1 total capital) instead of book
    equity (G136): one SA bank sits below r_i at the data on book equity only.
## Working rule (G39)
Cloud sessions cannot reach scholarly or regulator hosts. Web verification and data downloads are done
in local sessions; cloud sessions do code, tests and experiments.

## Blockers / decisions for Suat
- 2026-10-04 pilot: Gate G2 sign-off (Suat). G99, G110, G111, G112 decided by Claude in ADR-0048 (reversible by
  Suat). The pre-registration freeze stays Suat's decision; nothing frozen.
- 2026-10-04 `pilot_v2`: the ADR-0048 pt 3 rule selected no stress cell for any shock type (G116). Before the
  freeze Suat chooses: (a) base tier as the only P2 test, (b) a new alpha = 0 rule on other sourced dimensions
  (capital, random scenario factor) before a `pilot_v3`, (c) no confirmatory P2 claim. Claude did not change the
  rule after seeing the result.
- ADR-0035 pt 8 decided in review 2026-10-04 (Claude, reversible by Suat): every bank reads the signal (spec 5.5
  "idiosyncratic otherwise"); alpha = 0 switches off only the shared part. The task prompt's "alpha = 0 =>
  channel inert" was wrong: it would break the ADR-0007 invariant sigma_A = sigma_H, rho_A = 0 => alpha
  irrelevant.
- Otherwise none open. Decided under delegation (2026-10-03), reversible by Suat: ADR-0004 license,
  ADR-0007 invariants/accuracy_gain, ADR-0008 P2 inference rule + kappa.
- Publishing the repo stays Suat's decision.
- 2026-12-21 (ADR-0097 pt 6, G163): the reference portfolio is refused, not deferred: with a static book a
  supervisory signal after `detection_lag_steps` has nothing to act on. Suat decides whether it stays in the
  plan (it would need a dynamic book, a scope addition) or is dropped from BUILD_PLAN M4.

## Budget (cloud credit 250 USD, expires 2026-11-05 08:59 CET)
| Date | Session / task | Spent (USD) | Remaining (USD) |
| --- | --- | --- | --- |
| 2026-10-03 | Local bootstrap (not cloud) | 0 | 250 |
| 2026-10-03 | Cloud: related-work pass 1 + M1 config loader (PR #1, #2), combined | 4 | 246 |
| 2026-10-04 | Cloud: data.build, two-bank theory, toy figure, reconstruction, theta theory (PR #3-#8), combined; reconstruction follow-up started | 25 | 221 |
| 2026-10-04 | Cloud: reconstruction follow-up + intragroup netting / clearing cross-check (PR #9, #10), combined; system-state task started | 16 | 205 |
| 2026-10-04 | Cloud: SystemState etc., engine.run, credit.decisions (PR #11-#13), combined; AI-signal task started | 22 | 183 |
| 2026-10-04 | Cloud: engine.aisignal, credit.housing (PR #15, #16), combined; outcomes task started | 19 | 164 |
| 2026-10-04 | Cloud: outcomes / indices / P2 rule, pilot grid + runtime + G99 (PR #19, #20), combined; ADR-0048 task started | 27 | 137 |
| 2026-10-06 | Cloud: ADR-0048 implementation, single split, pilot_v2 (PR #22) | 17 | 120 |
| 2026-10-04 | Cloud: ADR-0048 implementation (m4-p2-design: single split + g99_size_v2, pilot_v2, rq2) | (Suat to fill) | - |
| 2026-10-06 | Cloud: PD-bias channel design (m4-pd-channel-design: spec 2.2, ADR-0052, design script) | (Suat to fill) | - |
| 2026-10-06 | Cloud: PD-bias implementation + `pd_pilot_v1` (m4-pd-channel: ADR-0054..0056) | (Suat to fill) | - |
| 2026-10-07 | Cloud: ADR-0060 floors + requirement view, `pd_pilot_v2` (ADR-0061; about 2.9 h of compute) | (Suat to fill) | - |

## Weak points (hostile referee)
- (2026-12-22, ADR-0101) The CS 2022-23 diagnostic, as frozen, is decided by arithmetic at group level: T1 holds
  and T2 misses from the inputs alone. It tests the liquidity waterfall, not reproduction; a legal-entity state
  (decision for Suat: inside G168's scope or not) is what would make it informative.
19. `shapley_v1`: the AI-correlation player contributes well under 1% of systemic loss and its CI covers zero in
    every row, while run and fire sale (with unsourced corner values, G64, G65) carry nearly all of the stress
    loss through one interaction that Shapley splits equally. A referee will say the attribution shows the
    engine's liquidity calibration, not the paper's mechanism. Answer: report the coalition table next to phi,
    keep the corner labelled as a stress row, and repeat the attribution on any pre-fixed row where W(alpha) rises.
18. `equilibrium_v1`: the private equilibrium and the by-size planner optimum coincide at full adoption in every
    row, so the engine shows no wedge where the theory toy has a P2 region. A referee will say the engine's
    specification cannot produce the paper's mechanism (no failures in the main rows; W falls with alpha even at
    theta 0.2 and in the stress corner) and that the planner searches only the by-size grid. Answer: report the
    null with its scope, keep the toy region as theory only, and search for rising W(alpha) on pre-fixed rows
    (ADR first) before any equilibrium claim.
17. `pd_pilot_v2` (floors): the floor thresholds are 0.60 x CMS2 b per book, which does not reproduce two banks'
    OV1 5a (deviations of -5,564 and +792 CHF mn; G134), the book-level bound binds in 7.3% of IRB bank-seeds at theta
    0.2 (pool PD vs book RWA, G128) and the requirement view uses book equity (G136). A referee will say the
    containment shares rest on a floor anchoring that the data do not confirm. Answer: report the deviations next
    to every share, keep the economic measure as the floor-free bound, and read the per-class floor split before
    any claim; the base-scenario finding "no hidden breach at 8% or r_i" does not depend on the anchoring.
16. PD-bias pilot (`pd_pilot_v1`): in the combined scenario at the base calibration no bank fails or breaches the 8%
    minimum in either view, so every Q2 threshold is "none" and every loss row is flat; a referee will say the
    channel was tested where it cannot bind (3 IRB banks with equity / RWA above 20%). Answer: report it as the
    base result (stated in advance), and run the pre-specified stress rows and the larger table before any claim;
    the pool-PD risk weight is not reconciled to reported IRB RWA (G128) and Q3 needs the SA weights (G127).
15. PD-bias channel (ADR-0052, designed): in the main specification it changes no loss by construction (reported
    data, reported trigger, no capital response), so a referee may call it a diagnostic; its loss effects rest on
    an unsourced capital response or a supervisor that sees the truth. The level error's scale is tied to theta
    (one latent parameter), the RSV-based interval for theta is wide ([0.0176, 0.4886]) and made of upper bounds,
    and the symmetric law overstates PDs on average, the opposite of Behn et al.'s finding. Answer: report Q1 as a
    supervisory quantity, the loss rows next to it with labels, theta* against Theta_RSV, and Behn as a separate
    row; search a source for the capital response (Opportunities 2).
14. Stress tier empty (G116): on every sourced ADR-0038 row vector failures at alpha = 0 happen in all or none of
    the seeds (323 of 324 cells), so they do not respond to the credit draws; where combined cells fail, the
    unsourced funding shock comes with every failure (G114). A referee will say the engine's failure region is a
    step function of calibration rows, not of correlated credit errors, and that any P2 test there has no power.
    Answer: report it, keep the rule unchanged, and let Suat decide the freeze design (base tier only, a new
    pre-fixed rule on capital or a random scenario factor, or no confirmatory claim).
13. Pilot: at the base calibration no bank fails because of credit losses (the only failure is a deterministic
    liquidity failure from the 20% funding shock), so the engine has no convexity that responds to correlated
    credit errors; a referee will say P2 cannot appear by construction there. Answer: report it as the base result
    and locate P2 (if anywhere) on the sourced severity / approval-share / fire-sale rows with a rule fixed before
    looking (G112). The pre-registered P2 test was liberal on engine nulls (G99) and must be fixed before the
    freeze.
12. The P2 test conditions on the cross-fitted selections (ADR-0043 pt 5); its size is checked only on an i.i.d.
    normal null (G99). A referee will ask for the size on engine-like nulls and for power on a planted gap; both must
    be simulated before the freeze. Tail values with 200 seeds rest on 2 runs above p99 (G100); the indices' free
    choices (ABRI window and speed, MC applicant set, ASCM weights) have no source and are reported as sweeps
    (G102, G103).
11. The housing channel has five unsourced parameters (G11, G95, G96) and a timing consequence a referee will find
    at once: with loss_steps = 1 the credit-growth feedback never reaches a loss, so the channel is the scenario's
    LGD effect only (ADR-0040 pt 5). The answer is that this is the less amplifying reading (no re-marking of
    defaulted mortgages); the re-marking and loss_steps > 1 rows (G97) must be shown next to it. The additive LGD
    anchoring and the national index are assumptions without a source (G97).
10. The AI-signal channel has four unsourced parameters (G83, G84) and several design choices (G86: price
    observable, persistent misreading tied to the credit technology's sigma and rho, target sale). A referee will
    ask why the stress-reading error should scale with credit-scoring accuracy; the answer is that this is the
    only choice that keeps ADR-0007 exact, and every channel result must be shown as a sweep with the channel
    off as reference (H4). The channel is not monotone in s_sell or the threshold (G87).
9. The credit layer's segment parameters and shock loadings have no source (G76, G77), so until they do, every
   engine loss level is a sweep over assumptions; and the scenario loss includes the losses expected without a
   shock (G78). A referee will ask how a +200 bp shock maps to the default factor; the answer must be the
   loading range with its source, reported with every result.
8. Engine behaviour rules without sources: one pass per step (runs react with a one-step lag), no resolution
   regime (G72), runs not linked to the public distress signal in the main specification (ADR-0036; link as a
   robustness row, G85). Each was chosen as the option with no new parameter; a
   referee may ask for the within-step cascade and a resolution variant as robustness rows.
7. The amplification channels the P4 boundary depends on (fire-sale depth/impact, run threshold/share,
   deadweight costs) have no sourced parameter yet (G64, G65, G67). Until they do, any engine result with
   these channels on is a sweep over assumptions, and the main fire-sale motive is liquidity only (G68).
1. P2 may be read as "convexity assumed". Two-bank answer: no wedge for gamma <= 1 (Prop. 1, scan).
   Engine must show the same with convex channels off.
6. With a model-level error (theta) the two-bank P2 region survives large pools but stays narrow (0.7% of
   cells at theta = 0.2), and most of it comes from adopters sharing one realized model quality, not
   from the cyclical misestimation ADR-0017 derived. A referee will ask why a "shared accuracy draw" is
   economically plausible and how large theta is; answer must stay "theta is a reported threshold" and
   the beta spread a separate sensitivity (G57).
5. Two-bank P2 is narrow (0.15% of cells, small pools only, Prop. 3). A referee will ask whether the
   engine's P2 comes only from granularity or from an assumed non-diversifiable error (G46). Answer must
   be an a priori modelling choice, documented before results.
2. rho/sigma not observed. Plan: interval mapping + full sweep.
3. Network reconstruction uncertainty. Band = maxent, ACvP-prior, greedy, ensemble (ADR-0020); domestic
   marginals with an external creditor (ADR-0018); intragroup parent positions removed (ADR-0022/0023), so
   the network is no longer a star (largest node 0.218 of claims). Remaining: the netting rests on
   [ASSUMPTION]s (positions domestic, one share per category, G60), row (b) dropped as unsupported by the data (G61), and the
   ACvP parameters are the exact-marginal limit (no published values, G58 closed).
4. "Sahoo & Sahoo already showed this." Answer (ADR-0009): they show the volatility wedge and leave the
   net effect open; we quantify the net effect with default losses and contagion. Must be visible in F2.
