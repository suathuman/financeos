# 01 — Science specification (single source of truth for the economics)

Notation: banks i = 1..N; borrowers j; providers g; time steps t = 0..T (default T = 12, weekly).
All money in CHF millions. All rates as decimals. Every parameter lives in `experiments/configs/` and
`assumptions.yml` with a source or a `[ASSUMPTION]` tag.

## 1. Research questions

- **RQ-core (paper 1):** When is privately optimal adoption of a more accurate shared AI credit model
  systemically dominated, and how large is the gap? (P1-P4)
- RQ1: How measurable are AI provider/model/data dependencies of Swiss banks from public sources?
- RQ2: How do systemic outcomes respond to decision-error correlation rho under rate, housing,
  liquidity and combined shocks? (H1 sanity, H2 nonlinearity)
- RQ3: Which policies (adoption cap, fallback model, supervisory reference portfolio, concentration
  capital add-on, human override) reduce systemic loss, at what accuracy/credit cost?
- RQ4: When do synchronized AI reactions produce dynamics distinct from a conventional run? (H4)
- RQ5: How sensitive is a 2023 Credit Suisse diagnostic narrative to hypothetical AI adoption? (counterfactual)

## 2. Credit decision layer (the AI channel)

Borrower j in segment s has true latent riskiness x_j ~ F_s. Bank i's estimate:

    xhat_ij = x_j + e_ij
    e_ij    = sigma_i * ( sqrt(rho_i) * C_{g(i), j} + sqrt(1 - rho_i) * U_ij )

- C_{g,j}: provider-level common error for borrower j (shared by all banks on provider g).
- U_ij: bank-specific error. Independent standard normals.
- Technology A (shared model of provider g): sigma_i = sigma_A, rho_i = rho_A.
- Technology H (in-house): sigma_i = sigma_H, rho_i = 0.
- Accuracy gain (config key `accuracy_gain`): g = sigma_H - sigma_A >= 0, with sigma_H fixed at its
  config value, so sigma_A = sigma_H - g. Configs give either (sigma_A, sigma_H) or (sigma_H,
  accuracy_gain), never all three (ADR-0007).
- Neutrality checks (ADR-0007): alpha = 0 makes rho_A irrelevant; sigma_A = sigma_H with rho_A = 0
  makes alpha irrelevant. rho_A = 0 alone does not, because adopters keep the accuracy advantage.
- Generalized pairwise structure for RQ1 mapping (Kikuchi-type, preprint, [VERIFY]):
  corr(e_i, e_k) = rho_0 + delta_P * 1[g(i) = g(k)] + delta_D * overlap_data(i, k).

Lending rule: bank i approves borrowers with xhat_ij below its threshold tau_i (risk appetite set so
that approval share matches calibrated loan growth). Approved loans enter the balance sheet by segment
(mortgage by region, corporate, consumer).

Key property: adopters of the same provider approve largely the **same mis-scored borrowers**, so their
realized credit losses are correlated even with identical average quality. This is the AI channel.

**Model-level error (ADR-0017, closes G46).** Borrowers have heterogeneous cyclical sensitivity beta_j;
z_j is its standardized value. The scoring error gets a model-level component that misprices it:

    e_ij = sigma_i * ( sqrt(theta) * b_i * z_j + sqrt(1 - theta) * ( sqrt(rho_i) C_{g(i),j} + sqrt(1 - rho_i) U_ij ) )
    b_i  = sqrt(rho_i) * Bbar_g + sqrt(1 - rho_i) * Btilde_i,   Bbar_g, Btilde_i ~ N(0, 1) independent

- theta in [0, 1): share of error variance that is model-level (latent, reported as a threshold theta*,
  never estimated). theta = 0 is the borrower-level-only structure above (nesting).
- Same theta for both technologies; in-house models (rho_H = 0) have independent b_i. Total error variance
  stays sigma_i^2, so accuracy_gain keeps its meaning (ADR-0007); ADR-0007 invariants still hold.
- Why this form: under the rank rule a bank-wide uniform bias has no effect, and a coefficient error on a
  risk-irrelevant feature diversifies at first order; a shared misestimation of cyclical sensitivity tilts
  all adopters' portfolios the same way and survives large pools (ADR-0017).
- Defaults then use D_j = 1[ x_j + sqrt(beta_j) * M_s + sqrt(1 - beta_j) * eta_j > d_s ] with beta_j
  spread around the segment's beta [ASSUMPTION, spread swept].
- Engine evaluates the borrower-level part in the large-pool limit (no granularity-driven P2).

Defaults under shock s: D_j = 1[ x_j + sqrt(beta) * M_s + sqrt(1-beta) * eta_j > d_s ].
Loss for bank i in segment s: LGD_s(t) * sum over approved defaults * exposure.

**Vasicek bridge (for exposition only):** this is a one-factor structure in the family of the Vasicek /
Basel IRB ASRF model; there rho is asset correlation, here decision-error correlation. Not the same
object. Say so in every text that uses the analogy.

### 2.1 Engine credit layer (`credit.decisions`, ADR-0032..0034)

`CreditShock` is the engine's shock input (6.1) built from one config. Units: CHF mn; loss rates are
fractions of a loan book; M in units of the systematic factor (sd 1).

- **Book (ADR-0032 pt 1).** The approvals of section 6 step 2 are the reported loan books at t = 0: segment
  `mortgage` = `mortgages`, segment `corporate` = `corporate_loans` (all non-mortgage customer loans, a
  proxy, 03 section 7; there is no separate consumer segment). The credit layer sets the *quality* of each
  book (which borrowers the rank rule with approval share a_s financed), never its size. No new loans are
  originated over the horizon (static book) [ASSUMPTION]; new lending is measured as capacity (dCredit,
  section 7, ADR-0037, G88).
