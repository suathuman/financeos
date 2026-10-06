# ADR-0052 PD-bias channel: design (error law, reported vs true PD, IRB capital, anchoring, triggers, calibration plan, tests)
Date: 2026-10-06. Status: ACCEPTED as design (Claude, under Suat's delegation, CLAUDE.md section 8; scope approved by
Suat in ADR-0051 pt 2). Suat can reverse any point. Spec: `docs/01_SCIENCE_SPEC.md` section 2.2.
Written and committed **before** any computation with the channel: no engine code, no engine run, no P2 gap
W(1) - W(alpha) informed any point. The calibration rule (pt 15) is fixed here; its numbers are computed afterwards
by `scripts/pd_bias_design.py` and appended below the line "Computation" without changing any point above it.

## Context
ADR-0051 pt 2 approved a channel through which a shared credit model's misestimation of default probabilities
(PDs) misstates the capital (IRB risk weights), provisions and limits of all its adopters at once, with the
questions of banks and supervisors as the target (pt 2f): Q1 capital and provision shortfall in a stress as a
function of provider concentration; Q2 the concentration at which systemic loss starts to rise; Q3 which policy
shrinks it. Requirements 2a-2f: one error law from (b_i, theta) where possible; calibration targets Behn,
Haselmann & Vig (JF 2022) and Rajan, Seru & Vig (2010 WP) (quotes CHECKED in `docs/AUDIT_2026-10-06.md`); uses
switchable; reported vs true ratio; an explicit decision on ex-ante capital.

## Decision

### A. What the channel is
1. **Scope.** The channel adds the bank's and the supervisor's *belief* (the reported PD) and what follows from it.
   It never changes an approval (rank rule, 2.1) or a credit loss: the engine's losses already come from the true
   default law. Three uses, each switchable (`pd_bias.uses`): capital (main), provisions (off in the main
   specification, G119 / G78), limits (off, no data, G122).

### B. Error law (pt 2a)
2. **The existing error alone gives no first-order PD error; a level draw with the same law is added.** Under the
   development-sample calibration (pt 4) the coefficient error b_is shifts the believed default threshold of a
   type-z borrower by -s_i b_is z / v_i^2 (spec 2.2.1). The two types have opposite signs, so over the approved
   pool the PD error cancels at first order; what is left is second order (the PD is convex in the shift, and the
   ranking moves with b; its size at the base is computed in "Computation"). The first-order PD error of a model
   is a level (calibration) error. ADR-0017 excluded it from the scoring error because the rank rule ignores a
   uniform shift; capital does not. The channel therefore adds y_is = sqrt(rho_i) Ybar_{g,s} + sqrt(1 - rho_i)
   Ytilde_{i,s} with scale s_i = sigma_i sqrt(theta):
   the same technology parameters, the same provider structure and the same scale as b. **No new scale or
   correlation parameter**: theta, sigma_i and rho_i govern both parts, so the ADR-0051 pt 2b targets anchor theta
   itself (pt 15). Why not a separate scale parameter: it would have no source (the targets below identify one
   scale, not two) and would make theta and the PD error independent knobs, i.e. two latent parameters where the
   evidence speaks to one. Separate draws per segment (as b, ADR-0032 pt 3, the less amplifying choice).
3. **y independent of b [ASSUMPTION]; rows y = b and y = -b (`pd_bias.level_link`).** No source links the sign of
   a model's calibration error to the sign of its coefficient error. b < 0 tilts the approved pool towards
   cyclically sensitive borrowers (higher stress losses); y = -b would give those banks understated PDs as well
   (comonotone: more amplifying), y = b overstated PDs (less amplifying). Independence is the only choice without
   an invented economic link; both links are rows. Draws: own generator SeedSequence(seed, spawn_key=(2,)), order
   Ytilde (nodes x segments) then Ybar (providers x segments), always in full, so the 2.1 draws and the AI-signal
   draws (spawn_key (1,)) are unchanged whatever the channel's switches (ADR-0033 pt 4, ADR-0035 pt 8 pattern).
