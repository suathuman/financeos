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

## 7. Model-level error theta: two banks in the large-pool limit (ADR-0017, ADR-0019)

Code: `src/financeos/theory/two_bank_theta.py`; choices: ADR-0019 (written and committed with the grid
before any result); scan `experiments/theory_two_bank_theta.py`. Everything in sections 1-6 is the case
theta = 0. Status: draft; formulas are [VERIFY] until reviewed; parameters are uncalibrated [ASSUMPTION].

### 7.1 Model

Changes to section 1 (all other assumptions [A1]-[A9] unchanged):

- [A3'] Scoring (spec section 2, ADR-0017):
  e_ij = sigma_i ( sqrt(theta) b_i z_j + sqrt(1 - theta) ( sqrt(rho_i) C_j + sqrt(1 - rho_i) U_ij ) ),
  b_i = sqrt(rho_i) Bbar + sqrt(1 - rho_i) Btilde_i, with the same theta for A and H (rho_H = 0). So
  corr(b_1, b_2) = rho_A if both banks adopt and 0 otherwise. Total error variance stays sigma_i^2, so the
  accuracy gain sigma_H - sigma_A keeps its meaning (ADR-0007).
- [A10] Cyclical sensitivity [ASSUMPTION, ADR-0019 pt 2]: beta_j = beta + delta z_j, z_j = +1 or -1 with
  probability 1/2, independent of x_j, eta_j and the scoring errors; D_j = 1[x_j + sqrt(beta_j) M +
  sqrt(1 - beta_j) eta_j > d]. delta (`beta_spread`) in {0, 0.1, 0.2} around beta = 0.3. delta = 0 is a
  control: z_j is then a risk-irrelevant feature.
- [A11] Large pool, m -> infinity (ADR-0017 pt 5). There is no granularity channel.

**Large-pool loss.** Given the macro shock M and the bank's coefficient error b_i, the rank cut-off
tau_i(|b_i|) solves (1/2) sum_z Phi((tau - sigma_i sqrt(theta) b_i z) / sqrt(1 + sigma_i^2 (1 - theta))) = a,
and the loss rate is deterministic:

    L_i = l(M, b_i; sigma_i) = (LGD / a) (1/2) sum_z E_x[ p_D(x, z, M) Phi((tau_i - x - sigma_i sqrt(theta) b_i z) / (sigma_i sqrt(1 - theta))) ].   (4)

The borrower-level common error C_j has disappeared (Prop. 3): what is left of rho_A is the correlation of
the two banks' *model* draws b_1, b_2. l is strictly increasing in M (test `test_larger_shock_never_lowers_expected_losses`). In the
examples computed (e.g. theta = 0.2, delta = 0.1) it is U-shaped and asymmetric in b: a large |b| scores
borrowers less accurately, and b < 0 tilts the portfolio towards cyclically sensitive borrowers. Failure F_i = 1[l(M, b_i) > k].

**Numerics.** Fixed M: the failure set S = {b : l(b) > k} is a union of intervals found exactly (sign
changes on a 384-node b-grid, refined by bisection on (4)); P_i = P(b in S) and P_12 = P(b_1 in S_1,
b_2 in S_2) are normal and bivariate-normal rectangle probabilities. Random M: F_i = 1[M > M_i*(b_i)] with
M*(b) solved exactly; P_12 = E[Phibar((max(M_1*(b_1), M_2*(b_2)) - mu_M) / s_M)] by a 2-D Gauss-Legendre
rule. Loss second moments use the Mehler expansion E[L_1 L_2 | M] = sum_n r^n c_n d_n (Hermite
coefficients of l in b). Checks (tests/test_two_bank_theta.py): theta = 0 with delta = 0 reproduces the
m -> infinity limit of `two_bank` to 1e-12 (means, failure probabilities, W, equilibria, P2 flag); with
random M it reproduces the exact threshold P(M > M*) from an independent root search; ADR-0007 invariants
hold exactly at theta > 0; an explicit-borrower Monte Carlo (m = 10,000, 1,000 draws) agrees within
Monte Carlo and granularity error.

### 7.2 Proposition 4

**Proposition 4 (model-level error, large-pool limit).** [VERIFY: draft; parts (b) and (d) use standard
facts (Mehler expansion; continuity of l in sigma) not yet written out in full.]

(a) *theta = 0: no wedge.* For every beta spread delta, the P2 region is empty in the large-pool limit.
*Proof.* With theta = 0 the approval rule does not depend on z, so for each z-type the Plackett argument of
Lemma 1 applies (corr(Y_z, Z) = 1/sqrt((2 - beta_z)(1 + sigma^2)) decreases in sigma); averaging over z,
mu_A(M) < mu_H(M) for every M. L_i no longer depends on b, and the state-by-state argument of Prop. 3
applies unchanged. Tests: `test_theta_zero_rho_irrelevant_and_p2_empty`, nesting tests.

(b) *rho_A acts only through the shared model draw and raises joint failure.* For theta > 0 the law of L_i
depends only on bank i's technology (Lemma 2 holds; equilibria are in dominant strategies). Given M,
P(F_1 F_2) under AA equals P(b_1 in S(M), b_2 in S(M)) with corr(b_1, b_2) = rho_A; by the Mehler expansion
this is sum_n rho_A^n a_n(M)^2 (a_n the Hermite coefficients of 1_S), nondecreasing in rho_A in [0, 1]
and strictly increasing when S(M) is neither empty nor everything. Averaging over M keeps the
monotonicity. Hence Prop. 1 still holds (gamma = 1: rho_A irrelevant for W), and for gamma > 1 W(1) is
nondecreasing in rho_A. Tests: `test_joint_failure_nondecreasing_in_rho`,
`test_gamma_one_makes_rho_irrelevant_for_welfare`.

(c) *Exact wedge at rho_A = 1.* With fixed M and rho_A = 1 (adopters share b), P_12^AA = P_A and
P_12^AH = P_A P_H, so

    W(1) - W(1/2) = (mu_A - mu_H)/2 + phi 2^-gamma (P_A - P_H) + phi (1 - 2^(1-gamma)) P_A (1 - P_H).   (5)

With random M the last factor is P_A - P_12^AH. Test: `test_rho_one_welfare_difference_formula`.
At theta = 0 (fixed M) P_A, P_H are 0 or 1 and an adopter failure implies an in-house failure
(mu_A < mu_H), so P_A (1 - P_H) = 0: the joint term in (5) vanishes, which is Prop. 3 again. For theta > 0
failure becomes a random event driven by the model draw b, which does not average out with pool size, and
P_A (1 - P_H) > 0 whenever both failure probabilities are interior.

(d) *Existence near zero accuracy gain.* Fix theta > 0, gamma > 1, phi > 0, fixed M, and suppose
0 < P_H < 1 at sigma_A = sigma_H. As the accuracy gain goes to 0, mu_A -> mu_H and P_A -> P_H, so at
rho_A = 1 the right side of (5) tends to phi (1 - 2^(1-gamma)) P_H (1 - P_H) > 0. If adoption is privately
chosen there (lambda = 0 and mu_A < mu_H), cells with a small enough accuracy gain and rho_A = 1 are in P2,
however large the pool. The size of that region is a quantitative question; section 7.3 answers it on the
pre-fixed grid. Test (one example cell): `test_theta_creates_p2_at_small_gain_and_rho_one`.

Reading: with a model-level error, AI correlation is no longer a granularity phenomenon. Adopters of one
model draw one coefficient error, so in a large pool they fail on the same model draw rather than on the
same few borrowers. Whether this matters depends on how the accuracy benefit compares with the joint
failure term in (5), which is what the scan measures.

### 7.3 Numerical results (theta scan)

Run `theory_two_bank_theta_v1`, git 71124ef (clean tree), config
`experiments/configs/theory/two_bank_theta.yaml` (committed with ADR-0019 before the run, git e1cc4f0),
MC seed 20261003, runtime 1269 s. Tables copied verbatim from `results/theory_two_bank_theta_v1/summary.md`
(`experiments/theory_two_bank_theta.py`) and `extra.md` (`experiments/theory_two_bank_theta_tables.py`).

Scenarios: 1296; cells per scenario: 315; total cells: 408240. Large-pool limit (m -> infinity). lambda = 0 (P2 counts are upper bounds with respect to the private failure cost).

By theta (all other scenario keys pooled):

| theta | P2 cells / cells | share | scenarios with P2 / scenarios | P2 not in vol region | P2 with P_A > P_H | alpha* = 0 in P2 | alpha* = 1/2 in P2 | max EXT | max EXT / W(alpha*) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 / 68040 | 0.0% | 0 / 216 | 0 | 0 | 0 | 0 | 0.0000 | 0.0% |
| 0.05 | 26 / 68040 | 0.0% | 15 / 216 | 0 | 0 | 0 | 26 | 0.0267 | 3.2% |
| 0.1 | 146 / 68040 | 0.2% | 45 / 216 | 0 | 0 | 0 | 146 | 0.0800 | 81.3% |
| 0.2 | 456 / 68040 | 0.7% | 82 / 216 | 0 | 0 | 0 | 456 | 0.2496 | 108.1% |
| 0.3 | 817 / 68040 | 1.2% | 90 / 216 | 0 | 0 | 0 | 817 | 0.3912 | 111.8% |
| 0.5 | 1547 / 68040 | 2.3% | 90 / 216 | 0 | 0 | 0 | 1547 | 0.5634 | 104.9% |

P2 cells by theta and `convexity` (17010 cells per entry):

| theta \ convexity | 0.5 | 1 | 2 | 3 |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 |
| 0.05 | 0 | 0 | 2 | 24 |
| 0.1 | 0 | 0 | 25 | 121 |
| 0.2 | 0 | 0 | 122 | 334 |
| 0.3 | 0 | 0 | 236 | 581 |
| 0.5 | 0 | 0 | 509 | 1038 |

P2 cells by theta and `beta_spread` (22680 cells per entry):

| theta \ beta_spread | 0 | 0.1 | 0.2 |
| --- | --- | --- | --- |
| 0 | 0 | 0 | 0 |
| 0.05 | 2 | 3 | 21 |
| 0.1 | 26 | 38 | 82 |
| 0.2 | 104 | 129 | 223 |
| 0.3 | 211 | 245 | 361 |
| 0.5 | 446 | 478 | 623 |

P2 cells by theta and `failure_cost` (22680 cells per entry):

| theta \ failure_cost | 0.5 | 2 | 5 |
| --- | --- | --- | --- |
| 0 | 0 | 0 | 0 |
| 0.05 | 4 | 10 | 12 |
| 0.1 | 36 | 54 | 56 |
| 0.2 | 120 | 160 | 176 |
| 0.3 | 221 | 290 | 306 |
| 0.5 | 449 | 539 | 559 |

P2 cells by theta and `macro_sd` (34020 cells per entry):

| theta \ macro_sd | 0 | 0.5 |
| --- | --- | --- |
| 0 | 0 | 0 |
| 0.05 | 11 | 15 |
| 0.1 | 88 | 58 |
| 0.2 | 273 | 183 |
| 0.3 | 481 | 336 |
| 0.5 | 839 | 708 |

P2 cells by theta and `capital_ratio` (22680 cells per entry):

| theta \ capital_ratio | 0.035 | 0.05 | 0.065 |
| --- | --- | --- | --- |
| 0 | 0 | 0 | 0 |
| 0.05 | 0 | 14 | 12 |
| 0.1 | 6 | 103 | 37 |
| 0.2 | 29 | 290 | 137 |
| 0.3 | 63 | 444 | 310 |
| 0.5 | 158 | 724 | 665 |

theta* (smallest grid theta with P2; ADR-0019 pt 7) over 68040 (scenario without theta, accuracy_gain, rho_A) cells:

| theta* | cells | of which monotone |
| --- | --- | --- |
| 0 | 0 | 0 |
| 0.05 | 26 | 26 |
| 0.1 | 120 | 120 |
| 0.2 | 310 | 310 |
| 0.3 | 361 | 361 |
| 0.5 | 730 | 730 |
| none (no P2 for any grid theta) | 66493 | - |

Non-monotone cells (in P2 at some theta, not at a larger grid theta): 0.

theta* by convexity (cells with a finite theta* / cells):

| convexity | theta* = 0 | theta* = 0.05 | theta* = 0.1 | theta* = 0.2 | theta* = 0.3 | theta* = 0.5 | none |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.5 | 0 | 0 | 0 | 0 | 0 | 0 | 17010 |
| 1 | 0 | 0 | 0 | 0 | 0 | 0 | 17010 |
| 2 | 0 | 2 | 23 | 97 | 114 | 273 | 16501 |
| 3 | 0 | 24 | 97 | 213 | 247 | 457 | 15972 |

P2 cells by accuracy gain and theta (all scenarios pooled):

| accuracy_gain | theta = 0 | theta = 0.05 | theta = 0.1 | theta = 0.2 | theta = 0.3 | theta = 0.5 |
| --- | --- | --- | --- | --- | --- | --- |
| 0.05 | 0 | 26 | 136 | 349 | 551 | 817 |
| 0.10 | 0 | 0 | 10 | 92 | 193 | 427 |
| 0.15 | 0 | 0 | 0 | 15 | 61 | 197 |
| 0.20 | 0 | 0 | 0 | 0 | 12 | 81 |
| 0.25 | 0 | 0 | 0 | 0 | 0 | 21 |
| 0.30 | 0 | 0 | 0 | 0 | 0 | 4 |
| 0.35 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.40 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.45 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.50 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.55 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.60 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.65 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.70 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.75 | 0 | 0 | 0 | 0 | 0 | 0 |

P2 cells by rho_A and theta (all scenarios pooled):

| rho_A | theta = 0 | theta = 0.05 | theta = 0.1 | theta = 0.2 | theta = 0.3 | theta = 0.5 |
| --- | --- | --- | --- | --- | --- | --- |
| 0.00 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.05 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.10 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.15 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.20 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.25 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.30 | 0 | 0 | 0 | 0 | 1 | 4 |
| 0.35 | 0 | 0 | 0 | 2 | 3 | 7 |
| 0.40 | 0 | 0 | 0 | 3 | 3 | 18 |
| 0.45 | 0 | 0 | 0 | 3 | 11 | 22 |
| 0.50 | 0 | 0 | 0 | 6 | 14 | 30 |
| 0.55 | 0 | 0 | 1 | 11 | 20 | 47 |
| 0.60 | 0 | 0 | 2 | 13 | 23 | 65 |
| 0.65 | 0 | 0 | 4 | 17 | 35 | 76 |
| 0.70 | 0 | 0 | 7 | 18 | 47 | 99 |
| 0.75 | 0 | 0 | 11 | 28 | 57 | 122 |
| 0.80 | 0 | 0 | 12 | 40 | 68 | 146 |
| 0.85 | 0 | 2 | 12 | 46 | 91 | 168 |
| 0.90 | 0 | 3 | 18 | 60 | 110 | 198 |
| 0.95 | 0 | 6 | 26 | 78 | 143 | 235 |
| 1.00 | 0 | 15 | 53 | 131 | 191 | 310 |

Interior failure probability of the in-house bank (0 < P_H < 1), physics cells by theta (one per beta_spread x macro_sd x capital_ratio; P_H does not depend on convexity, failure_cost, lambda or the cell):

| theta | macro_sd = 0 | macro_sd > 0 |
| --- | --- | --- |
| 0 | 0 / 9 | 9 / 9 |
| 0.05 | 6 / 9 | 9 / 9 |
| 0.1 | 6 / 9 | 9 / 9 |
| 0.2 | 6 / 9 | 9 / 9 |
| 0.3 | 6 / 9 | 9 / 9 |
| 0.5 | 6 / 9 | 9 / 9 |

theta* map, base scenario (convexity 2, failure_cost 0.5, macro_sd 0, capital_ratio 0.05, private_failure_cost 0), beta_spread 0; '-' = no P2 at any grid theta, '*' = non-monotone:

| rho_A \ gain | 0.05 | 0.10 | 0.15 | 0.20 | 0.25 | 0.30 | 0.35 | 0.40 | 0.45 | 0.50 | 0.55 | 0.60 | 0.65 | 0.70 | 0.75 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.00 | 0.1 | 0.3 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.95 | 0.2 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.90 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.85 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.80 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.75 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.70 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.65 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.60 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.55 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.50 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.45 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.40 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.35 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.30 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.25 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.20 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.15 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.10 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.05 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.00 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

theta* map, base scenario (convexity 2, failure_cost 0.5, macro_sd 0, capital_ratio 0.05, private_failure_cost 0), beta_spread 0.1; '-' = no P2 at any grid theta, '*' = non-monotone:

| rho_A \ gain | 0.05 | 0.10 | 0.15 | 0.20 | 0.25 | 0.30 | 0.35 | 0.40 | 0.45 | 0.50 | 0.55 | 0.60 | 0.65 | 0.70 | 0.75 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.00 | 0.1 | 0.3 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.95 | 0.2 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.90 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.85 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.80 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.75 | 0.2 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.70 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.65 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.60 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.55 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.50 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.45 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.40 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.35 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.30 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.25 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.20 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.15 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.10 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.05 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.00 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

theta* map, base scenario (convexity 2, failure_cost 0.5, macro_sd 0, capital_ratio 0.05, private_failure_cost 0), beta_spread 0.2; '-' = no P2 at any grid theta, '*' = non-monotone:

| rho_A \ gain | 0.05 | 0.10 | 0.15 | 0.20 | 0.25 | 0.30 | 0.35 | 0.40 | 0.45 | 0.50 | 0.55 | 0.60 | 0.65 | 0.70 | 0.75 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.00 | 0.1 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.95 | 0.1 | 0.3 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.90 | 0.2 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.85 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.80 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.75 | 0.2 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.70 | 0.2 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.65 | 0.2 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.60 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.55 | 0.3 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.50 | 0.5 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.45 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.40 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.35 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.30 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.25 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.20 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.15 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.10 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.05 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| 0.00 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

Monte Carlo check (explicit borrowers, m = 20000, 2000 draws, seed 20261003; ADR-0019 pt 8): 21 cells; same sign with |z| > 2 in 17; |diff_semi - diff_mc| <= 3 SE in 21; median |W(1)_semi / W(1)_mc - 1| = 3.95%.

| rule | theta | beta_spread | convexity | failure_cost | macro_sd | capital_ratio | gain | rho_A | P2 | W(1) - W(alt) semi | MC (SE) | z | P_A semi | P_A MC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a | 0.05 | 0 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0013 | 0.0048 (0.0073) | 0.7 | 0.002 | 0.005 |
| a | 0.05 | 0.1 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0055 | 0.0139 (0.0078) | 1.8 | 0.004 | 0.006 |
| a | 0.05 | 0.2 | 3 | 5 | 0.5 | 0.065 | 0.05 | 1.00 | yes | 0.0267 | 0.0436 (0.0115) | 3.8 | 0.161 | 0.170 |
| a | 0.1 | 0 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0627 | 0.0639 (0.0157) | 4.1 | 0.024 | 0.028 |
| a | 0.1 | 0.1 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0720 | 0.0920 (0.0172) | 5.4 | 0.026 | 0.032 |
| a | 0.1 | 0.2 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0800 | 0.1093 (0.0178) | 6.1 | 0.027 | 0.034 |
| a | 0.2 | 0 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.2496 | 0.2685 (0.0275) | 9.8 | 0.087 | 0.093 |
| a | 0.2 | 0.1 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.2449 | 0.2558 (0.0268) | 9.5 | 0.084 | 0.091 |
| a | 0.2 | 0.2 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.2316 | 0.2605 (0.0263) | 9.9 | 0.076 | 0.085 |
| a | 0.3 | 0 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.3912 | 0.3972 (0.0325) | 12.2 | 0.139 | 0.144 |
| a | 0.3 | 0.1 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.3789 | 0.3664 (0.0313) | 11.7 | 0.133 | 0.134 |
| a | 0.3 | 0.2 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.3463 | 0.3555 (0.0305) | 11.7 | 0.116 | 0.121 |
| a | 0.5 | 0 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.5634 | 0.5234 (0.0365) | 14.3 | 0.211 | 0.207 |
| a | 0.5 | 0.1 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.5490 | 0.5307 (0.0366) | 14.5 | 0.203 | 0.200 |
| a | 0.5 | 0.2 | 3 | 5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.5051 | 0.4958 (0.0354) | 14.0 | 0.179 | 0.177 |
| b | 0 | 0.1 | 2 | 0.5 | 0 | 0.05 | 0.05 | 1.00 | no | -0.0008 | -0.0009 (0.0001) | -10.3 | 0.000 | 0.000 |
| b | 0.05 | 0.1 | 2 | 0.5 | 0 | 0.05 | 0.05 | 1.00 | no | -0.0013 | -0.0008 (0.0008) | -1.1 | 0.004 | 0.006 |
| b | 0.1 | 0.1 | 2 | 0.5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0015 | 0.0028 (0.0016) | 1.7 | 0.026 | 0.032 |
| b | 0.2 | 0.1 | 2 | 0.5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0118 | 0.0125 (0.0025) | 4.9 | 0.084 | 0.091 |
| b | 0.3 | 0.1 | 2 | 0.5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0207 | 0.0196 (0.0030) | 6.6 | 0.133 | 0.134 |
| b | 0.5 | 0.1 | 2 | 0.5 | 0 | 0.05 | 0.05 | 1.00 | yes | 0.0325 | 0.0307 (0.0035) | 8.7 | 0.203 | 0.200 |

From `extra.md`:

Cells: 408240. Private equilibria (alpha_priv): 1: 408240.
Cells with mean_loss_A >= mean_loss_H (Lemma 1 fails): 0.

| theta | cells | vol-region cells (N=2) | P2 cells | P2 inside vol region | max accuracy gain in P2 | min rho_A in P2 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 68040 | 16848 | 0 | 0 | - | - |
| 0.05 | 68040 | 16848 | 26 | 26 | 0.05 | 0.85 |
| 0.1 | 68040 | 16848 | 146 | 146 | 0.10 | 0.55 |
| 0.2 | 68040 | 16848 | 456 | 456 | 0.15 | 0.35 |
| 0.3 | 68040 | 16848 | 817 | 817 | 0.20 | 0.30 |
| 0.5 | 68040 | 16848 | 1547 | 1547 | 0.30 | 0.30 |

### 7.4 Reading (mechanism statements for an uncalibrated stylized model, not estimates)

1. **theta = 0: empty.** No P2 cell in 68,040 large-pool cells, for every beta spread, both macro settings
   and every capital ratio (Prop. 4(a)); this is Prop. 3 again, now without any finite-pool effect.
2. **theta > 0: a non-empty region in large pools.** Unlike section 6, where P2 disappeared for m >= 8000,
   the model-level error gives P2 cells with m -> infinity: 26 cells at theta = 0.05, 146 at 0.1, 456 at
   0.2, 817 at 0.3 and 1,547 at 0.5 (of 68,040 per theta). The region grows with theta in every table and
   is monotone in theta on the grid (0 non-monotone cells), so theta* is well defined.
3. **It stays narrow.** At the primary value theta = 0.2 ([ASSUMPTION] "moderate", ADR-0017 pt 4) P2 holds
   in 456 cells (0.7%), only for accuracy gain <= 0.15 and rho_A >= 0.35; even at theta = 0.5 only for gain
   <= 0.30. When the shared model is clearly more accurate, the accuracy benefit in default losses
   dominates for every grid theta. In the base scenario the boundary theta* is 0.1 at the smallest gain
   and rho_A = 1 and rises quickly as the gain grows or rho_A falls.
4. **Convexity is still required.** No P2 cell for gamma <= 1 at any theta (Prop. 1, Prop. 4(b)).
5. **The cyclical tilt is not what drives it.** With beta_spread = 0, where z_j is risk-irrelevant and the
   model-level error only makes realized accuracy a shared random draw, the region is already 104 cells
   at theta = 0.2 (129 at spread 0.1, 223 at spread 0.2). The shared misestimation of cyclical sensitivity
   enlarges the region, but most of it comes from adopters sharing one realized model quality. This was
   not expected from ADR-0017's derivation (which called that channel weaker); it is reported as found.
6. **Volatility benchmark.** Every P2 cell lies inside the N = 2 volatility region (16,848 cells per theta),
   which does not depend on theta (ADR-0019 pt 5). Counting the accuracy benefit in default losses still
   removes most of the region a volatility criterion flags, also with a model-level error.
7. **Private choice.** Adoption is the unique private equilibrium in all 408,240 cells, and mu_A < mu_H in
   every cell: Lemma 1 holds numerically at theta > 0 on this grid (not proven, G56). With lambda = 0 the
   counts are upper bounds; no P2 cell has P_A > P_H.
8. **Optimum.** Where P2 holds the optimum is partial adoption (alpha* = 1/2 in all P2 cells), never zero
   adoption. EXT relative to W(alpha*) can exceed 100% because W(alpha*) is small in those cells.
9. **Monte Carlo check.** All 21 selected cells agree within 3 standard errors with an explicit-borrower
   simulation (m = 20,000). The four cells without |z| > 2 have |W(1) - W(alt)| <= 0.0055 in the
   semi-analytic model. Adopter failure probabilities differ by less than 0.01; the finite pool adds a
   granularity term that the large-pool limit leaves out.

## 8. What this means for the project

- P2 in the two-bank model is a narrow, knife-edge phenomenon unless failure costs are strongly convex
  and adopters' expected losses sit near the failure threshold; with large pools it disappears. This does
  not support P2 as a general property of the spec's error structure; it says where to look.
- Hostile-referee question 1 ("P2 is convexity in disguise") gets a precise answer in this model: without
  convexity (gamma <= 1) correlation never creates the wedge (Prop. 1; numerically for gamma < 1).
- Before M3 (`credit.decisions`) the engine needs an explicit, a priori decision on the error structure
  and portfolio granularity (G46). Decided in ADR-0017 without looking at P2: a shared model-level
  misestimation of cyclical sensitivity (share theta, reported as a threshold theta*), applied
  symmetrically to in-house models, nested at theta = 0; section 7 extends this model with it.
- With that model-level error (section 7) the wedge survives large pools: P2 is non-empty for every grid
  theta > 0, still only with convex failure costs, small accuracy gains (<= 0.15 at theta = 0.2) and high
  rho_A, and it is monotone in theta. Any P2 statement from the engine must name its theta; at theta = 0
  the two-bank answer is "no wedge in large pools". Most of the theta region exists already without the
  cyclical tilt (beta_spread = 0), so the engine should report the beta spread as a separate sensitivity.

## 9. Limits

Two banks, one period, no contagion or fire sales, fixed approval share, Gaussian borrower risk, normal
approximation of failure probabilities (tail underestimated when P(F) is tiny), uncalibrated parameters.
rho, sigma and theta are not observed; the beta_j spread is a two-point assumption independent of x_j
(ADR-0019 pt 2); section 7 uses the large-pool limit only, so it has no granularity term (finite-pool
effects are those of section 6). Lemma 1 is proven only for theta = 0 (G56). Results are mechanism statements for a stylized model, not forecasts and
not statements about any bank.

## 10. Reproduction

    uv run python experiments/theory_two_bank.py        # config: experiments/configs/theory/two_bank.yaml
    uv run python experiments/theory_two_bank_figure.py # Figure 1, needs the scan above
    uv run pytest -q tests/test_two_bank.py
    uv run python experiments/theory_two_bank_theta.py         # section 7; config two_bank_theta.yaml
    uv run python experiments/theory_two_bank_theta_tables.py  # extra.md, needs the theta scan
    uv run pytest -q tests/test_two_bank_theta.py tests/test_theory_theta_scan.py

The scan writes `results/theory_two_bank_v1/` (cells.csv, summary.csv, mc_check.csv, summary.md,
manifest.json with git hash, config, seed and runtime). Section 6 tables are copied from summary.md.
The theta scan writes `results/theory_two_bank_theta_v1/` (cells.csv.gz, theta_star.csv, summary.csv,
mc_check.csv, summary.md, manifest.json); section 7.3 tables are copied from summary.md and extra.md.
