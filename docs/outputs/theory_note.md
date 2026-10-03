# Theory note (draft v0): when is shared-AI credit scoring privately chosen but socially dominated?

FinanceOS (working title). Status: **draft, 2026-10-03**. Every formula below is a draft until reviewed
against a primary source or a test; open items are marked [VERIFY]. All parameters are uncalibrated
mechanism parameters [ASSUMPTION]. rho_A is a latent mechanism parameter (ADR-0003), not a measured
property of any bank. Code: `src/financeos/theory/two_bank.py`; choices: ADR-0013; spec section 10.

## 0. Positioning (ADR-0009)

The externality logic is not new and this note does not claim it is. Private optimisation with a convex
social cost of joint failure leading to too much homogeneity goes back at least to Wagner (2010, 2011) and
Ibragimov, Jaffee and Walden (2011); algorithmic monoculture to Kleinberg and Raghavan (2021); and Sahoo
and Sahoo (2026) state the correlation-versus-accuracy threshold for credit supply. Contribution sentence
(verbatim from ADR-0009 until results exist):

> "Building on the diversity-diversification literature (Wagner, 2010, 2011; Ibragimov, Jaffee and
> Walden, 2011), algorithmic monoculture (Kleinberg and Raghavan, 2021) and recent work that states the
> correlation-versus-accuracy threshold for credit supply (Sahoo and Sahoo, 2026), we ask whether the
> private-social wedge survives when the accuracy benefit is counted in realised default losses and losses
> propagate through bank balance sheets and interbank contagion (Eisenberg and Noe, 2001; Battiston et
> al., 2012), calibrated to public Swiss data, and we quantify it with network-uncertainty bands."

This note does the first half of that question for two banks without contagion: it counts the accuracy
benefit in realised default losses and asks where the wedge survives.

## 1. Model

Assumptions are tagged [A1]-[A9]; each is a modelling choice that can move results (ADR-0013).

- [A1] One pool of m applicants (`n_borrowers`), true riskiness x_j ~ N(0, 1) i.i.d.
- [A2] Default: D_j = 1[x_j + sqrt(beta) M + sqrt(1 - beta) eta_j > d], eta_j ~ N(0, 1) i.i.d.,
  0 <= beta < 1. M is the macro shock: fixed (`macro_sd` = 0, as in `one_factor`) or M ~ N(mu_M, s_M^2).
- [A3] Scoring (spec section 2): xhat_ij = x_j + e_ij with
  e_ij = sigma_i (sqrt(rho_i) C_j + sqrt(1 - rho_i) U_ij); A: (sigma_A, rho_A), H: (sigma_H, 0);
  0 < sigma_A <= sigma_H. The common error C_j is **borrower-level** and shared by adopters only, so
  corr(e_1j, e_2j) = r_e = rho_A if both adopt and 0 otherwise.
- [A4] Each bank approves the share a of the pool with the lowest xhat (rank rule), n = int(a m) loans.
  Technology changes which borrowers are financed, not how many.
- [A5] Loss rate L_i = LGD * (defaults among approved) / n; failure F_i = 1[L_i > k].
- [A6] Private cost J_i = E[L_i] + lambda P(F_i); adoption costs equal (c_A = c_H) and cancel.
- [A7] No interaction channel between the two banks (no interbank claims, no fire sales).
- [A8] Social loss (kappa = 0, ADR-0008): W = E[(L_1 + L_2)/2] + phi E[((F_1 + F_2)/2)^gamma].
- [A9] alpha in {0, 1/2, 1}; ties in W are resolved for adoption (conservative for P2).

The welfare function splits into three terms (exact, from (F_1 + F_2)/2 in {0, 1/2, 1}):

    W = (mu_1 + mu_2)/2  +  phi 2^-gamma (P_1 + P_2)  +  phi (1 - 2^(1-gamma)) P_12          (1)
        credit term          marginal-failure term       joint-failure term