4. **Reported PD = development-sample calibration.** The model maps a score to a PD with the calibration that is
   exact when its model-level error is zero (b = y = 0 believed), i.e. the model was right on the data it was
   developed on and b, y are its out-of-time error (the situation of Rajan, Seru & Vig's model and of Kiefer &
   Mayock's "out-of-time samples", audit). The reported PD of the approved pool is the pool average of that
   borrower PD (closed form, spec 2.2.2). Alternatives not chosen: (a) full recalibration to the bank's own
   realised default rate (PD^rep = PD^true) is the channel switched off; (b) a "pool-mean" calibration
   (PD^rep = E_b[PD^true]) requires the bank to know the law of its own coefficient error and integrate over it,
   which is not how PD models are calibrated. With y in the law the bias is two-sided: a shared draw can make all
   adopters understate or all overstate.
5. **True PD = TTC default share of the approved pool (M ~ N(0, 1)); IRB function of BCBS (2005).** TTC is the
   PD concept of IRB (one-year, long-run) and of the threshold calibration (ADR-0038 pt 13), so the data's PD and
   the model's PD are the same object. IRB constants: confidence 0.999, mortgage R = 0.15 and the corporate R(PD)
   are CHECKED (docs/PARAMETER_SOURCES.md); 12.5, the maturity adjustment coefficients, the effective maturity,
   the PD floor and the 1.06 scaling factor are [VERIFY] (G120), and the three that are config values are null
   until checked. The same LGD_s enters both PDs (the channel isolates the PD).

### C. Capital, anchoring, triggers (pts 2c(i), 2d, 2e)
6. **Anchoring: the data are the reported values (`reported_data`, main).** RWA^rep_i = rwa_i (data), RWA^true_i =
   rwa_i + GAP_i. Why: (i) it is ADR-0032 pt 1 applied to capital: no reported number is altered, technology moves
   only what is true behind it; (ii) it is the supervisor's position: the reported numbers are what is observed,
   and the question is the distribution of the truth behind them when k banks use one model; (iii) at theta = 0
   it is exactly the channel off. Row `reference_data`: the data are the bank's state under a calibrated model of
   its **own** technology (b = y = 0), so both views move. The reference uses the bank's own sigma_i, not sigma_H:
   otherwise an adopter's more accurate model would lower its RWA even with no PD error (an accuracy-capital
   relief, a real but different mechanism, G124) and theta = 0 would no longer nest. RWA^true - RWA^rep = GAP_i in
   both anchorings; the anchoring only decides which side sits at the data.
7. **Triggers on the reported ratio (ADR-0051 pt 2d confirmed).** Solvency failure NW_i <= f_E RWA^rep_i and the
   run trigger NW_i / RWA^rep_i < tau_run: CAO Art. 42 compliance is assessed on reported capital ratios, and
   depositors see published ratios. The true ratio is computed in every step as a diagnostic (hidden shortfall,
   hidden failures, detection lag). Row `trigger_view: true`: both triggers on RWA^true (a supervisor and a market
   that see the truth). **Consequence stated in advance:** in the main specification (reported_data, reported
   trigger, no capital response, provisions and limits off) the channel changes no existing outcome (L_sys, F_n,
   runs, dCredit) bit for bit; it adds the supervisory quantities of pt 14. In a 12-week horizon with equity from
   the data a misstated PD cannot create a loss; it hides a shortfall. Loss effects need behaviour (pt 8) or a
   supervisor that sees the truth (row); both are reported next to the main specification, never instead of it.
8. **Ex-ante capital (pt 2e): main `capital_response: none`.** No source in the repo gives how Swiss banks' equity
   responds to a lower model RWA. Row `constant_ratio` (labelled unsourced, only with `reference_data`): the bank
   keeps its observed reported capital ratio, E_i <- E_i RWA^rep_i / rwa_i (+ any add-on), the change moved to other
   liabilities so that total assets and every asset line stay at the data (debt-for-equity substitution, the
   option that alters no reported asset). This is the row through which a PD understatement becomes thinner
   capital and possibly more failures; it is a candidate for a source search (Opportunities).

