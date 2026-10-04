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

## 3. Adoption decision (P1) and social optimum

Each bank chooses technology T_i in {A, H} to minimize private expected cost:

    J_i(T_i; T_-i) = E[ credit losses_i ] + c_T + lambda_i * E[ own failure cost ]

taking others' choices as given. Private equilibrium alpha_priv = share of A in the Nash outcome
(compute by best-response iteration on a grid; report multiple equilibria if found).

Social planner chooses the adoption profile (or share alpha with a fixed assignment rule, by size and
random draws) to minimize:

    W(alpha) = E[ L_sys(alpha) ] + kappa * Q_0.99[ L_sys(alpha) ]

Externality: EXT = W(alpha_priv) - W(alpha*). Report EXT in CHF and as % of system equity, with CIs.

## 4. Balance sheets

Assets: mortgages by region r, corporate loans, consumer loans, marketable securities (HQLA L1, L2),
interbank assets, cash/central-bank reserves. Liabilities: retail deposits (sticky, flighty), wholesale
funding, interbank liabilities, bonds; equity E_i = assets - liabilities.
Capital ratio CET1_i proxy = E_i / RWA_i (RWA from Pillar 3 or a documented risk-weight map).
Liquidity: LCR-style buffer = HQLA after haircuts / stressed outflows over horizon.

Failure rule (two triggers, both reported): solvency failure if E_i <= f_E * RWA_i (default f_E = 0,
alternative = regulatory minimum); liquidity failure if a funding need cannot be met after selling HQLA
and eligible assets at fire-sale prices.

## 5. Amplification channels (each switchable for ablation)

1. **Interbank clearing (primary):** Eisenberg-Noe (2001) greatest clearing vector on the reconstructed
   network; extension: Rogers-Veraart default costs [VERIFY] as alternative spec.
2. **Fire sales:** asset k price P_k(t) = P_k(0) * exp( - theta_k * Q_k(t) / depth_k ), Q_k = total
   sold. Banks sell to (a) restore leverage target (Greenwood-Landier-Thesmar-type rule [VERIFY]) or
   (b) cover liquidity shortfall. Mark-to-market losses hit all holders.
3. **Housing feedback:** regional price index HPI_r(t+1) = HPI_r(t) * (1 + eta_ms * g_credit_r(t) +
   shock_r(t)); collateral -> LTV -> LGD_mortgage. eta_ms range from Swiss evidence; sensitivity band.
4. **Run / deposit flight:** flighty deposits leave when E_i/RWA_i falls below threshold or when a
   public distress signal fires; outflow share per step is a parameter.
5. **AI-signal feedback (ABRI channel):** each step banks read a market signal (prices, spreads, peer
   distress) through their model. Response r_i(t) = 1[ signal_i(t) > threshold ], with
   signal_i = common market signal + model error (shared for adopters, idiosyncratic otherwise).
   Response: cut new lending by k_cut and sell securities by s_sell. Adopters respond synchronously.

**DebtRank role (ADR-0002):** impact/centrality diagnostic computed on the same network, and an
alternative contagion specification for robustness. Never stacked on top of Eisenberg-Noe in the same run.

## 6. One simulation run (order of operations)

1. Load config: N, network draw, rho, alpha (or adoption profile), policy, shock, seed.
2. t = 0: generate borrower pools, scoring errors, approvals -> initial balance sheets reconcile to data.
3. Apply shock s (rate +200bp -> PD and debt-service; housing -15%; liquidity -20% funding; combined).
4. For t = 1..T until convergence: realize defaults -> losses -> housing update -> AI-signal reactions
   -> deposit flows -> fire-sale round -> clearing -> update equity/liquidity -> failure checks.
5. Record outcome vector (section 7) and channel bookkeeping for attribution.

## 7. Outcome vector (never collapse to one number without reporting components)

| Symbol | Definition |
| --- | --- |
| L_sys | Primary: total equity loss across banks (CHF) + deadweight default costs. Deadweight costs are a switchable component (`channels.default_costs`); with all amplification channels and default costs off, L_sys equals the sum of direct credit losses (engine invariant) |
| F_n, F_a | Number of failed banks; asset share of failed banks |
| dCredit | Change in new lending vs no-shock baseline (%) |
| LiqShort | Total unmet liquidity need (CHF) |
| TTF | Steps until first failure (inf if none) |
| Tail | p95, p99 of L_sys over seeds x network draws |

## 8. Measures

- DeltaL(rho, s) = L_sys(rho, s) - L_sys(0, s)   [always reported]
- SAR(rho, s) = DeltaL / L_sys(0, s) only if L_sys(0, s) > epsilon; else undefined (report DeltaL, Tail)
- EXT (section 3), Diversity Benefit = W(policy off) - W(policy on), plus policy cost columns
- PC = HHI of provider shares (asset-weighted); DC = data-source concentration; MC = mean pairwise
  correlation of decisions on a common synthetic applicant set; ASCM = weighted composite, weights are a
  sensitivity dimension, components always shown
- ABRI = asset share of banks reacting within window w to a common signal x reaction speed
- Attribution: exact Shapley over 5 channels {AI correlation, housing, fire sale, clearing, run}
  using 2^5 on/off runs with common random numbers; report efficiency check (sum = total).

## 9. Hypotheses (pre-registered before the confirmatory run)

- **P1 (private equilibrium):** if sigma_A < sigma_H and c_A <= c_H, adoption of A is a best response.
- **P2 (main):** there exists a non-empty region of (sigma_H - sigma_A, rho_A, fire-sale depth,
  capital) where W(alpha = 1) > W(alpha*) with alpha* < 1.
  Decision rule (ADR-0008): primary W = E[L_sys] (kappa = 0); <= 4 primary cells fixed before the
  confirmatory run; alpha* chosen on one half of seeds, gap estimated on the other (cross-fitting);
  one-sided paired bootstrap with Holm correction (FWER 0.05); supported if rejected in >= 80% of
  network draws for at least one primary cell. Null: no such cell.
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
- **Grids.** `grid:` maps parameter keys to non-empty lists of scalars. A key is a dotted path
  (`shock.type`) or a bare name: a bare name that is a top-level field refers to it, otherwise it must match
  exactly one nested scalar field (`rho_A` -> `credit.rho_A`); ambiguous or unknown keys are errors. Grid
  values override the scalar of the same path. Cells are the Cartesian product in file order (last key
  varies fastest); every cell is validated as a full config. Robustness variants may carry a `sweep:` with
  the same semantics, applied on top of the variant's overrides.