with mu_i = E[L_i], P_i = P(F_i), P_12 = P(F_1 F_2). Only the last term depends on the dependence between
the banks, and its sign is the sign of gamma - 1.

## 2. Semi-analytic solution

**Large-pool moments.** Write Y = x + sqrt(1 - beta) eta, c(M) = d - sqrt(beta) M, so D = 1[Y > c(M)].
The rank rule approves, to first order, xhat_i < tau_i with tau_i = sqrt(1 + sigma_i^2) Phi^-1(a). Given x,
default and the two approval events are independent of each other except through (e_1, e_2):

    p_D(x)  = 1 - Phi((c - x) / sqrt(1 - beta))
    a_i(x)  = Phi((tau_i - x) / sigma_i)
    a_12(x) = Phi2((tau_1 - x)/sigma_1, (tau_2 - x)/sigma_2; r_e)

and every needed moment is a one-dimensional integral against the N(0, 1) density:
E[D A_i] = E_x[p_D a_i], E[A_1 A_2] = E_x[a_12], E[D A_1 A_2] = E_x[p_D a_12]. They are computed with
composite Gauss-Legendre (6400 nodes on [-10, 10]); a test checks E[D A_i] against the bivariate-normal
closed form a - Phi2(c / sqrt(2 - beta), Phi^-1(a); r_i), r_i = 1/sqrt((2 - beta)(1 + sigma_i^2)), to 1e-9.

**Finite-pool covariance (rank rule).** The loss rate is a ratio with an estimated cut-off. Its influence
function, using the influence function of the sample quantile, is [VERIFY: standard delta-method result;
derived here, checked only against Monte Carlo]

    IF_i = (LGD / a) [ (D - q_i) A_i - E((D - q_i) A_i) ],   q_i = P(D = 1 | xhat_i = tau_i),

where q_i has a closed form: given xhat_i = tau_i, Y ~ N(tau_i/(1 + sigma_i^2), sigma_i^2/(1 + sigma_i^2)
+ 1 - beta). Hence, to first order in 1/m,

    Var(L_i)      = LGD^2 / (m a^2) [ E(D A_i)(1 - 2 q_i) + q_i^2 a - (E(D A_i) - q_i a)^2 ]
    Cov(L_1, L_2) = LGD^2 / (m a^2) [ E(D A_1 A_2)(1 - q_1 - q_2) + q_1 q_2 E(A_1 A_2)
                                       - (E(D A_1) - q_1 a)(E(D A_2) - q_2 a) ].

rho_A enters **only** through E(A_1 A_2) and E(D A_1 A_2) (the overlap of the two approved sets), i.e.
only through the covariance. The marginal distribution of each bank's loss does not depend on rho_A.

**Failure probabilities.** Given M, (L_1, L_2) is approximated as bivariate normal (CLT over the m
applicants) [VERIFY: approximation, see section 6]. With the continuity correction
k_cc = (floor(k n / LGD) + 1/2) LGD / n for the integer default count:
P_i = Phi((mu_i - k_cc)/s_i), P_12 = Phi2((mu_1 - k_cc)/s_1, (mu_2 - k_cc)/s_2; r_12). If s_M > 0 all
conditional quantities are integrated over M with 48-node Gauss-Hermite.

**Check against the Monte Carlo toy.** `tests/test_two_bank.py` compares means, standard deviations,
loss correlation, P_i, P_12 and W with `one_factor.simulate` (two banks, 4000 draws, two parameter sets,
all three profiles); all agree within Monte Carlo error plus a small approximation tolerance. The neutrality
invariants of ADR-0007 hold exactly (alpha = 0 makes rho_A irrelevant; sigma_A = sigma_H with rho_A = 0
makes alpha irrelevant).

Side finding (not a model result): `one_factor` tests failure as `loss > capital_ratio` in floating point.
When k n / LGD is an integer, a bank with exactly that many defaults is counted as failed because
0.45 * 0.1 = 0.045000000000000005 > 0.045. The scan config avoids such k (G48).

## 3. Private choice (P1)