### D. Data flags (pt 2c, G118, G119)
9. **IRB coverage per bank and segment from the data; missing -> standardised approach (c = 0).** New extract
   fields (page-checked like every field, ADR-0012): `irb_ead_mortgage`, `irb_ead_corporate` (Pillar 3 CR6 IRB EAD
   subtotals) and `rwa_irb` (OV1); bank table fields `irb_share_<s>` = clip(irb_ead_<s> / book_<s>, 0, 1) with
   field_status `derived`, and 0 with status `assumption` when the extract has no verified value. The EAD / book
   mapping (CR6 EAD includes converted off-balance exposures; the book is on-balance) is an [ASSUMPTION] recorded
   with G118. `pd_bias.irb_source`: `data` (main), `none`, `all` (what-if). Output floor: `pd_bias.output_floor`
   and `pd_bias.sa_risk_weight.<s>` null [VERIFY: Swiss level and phase-in; SA weights of the two books]; a null
   floor means no floor (the data's RWA contain any floor binding at the reporting date).
10. **Provisions: per-bank `provision_basis` in {expected_loss, incurred}; missing -> incurred (no model
    provisions).** Swiss banks report under the FINMA accounting rules or IFRS, and which banks build
    expected-loss provisions on internal PDs is G119 [VERIFY]. The use is a diagnostic under the main gross loss
    basis (ADR-0032 pt 5 books every default; a provision offset would double count) and moves net worth only under
    the provision-netted basis of G78 (not implemented): booked loss = scenario loss - P^rep. Forward-looking
    provision build-up in the stress (lifetime ECL) is not modelled (G125).
11. **Limits: designed as a slot only.** Undrawn commitments are not in the bank table, CCF and the cut rule have
    no source; the use stays off and refused while its keys are null (G122). Khandani, Kim & Lo's 6-25% is the
    target for its later calibration.
12. **Systematic understatement (Behn et al.) is a separate, AI-independent row** (`pd_bias.systematic_shift`,
    main 0): every IRB bank reports (1 - g_sys) PD^rep. Reason in pt 15 (C2).

### E. Neutralities, nesting, tests (pt 2a)
13. **Why the invariants hold (short proofs; tests below).** Every new quantity is a function of (sigma_i, theta,
    b_is, y_is), segment parameters, bank data and policy; technology enters only through (sigma_i, rho_i, provider).
    (a) alpha = 0: every sample bank is in-house, b = Btilde and y = Ytilde exactly (sqrt(0) = 0, as in 2.1); rho_A
    is never used, so every new outcome is independent of rho_A bit for bit. (b) sigma_A = sigma_H, rho_A = 0: an
    adopter's y = 0 Ybar + 1 Ytilde = Ytilde and b = Btilde exactly, with the same sigma; all banks have the same
    law, so alpha, the assignment and the provider split change nothing (the `concentration_addon` policy is
    technology-labelled and must be 0 for this property). (c) theta = 0: s_i = 0, so Delta = 0 and PD^rep, PD^true
    are computed from identical arguments (bit for bit); GAP = 0; and under `reference_data` tau does not depend on
    b at theta = 0, so PD^v = PD^0 bit for bit and both views equal the data; `constant_ratio` must be coded
    additively, E_i + E_i (RWA^rep_i - rwa_i) / rwa_i, so that a zero change returns E_i exactly (a product and a
    division would move the last bit). (d) The 2.1 draws, approvals and
    losses never depend on the channel, so the channel off reproduces the current engine, and the main
    specification on reproduces every existing outcome (pt 7). (e) L_sys = sum of direct losses with all channels
    and default costs off also under `constant_ratio`: L_sys is measured against the run's own t = 0 state (spec 7).
    **Test plan** (tests first, CLAUDE.md rule 8):
    - Unit (`credit.pdbias`): PD^true closed form = Gauss-Hermite over M of LR / LGD (1e-10); PD^rep closed form =
      direct quadrature over xhat of the model's borrower PD (independent path, 1e-9); theta = 0 -> PD^rep == PD^true
      bit for bit for any b, y; b = y = 0 -> equal (1e-14); PD^rep strictly decreasing in y; PD^true independent of
      y, of beta_spread and even in b; DR^true(M) computed as 2.1 `loss_rate` / LGD (no second code path for the
      true law); corporate R(PD) = `calibrate_parameters.corporate_r`; RW_s nondecreasing in PD on [pd_floor,
      0.2]; golden IRB values only after
      G120 (taken from the verified primary text, never typed from memory); draw stream, order and completeness.
    - Engine (Hypothesis, `invariant` marker): channel off -> stored pre-implementation outputs bit for bit (golden
      file generated before any engine change, like `tests/golden_pr13.py`, and the existing PR #13 / #15 goldens);
      main specification on vs off -> every existing `RunResult` field bit for bit; theta = 0 -> RG = HS = HF = 0
      and true flags = reported flags; ADR-0007 (a), (b) for every new outcome under every anchor x trigger x
      capital-response combination (add-on 0); `irb_source: none` -> all hidden quantities 0 at any theta;
      `trigger_view: true` with GAP = 0 = reported view bit for bit; `constant_ratio`: asset lines unchanged,
      E / RWA^rep = data ratio (+ add-on), L_sys identity with channels off; RG nondecreasing under a common
      increase of every y; same config + seed -> bit-identical; rest nodes never in a new outcome.
    - Outcomes (`metrics.outcomes`): new columns aggregated by 8.1; ADR-0007 pairs give paired contrasts of exactly
      0; group aggregates suppressed below 3 banks.
    - Script: `tests/test_pd_bias_design.py` pins the closed forms of this design against independent quadrature
      and the calibration roots (pt 15) against their equations.

### F. Outputs and the questions (pt 2f)
14. **Outputs (spec 2.2.10) and how they answer Q1-Q3** (tables and figures in `docs/06_PRODUCTS.md` section 7).
    Q1: RG, TS^rep / TS^true at t = 0 and at the horizon, HS, PG, by the adoption share and the number of providers
    (concentration measured by PC, 8.2, with its components), in the base combined scenario. Q2: the concentration
    threshold rule, fixed here: PC*_X = the smallest grid PC at which the paired contrast of outcome X against
    alpha = 0 (same seeds and networks, 8.1) has its lower 95% bootstrap bound above 0 in at least 80% of the
    ensemble networks (the share rule of spec 9); X in {p99 HS, E[TS^true(T)], E[L_sys] under `trigger_view: true`,
    E[L_sys] under `constant_ratio`}; grid points where the rule holds and fails again at a larger PC are reported
    as non-monotone, never hidden; exploratory (pilot seeds), never a confirmatory claim unless pre-registered. Q3:
    the same outcomes and the requirement coverage CR under provider diversity (G), adoption cap, the
    `concentration_addon` and the output floor, each with its accuracy cost (paired change in E[direct credit
    loss]). Every number from the engine with a manifest; no per-bank output (Hard Rule 6, G52).

### G. Calibration plan (pt 2b), fixed before computing
15. **Targets, moments, scenarios, formulas.** Readings that the cloud cannot check are [VERIFY] (G121, G39).
    - **C1 Rajan, Seru & Vig (2010 WP, p. 25): "an underprediction of about 55% on actual defaults of 13.9%"
      (2004 vintage).** A model fitted on an earlier regime and used by many lenders, failing in one stress vintage:
      one realisation of a shared model-level draw. Moment: the relative underprediction of the point-in-time
      default share. Model counterpart: mortgage segment at the base.yaml parameters; b = 0 (isolates the level
      error); technology sigma_H (main) and sigma_A = sigma_H - accuracy_gain (reported); y at quantile q, y_q =
      Phi^-1(q); factor M_RSV(theta) such that DR^true(M_RSV, b = 0) = 0.139 (the model at the source's default
      level). Equation solved for theta in (0, 1):

          DR^rep(M_RSV, b = 0, y_q) / DR^true(M_RSV, b = 0) = 1 - 0.55      (reading R-a: 55% of actual, main)
                                                              = 1 / 1.55    (reading R-b: 55% of predicted)

      "none" if no root below 0.999. q in {0.8413 (one standard deviation: a typical error), 0.99, 0.999 (the
      severity convention of ADR-0038 pt 14)}: RSV report one realisation selected because it was a crisis vintage,
      and no source gives its probability. Evidence interval Theta_RSV = [smallest, largest root over q and the two
      readings] at sigma_H. Each root is an **upper bound** for its reading: the 55% includes [VERIFY] the macro
      surprise the 2004 model could not foresee, while DR^rep here knows M. Use: theta stays a reported threshold
      (ADR-0017 pt 4); every theta* and PC* is reported with its position relative to Theta_RSV; the primary values
      0 and 0.2 stay; no grid or base value changes because of this computation unless a later ADR says so before
      any engine run with the channel.
    - **C2 Behn, Haselmann & Vig (JF 2022): IRB PDs below realised default rates by 0.5-1.1 pp on base rates of 2-3%;
      capital 76% higher with actual default rates.** German banks' own (in-house) models, corporate loans [VERIFY:
      segment, period, which base, pairing; whether the paper attributes the gap to reporting incentives]. Under the
      2.2.1 law the cross-bank average of PD^rep - PD^true over independent in-house draws is second order and of
      either sign (computed), so the law **cannot** produce a systematic average understatement; Behn's gap is
      therefore not a theta moment. It sets the `systematic_shift` row: g_sys = relative gap (DR - PD) / DR at the
      readings' extremes (reading B-a: base = realised, g in [0.5 / 3, 1.1 / 2]; B-b: base = reported PD, g in
      [0.5 / 3.5, 1.1 / 3.1]); rows = the smallest and the largest value. Capital check: K_corp(DR) / K_corp(PD) - 1
      at the reading pairs with the 2.2.3 function [VERIFY constants] against the 76%; a mismatch is expected
      (pool-level PD vs a loan-level PD distribution) and recorded, never tuned.
    - **C3 Second-order size and sign (no target):** at theta = 0.2 and the base, the b-only PD error PD^rep(b, 0) /
      PD^true(b) - 1 over b quantiles, and the in-house cross-bank mean E_{b,y}[PD^rep] / E_b[PD^true] - 1, per
      segment. Reported so the local review sees how much of the channel comes from the level draw.
    - Not targeted: ESRB (2017) gives no magnitude for provisions; Khandani, Kim & Lo is for the limits use.
      Behn's 76% is an over-identifying check, not a target.