- **Loss rate, large-pool limit (ADR-0017 pt 5, ADR-0032 pt 2).** For node i with error scale sigma_i,
  model draw b in segment s and factor M_s: w = sigma_i sqrt(1 - theta), s_i = sigma_i sqrt(theta),
  v = sqrt(1 + w^2); the rank cut-off tau solves (1/2) sum_{z = +/-1} Phi((tau - s_i b z) / v) = a_s; with
  beta_z = beta_s + delta z (delta = `beta_spread`) and q_z = sqrt(2 - beta_z),

      LR_is(M_s, b) = (LGD_s / a_s) (1/2) sum_{z = +/-1} Phi2( (sqrt(beta_z) M_s - d_s) / q_z, (tau - s_i b z) / v ; -1 / (q_z v) ),

  the share of approved borrowers that default times LGD (default index x + sqrt(beta_z) M + sqrt(1 - beta_z)
  eta > d_s, approval x + e < tau, both bivariate normal given (M, b, z)). This is equation (4) of the theory
  note section 7 in closed form (Phi2 via Owen's T); `theory.two_bank_theta.loss_curve` is the test oracle.
  The borrower-level errors (C, U) enter only through w; no granularity term (ADR-0017 pt 5).
- **Model draws (ADR-0032 pt 3, ADR-0033 pt 4).** b_is = sqrt(rho_i) Bbar_{g(i),s} + sqrt(1 - rho_i)
  Btilde_{i,s}; A: (sigma_A, rho_A), H: (sigma_H, 0), same theta. Separate draws per segment (a mortgage and
  a corporate model are different models) [ASSUMPTION, less amplifying than one draw for both, G80].
  Adopters of one provider share Bbar; providers are independent.
- **Technology (ADR-0033).** Sample banks: k = floor(alpha n_banks + 1/2) adopters; `by_size`: largest
  t = 0 total assets first (ties in table order) [ASSUMPTION]; `random`: the first k of a permutation drawn
  from the run's generator. Adopters are spread over `credit.providers` round robin in adoption order.
  Rest-of-system nodes are aggregates of many banks: in-house, LR = E_b[LR(M_s, b; sigma_H)] (independent b
  average out) [ASSUMPTION, G79]; alpha refers to sample banks only.
- **Scenario factor (ADR-0032 pt 4).** M_s = mu_s + macro_sd x epsilon with mu_s = `macro_per_bp`_s x
  size_bp (types rate, combined) + `macro_per_housing_drop`_s x housing_drop (types housing, combined),
  linear and additive [ASSUMPTION, G77]; epsilon ~ N(0, 1) common to both segments. Type `liquidity`: no
  credit loss (ADR-0029 pt 2). Loadings >= 0, so a larger shock never lowers a loss rate.
- **Loss and timing (ADR-0032 pt 5).** Scenario loss of node i: sum_s LR_is x book_is at t = 0, i.e. all
  defaults among approved borrowers in the scenario (section 2 "Defaults under shock s"), including the part
  expected without a shock [a provision-netted variant is G78]. Booked in equal parts at steps
  1..`loss_steps`. LGD_s is a constant per segment; with `channels.housing` on, the mortgage LGD of the step's
  losses follows the house-price index (5.3.1, ADR-0040) and LGD_s is its t = 0 level.
- **Draws and common random numbers (ADR-0033 pt 4).** One realization per run from the run's generator,
  in a fixed order: epsilon; Bbar (providers x segments); Btilde (nodes x segments); a permutation of the
  sample banks. Every alpha, rho_A, sigma, assignment and shock type uses the same draws, so the ADR-0007
  neutralities hold bit for bit: alpha = 0 -> outcomes do not depend on rho_A; sigma_A = sigma_H and
  rho_A = 0 -> outcomes do not depend on alpha. With theta = 0 and macro_sd = 0 the losses are deterministic
  and do not depend on rho_A at any alpha (Prop. 3 in the engine).
- **Lending stop (ADR-0034).** A failed bank originates no new loans. With the static book this has no
  balance-sheet effect in this version; the layer records per step which sample banks lend (not failed at
  the start of the step), the same set `engine.run` uses for dCredit (section 7, ADR-0037) and as the readers
  of the AI signal (5.5.1). `CreditShock.technology_profile()` gives the AI-signal channel each node's
  (sigma_i, rho_i, provider) after the realization (ADR-0035 pt 10).

### 2.2 PD-bias channel (`credit.pdbias`, ADR-0052; implemented, ADR-0053, ADR-0054; floors and requirement view ADR-0057, ADR-0058, ADR-0060)

Status: design of 2026-10-06 (ADR-0052, scope ADR-0051 pt 2); constants and readings verified (ADR-0053);
implemented 2026-10-06 (`credit.pdbias`, `engine.run`, ADR-0054; tests of ADR-0052 pt 13 pass: closed forms vs
independent quadrature, Basel II Annex 5 golden risk weights, golden identity of the pre-implementation engine,
theta = 0 nesting and ADR-0007 neutralities for every new outcome). Implementation choices that the design left
open (draw timing, floors under each anchoring, the gap bound, outcome definitions, suppression) are in ADR-0054.

Purpose. A bank's credit model also produces the default probabilities (PDs) that set its IRB risk weights,
its provisions and its limits. A shared model's PD error is common to all its adopters, so their capital,
provisions and limits are misstated together. The channel never changes an approval or a credit loss of 2.1:
the engine's losses already come from the true default law; the channel adds what the banks and the
supervisor *believe* and what follows from that belief. Units: PDs, risk weights, coverage shares and ratios
are decimals; books, EAD, RWA, provisions and shortfalls are CHF mn.

**2.2.1 Error law (ADR-0052 pts 2-3).** Sample bank i, segment s, technology (sigma_i, rho_i, provider g(i))
and model draw b_is as in 2.1; w_i = sigma_i sqrt(1 - theta), s_i = sigma_i sqrt(theta), v_i = sqrt(1 + w_i^2),
tau_is the rank cut-off of 2.1 at tilt s_i b_is.
- What the 2.1 error alone implies. If the model maps scores to PDs with the calibration that is exact when
  its model-level error is zero (2.2.2), the coefficient error b_is shifts the believed default threshold of a
  type-z borrower by -s_i b_is z / v_i^2: opposite signs for z = +1 and z = -1, so over the approved pool the PD
  error cancels at first order and is left only at second order (convexity of the PD in the shift, and the
  ranking; at the base it is an overstatement, ADR-0052 "Computation"). The first-order PD error is a level
  (calibration) error, which the rank rule ignores (a uniform shift leaves the ranking unchanged, ADR-0017) but
  capital does not.
- Level draw, same law as b (no new scale parameter):

      y_is = sqrt(rho_i) Ybar_{g(i),s} + sqrt(1 - rho_i) Ytilde_{i,s},   Ybar, Ytilde ~ N(0, 1)

  independent of each other and of every 2.1 and 5.5.1 draw [ASSUMPTION: y independent of b; rows y = b and
  y = -b, `pd_bias.level_link`]. The level error in units of x is s_i y_is: the same scale as the coefficient
  error, so theta = 0 removes both. Adopters of one provider share Ybar (rho_A); in-house models (rho_H = 0)
  are independent. Separate draws per segment (as b, ADR-0032 pt 3).
- Effective shift of the model's believed default threshold for type z:

      Delta_isz = s_i ( y_is - b_is z / v_i^2 )        (y > 0: the model believes borrowers are safer)

**2.2.2 PDs (ADR-0052 pts 4-5).**
- True through-the-cycle (TTC) PD of the approved pool, factor at its unconditional law M ~ N(0, 1) (the PD
  concept of the threshold calibration, ADR-0038 pt 13; the TTC default index x + U, U ~ N(0, 1), does not
  depend on beta_z):

      PD^true_is = (1 / (2 a_s)) sum_{z = +/-1} Phi2( -d_s / sqrt(2), k_isz ; -1 / (sqrt(2) v_i) ),
      k_isz = (tau_is - s_i b_is z) / v_i,

  which equals E_M[LR_is(M, b_is)] / LGD_s of 2.1 (test oracle: Gauss-Hermite over M).
- Reported TTC PD: the approved-pool average of the model's own borrower PD under its development-sample
  calibration (the law with b = y = 0 believed: x | xhat ~ N(xhat / v_i^2, w_i^2 / v_i^2)), plus the level
  error:

      PD^rep_is = (1 / (2 a_s)) sum_{z = +/-1} Phi2( -(d_s + Delta_isz) / sqrt(2), k_isz ; -1 / (sqrt(2) v_i) ).

  Derivation: given z, xhat ~ N(s_i b_is z, v_i^2); the model PD of a borrower is Phi((xhat / v^2 - s y - d) /
  r) with r^2 = 1 + w^2 / v^2; for Z' ~ N(0, 1) independent, the average over xhat < tau is
  P(r Z' - xhat / v^2 <= s y + d, xhat < tau), and r Z' - xhat / v^2 has variance 2 and covariance -1 with xhat.
- Point in time under factor M (provisions use): DR^true_is(M) = LR_is(M, b_is) / LGD_s (2.1); DR^rep_is(M) =
  the same expression with d_s replaced by d_s + Delta_isz in the default argument (variance q_z^2 = 2 - beta_z;
  the model uses the true loadings beta_z [ASSUMPTION]: its error is in the score only).
- Properties: theta = 0 -> s_i = 0 -> Delta = 0 -> PD^rep = PD^true bit for bit (identical arguments);
  b = y = 0 -> PD^rep = PD^true (a calibrated model); PD^rep is strictly decreasing in y.

**2.2.3 IRB risk weight (ADR-0052 pt 5, ADR-0053 pt 1).** BCBS (2005) explanatory note and Basel II (2006) para
272; Switzerland applies the Basel III final text (CAO Art. 77 para 5): every constant CHECKED
(docs/PARAMETER_SOURCES.md section 8), golden values Basel II Annex 5 reproduced (tests):

      K_s(PD) = LGD_s [ Phi( (Phi^-1(PD) + sqrt(R_s) Phi^-1(0.999)) / sqrt(1 - R_s) ) - PD ] MA_s(PD),
      RW_s(PD) = 12.5 c_sf K_s(max(PD, pd_floor)),

  mortgage (retail residential): R = 0.15, MA = 1; corporate: R(PD) = 0.12 w + 0.24 (1 - w), w = (1 - e^(-50 PD)) /
  (1 - e^(-50)) (no SME adjustment, ADR-0038 pt 10), MA = (1 + (Mat - 2.5) bm) / (1 - 1.5 bm), bm = (0.11852 -
  0.05478 ln PD)^2; Mat = `pd_bias.irb.corporate_maturity` = 2.5 years (F-IRB), pd_floor =
  `pd_bias.irb.pd_floor` = 0.0005 (Basel III final; Basel II row 0.0003), c_sf = `pd_bias.irb.scaling_factor` = 1.0
  (Basel III final; Basel II row 1.06), 12.5 = 1 / 8%. LGD_s = `credit.<s>.lgd` for both PDs:
  the channel isolates the PD (no separate downturn LGD [ASSUMPTION]). The corporate formula is applied to the
  whole corporate proxy book (ADR-0038 pt 10).

**2.2.4 Exposure under IRB (G118, ADR-0052 pt 9).** EAD^IRB_is = c_is x book_is (t = 0 book of 2.1), c_is in [0, 1]
the IRB coverage of segment s at bank i, from the bank table (`irb_share_mortgage`, `irb_share_corporate` =
Pillar 3 CR6 IRB EAD of the segment / segment book, clipped to [0, 1], page-checked like every extract field).
**A bank without a verified value is on the standardised approach: c_is = 0** (its model PD moves no risk
weight). `pd_bias.irb_source`: `data` (main) | `none` (every bank standardised) | `all` (c = 1 for every sample
bank, a what-if row). Rest-of-system nodes have no RWA (4.1) and no capital use.

**2.2.5 Capital (use `capital`; ADR-0052 pts 6-8).** Gap per sample bank (CHF mn, signed):

      GAP_i = sum_s EAD^IRB_is [ RW_s(PD^true_is) - RW_s(PD^rep_is) ].

- Anchoring, `pd_bias.anchor`. `reported_data` (main): RWA^rep_i = rwa_i (the reported RWA of the data,
  unchanged), RWA^true_i = rwa_i + GAP_i; no reported number changes (ADR-0032 pt 1). `reference_data` (row): the
  data are the bank's state under a calibrated model of its own technology (b = y = 0): RWA^v_i = rwa_i + sum_s
  EAD^IRB_is [RW_s(PD^v_is) - RW_s(PD^0_is)] for v in {rep, true}, PD^0_is = PD^rep_is at b = y = 0. In both
  anchorings RWA^true_i - RWA^rep_i = GAP_i.
- Floors in both views (ADR-0057, implemented by ADR-0060 pts 3-6). The requirement a bank and its supervisor face
  is floored whatever the PD. Book changes against the data: `reported_data` D^rep_is = 0, D^true_is = GAP part of
  book s; `reference_data` D^v_is = EAD^IRB_is [RW_s(PD^v_is) - RW_s(PD^0_is)]. With the bank's book anchors
  (P_is = pre-floor IRB RWA of the book, CR6 / CMS2 a; S_is = its SA-BIZ recalculation, CMS2 b; X_0i = RWA before
  the output floor, KM1 4a; A_i = X_0i + CMS2 (d - c), the output-floor base):

      B_m(D) = max(max(P_m + D, 0), f_m S_m),   B_c(D) = max(P_c + D, 0),
      X_i(D) = X_0i + sum_s [B_s(D_s) - B_s(0)],   F_i(D) = max(X_i(D), f_OF,i A_i),
      RWA^v_i (regulatory) = rwa_i + F_i(D^v_i) - F_i(0),   v in {rep, true}.

  f_m = `pd_bias.mortgage_floor` (main 0.60, CAO Art. 148e let. a at 31.12.2025; rows 0.65 / 0.70 / 0.725 = Art. 77
  para 2 final; null = off); f_OF,i = `pd_bias.output_floor`: `bank` (main: the bank's applied value, OV1 line 26;
  banks without one `pd_bias.output_floor_default` = 0.725, CAO Art. 45a para 3 let. b), a number for every bank,
  or null. So the reported view under `reported_data` is the data bit for bit, theta = 0 nests exactly, and a
  mortgage increase reaches the requirement only above f_m S_m. Other IRB classes, floor adjustments booked on
  corporate classes and SA lines are held at the data (ADR-0060 pt 3, G134). Row `pd_bias.corporate_floor: data`
  (ADR-0085; main `none`): where the bank's sectoral-floor adjustment on its corporate classes a_c (bank field
  `corporate_floor_adj`, CMS2 a - CR6 per class) is identified and positive, B_c(D) = max(max(P_c + D, 0), P_c +
  a_c): the floor binds at the data and absorbs the first a_c of a corporate increase (an upper bound on the
  floor's corporate containment, since the floor covers only the mortgage-backed part of the class). Banks without book anchors (SA banks
  under `irb_source: all`): one book anchored at rwa with the total bound below, no sectoral floor, the output
  floor with A_i = rwa where the bank is SA only. The theta = 0 reconstruction max(X_0 - OV1 5a + max(0, f_m S_m -
  P_m), f_OF A) is compared with rwa in `data.build` (reported, never substituted; ADR-0060 pt 4).
- Economic measure (diagnostic, ADR-0057 pt 4): RWA^v_i (economic) = rwa_i + sum_s D^v_is, no floor, gap bounded
  below by -rwa_irb_i (all of RWA under `irb_source: all`; ADR-0054 pt 5): the `pd_pilot_v1` definition.
- Ex-ante capital (ADR-0051 pt 2e, ADR-0053 pt 6), `pd_bias.capital_response`: `none` (main: t = 0 equity from
  the data); rows, only with `reference_data`: `constant_ratio` (sourced upper-bound behaviour: full adjustment)
  E_i <- E_i + E_i (RWA^rep_i - rwa_i) / rwa_i, and `partial_ratio` E_i <- E_i + k E_i (RWA^rep_i - rwa_i) / rwa_i
  with k = `pd_bias.partial_ratio` = 0.36 (Berrospide & Edge: one year of adjustment); the change moved to other
  liabilities (total assets and every asset line unchanged) [ASSUMPTION]; coded additively (a zero change returns
  E_i exactly); RWA^rep is the regulatory reported RWA. With the `concentration_addon` policy the response also
  raises k x addon_i x RWA^rep_i of equity, moved from other liabilities the same way (ADR-0098 pt 4); under
  `none` the add-on moves no balance sheet.
- RWA^rep_i and RWA^true_i are fixed over the horizon (as rwa, 4.1).
- Triggers (ADR-0051 pt 2d), `pd_bias.trigger_view`: `reported` (main): solvency failure NW_i <= f_E RWA^rep_i
  (4.2) and run trigger NW_i / RWA^rep_i < tau_run (5.4); `true` (row): the regulatory RWA^true_i in both. The
  other views are computed in every step as diagnostics and never set a flag.
- Policy levers (Q3). `concentration_addon` (existing policy type, `cet1_addon_per_hhi`): adopter i's add-on
  addon_i = cet1_addon_per_hhi x PC (8.2) of the run's realised assignment (decimal of RWA), in-house banks 0;
  it is a buffer, not a minimum: it enters the requirement coverage (2.2.10) and the equity of the
  capital-response rows (`constant_ratio`, `partial_ratio`, same k), never the failure rule, the run trigger or
  the requirement view's r_i (ADR-0098). It needs the channel and the `capital` use on (else refused). Output floor: f_OF swept.
  Provider diversity and adoption caps: `credit.providers`, alpha, `adoption_cap`.

**2.2.5a Requirement view (diagnostic; ADR-0058, ADR-0060 pt 7).** r_i = bank field `capital_requirement`: the
bank's disclosed total going-concern requirement (decimal of RWA; KM1 12e where only that is disclosed, flagged
`capital_requirement_lower_bound`; missing -> the bank is left out and counted). `pd_bias.requirement_view`:
`total_requirement` (main) or `minimum` (r_i = f_E for every bank; the Q-C row "requirement element off").
Numerator (ADR-0084, `pd_bias.requirement_numerator`): K_i(t) = NW_i(t) + (KREG_i - E_i), with KREG_i the bank
field `regulatory_capital` (going-concern eligible capital where r_i is a going-concern requirement, else KM1 row 3
total capital) and E_i the bank's book equity, so K_i(0) / RWA_i is the disclosed ratio and losses reduce K one for
one (`regulatory_capital`, main); `book_equity`: K_i(t) = NW_i(t) (the `pd_pilot_v2` definition, a row). Banks
without KREG use NW.
TS^v_req(t) = sum_i max(0, r_i RWA^v_i - K_i(t)) for v in {rep, true (regulatory)}; breach flags K_i(t) <= r_i
RWA^v_i after each step's clearing. Never a failure, run or loss input (the failure rule stays f_E on NW, ADR-0051
pt 1). The offset KREG_i - E_i (deductions, AT1, Tier 2) is held at the data [ASSUMPTION: no loss reaches Tier 2
first; G136].