**Lemma 1 (accuracy lowers expected losses).** For every M, E[D A_i] is strictly increasing in sigma_i,
so mu_A < mu_H whenever sigma_A < sigma_H.
*Proof.* Standardise Z = xhat_i / sqrt(1 + sigma_i^2); approval is Z < Phi^-1(a) for every sigma_i.
(Y, Z) is bivariate normal with corr(Y, Z) = 1 / sqrt((2 - beta)(1 + sigma_i^2)), strictly decreasing in
sigma_i. E[D A_i] = P(Y > c) - P(Y > c, Z >= Phi^-1(a)), and the orthant probability is strictly increasing
in the correlation (d Phi2 / d r = phi2 > 0, Plackett). Averaging over M keeps the strict inequality. QED.
(Large-pool mean; the finite-pool bias is O(1/m). Test: `test_lemma1_mean_loss_strictly_increasing_in_sigma`.)

**Lemma 2 (dominant strategies).** Under [A7], the law of L_i depends only on bank i's technology (see
the covariance formulas: rho_A and the other bank's sigma enter only Cov). Hence J_i does not depend on
T_-i, the 2x2 game has dominant strategies, and the private equilibrium is unique unless J_i(A) = J_i(H).

**P1.** With lambda = 0, adoption is the dominant strategy whenever sigma_A < sigma_H (Lemma 1). With
lambda > 0 it remains dominant if P_A <= P_H; P_A > P_H can happen when the mean loss is above k, because
a more accurate portfolio has a smaller variance and therefore fails more surely. The scan uses lambda = 0
and reports how many P2 cells have P_A > P_H (those cells could leave P2 for large enough lambda), so the
region below is an upper bound with respect to lambda.

## 4. Social choice (P2)

From (1), compare all-adopt (alpha = 1) with an alternative alpha' in {0, 1/2}:

    W(1) - W(alpha') = Delta_credit + Delta_marginal + phi (1 - 2^(1-gamma)) (P_12^AA - P_12^alpha').   (2)

Delta_credit < 0 by Lemma 1 (the accuracy benefit in realised default losses), and Delta_marginal <= 0
whenever P_A <= P_H.