### H. Configuration and implementation
16. **Config keys (all required, no defaults; null = no checked value, refused by the engine when needed).**

        channels: {..., pd_bias: false}            # main pilot: true once G118 / G120 are closed
        pd_bias:
          uses: {capital: true, provisions: false, limits: false}
          anchor: reported_data                    # row: reference_data
          trigger_view: reported                   # ADR-0051 pt 2d; row: true
          capital_response: none                   # row: constant_ratio (needs reference_data), unsourced
          level_link: independent                  # rows: same, opposite
          irb_source: data                         # missing flag -> standardised; rows: none, all
          systematic_shift: 0.0                    # rows: Behn readings (pt 15 C2) [VERIFY G121]
          output_floor: null                       # [VERIFY] Swiss level / phase-in (G118)
          sa_risk_weight: {mortgage: null, corporate: null}   # [VERIFY] (G118)
          irb: {confidence: 0.999, mortgage_correlation: 0.15,  # CHECKED (BCBS 2005)
                scaling_factor: null, corporate_maturity: null, pd_floor: null}   # [VERIFY] (G120)
          limits: {ccf: null, pd_cut: null}        # no source (G122); undrawn commitments come from data
        policy: {name: concentration_addon, cet1_addon_per_hhi: ...}   # Q3 sweep, labelled unsourced

    Bank table: `irb_share_mortgage`, `irb_share_corporate`, `rwa_irb`, `provision_basis` (pt 9-10). Domain
    checks: shares and g_sys in [0, 1); output floor in [0, 1]; `constant_ratio` refused without `reference_data`;
    `limits` refused while null; a null `irb.*` refuses the capital use when any bank has c > 0.