**2.2.6 Provisions (use `provisions`; off in the main specification; G119, G78).** Bank field `provision_basis`
in {`expected_loss`, `incurred`}; missing -> `incurred` (the model PD moves no provision). For an expected-loss
bank: stock held at t = 0 P^rep_is = LGD_s book_is DR^rep_is(0) (12-month PD at the no-shock factor M = 0
[ASSUMPTION]); stock needed P^true_is = LGD_s book_is DR^true_is(0); provision gap PG = sum (P^true - P^rep)
(diagnostic). Effect on net worth only under the provision-netted loss basis (G78 row, not implemented): booked
loss = scenario loss of 2.1 - P^rep_is, so an understated provision leaves more of the scenario loss to equity.
Under the main gross basis (ADR-0032 pt 5) every default is booked in full and no provision stock is used, so
the use is a diagnostic there (no double count). The build-up of forward-looking provisions on the performing
book in the stress (lifetime ECL) is not modelled (G125).

**2.2.7 Limits (use `limits`; off; no data, G122).** Drawdowns on undrawn committed lines raise the exposure of
borrowers who default; a bank cuts the lines of borrowers whose model PD exceeds pd_cut_s, so an understated PD
leaves more lines open (Khandani, Kim & Lo 2010: 6-25% of losses saved by ML-based line cuts, audit). Inputs
undrawn commitments U_is (not in the bank table), conversion factor CCF_s and pd_cut_s: `pd_bias.limits.*`
null; the engine refuses the use while any is null. The loss formula is fixed in the implementation ADR when
the data exist.

**2.2.8 Systematic understatement row (ADR-0052 pt 12).** `pd_bias.systematic_shift` g_sys in [0, 1), main 0:
every IRB bank reports (1 - g_sys) PD^rep_is (both technologies alike, independent of the AI choice; the Behn,
Haselmann & Vig reading). With g_sys > 0 the hidden quantities are non-zero at theta = 0 by design; the ADR-0007
neutralities still hold.

**2.2.9 Draws (ADR-0052 pt 3).** Own generator SeedSequence(seed, spawn_key=(2,)), order Ytilde (nodes x
segments), then Ybar (providers x segments), always in full whether or not the channel or a use is on. The 2.1
draws (default_rng(seed)) and the 5.5.1 draws (spawn_key (1,)) are unchanged.

**2.2.10 Outcomes (section 7 additions; run level, aggregated as in 8.1; ADR-0052 pt 14).**
- RG = sum_i f_E (RWA^true_i - RWA^rep_i): requirement gap (CHF mn, signed), also as a share of sum_i f_E RWA^rep_i.
- TS^v(t) = sum_i max(0, f_E RWA^v_i - NW_i(t)), v in {rep, true}: capital shortfall against the minimum at t = 0
  and at the horizon; HS = TS^true(T) - TS^rep(T): hidden shortfall.
- F_n^true, F_a^true: sample banks with NW_i(t) <= f_E RWA^true_i at some step (absorbing diagnostic flags,
  conditional on the path the reported view produced); HF = F_n^true - F_n under the main view: hidden failures.
- Detection lag: per bank first reported breach step minus first true breach step (signed; negative = the
  reported view acts first); reported as the share of true breaches without a reported breach within the horizon
  and the mean lag over the others.
- PG (provisions use on).
- Requirement coverage CR = sum_i min(Req^pol_i, Req^true_i) / sum_i Req^true_i, Req^pol_i = (f_E + addon_i)
  RWA^rep_i (after the floor), Req^true_i = f_E RWA^true_i (sample banks with IRB coverage; undefined if none).
- Every quantity above in the regulatory measure (main) and, with suffix `_econ`, in the economic measure (2.2.5).
- Requirement view (2.2.5a): TS^v_req at t = 0 and T, HS_req = TS^true_req(T) - TS^rep_req(T), F_n_req_rep /
  F_n_req_true (banks breaching r_i in that view at some step), DL_req_* (true r_i breaches, those never breached
  in the reported view, summed lag), HB_min_undetected (banks breaching the true minimum with no reported breach of
  r_i at or before that step), n_req_missing.
No per-bank value is an output (Hard Rule 6, G52); group aggregates (adopters / in-house) only with >= 3 banks.

**2.2.11 Invariants (tests, ADR-0052 pt 13).** Channel off -> every existing output bit for bit; main
specification on (`reported_data`, `reported` trigger, `none` capital response, provisions and limits off, g_sys
0) -> every existing outcome bit for bit equal to the channel off; theta = 0 -> RWA^true = RWA^rep and every
hidden quantity exactly 0; ADR-0007 (alpha = 0 -> rho_A irrelevant; sigma_A = sigma_H, rho_A = 0 -> alpha
irrelevant) for every new outcome with the add-on at 0; RW_s nondecreasing in PD on [pd_floor, 0.2] [VERIFY
the bound]; with all amplification channels and default costs off, L_sys = sum of direct credit losses also
under `constant_ratio`. Floors (ADR-0060): a floor that does not bind is a no-op in both views; per floored book
the regulatory true RWA <= max(economic, reported) (ADR-0057 pt 5; at the bank total only when the books' changes
share a sign, else RWA^true_reg <= rwa + max(0, max(D_m, 0) + max(D_c, -P_c)), ADR-0060 pt 9); the economic measure equals
the 2d3b9ac definition (golden file). Concentration add-on (ADR-0098 pt 7): c = 0 -> no-policy output bit for bit;
alpha = 0 -> add-on 0 for every bank; under the main view every loss outcome equals the no-add-on run for any c
and `Req_uncovered` is non-increasing in c. Alpha-neutrality with identical technologies holds only with the
add-on at 0 (adopters carry the buffer).

### 2.3 Policy layer (`credit.decisions`, ADR-0097)

`policy` (spec 12) acts on t = 0 book quality through the credit layer of 2.1; no policy adds, removes or reorders
a draw (ADR-0033 pt 4), and `policy: none` is the unchanged path, bit for bit. Static book (2.1): a policy that
acts on lending after t = 0 has nothing to act on.

- **Adoption cap** (`adoption_cap`, c = `max_provider_share` in (0, 1]). A provider's share is its adopters' share
  of sample-bank t = 0 total assets (as PC, 8.2). The row's k adopters (2.1; `profile`: the named banks in by-size
  order) are taken in adoption order; the next kept adopter goes to provider (number kept so far) mod G; at the
  first adopter whose provider's share would exceed c (relative tolerance 1e-12) adoption stops: it and every
  later one of the k stay in-house. The adopter sets are therefore nested in c (a dose), and a cap below the
  largest adopter's share means no adoption under by-size order. No bank outside the row's k adopters is added. The cap is applied to the row's assignment; banks
  do not re-optimise [ASSUMPTION]. The realised adoption share (count and assets) is reported. c = 1 is neutral.
- **Fallback, book split** (`fallback_model`, s = `crosscheck_share` in [0, 1], `disagreement_threshold` must be
  0). Each adopter scores a share s of each segment book with its in-house model (sigma_H, draw Btilde_is) and
  1 - s with the shared model, each part under its own rank rule:
  LR_is = (1 - s) LR(M_s, b_is; sigma_A) + s LR(M_s, Btilde_is; sigma_H). s = 0 is neutral; s = 1 equals alpha = 0
  bit for bit. Reusing Btilde correlates the two parts of one bank [ASSUMPTION, G160]. A two-model approval rule
  is not modelled (G161). PC and the technology profile are those of the assignment.