**Proposition 1 (no convexity, no wedge).** If gamma = 1 the joint-failure term vanishes, W depends only
on the marginal laws, and rho_A has no effect on W. If moreover P_A <= P_H, W(1) < W(alpha') for both
alternatives, so no P2 cell exists. (Exact; test `test_gamma_one_makes_rho_irrelevant_for_welfare`.)
For gamma < 1 the joint term has a negative coefficient, so more dependence lowers W; P2 cells can then
only come from P_A > P_H, not from correlation. Whether any arise is answered numerically (section 6).

**Proposition 2 (necessary condition for P2).** Let gamma > 1 and P_A <= P_H. Since P_12^AA <= P_A and
P_12^alpha' >= 0, a P2 cell requires

    phi (1 - 2^(1-gamma)) P_A  >  (mu_H - mu_A) / 2.                                              (3)

The convex cost of an adopter failure, weighted by how likely that failure is, must exceed half the
accuracy benefit in expected default losses. Correlation cannot create a wedge when adopters almost never
fail: then the accuracy benefit dominates. (Proof: insert the two bounds into (2) against alpha' = 1/2,
whose credit difference is (mu_A - mu_H)/2; against alpha' = 0 the bound is twice as strict.
Test: `test_prop2_necessary_condition_holds_on_every_p2_cell`.) (Algebra re-derived independently in the local review, 2026-10-03.)

**Proposition 3 (large pools remove the rho channel).** Hold everything but m fixed. As m -> infinity,
L_i -> mu_i(M) almost surely (law of large numbers; the rank cut-off converges to tau_i).
(a) Fixed M: P_i -> 1[mu_i > k] and P_12 -> 1[mu_1 > k] 1[mu_2 > k] (for k not equal to mu_A, mu_H).
(b) Random M (s_M > 0): mu_i(M) is increasing in M (test `test_larger_shock_never_lowers_expected_losses`),
so F_i -> 1[M > M_i*] and F_1 F_2 -> 1[M > max(M_1*, M_2*)] with M_A* > M_H*.
In both cases the limits do not depend on rho_A, and P_12^AA = P_12^AH (both equal the adopter's failure
probability). State by state (k < mu_A; mu_A < k < mu_H; k > mu_H) W(1) < W(1/2) < W(0) for every
gamma > 0, using Lemma 1 and 2^-gamma < 1. **The P2 region is empty in the large-pool limit.**
For finite m the rho channel survives only in a band where the adopters' expected loss is within
O(m^-1/2) of the failure threshold k (case a), or where the shock M is near the failure boundary (case b).
[VERIFY: regularity of the a.s. limit for the empirical quantile; standard Glivenko-Cantelli argument.]
Tests: `test_large_pool_limit_removes_the_rho_channel`, `test_prop3_large_pool_region_empty_with_random_macro_shock`.

Reading: with borrower-level common errors [A3] and a fixed approval share [A4], AI correlation is a
*granularity* phenomenon. Two adopters lend to the same mis-scored borrowers, but in a large portfolio the
mis-scorings average out, so what remains is the accuracy benefit. This is the main warning for the engine:
a P2 region there must come either from concentrated (granular) portfolios, from amplification channels
that make losses depend on joint distress, from the AI-signal channel (spec 5.5, a bank-level common
error that does not average out), or from an explicit non-diversifiable shared error (G46). None of these
is assumed here.

## 5. Comparison with the volatility threshold (Sahoo & Sahoo, 2026)

Their model (checked against the PDF, local session 2026-10-03, G47): bank credit supply is linear in the
assessment error e_i = sqrt(rho) eta + sqrt(1 - rho) nu_i, Var(L | mu) = b^2 sigma^2 [rho + (1 - rho)/N]
(their eq. 4), and the social loss is W = k1 sigma^2 + k2 rho sigma^2 (eq. 7, PDF p. 10): k1 sigma^2 is the
per-institution misallocation cost (the private accuracy benefit), k2 rho sigma^2 the cost of aggregate
credit volatility. Migration from (sigma0^2, rho0) to (sigma1^2, rho1) raises systemic model error iff
rho1/rho0 > sigma0^2/sigma1^2 (eq. 8, p. 10). They state that "Equation (7) only attributes the volatility
cost of correlation and does not attribute any benefits from correlation" and that fewer defaults from a
better shared model would be stabilising; whether the net effect is stabilising "is an empirical question
that this framework poses but does not answer" (p. 12). So their loss contains the accuracy benefit as
misallocation (k1), but not its effect on default losses and failures, which is what (2) adds. Two
analogues in our notation:

- Large-N threshold (ADR-0009): the correlated technology is socially worse iff rho_A sigma_A^2 >
  rho_H sigma_H^2. Our in-house technology has rho_H = 0 (spec section 2), so this flags **every**
  rho_A > 0, whatever the accuracy gain.
- N = 2 analogue: aggregate scoring-error variance Var(e_1 + e_2) = 2 sigma_H^2 (alpha = 0),
  sigma_A^2 + sigma_H^2 (alpha = 1/2), 2 sigma_A^2 (1 + rho_A) (alpha = 1). All-adopt is not
  variance-minimal iff sigma_A^2 (1 + 2 rho_A) > sigma_H^2 (against alpha = 1/2). This region depends
  only on (sigma_A, sigma_H, rho_A).

Where and why our region differs (section 6 gives the numbers):

1. **Accuracy benefit counted in default losses.** Delta_credit in (2) is first order in the accuracy gain
   and always favours adoption. Their k1 term counts accuracy only as misallocation; the threshold (8)
   compares volatility alone (S1 > S0) and ignores k1.
2. **Correlation is costly only through joint failure.** In (2) rho_A enters only via P_12, which is
   bounded by P_A (Prop. 2). A volatility loss charges correlation at every level, even when nobody fails.
3. **Convexity is required** (Prop. 1); the volatility loss is already quadratic in errors.
4. **Granularity.** The volatility region does not depend on m, k, phi or the macro shock; ours vanishes as
   m grows (Prop. 3).
5. **Credit supply is fixed here** [A4], so their outcome variable is constant in our model; the mapping
   to Var(e_1 + e_2) is an analogue, not their model.

## 6. Numerical results (two-bank scan)

Run `theory_two_bank_v1`, git f588445 (clean tree), config `experiments/configs/theory/two_bank.yaml`,
seed 20261003, runtime 503 s. Tables copied verbatim from `results/theory_two_bank_v1/summary.md` and
`region_location.md` (`experiments/theory_two_bank_tables.py`). lambda = 0, so the P2 counts are upper
bounds with respect to the private failure cost (section 3); no P2 cell has P_A > P_H.

Scenarios: 288; cells per scenario: 315; total cells: 90720.

| Total cells | P2 | Volatility region (N=2) | Large-N threshold | P2 and vol | P2 not vol | vol not P2 | P2 with P_A > P_H |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 90720 | 138 | 22464 | 86400 | 138 | 0 | 22326 | 0 |

By `convexity`:

| convexity | P2 cells / cells | share | scenarios with P2 / scenarios | vol-region cells | max EXT | max EXT / W(alpha*) |
| --- | --- | --- | --- | --- | --- | --- |
| 0.5 | 0 / 22680 | 0.0% | 0 / 72 | 5616 | 0.0000 | 0.0% |
| 1 | 0 / 22680 | 0.0% | 0 / 72 | 5616 | 0.0000 | 0.0% |
| 2 | 28 / 22680 | 0.1% | 19 / 72 | 5616 | 0.1478 | 12.7% |
| 3 | 110 / 22680 | 0.5% | 32 / 72 | 5616 | 0.3111 | 31.1% |

By `failure_cost`:

| failure_cost | P2 cells / cells | share | scenarios with P2 / scenarios | vol-region cells | max EXT | max EXT / W(alpha*) |
| --- | --- | --- | --- | --- | --- | --- |
| 0.5 | 36 / 30240 | 0.1% | 15 / 96 | 7488 | 0.0304 | 21.5% |
| 2 | 47 / 30240 | 0.2% | 18 / 96 | 7488 | 0.1239 | 29.0% |
| 5 | 55 / 30240 | 0.2% | 18 / 96 | 7488 | 0.3111 | 31.1% |

By `n_borrowers`:

| n_borrowers | P2 cells / cells | share | scenarios with P2 / scenarios | vol-region cells | max EXT | max EXT / W(alpha*) |
| --- | --- | --- | --- | --- | --- | --- |
| 500 | 122 / 22680 | 0.5% | 35 / 72 | 5616 | 0.3111 | 31.1% |
| 2000 | 16 / 22680 | 0.1% | 16 / 72 | 5616 | 0.1013 | 22.8% |
| 8000 | 0 / 22680 | 0.0% | 0 / 72 | 5616 | 0.0000 | 0.0% |
| 32000 | 0 / 22680 | 0.0% | 0 / 72 | 5616 | 0.0000 | 0.0% |

By `macro_sd`:

| macro_sd | P2 cells / cells | share | scenarios with P2 / scenarios | vol-region cells | max EXT | max EXT / W(alpha*) |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 63 / 45360 | 0.1% | 22 / 144 | 11232 | 0.3111 | 31.1% |
| 0.5 | 75 / 45360 | 0.2% | 29 / 144 | 11232 | 0.1350 | 8.7% |

By `capital_ratio`:

| capital_ratio | P2 cells / cells | share | scenarios with P2 / scenarios | vol-region cells | max EXT | max EXT / W(alpha*) |
| --- | --- | --- | --- | --- | --- | --- |
| 0.035 | 51 / 30240 | 0.2% | 19 / 96 | 7488 | 0.1570 | 4.0% |
| 0.05 | 56 / 30240 | 0.2% | 18 / 96 | 7488 | 0.3111 | 31.1% |
| 0.065 | 31 / 30240 | 0.1% | 14 / 96 | 7488 | 0.0812 | 21.3% |

Monte Carlo check (one_factor, 2000 draws, seed 20261003): 22 max-EXT cells checked; MC EXT > 0 with z > 2 in 20; median |EXT_semi - EXT_mc| = 0.0067; median relative error of W(1) = 4.17%.

Where the P2 cells lie in the (accuracy gain, rho_A) grid (accuracy gain g = sigma_H - sigma_A, sigma_H = 0.8):

P2 cells: 138 of 90720.

| accuracy_gain | P2 cells | min rho_A | max EXT |
| --- | --- | --- | --- |
| 0.05 | 109 | 0.75 | 0.3111 |
| 0.10 | 19 | 1.00 | 0.1456 |
| 0.15 | 10 | 1.00 | 0.0356 |

| rho_A | P2 cells |
| --- | --- |
| 0.75 | 2 |
| 0.80 | 5 |
| 0.85 | 12 |
| 0.90 | 16 |
| 0.95 | 23 |
| 1.00 | 80 |

Reading (mechanism statements for an uncalibrated stylized model, not estimates):

1. P2 is rare: 138 of 90,720 cells (0.15%). It appears only with convex failure costs (gamma = 2, 3),
   never for gamma <= 1 (Prop. 1, here also for gamma = 0.5), and only in small pools (m = 500, 2000);
   none for m = 8000 or 32000 (Prop. 3).
2. It needs a small accuracy gain (g <= 0.15, i.e. sigma_A >= 0.65) and very high correlation (rho_A >=
   0.75; 80 of 138 cells at rho_A = 1). When the shared model is clearly more accurate, the accuracy
   benefit in default losses dominates in every scenario.
3. The volatility benchmarks flag far more: the N = 2 variance analogue flags 22,464 cells and the
   large-N threshold of ADR-0009 86,400 cells (95%). Every P2 cell is inside both, so P2 here is a strict
   and very small subset of the volatility region. Counting the accuracy benefit in default losses
   removes almost all of the region a volatility criterion would flag. This is the quantitative answer
   to the question Sahoo & Sahoo leave open, within this model.
4. Where P2 exists, EXT can be large relative to the optimum (max 31% of W(alpha*)), so the result is
   narrow, not negligible.
5. Monte Carlo check: in 20 of 22 checked max-EXT cells the independent `one_factor` simulation confirms
   EXT > 0 with z > 2; in the other two (scenarios 246, 270; EXT_semi < 0.004) the Monte Carlo EXT has the
   same sign but z < 1. Median relative error of W(1) is 4.2% (normal-tail approximation, ADR-0013 pt 3).

### 6.1 Figure: where the wedge lives in (accuracy gain, rho_A)

![Two-bank EXT heatmap](figures/two_bank_ext_heatmap.png)

*Figure 1.* Two-bank model, uncalibrated and stylized. x-axis: accuracy gain sigma_H - sigma_A; y-axis:
rho_A (latent mechanism parameter, ADR-0003); one square per scanned cell, no interpolation. Columns:
convexity gamma in {2, 3} x pool size m in {500, 8000}. **Top row:** the base scenario of the scan (every
other scenario key at its `base` value: failure_cost 0.5, macro_sd 0, capital_ratio 0.05; fixed by
ADR-0015, not chosen by looking at P2); colour = EXT = W(1) - W(alpha*) in P2 cells, grey = not in P2;
dashed black = boundary where the social optimum alpha* changes; dotted grey = boundary of the N = 2
volatility region (section 5). The private equilibrium is alpha = 1 in every cell (lambda = 0, Lemmas 1-2),
so it has no boundary; each panel states its value. **Bottom row:** for each cell, in how many of the 18
scenarios of that panel (failure_cost, macro_sd, capital_ratio varied) the cell is in P2. Panels for
gamma <= 1 are not drawn because they are empty (Prop. 1, table above). Script
`experiments/theory_two_bank_figure.py`, config `experiments/configs/theory/two_bank_figure.yaml`, output
`results/theory_two_bank_fig_v1/` (manifest with git hash and sha256 of the source cells.csv). Source scan
re-run on a clean tree for this figure (git c30ab95; scan code, theory module and scan config unchanged since
PR #4, 249bd3a); its summary.md and region_location.md tables match the ones quoted above. Table copied verbatim from `figure_summary.md`:

| convexity | n_borrowers | base P2 cells | base max EXT | private eq. alpha (base) | cells in P2 in >= 1 scenario | max scenarios per cell | (cell, scenario) pairs in P2 | scenarios |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 500 | 2 | 0.0140 | 1 | 3 | 17 | 26 | 18 |
| 2 | 8000 | 0 | 0.0000 | 1 | 0 | 0 | 0 | 18 |
| 3 | 500 | 6 | 0.0304 | 1 | 8 | 18 | 96 | 18 |
| 3 | 8000 | 0 | 0.0000 | 1 | 0 | 0 | 0 | 18 |

P2 cells outside the N = 2 volatility region, whole scan: 0.
Social optimum alpha* in P2 cells, whole scan: alpha* = 0.5: 138.
Largest private equilibrium alpha_priv, whole scan: 1: 90720 cells.

Reading (same caveats as above; the figure adds no new result, it shows where the 138 cells are):

- The wedge sits in one corner: smallest accuracy gains and rho_A close to 1. Even in the most
  favourable panel shown (gamma = 3, m = 500) at most 8 of 315 cells are in P2 in any scenario.
- With m = 8000 both panels are empty in every scenario (Prop. 3). Most of the plane is grey in every
  panel; the empty panels are part of the result, not omitted.
- Within a small-pool panel the corner is robust across the other scenario keys (one cell is in P2 in all
  18 scenarios for gamma = 3), so the region is narrow rather than a single-scenario artefact.
- Every P2 cell lies inside the volatility region, which covers a much larger part of the plane (the area
  to the upper left of the dotted line). The figure is the visual form of reading 3.
- Where P2 holds, the optimum is partial adoption (alpha* = 1/2 in all 138 cells), never zero adoption:
  the toy shows an interior optimum in that corner only (build plan Gate G0). This is a statement about
  a stylized two-bank model, not about any bank.

## 7. What this means for the project

- P2 in the two-bank model is a narrow, knife-edge phenomenon unless failure costs are strongly convex
  and adopters' expected losses sit near the failure threshold; with large pools it disappears. This does
  not support P2 as a general property of the spec's error structure; it says where to look.
- Hostile-referee question 1 ("P2 is convexity in disguise") gets a precise answer in this model: without
  convexity (gamma <= 1) correlation never creates the wedge (Prop. 1; numerically for gamma < 1).
- Before M3 (`credit.decisions`) the engine needs an explicit, a priori decision on the error structure
  and portfolio granularity (G46). Decided in ADR-0017 without looking at P2: a shared model-level
  misestimation of cyclical sensitivity (share theta, reported as a threshold theta*), applied
  symmetrically to in-house models, nested at theta = 0; the next theory step extends this model with it.

## 8. Limits

Two banks, one period, no contagion or fire sales, fixed approval share, Gaussian borrower risk, normal
approximation of failure probabilities (tail underestimated when P(F) is tiny), uncalibrated parameters.
rho and sigma are not observed. Results are mechanism statements for a stylized model, not forecasts and
not statements about any bank.

## 9. Reproduction

    uv run python experiments/theory_two_bank.py        # config: experiments/configs/theory/two_bank.yaml
    uv run python experiments/theory_two_bank_figure.py # Figure 1, needs the scan above
    uv run pytest -q tests/test_two_bank.py

The scan writes `results/theory_two_bank_v1/` (cells.csv, summary.csv, mc_check.csv, summary.md,
manifest.json with git hash, config, seed and runtime). Section 6 tables are copied from summary.md.