17. **Order of work.** Local (no credit): G118 (CR6 / OV1 values for the 10 banks, Swiss output floor), G119,
    G120, G121. Cloud implementation (one session): golden outputs before any engine change; config keys;
    data fields; `credit.pdbias`; `engine.run` views, diagnostics and the `constant_ratio` state; outcomes; tests;
    an exploratory pilot config with a registered seed block; report. Details and cost in `docs/STATUS.md` Next.

## What was not chosen to make P2 or a "problem" more likely
Independence of y and b (not the comonotone link), separate segment draws, the reported-data anchoring (which
makes the main specification change no loss), the reported trigger, no capital response in the main
specification, missing IRB flag -> standardised, missing provision basis -> no model provisions, Behn's
systematic gap outside the AI channel, and RSV roots read as upper bounds. Each is the less amplifying or the
data-preserving option; where it is not (y has the scale of b, chosen to keep one latent parameter), the reason
is stated.

## Consequences
- Spec section 2.2 (designed), 4.2, 7 and 12 notes; `docs/06_PRODUCTS.md` section 7; gaps G120-G125 opened;
  G117 narrowed (design done; calibration readings G121, implementation next).
- The main specification's existing outcomes are unchanged by construction; the channel's answer to Q1 is a
  supervisory quantity, and its loss effects are rows with labels.