- **Human override** (`human_override`, h = `share`): the book split with s = h (in-house error scale for the
  underwriter, G162).
- **Concentration add-on** (`concentration_addon`): as 2.2 "Policy levers" (ADR-0098); the credit layer is
  unchanged by it (no draw, no adoption change); it acts only in the PD-bias capital views.
- **Reference portfolio** (`reference_portfolio`): refused (static book, G163).
- **Outcomes** (ADR-0097 pt 7), paired with `none`: change in E[L_sys], ES_0.95 of L_sys (section 7 Tail), E[F_n];
  accuracy cost = change in E[direct credit loss]; credit-supply cost = change in E[dCredit]; realised adopter
  count and asset share. Report wording "reduces"/"raises" E[L_sys] only under the section 9 share rule (CI
  entirely below/above zero on at least 80% of networks); otherwise counts only.

## 3. Adoption decision (P1) and social optimum

Each bank chooses technology T_i in {A, H} to minimize private expected cost:

    J_i(T_i; T_-i) = E[ credit losses_i ] + c_T + lambda_i * E[ own failure cost ]

taking others' choices as given. Private equilibrium alpha_priv = share of A in the Nash outcome
(compute by best-response iteration on a grid; report multiple equilibria if found).

Social planner chooses the adoption profile (or share alpha with a fixed assignment rule, by size and
random draws) to minimize:

    W(alpha) = E[ L_sys(alpha) ] + kappa * Q_0.99[ L_sys(alpha) ]

Externality: EXT = W(alpha_priv) - W(alpha*). Report EXT in CHF and as % of system equity, with CIs.

### 3.1 Engine counterfactuals (`counterfactual.adoption`, ADR-0095)

- **Explicit profiles.** `adoption.assignment: profile` with `adoption.profile` (one boolean per sample bank,
  table order). alpha must give k = sum(profile) adopters (ADR-0033 pt 1). Providers are assigned round robin
  in by-size order among the adopters, as under `by_size`. The draw order is unchanged (the permutation is
  still drawn), so the profile of the k largest banks reproduces the `by_size` run bit for bit.
- **Private cost** of sample bank i on seed s (CHF mn):
  C_is = CL_is + ell x E0_i x F_is.
  - CL_is is the bank's cumulative direct credit loss over the run (mortgage losses at the LGD of the
    house-price path, so it can depend on the other banks' choices).
  - E0_i is t = 0 book equity.
  - F_is is the final failure flag.
  - c_A = c_H, which cancel.
  - ell = 0 in the main specification. This gives an upper bound on the P2 region (ADR-0013 pt 4); ell = 1 is
    a row [ASSUMPTION: failure costs the owners their t = 0 equity; G157].
  - J_i(profile) = mean over seeds of C_is. All profiles use the same seeds and network (common random
    numbers, ADR-0033 pt 4).
- **Best responses.** Sweep the sample banks in table order. Bank i switches only if the other technology
  lowers J_i by more than TIE_RTOL x max(1, |J_i|), so ties keep the current choice. Two starts: all adopt
  and none adopt. Stop after a sweep with no switch, which is a pure Nash equilibrium for these seeds, or after
  n_banks sweeps, which is reported as "no pure equilibrium found". Every equilibrium found is reported with
  its share alpha_priv. Robustness: at each equilibrium, each bank's deviation gain J_i(deviate) - J_i(eq)
  gets a paired percentile-bootstrap 95% CI over seeds. The count of banks whose lower bound is <= 0 is
  reported.
- **Planner and EXT.**
  - alpha* is the largest minimiser of W (kappa = 0) over a fixed alpha grid under `by_size`. The
    selection uses seed half A only, as in the P2 statistic (ADR-0048 pt 1).
  - EXT = W(equilibrium profile) - W(alpha*) on half B: per-seed paired differences, with a
    percentile-bootstrap 95% CI.
  - EXT is reported in CHF mn and as % of the t = 0 book equity of all nodes.
  - The in-sample gap on all seeds is secondary.
  - Per network; the band is the extremes over networks.
- **Outputs are aggregates**: alpha_priv, counts, W, EXT and CIs. No profile, label or per-bank cost or
  failure probability is written (G52, Hard Rule 6). Always exploratory until a confirmatory design exists.
  This is never a P2 decision.

## 4. Balance sheets

Assets: mortgages by region r, corporate loans, consumer loans, marketable securities (HQLA L1, L2),
interbank assets, cash/central-bank reserves. Liabilities: retail deposits (sticky, flighty), wholesale
funding, interbank liabilities, bonds; equity E_i = assets - liabilities.
Capital ratio CET1_i proxy = E_i / RWA_i (RWA from Pillar 3 or a documented risk-weight map).
Liquidity: LCR-style buffer = HQLA after haircuts / stressed outflows over horizon.

Failure rule (two triggers, both reported): solvency failure if E_i <= f_E * RWA_i (default f_E = 0,
alternative = regulatory minimum); liquidity failure if a funding need cannot be met after selling HQLA
and eligible assets at fire-sale prices.

### 4.1 System state (`engine.state`, ADR-0025)

`SystemState` is an immutable snapshot (frozen dataclass, read-only arrays); every update returns a new
state. Nodes = rows of the bank table (03 section 7: sample banks and rest-of-system nodes, table order,
anonymous labels). All amounts CHF mn. `build_state(table, marginals, X)` combines the bank table, the
interbank marginals (ADR-0018/0021/0022) and one reconstructed network X (X[i, j] = i lends to j; network
liabilities L = X^T). Per node i:

| field | definition | source |
| --- | --- | --- |
| `buffer` | liquidity buffer, used at par, not price-impacted | sample bank: reported HQLA (Pillar 3 LIQ1, after haircuts); rest node: liquid assets (cash + central-bank sight deposits) [ASSUMPTION, no HQLA for rest nodes, G50] |
| `holdings[i, k]`, `prices[k]` | marketable non-HQLA securities of common asset class k, in units (1 unit = CHF 1 mn at t = 0, price 1) | securities (financial investments) minus the part of HQLA held in securities: securities - clip(HQLA - liquid assets, 0, securities) for sample banks, securities for rest nodes; one class in the main build [ASSUMPTION, G64] |
| `mortgages`, `corporate_loans` | loan books at book value after credit losses | bank table |
| `network` | L[i, j] = nominal amount i owes j (domestic network) | reconstruction (03 section 5) |
| `ext_interbank_assets` | foreign and intragroup claims on banks, at book | marginals (ADR-0018 point 2, ADR-0022 point 3) |
| `other_assets` | residual: total assets - buffer - holdings - loans - network claims - ext_interbank_assets | identity (contains - asset_reclass under debtor_exact automatically, ADR-0021 point 4) |
| `ext_liabilities` | owed to the external creditor EXT | `InterbankMarginals.ext_liabilities` |
| `deposits` | customer deposits | bank table (retail/wholesale split unpublished, G49) |
| `other_liabilities` | residual: total assets - equity - deposits - network liabilities - ext_liabilities (bonds, mortgage-bond loans, other) | identity |
| `rwa` | risk-weighted assets, fixed over the horizon [ASSUMPTION] | sample: Pillar 3; rest nodes: missing |
| `lcr_outflow` | reported 30-day stressed net cash outflow = HQLA / LCR | sample banks; rest nodes: missing |
| `failed_solvency`, `failed_liquidity` | absorbing failure flags (4.2) | engine |
| `sold[k]`, `cum_credit_loss`, `cum_mtm_loss` | cumulative fire-sale quantity and channel bookkeeping | engine |

So book equity at t = 0 equals reported equity for every node and every marginals method, and under
`creditor_exact` other liabilities = total assets - equity - customer deposits - reported due to banks: no
reported line changes. Residual lines may be negative; they are kept and listed (`residual_flags`), never
clipped. A missing value in a field the engine needs is an error (rest nodes: only rwa, lcr_outflow).
Clearing input (ADR-0024 point 4): non-network assets net of senior liabilities
e_i = buffer + holdings . prices + loans + other_assets + ext_interbank_assets - deposits - other_liabilities
[ASSUMPTION: deposits and other liabilities senior to interbank and EXT obligations], p_bar_i = sum_j L_ij +
ext_i.

### 4.2 Failure rules (`engine.failure`, ADR-0028)

After clearing (Eisenberg-Noe with EXT, `engine.clearing`; with `channels.clearing` off every node pays
p_bar) the net worth is NW_i = e_i + sum_j Pi_ji p_j - p_bar_i (claims at clearing value, liabilities at
nominal; NW_i < 0 iff i defaults or its senior creditors lose).
- **Solvency failure:** NW_i <= f_E * RWA_i, f_E = `failure.solvency_threshold` >= 0 (f_E = 0: NW_i <= 0).
  Main specification (ADR-0051 pt 1): `regulatory_minimum` = 0.08 (CAO Art. 42(1)(b); below it a bank is
  "deemed non-compliant", Art. 42(3)); f_E = 0 is the robustness row. NW is model net worth, not regulatory
  capital (ADR-0038 pt 6). RWA_i is the reported RWA; with the PD-bias channel (2.2.5, ADR-0054 pt 3) the trigger
  uses RWA^rep_i (main) or RWA^true_i (row), and the other view is a diagnostic.
- **Liquidity failure:** unmet funding need u_i > 1e-9 x need_i after the buffer and fire-sale proceeds (5.4).
- Flags are absorbing. Only sample banks (node_type bank) fail and count in F_n, F_a. Rest-of-system nodes
  take losses and clear like every node (pro-rata payments when their aggregate cannot pay), are never
  subject to runs or liquidity failure (no RWA, HQLA, LCR), and NW_i <= 0 is reported as `ros_insolvent`
  (G50).
- **Deadweight default costs** (`channels.default_costs`): c_dw x book total assets at t = 0 of each bank
  in the step it first fails (monotone in the failed set); a separate L_sys component, not fed back
  into clearing in this version (Rogers-Veraart propagation is the 5.1 robustness spec and needs the
  ADR-0024 cross-check first). c_dw has no sourced value (G67).
- What a failed bank does afterwards is set with `engine.run` (6.1, ADR-0029): no resolution action is
  modelled; it keeps clearing and stays subject to the deposit and fire-sale rules (G72). It originates no
  new loans (lending stop, 2.1, ADR-0034); its existing book keeps taking the scheduled credit losses.

## 5. Amplification channels (each switchable for ablation)

1. **Interbank clearing (primary):** Eisenberg-Noe (2001) greatest clearing vector on the reconstructed
   network; extension: Rogers-Veraart default costs [VERIFY] as alternative spec.