## Computation
Appended after the design commit f3fd8d9; no point above was changed after it. Command
`uv run python scripts/pd_bias_design.py` at git dc6c87a (clean tree), config `experiments/configs/base.yaml`,
deterministic; tables copied verbatim; closed forms checked by `tests/test_pd_bias_design.py` (reported PD vs
direct quadrature 1e-8, true PD vs the factor average of the 2.1 loss law 1e-9). IRB values use the [VERIFY]
constants of G120; the readings of both papers are [VERIFY] (G121).

#### C3 PD error from the coefficient draw b alone (theta 0.2, sigma_H)

| segment | PD^true(b=0) | b = -2 | b = -1 | b = 0 | b = 1 | b = 2 | in-house mean, b only | in-house mean, b and y |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mortgage | 0.003834 | +2.23e-01 | +4.08e-02 | +0.00e+00 | +4.08e-02 | +2.23e-01 | +5.29e-02 | +0.3703 |
| corporate | 0.009704 | +1.96e-01 | +3.78e-02 | +0.00e+00 | +3.78e-02 | +1.96e-01 | +4.64e-02 | +0.2835 |

Entries: PD^rep / PD^true - 1 (y = 0); in-house means: E[PD^rep] / E[PD^true] - 1 over independent draws.

#### Level draw alone at theta 0.2 (b = 0): PD^rep(y_q) / PD^true - 1

| segment | sigma | y = -Phi^-1(0.99) | y = -1 | y = 1 | y = Phi^-1(0.99) |
| --- | --- | --- | --- | --- | --- |
| mortgage | 0.8 | +4.4613 | +1.1757 | -0.5733 | -0.8774 |
| mortgage | 0.5 | +2.2006 | +0.6839 | -0.4252 | -0.7381 |
| corporate | 0.8 | +3.4853 | +0.9953 | -0.5334 | -0.8486 |
| corporate | 0.5 | +1.7855 | +0.5847 | -0.3883 | -0.6966 |

#### C1 Rajan, Seru & Vig: theta roots (mortgage, b = 0, factor M_RSV with true default share 13.9%)

| reading | sigma | q = 0.8413 | q = 0.99 | q = 0.999 |
| --- | --- | --- | --- | --- |
| R-a (55% of actual) | 0.8 | 0.4886 | 0.0927 | 0.0527 |
| R-a (55% of actual) | 0.5 | none < 0.999 | 0.2264 | 0.1289 |
| R-b (55% of predicted) | 0.8 | 0.1665 | 0.0310 | 0.0176 |
| R-b (55% of predicted) | 0.5 | 0.4070 | 0.0762 | 0.0432 |

M_RSV at theta 0.2, sigma_H: 4.0281 (base combined scenario factor: 3.0902, ADR-0038 pt 14).
Theta_RSV (sigma_H, all readings and quantiles): [0.0176, 0.4886]; each root an upper bound for its reading (ADR-0052 pt 15).

#### C2 Behn, Haselmann & Vig: systematic-shift rows and IRB capital-gap check (corporate)