2. **Fire sales:** asset k price P_k(t) = P_k(0) * exp( - theta_k * Q_k(t) / depth_k ), Q_k = total
   sold. Banks sell to (a) restore leverage target (Greenwood-Landier-Thesmar-type rule [VERIFY]) or
   (b) cover liquidity shortfall. Mark-to-market losses hit all holders.
   Round (`engine.firesale.firesale_round`, ADR-0026): node i asks to raise v_i >= 0 (CHF mn); main
   specification v = liquidity need after the buffer (5.4, motive b); motive (a) is not implemented (G68).
   Each seller sells the same fraction phi_i of every holding (vertical slice [ASSUMPTION]). All sales of a
   round clear at one price per class (uniform price): P'_k = P_k exp(-theta_k Q_k / depth_k),
   Q_k = sum_i phi_i h_ik, phi_i = min(1, v_i / sum_k h_ik P'_k). Selected fixed point: the greatest prices
   (least sales), reached by monotone iteration from P' = P. With P_k(0) = 1 this is the formula above with
   Q_k(t) = cumulative quantity sold. Proceeds phi_i sum_k h_ik P'_k go to the buffer; every holder books
   the mark-to-market loss sum_k h_ik (P_k - P'_k); the HQLA buffer is not price-impacted [ASSUMPTION].
   theta_k >= 0 (dimensionless) and depth_k > 0 (CHF mn) have no sourced values (G64): required inputs,
   no defaults. Channel off: theta = 0 (sales at the current price, no mark-to-market loss).
3. **Housing feedback:** regional price index HPI_r(t+1) = HPI_r(t) * (1 + eta_ms * g_credit_r(t) +
   shock_r(t)); collateral -> LTV -> LGD_mortgage. eta_ms range from Swiss evidence; sensitivity band.
   Engine version (one national index, ADR-0040): 5.3.1.
4. **Run / deposit flight:** flighty deposits leave when E_i/RWA_i falls below threshold or when a
   public distress signal fires; outflow share per step is a parameter.
   Liquidity module (`engine.liquidity`, ADR-0027). Outflows are taken from customer deposits D_i (the
   only published deposit line, G49): funding shock f x D_i at the shock step for every node
   (f = `shock.funding_drop` [ASSUMPTION base]); run (`channels.run`): a sample bank with NW_i / RWA_i <
   tau_run, or flagged by the public distress signal (set by `engine.run`), loses omega x D_i(t) per step;
   rest nodes have no run (no RWA, G50). Total outflow per step <= D_i. tau_run and omega have no sourced
   values (G65). Public distress signal (ADR-0036, closes G71): the public stress index S_{t-1} of 5.5.1. Main
   specification: runs are not linked to it (`deposit_run.on_public_signal: false`; the less amplifying
   option). Robustness row: with `on_public_signal: true`, S_{t-1} > s_run (`deposit_run.signal_threshold`,
   no source, G85) flags every sample bank in step t. Waterfall: (1) buffer at par; (2) the remaining need is the node's fire-sale demand v_i;
   (3) proceeds pay the need; (4) the unmet part u_i stays owed (deposits remain on the balance sheet) and
   triggers liquidity failure (4.2). LiqShort = sum_i u_i. Diagnostic LCR proxy = buffer_i / lcr_outflow_i
   (equals the reported LCR at t = 0).
5. **AI-signal feedback (ABRI channel):** each step banks read a market signal (prices, spreads, peer
   distress) through their model. Response r_i(t) = 1[ signal_i(t) > threshold ], with
   signal_i = common market signal + model error (shared for adopters, idiosyncratic otherwise).
   Response: cut new lending by k_cut and sell securities by s_sell. Adopters respond synchronously.

### 5.3.1 Engine housing channel (`credit.housing`, ADR-0040)

Units: HPI, LTV, LGD, shortfalls and growth rates are dimensionless decimals; books in CHF mn; g per step.

- **One national index** HPI_t, HPI_0 = 1: the house-price level relative to the no-shock path [ASSUMPTION,
  G97]. The regional form of 5.3 needs regional shocks, elasticities and LTVs (none sourced) and the nodes'
  regional books (G51); with one national shock it would differ only through regional credit growth (G97 row).
- **Update** (step t, first in the step, 6.1): HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t) with h_1 =
  `shock.housing_drop` for types `housing` and `combined` (the scenario's fall, the magnitude the credit factor
  of 2.1 already uses), h_t = 0 otherwise, g_0 = 0. eta = `housing.credit_elasticity` >= 0 (HPI growth per unit
  of mortgage credit growth; no source, G11).
- **Credit growth** g_t: deviation of national mortgage credit growth from the no-shock path in step t,
  g_t = - o sum_i M_i (1 - c_i(t)) / sum_i M_i over all nodes, M_i = t = 0 mortgage book (negative residual
  books count as 0), c_i(t) = l_i(t) (1 - k_cut r_i(t)) the step's lending capacity of sample bank i (lending
  stop and AI lending cut, ADR-0037), c_i = 1 for rest nodes (no lending decision). o =
  `housing.origination_rate` in [0, 1]: gross new mortgage lending per step as a share of the t = 0 mortgage
  book (no source, G95). A capacity cut lowers the stock one for one; no other lender takes over the refused
  borrowers [ASSUMPTION, G97]. eta o < 1 (config check), so HPI_t > 0; g_t <= 0 and h_t >= 0, so HPI is
  non-increasing over the steps and in (0, 1]. No link from fire sales or the public stress index to HPI
  (5.3 names credit growth and the shock only).
- **Collateral LGD.** Shortfall S(h) = sum_k w_k max(0, 1 - (1 - c) h / LTV_k): LTV_k = t = 0 loan-to-value of
  bucket k (`housing.ltv`, > 0), w_k its share of the mortgage exposure (`housing.ltv_weights`, sum 1), c =
  `housing.sale_cost` in [0, 1) the share of the collateral's market value lost in the forced sale (no source
  for any of them, G96; one distribution for every node [ASSUMPTION, G96]). Mortgage LGD at index h:
  LGD(h) = min(1, LGD_m + S(h) - S(1)), LGD_m = `credit.mortgage.lgd` = the LGD at t = 0 prices. So LGD(1) =
  LGD_m exactly, and a house-price fall adds the increase of the collateral shortfall [ASSUMPTION: additive
  anchoring at the observed level, G97]. Required S(1) <= LGD_m (the non-collateral part of the observed LGD,
  e.g. workout costs, is non-negative); otherwise `engine.run` refuses the config. LGD(h) is non-increasing in h.
- **Losses.** Node i's mortgage loss booked at step t = the credit layer's scheduled loss at constant LGD_m x
  LGD(HPI_t) / LGD_m (= default share x LGD(HPI_t) x the step's share of the book). Defaults booked at an
  earlier step are not re-marked when the index falls later (LGD of the booking step) [ASSUMPTION, less
  amplifying; re-marking is a G97 row]. With `credit.loss_steps` = 1 every loss is booked at step 1, so only
  the scenario fall reaches losses; the credit-growth feedback reaches losses booked later. The index does not
  feed back into the default factor M of 2.1 (fixed at the realization) [ASSUMPTION, less amplifying, G97].
- **Shock input.** The channel needs the credit layer's LGD (`CreditShock.mortgage_lgd`); with given losses
  (`DirectLossShock`) `engine.run` refuses it. No random draw: A and H are treated alike, so the ADR-0007
  neutralities hold bit for bit with the channel on.
- **Off.** HPI held at 1, LGD = LGD_m: exactly the PR #15 operations (tested against stored outputs to 1e-12).
  On with HPI staying at 1 (no housing fall, no failure, no lending cut, or eta o = 0 without a housing
  fall) is bit for bit the channel off (LGD(1) / LGD_m = 1 exactly).
- **Monotonicity.** Guaranteed and tested: LGD non-increasing in HPI; HPI non-increasing over the steps; with
  fire sales, runs and the AI-signal channel off, the HPI path is non-increasing and direct losses, failures
  and L_sys non-decreasing in housing_drop, eta and o (failures are then monotone in the losses, and fewer
  lenders mean a lower index). With fire sales, runs or the AI-signal channel on: not guaranteed (G98).

### 5.5.1 Engine AI-signal channel (`engine.aisignal`, ADR-0035; public signal ADR-0036)

- **Public stress index** S_t in [0, 1], end of step t, S_0 = 0; `public_signal.observable`: `price` (main)
  S_t = 1 - (H0 . P_t) / (H0 . P_0) with H0 = t = 0 system holdings per class (one class: 1 - P_t); `failures`
  (robustness) S_t = F_a(t). Credit losses (quarterly) and same-provider status (not public, RQ1) are not used
  (G86).
- **Readers and lag.** Sample banks not failed at the start of step t read S_{t-1} (one-step lag, as runs);
  rest nodes and failed banks do not react [ASSUMPTION, less amplifying, G86]. No reaction at step 1.
- **Reading.** reading_i(t) = S_{t-1} exp(kappa sigma_i e_i), e_i = sqrt(rho_i) Cbar_{g(i)} + sqrt(1 - rho_i)
  U_i with the technology's (sigma_i, rho_i) of section 2 (A: sigma_A, rho_A; H: sigma_H, 0), Cbar_g, U_i
  independent N(0, 1), one draw per run, independent of the credit draws [ASSUMPTION, G86]; kappa =
  `ai_signal.noise_scale` (G83). Multiplicative: S = 0 -> no reaction. r_i(t) = 1[reading_i(t) > tau_AI],
  tau_AI = `ai_signal.reaction_threshold` > 0 (G83), no memory.
- **Responses.** Lending: capacity x (1 - k_cut) in a reacting step (dCredit, section 7; no balance-sheet
  effect with the static book; with `channels.housing` on it lowers the credit growth g of 5.3.1). Securities: a reacting bank holds at most
  (1 - s_sell) x its t = 0 units; target fraction phi_T = max(0, 1 - (1 - s_sell) / c_i), c_i = current / t = 0
  units. Sold in the step's single fire-sale round with the liquidity sales at one uniform price:
  phi_i(P') = min(1, max(phi_T,i, v_i / h_i . P')) (5.2; greatest fixed point). k_cut =
  `ai_signal.lending_cut`, s_sell = `ai_signal.securities_sale` in [0, 1] (G84). Selling s_sell of current
  holdings in every reacting step is a robustness row (G86).