| reading | reported PD | realised DR | g_sys = (DR - PD) / DR | K(DR) / K(PD) - 1 [VERIFY G120] |
| --- | --- | --- | --- | --- |
| B-a (base = realised) | 0.0150 | 0.0200 | 0.2500 | 0.0877 |
| B-b (base = reported) | 0.0200 | 0.0250 | 0.2000 | 0.0636 |
| B-a (base = realised) | 0.0250 | 0.0300 | 0.1667 | 0.0514 |
| B-b (base = reported) | 0.0300 | 0.0350 | 0.1429 | 0.0446 |
| B-a (base = realised) | 0.0090 | 0.0200 | 0.5500 | 0.2931 |
| B-b (base = reported) | 0.0200 | 0.0310 | 0.3548 | 0.1285 |
| B-a (base = realised) | 0.0190 | 0.0300 | 0.3667 | 0.1346 |
| B-b (base = reported) | 0.0300 | 0.0410 | 0.2683 | 0.0950 |

Row values g_sys: 0.1429 and 0.5500. Behn's capital gap: 0.76.

### Reading (design statements, not results about any bank)
1. **The coefficient draw alone gives a PD error that is even in b and positive** (the model overstates the PD of
   its pool by about 4% at |b| = 1 and 20-22% at |b| = 2, theta 0.2): first-order terms cancel as derived (pt 2);
   what is left cannot make a model understate. The level draw is needed for a two-sided PD error, as pt 2 says.
2. **With the level draw the law is median-unbiased in the index but overstates PDs on average** (in-house
   cross-bank mean +37% mortgage, +28% corporate at theta 0.2): the PD is convex in the threshold shift. So the
   expected requirement gap of independent banks is negative, and the channel's content is its tail and the
   comovement of adopters (one shared draw), not its mean. This is the less amplifying direction for capital on
   average and confirms C2: the law cannot produce Behn et al.'s systematic understatement. Not changed after
   seeing it; a "mean-unbiased centring" alternative is listed for the local review (STATUS Opportunities).
3. **Size:** at theta 0.2 a one-standard-deviation level error moves the TTC PD by -57% / +118% (mortgage, sigma_H)
   and less for the more accurate model (-43% / +68% at sigma_A): the scale s_i = sigma_i sqrt(theta) gives the
   accuracy gain a calibration benefit too (pt 2).
4. **C1: Theta_RSV = [0.0176, 0.4886] at sigma_H** (main reading R-a: 0.053 at the 99.9% reading, 0.093 at 99%,
   0.489 at one standard deviation). The primary values 0 and 0.2 and the grid {0, 0.05, 0.1, 0.2, 0.3, 0.5} lie
   inside or span it; nothing is changed. Every root is an upper bound for its reading (pt 15). The source's
   default level puts M_RSV at 4.03, beyond the 99.99% severity row (3.72), so the moment is taken further in the
   tail than the base scenario, where the same theta gives larger relative PD errors.
5. **C2: g_sys rows 0.1429 and 0.5500.** The pool-level IRB capital gap at the reading pairs is 4.5%-29.3%, far
   below Behn et al.'s 76%: the 76% is not reproduced by one pool PD per segment. Possible reasons (loan-level PD
   buckets with larger relative gaps at low PDs, other inputs of their computation) are G121 items; nothing is
   tuned to it.

## Amendment (ADR-0053, 2026-10-06, local)
Pts 5, 8, 9, 10 and 15 are amended by ADR-0053: IRB constants (scaling 1.0, PD floor 0.0005, M 2.5), output and
mortgage floors 0.725, IRB coverage file, provision mapping, `partial_ratio` / `constant_ratio` capital rows; C1 uses
reading R-a only with a 24-month to one-year conversion (target 0.0721, ratio 0.45); C2 rows 0.135 / 0.498 from Table
II, the 76% check on four PD buckets. The "Computation" tables above predate these corrections.

## Amendment (ADR-0054..0056, 2026-10-06, cloud implementation)
Implemented (ADR-0054; implementation choices there). The "Computation" tables above are superseded by ADR-0055
(ADR-0053 readings and constants); they stay here as history. Exploratory pilot design: ADR-0056.