- **Draws.** Own generator `SeedSequence(seed, spawn_key=(1,))`, order U (nodes), then Cbar (providers), always
  in full: the credit realization does not depend on the channel, and the ADR-0007 neutralities hold bit for bit
  (alpha = 0 -> no shared draw used, rho_A irrelevant; sigma_A = sigma_H, rho_A = 0 -> alpha irrelevant).
  alpha = 0 does not switch the channel off: in-house banks react to their own reading ("idiosyncratic
  otherwise"), independently of each other given S.
- **Off.** Channel off -> exactly the PR #13 operations (tested bit for bit against stored outputs).
  Monotonicity over several steps with the channel on is not guaranteed (G87).

**DebtRank role (ADR-0002):** impact/centrality diagnostic computed on the same network, and an
alternative contagion specification for robustness. Never stacked on top of Eisenberg-Noe in the same run.

## 6. One simulation run (order of operations)

1. Load config: N, network draw, rho, alpha (or adoption profile), policy, shock, seed.
2. t = 0: generate borrower pools, scoring errors, approvals -> initial balance sheets reconcile to data.
3. Apply shock s (rate +200bp -> PD and debt-service; housing -15%; liquidity -20% funding; combined).
4. For t = 1..T until convergence: housing update -> realize defaults -> losses (mortgage LGD from the
   updated index) -> AI-signal reactions -> deposit flows -> fire-sale round -> clearing -> update
   equity/liquidity -> failure checks (ADR-0040 pt 5: the scenario's house-price fall must reach the losses of
   the step it hits).
5. Record outcome vector (section 7) and channel bookkeeping for attribution.

### 6.1 Deterministic loop (`engine.run`, ADR-0029; config keys ADR-0030)

`run(config, state, network, shock, seed)`: `state` is a t = 0 `SystemState` (4.1) with fresh bookkeeping,
`network` one reconstructed network X (X[i, j] = i lends to j) with the state's marginals, `shock` the shock
input: the direct credit losses per node and step (CHF mn, mortgages and corporate loans), either given
(`DirectLossShock`, tests and the nesting test) or produced by the credit layer (`credit.decisions.CreditShock`,
section 2.1). Before step 1 the run asks the shock input to check that it was built for the run's config and
state (`check_run`, ADR-0034 pt 3). Funding shock:
`shock.funding_drop` x customer deposits for every node at step 1 when `shock.type` is `liquidity` or
`combined`; `rate` and `housing` act only through credit losses; a `liquidity` shock has no credit losses.
Steps t = 1..T (T = `time.steps`, the maximum number of rounds), one pass per step:

  (a0) housing update (5.3.1, channel on): HPI_t from HPI_{t-1}, the previous step's credit growth g_{t-1}
      and the scenario fall at t = 1;
  (a) book the step's direct credit losses (2; mortgage losses at LGD(HPI_t) with the housing channel on);
  (a') AI-signal reactions (5.5.1, channel on): readers = sample banks not failed at the start of the step;
      reactions from S_{t-1}; lending capacity recorded (7); target sale fractions set for (d);
  (b) clearing as valuation (no state change): NW after the step's losses, the run trigger's input;
  (c) deposit flows: funding shock (t = 1) + runs (5.4) on sample banks with NW / RWA < tau_run (or, robustness
      row, flagged by the public distress signal S_{t-1} > s_run, ADR-0036), capped at deposits;
  (d) liquidity waterfall: buffer at par -> fire-sale round on the remaining need and the AI target sales
      (5.2, 5.5.1) -> unmet need (5.4);
  (e) clearing after the mark-to-market (5.1); (f) failure checks (4.2), absorbing; deadweight costs for
      banks failing for the first time.

So spec order 4 (losses -> deposit flows -> fire sale -> clearing -> failure checks) is kept; (b) only
values the state. A bank pushed below tau_run by this step's fire sale is run on in the next step (one
step = the reaction lag) [ASSUMPTION]. Failed banks keep clearing and stay subject to the same deposit and
fire-sale rules (no resolution regime modelled, G72). After (f) the public stress index S_t is computed
(5.5.1); with the housing channel on, g_t is computed from the step's lending capacity (used at t + 1). Stop: after step t the run stops early if t is at
or after the shock's last step, no bank failed for the first time, and the step's credit losses plus
outflows (plus, with the AI channel on, the step's sale proceeds) are <= `time.convergence_tol` x the
largest t = 0 total assets; with tolerance 0 this is an exact
fixed point (the step changed nothing, so every later step would repeat it). Otherwise it runs to T.
Index changes after the shock's last step reach no balance sheet (no loss is booked any more), so they do
not block the stop; the index path is continued to T with the repeating g (exact at the fixed point).
`run_band` runs one config over the networks of the reporting band (03 section 5.4) and reports every
outcome as a range with the networks at its ends; no network is preferred.

## 7. Outcome vector (never collapse to one number without reporting components)

| Symbol | Definition |
| --- | --- |
| L_sys | Primary: total equity loss across banks (CHF) + deadweight default costs. Deadweight costs are a switchable component (`channels.default_costs`); with all amplification channels and default costs off, L_sys equals the sum of direct credit losses (engine invariant) |
| F_n, F_a | Number of failed banks; asset share of failed banks |
| dCredit | Change in new-lending capacity of sample banks vs the no-shock run, decimal in [-1, 0] (ADR-0037) |
| LiqShort | Total unmet liquidity need (CHF) |
| TTF | Steps until first failure (inf if none) |
| Tail | VaR (p95, p99) and ES at 0.95 and 0.99 of L_sys over seeds, per network; reported as the band over networks (8.1, ADR-0041) |
| PD-bias outcomes | 2.2.10, ADR-0052, definitions ADR-0054 pt 6 (`RunResult.pd_outcomes`, `engine.run.PD_OUTCOMES`): requirement gap RG (and share), shortfalls TS^rep / TS^true at t = 0 and T and hidden shortfall HS, true-view failures F_n_true / F_a_true and hidden failures HF, detection lag (three counts), provision gap PG, requirement coverage (Req_true, Req_uncovered), equity change dE, adopter / in-house splits with their IRB-bank counts (suppressed below 3, G52), gap-bound and non-positive-RWA counters |

L_sys accounting (ADR-0028). Losses are counted once, at whoever bears them, relative to the no-shock
initial state (same clearing mode): shareholders sum_i [max(NW0_i, 0) - max(NW_i, 0)] (sample banks and
rest nodes reported separately), EXT sum_i ext_i (p_bar_i - p_i) / p_bar_i, senior creditors (depositors,
other liabilities) sum_i [max(-NW_i, 0) - (p_bar_i - p_i)], each minus its initial value, plus deadweight
costs. Without deadweight costs this equals direct credit losses + fire-sale mark-to-market losses
(Eisenberg-Noe clearing moves losses between claimants and creates none), so with every amplification
channel and default costs off L_sys = sum of direct credit losses (tested).

Per run (`engine.run.RunResult`, ADR-0029): F_n counts failed sample banks (rest nodes never fail); F_a = t = 0
book total assets of failed sample banks / those of all sample banks; failures are split by trigger
(solvency, liquidity) with the step of each bank's first failure; TTF = first step with a failure (inf if
none); LiqShort = sum over steps and nodes of the unmet need; the price path (t = 0..steps run), the
clearing shortfall, `ros_insolvent` nodes and the number of steps are returned. dCredit (ADR-0037, closes
G81): bank i's new lending per step is proportional to its t = 0 loan book w_i = mortgages + corporate loans
(one unknown origination rate for every bank and step, which cancels) [ASSUMPTION, G88]; dCredit =
sum_{t=1..T} sum_i w_i l_i(t) (1 - k_cut r_i(t)) / (T sum_i w_i) - 1 over sample banks, l_i(t) = not failed at
the start of step t (lending stop), r_i(t) = AI-signal reaction (0 with the channel off), T = `time.steps`
(steps after an early stop repeat the last one, exact at the fixed point). The no-shock run has no failure
and S = 0, hence dCredit = 0: the ratio is the change vs the no-shock run (tested). No balance-sheet effect
in this version (static book). Also returned: the lending set and the reactions per step, the S path and the
misreadings. Housing (5.3.1, ADR-0040): the index path HPI_0..HPI_steps, the outcome `HPI` = HPI_T at the
horizon (1 with the channel off), and per step the index, mortgage LGD and credit growth. Tail is a statistic
over seeds (per network, then the band over networks; 8.1), not a run output. L_sys is monotone in a larger credit shock within one step and, without fire sales and runs, over
several steps (tested); with fire sales over several steps it is not guaranteed (nor with the AI-signal
channel, G87): units sold earlier escape later price falls, so their loss falls on
outside buyers (ADR-0029 point 8, G74). Direct losses are monotone.

## 8. Measures

- DeltaL(x; x_ref) = E[L_sys(x)] - E[L_sys(x_ref)]: difference of mean L_sys between two cells x, x_ref that
  differ in the adoption profile or the technology (alpha, rho_A, accuracy gain, ...) and nothing else,
  estimated from runs paired by seed and network (common random numbers, 8.1) [always reported]. The
  original definition DeltaL(rho, s) = L_sys(rho, s) - L_sys(0, s) is the case x_ref = (rho_A = 0, same
  everything else). The same paired contrast is used for every other outcome and statistic (e.g. the
  difference in p99 L_sys for H1).
- SAR(x; x_ref) = DeltaL / E[L_sys(x_ref)] (ratio of means) only if E[L_sys(x_ref)] > epsilon, epsilon =
  1e-9 x the sum of t = 0 total assets of all nodes (numerical zero, ADR-0041 pt 6); else undefined (report
  DeltaL, Tail). Always reported next to DeltaL and E[L_sys(x_ref)], never alone.
- EXT (section 3), Diversity Benefit = W(policy off) - W(policy on), plus policy cost columns
- PC = HHI of provider shares (asset-weighted); DC = data-source concentration; MC = mean pairwise
  correlation of decisions on a common synthetic applicant set; ASCM = weighted composite, weights are a
  sensitivity dimension, components always shown. Operational definitions: 8.2.
- ABRI = asset share of banks reacting within window w to a common signal x reaction speed (8.2)
- Attribution: exact Shapley over 5 channels {AI correlation, housing, fire sale, clearing, run}
  using 2^5 on/off runs with common random numbers; report efficiency check (sum = total). Engine
  definition: 8.3.

### 8.1 Cell aggregation (`metrics.outcomes`, ADR-0041)

A cell (one validated config, a grid cell) is run for every seed of a seed list over every network of the
reporting band (6.1 `band_for_config`); the runs of a cell are a seeds x networks table of the scalar outcome
vector of section 7 (`RunResult.outcomes()`), plus `any_failure` = 1[F_n > 0]. No per-bank value is part of a
cell's output (Hard Rule 6, G52). Units: as the outcome (CHF mn for losses, decimals for shares).

- **Per network, never pooled.** Every statistic is computed over seeds for each network separately. The band
  reports, per statistic, the minimum and maximum of the per-network point estimates with the networks at the
  ends (first in band order on ties), and the lowest CI bound and the highest CI bound with their networks.
  No mean or median over networks is computed: the band mixes designed benchmarks (maxent, ACvP, greedy) with
  random ensemble draws, so any weight would depend on `network.draws` (ADR-0041 pt 2).
- **Statistics.** mean; VaR_q = inf{l : F_n(l) >= q} (lower empirical quantile, the order statistic L_(k),
  k = ceil(n q)); ES_q = (1 / (1 - q)) x integral from q to 1 of VaR_u du on the empirical distribution
  (= the mean of the worst n (1 - q) runs when n q is an integer; ES_0 = mean, ES_q >= VaR_q). Tail levels
  q in {0.95, 0.99} (section 7). With n (1 - q) < 1, VaR_q is the sample maximum (reported with n; G100).
- **Monte Carlo error.** SE of a mean = sample standard deviation (ddof 1) / sqrt(n); SE of any other
  statistic = standard deviation of its bootstrap distribution. CI = 95% percentile bootstrap over seeds
  (docs/05 section 4), B resamples of the seed index, B and the bootstrap seed recorded by the caller; network k
  uses the stream SeedSequence(seed, spawn_key=(k,)).
- **Paired contrasts (DeltaL etc.).** Two cells are paired only if they have the same seeds in the same order,
  the same network names with the same network digests, and the same t = 0 state digest (checked; otherwise
  an error). Then the contrast of a statistic is stat(x) - stat(x_ref) per network, its bootstrap resamples
  the same seed indices in both cells, and the SE of a mean contrast is sd(x - x_ref) / sqrt(n). Because the
  credit and AI draws depend only on the seed (ADR-0033 pt 4, ADR-0035 pt 8), equal cells give a contrast of
  exactly 0, and so do the ADR-0007 neutral pairs (tested).
- **TTF.** Reported as the share of runs with a failure (mean of `any_failure`) and the mean TTF over the runs
  with a failure (n reported; undefined without failures); inf is never averaged or imputed.

### 8.2 Indices (`metrics.indices`, ADR-0042)

Indices describe the technology profile and the reaction pattern of a run; none is a risk score, none is
shown without its components, and none is mapped to rho (ADR-0003, ADR-0009 pt 4). They are run-level values
aggregated like any outcome (8.1). Shares are of t = 0 book total assets of sample banks (rest nodes excluded:
aggregates without a decision, ADR-0033 pt 3).

- **PC** = sum over model sources of the squared asset share; a source is a provider g (all its adopters
  together) or an in-house bank (its own model). PC = 1 when every sample bank uses one provider; at alpha = 0
  it is the asset HHI of the sample banks. Components: each provider's share, the in-house share, the adopter
  share. PC is structural: it moves with alpha even when sigma_A = sigma_H and rho_A = 0 (ADR-0007 does not
  apply to it; provider concentration is not decision convergence, ADR-0009 pt 4).
- **DC** = sum over data sources d of s_d^2, s_d = sum_i a_i w_id / sum_i a_i, w_id = bank i's weight on data
  source d (rows sum to 1). The engine has no data-source assignment (spec 2 uses `overlap_data` only for the
  RQ1 mapping), so DC is computed only from an explicit assignment (RQ1 / Passport input) and is undefined
  for engine cells (G101).
- **MC** = mean over pairs of sample banks of the Pearson (phi) correlation of their approve / reject decisions
  on a common synthetic applicant set, per segment (mortgage, corporate; never combined). Applicant j: x_j ~
  N(0, 1), z_j = +/-1 with probability 1/2, C_gj and U_ij ~ N(0, 1), drawn once from a fixed seed in the order
  x, z, U (nodes x m), C (providers x m), common to every cell and seed. Bank i's estimate is xhat_ij = x_j +
  e_ij with the error of section 2 including theta, its technology (sigma_i, rho_i, provider) and its realized
  model draw b_is of the run; it approves xhat_ij <= tau_is, the large-pool rank cut-off of 2.1 (approval
  share a_s). The applicant count m and the seed are arguments recorded by the caller (G103). MC obeys the
  ADR-0007 neutralities exactly.
- **ASCM** = sum_c w_c x component_c over named components (PC, DC, MC per segment), weights w_c >= 0 summing to
  1, given by the caller (a sensitivity dimension; no default); a component with positive weight must be
  defined. The result always carries every component and the weights.
- **ABRI** (AI-signal channel, 5.5.1). Signal onset tau = first step t at which the readers see a positive
  public stress index (S_{t-1} > 0); window w >= 1 steps (argument, no source, G102). For sample bank i with a
  first AI reaction at t_i in [tau, tau + w - 1] the delay is d_i = t_i - tau. ABRI = sum_i a_i / (1 + d_i) /
  sum over sample banks a_i, in [0, 1]: the asset share reacting within the window times the asset-weighted
  mean reaction speed 1 / (1 + d_i) (speed 1 = reaction in the onset step). Components: asset share, speed,
  onset, number of reacting banks. No onset (S stays 0) or channel off: ABRI = 0. The window is truncated at
  the horizon; with an early stop the reactions repeat (fixed point), so the steps run are enough.

### 8.3 Channel attribution (`counterfactual.shapley`, ADR-0096)

Players P = {ai_correlation, clearing, firesale, housing, run}, n = 5. A coalition S (subset of P) is the
config with the players in S on and the others off; everything else is the config's.

- **Off.** clearing, firesale, housing, run: `channels.<name>: false` (section 5, each channel's own off).
  ai_correlation: rho_A = 0 with sigma_A, alpha, assignment, providers and every draw unchanged, so adopters keep
  the accuracy gain and lose only the shared part of their errors (ADR-0007). It acts wherever rho_A acts: the
  credit layer's model draws b (2.1) and the AI-signal reading (5.5.1).
- **Held fixed** in all 2^5 coalitions: `ai_signal`, `default_costs`, `pd_bias` and every parameter. With
  default costs on, deadweight losses of failures are attributed to the channels that cause the failures; the
  components of L_sys are reported per coalition next to the values.
- **Value.** v_s(S) = outcome of seed s under coalition S on one network, paired by seed and network (common
  random numbers, 8.1). Outcomes: L_sys (main) and F_n. Per-seed Shapley value
  phi_p(s) = sum over S not containing p of |S|! (n - |S| - 1)! / n! x (v_s(S + p) - v_s(S)); the reported
  phi_p is its mean over seeds, which equals the Shapley value of the mean game (linearity). Tail statistics
  are not attributed this way (not linear); a tail attribution would be a separate, labelled game.
- **Efficiency check.** Every coalition value must be finite; for every seed, |sum_p phi_p(s) - (v_s(P) -
  v_s(empty))| <= 1e-9 x max(1, max over S of |v_s(S)|); a violation is an error. Total = v(P) - v(empty). It
  checks the computation (efficiency holds by telescoping), not the engine.
- **Inference and band.** 95% percentile bootstrap over seeds per network (B and seed recorded); band over
  networks as in 8.1 (min .. max of the per-network phi with the networks at the ends; never a mean over
  networks). Shares phi_p / total only when |total| > epsilon of section 8; negative values are kept (channels
  need not be monotone, G74, G87).
- **Identities.** With theta = 0, rho_A does not move any loss (Prop. 3 in the engine, 2.1) and with the
  AI-signal channel off ai_correlation is a null player bit for bit; the report flags a player whose phi is 0
  on every seed as null by identity rather than as an estimate.
- **Output.** phi and shares per row, network and player; the full table of the 2^5 coalition values (L_sys,
  its components direct_credit_loss, mtm_loss, L_deadweight, and F_n) as a band over networks, because an equal
  split hides which interaction carries the loss. Aggregates only (Hard Rule 6, G52).
- **Ablations (ADR-0099).** Per player k and seed: leave-one-out LOO_k(s) = v_s(P) - v_s(P \ {k}) and add-one
  ADD_k(s) = v_s({k}) - v_s(empty), the marginals of k at the full and the empty coalition, same outcomes,
  bootstrap and band as phi; a difference that is 0 on every seed is flagged null by identity. Only the 12
  coalitions they need are run. Intervals are per comparison and descriptive.

## 9. Hypotheses (pre-registered before the confirmatory run)

- **P1 (private equilibrium):** if sigma_A < sigma_H and c_A <= c_H, adoption of A is a best response.
- **P2 (main):** there exists a non-empty region of (sigma_H - sigma_A, rho_A, fire-sale depth,
  capital) where W(alpha = 1) > W(alpha*) with alpha* < 1.
  Decision rule (ADR-0008): primary W = E[L_sys] (kappa = 0); <= 4 primary cells fixed before the
  confirmatory run; alpha* chosen on one half of seeds, gap estimated on the other (single split,
  ADR-0048 pt 1; the cross-fitting of ADR-0008 pt 3 was liberal on engine nulls, G99);
  one-sided paired bootstrap with Holm correction (FWER 0.05); supported if rejected in >= 80% of
  network draws for at least one primary cell. Null: no such cell. Operational rule (ADR-0043 with the test
  statistic of ADR-0048 pt 1 / ADR-0049, coded in `metrics.inference.p2_decision`, copied into
  `docs/preregistration.md`): seeds in two contiguous halves A, B; alpha*_A = largest minimiser of W on half A
  (relative ties 1e-12 count for the larger alpha); T = W(1) - W(alpha*_A) on half B only; one-sided paired
  bootstrap of the seed indices of half B with alpha*_A fixed, p = (1 + #{T* - T >= T}) / (B + 1), B = 9999;
  Holm across the primary cells within each network; the 80% share is over the ensemble draws (`draw_*`), the
  benchmarks are reported next to it; pilot seeds are refused. The cross-fitted gap (both directions
  averaged) is reported as a secondary statistic, never the decision.
- **P3 (policy):** fallback-model and adoption-cap policies reduce W inside the P2 region; report the
  accuracy cost. Compare against concentration capital add-on.
- **P4 (boundary):** the P2 region expands with fire-sale depth and network density, shrinks with
  capital buffers. Report boundary shifts.
- H1 (sanity, not a finding): holding sigma fixed, higher rho weakly raises tail loss.
- H2: rho-loss relation nonlinear (test convexity / threshold via segmented regression).
- H4: synchronized AI reactions shorten TTF vs the same model with the AI-signal channel off.

## 10. Stylized theory module (financeos.theory)

Two-bank and N-bank versions of sections 2-3 with a convex failure cost phi * (failed share)^gamma.
Goal: test analytically or semi-analytically whether P2 requires gamma > 1 (convexity) and characterize
how the region depends on (sigma_A, sigma_H, rho_A, gamma, granularity). The full engine must reproduce
the toy model's qualitative result when all extra channels are off (nesting test).
Engine nesting test (ADR-0031): two isolated sample banks with loan book Lb and equity k x Lb, every
amplification channel off, deadweight costs on with rate c, T = 1, the toy's per-draw loss rates as direct
credit losses. Then per draw engine failures = toy failures and L_sys / (2 Lb) = toy system loss at gamma = 1
with phi = c x total assets / Lb, so the engine reproduces Prop. 1 (no wedge without convexity). gamma > 1 is
not nested: in the engine convexity can only come from the amplification channels.

Implemented: `theory/one_factor.py` (Monte Carlo toy, N banks) and `theory/two_bank.py` (semi-analytic,
N = 2; choices in ADR-0013; derivation in `docs/outputs/theory_note.md`). Two-bank definitions:

- Same error structure and default rule as section 2 (borrower-level common error C_j). Both banks screen
  the same pool of m applicants (`n_borrowers`) and approve the share a with the lowest estimates (rank
  rule); technology changes *which* borrowers are financed, not how many.
- Bank loss rate L_i = LGD * (defaults among approved) / (approved). Failure F_i = 1[L_i > k]
  (`capital_ratio`). M ~ N(stress_shock, macro_sd^2); macro_sd = 0 is the fixed scenario of one_factor.
- Private cost J_i = E[L_i] + lambda * P(F_i) (adoption costs equal, c_A = c_H, so they cancel).
- Social loss (kappa = 0, ADR-0008): W = E[(L_1 + L_2)/2] + phi * E[((F_1 + F_2)/2)^gamma]
  = credit term + phi 2^-gamma (P_1 + P_2) + phi (1 - 2^(1-gamma)) P_12.
- alpha in {0, 1/2, 1}; private equilibria = all pure Nash equilibria of the 2x2 game; alpha* = largest
  minimiser of W (ties within 1e-9 count for adoption). Two-bank P2 cell: alpha = 1 is an equilibrium and
  W(1) > W(alpha*) + 1e-9. EXT = W(alpha_priv) - W(alpha*).
- Volatility benchmark (ADR-0009; Sahoo & Sahoo eq. 4, 7, 8 checked against the PDF, G47): Var(e_1 + e_2) = 2 sigma_H^2, sigma_A^2 + sigma_H^2,
  2 sigma_A^2 (1 + rho_A) for alpha = 0, 1/2, 1; volatility cell = alpha = 1 is an equilibrium and the
  variance minimiser is < 1. Large-N threshold as stated in ADR-0009: rho_A sigma_A^2 > rho_H sigma_H^2,
  which with rho_H = 0 holds for every rho_A > 0.
- Property to carry into the engine design (theory note, Prop. 3): with borrower-level common errors and
  a fixed approval share, rho_A changes only the *joint* distribution of bank losses, through portfolio
  granularity; in the large-pool limit (m -> infinity) the rho channel vanishes (G46).
- Model-level error (ADR-0017, ADR-0019; `theory/two_bank_theta.py`): same game, welfare, P2 and tie rules,
  with the error law of section 2 including theta, evaluated in the large-pool limit (no `n_borrowers`).
  beta_j = beta + delta z_j with z_j = +/-1 (probability 1/2, independent of x_j and the errors)
  [ASSUMPTION]; delta = `beta_spread`. Given (M, b_i) the loss rate is deterministic, so rho_A acts only
  through corr(b_1, b_2). theta* = smallest grid theta at which a cell is in P2 (grid resolution, no
  interpolation). theta = 0 with delta = 0 is the m -> infinity limit of `two_bank` (nesting test).

## 11. Known limits (must appear in every paper/proposal)

rho and sigma are not observed; interbank exposures are reconstructed; behaviour is rule-based;
results are mechanism sensitivities for a stylized Swiss system, not forecasts; historical
counterfactuals are simulations, not recovered facts.

## 12. Configuration contract (`financeos.config`, ADR-0011)

Experiment configs live in `experiments/configs/*.yaml`; the loader is the only way code reads them.

- **Inheritance.** `extends: <file>` (relative to the child's directory) is resolved recursively; cycles
  and missing parents are errors. Mappings are deep-merged (child wins key by key); lists and scalars are
  replaced as a whole. Duplicate YAML keys are errors.
- **No hidden defaults.** The schema has no default values for any parameter. `base.yaml` is the single
  place where defaults are written, and a test checks it against `assumptions.yml` (shock sizes, horizon,
  fire-sale form, solvency threshold). Unknown keys and missing required keys are errors.
- **Domain constraints** (rejected at load time):
  `n_banks >= 1`; `network.draws >= 1`; `seeds >= 1`; `credit.providers >= 1`; `time.steps >= 1`;
  `credit.sigma_H > 0`; exactly one of `credit.accuracy_gain` or `credit.sigma_A` (section 2, ADR-0007);
  `accuracy_gain = g >= 0` and `sigma_A = sigma_H - g > 0` (strictly positive error scale);
  `0 <= rho_A <= 1` (it enters as sqrt(rho)); `0 <= alpha <= 1`; `shock.size_bp >= 0`;
  `0 <= shock.housing_drop < 1`; `0 <= shock.funding_drop < 1`; `failure.solvency_threshold` is f_E >= 0
  (section 4) or `regulatory_minimum`.
- **Engine parameters (ADR-0030).** `firesale.impact` theta >= 0 and `firesale.depth` > 0 (CHF mn, one
  value for every asset class); `deposit_run.capital_threshold` tau_run (finite, on NW / RWA) and
  `deposit_run.outflow_share` omega in [0, 1]; `failure.deadweight_cost_rate` c_dw in [0, 1];
  `time.convergence_tol` >= 0. These keys are required and may be `null` (written, never omitted): a null
  value means "no sourced value" (G64, G65, G67), and `engine.run` refuses a config whose switched-on
  channel needs a null value. `contagion: debtrank`,
  `price_impact_form: linear` and `regulatory_minimum` are refused by `engine.run` until implemented.
- **AI-signal and public-signal parameters (ADR-0035 pt 10, ADR-0036).** `public_signal.observable` in
  {`price`, `failures`} (base `price`); `ai_signal.reaction_threshold` tau_AI > 0, `ai_signal.noise_scale`
  kappa >= 0, `ai_signal.lending_cut` k_cut and `ai_signal.securities_sale` s_sell in [0, 1];
  `deposit_run.on_public_signal` (bool, base false) and `deposit_run.signal_threshold` s_run > 0. The five
  numeric keys are required and nullable (null in base.yaml: G83, G84, G85); `engine.run` refuses
  `channels.ai_signal` on with a null `ai_signal` value or with a shock input without technology
  (`DirectLossShock`), and `on_public_signal` with `channels.run` on and a null `signal_threshold`.
- **Housing parameters (ADR-0040 pt 9).** Section `housing`: `credit_elasticity` eta >= 0,
  `origination_rate` o in [0, 1], `ltv` (list of t = 0 loan-to-value buckets, each > 0), `ltv_weights` (same
  length, >= 0, sum 1 within 1e-9), `sale_cost` c in [0, 1); eta o < 1 when both are given. All five are required
  and nullable (null in base.yaml: G11, G95, G96); `engine.run` refuses `channels.housing` on with a null value,
  with a shock input without a mortgage LGD (`DirectLossShock`), and with S(1) > `credit.mortgage.lgd`.
  `channels.housing` on is no longer refused as such. List-valued keys cannot be grid keys (grids take scalars);
  LTV distributions are varied by robustness variants.
- **Credit-layer parameters (ADR-0032 pt 6).** `credit.theta` in [0, 1) (latent, reported as a threshold,
  ADR-0017 pt 4); `credit.beta_spread` delta >= 0; `credit.macro_sd` >= 0; `credit.loss_steps` integer in
  [1, `time.steps`]. Per segment (`credit.mortgage`, `credit.corporate`): `approval_share` a_s in (0, 1),
  `macro_loading` beta_s in [0, 1) with beta_s - delta >= 0 and beta_s + delta < 1, `default_threshold` d_s
  (finite), `lgd` in (0, 1], `macro_per_bp` >= 0, `macro_per_housing_drop` >= 0. The six segment keys are
  required and nullable like the engine parameters (no sourced value: G76, G77); `CreditShock.from_config`
  refuses null values (`CreditConfigError`, naming the gap). Segment keys are not unique bare names: grids
  use dotted paths (`credit.mortgage.lgd`).
- **PD-bias parameters (ADR-0052 pt 16, ADR-0053, ADR-0054; `config.schema.PDBiasConfig`).** `channels.pd_bias`
  (bool, base.yaml true) and a `pd_bias` section: `uses` {capital, provisions, limits} (bools), `anchor`
  {reported_data, reference_data}, `trigger_view` {reported, true}, `capital_response` {none, partial_ratio,
  constant_ratio} (the last two only with reference_data, a config error otherwise), `partial_ratio` in (0, 1],
  `level_link` {independent, same, opposite}, `irb_source` {data, none, all}, `systematic_shift` in [0, 1),
  `output_floor` (`bank`, a number in [0, 1], or null), `output_floor_default` in [0, 1], `mortgage_floor` in
  [0, 1] or null, `requirement_view` {total_requirement, minimum} (ADR-0060), `irb`
  {confidence, mortgage_correlation in (0, 1); scaling_factor, corporate_maturity > 0; pd_floor in [0, 1)}, `limits`
  {ccf, pd_cut}. All keys required; values pinned to assumptions.yml. Null keys (limits G122) are refused when a
  switched-on use needs them; `engine.run(..., irb=IRBCoverage)` needs the bank table's coverage, book anchors and
  requirements (`IRBCoverage.from_table`).
- **Grids.** `grid:` maps parameter keys to non-empty lists of scalars. A key is a dotted path
  (`shock.type`) or a bare name: a bare name that is a top-level field refers to it, otherwise it must match
  exactly one nested scalar field (`rho_A` -> `credit.rho_A`); ambiguous or unknown keys are errors. Grid
  values override the scalar of the same path. Cells are the Cartesian product in file order (last key
  varies fastest); every cell is validated as a full config. Robustness variants may carry a `sweep:` with
  the same semantics, applied on top of the variant's overrides.
- **Experiment section (ADR-0045).** A config run by the experiment CLI (`python -m financeos.experiments run`)
  carries `experiment:` with `run_id` (plain directory name), `role` in {`pilot`, `confirmatory`,
  `exploratory`}, `label`, `seed_start` and `network_seed` (>= 0), `bootstrap` {`resamples` >= 1, `seed` >= 0},
  `mc_applicants` {`m` >= 2, `seed` >= 0} and `unsourced` (list of grid / config keys whose values have no source;
  each must resolve like a grid key). All keys required, no defaults; the section is not part of the model.
  Seeds of the run = `seed_start` ... `seed_start + seeds - 1`; every cell uses the same seeds and the same band
  (built once from `network_seed`), and the CLI refuses cells with different network sections. Seed registry
  `experiments/seed_registry.yaml`: pilot / exploratory seeds must lie in a registered block of that role, and a
  confirmatory run's seeds must not touch any registered block (pre-registration: pilot seeds never reused).
