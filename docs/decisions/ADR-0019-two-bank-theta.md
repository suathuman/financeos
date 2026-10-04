# ADR-0019 Two-bank model with model-level error theta: large-pool limit, grid, theta* rule
Status: ACCEPTED 2026-10-03 (decided by Claude under Suat's delegation, CLAUDE.md section 8). Suat can
reverse any point. Written and committed **before** any theta result was computed; the grid file
`experiments/configs/theory/two_bank_theta.yaml` is committed together with this ADR.

## Context
ADR-0017 extends spec section 2 with a model-level error (share theta of error variance) that misprices
borrowers' cyclical sensitivity, and asks for the two-bank model to be extended first (build plan M2
theory task): large-pool limit, theta* boundary over a pre-fixed grid, theta = 0 nesting, ADR-0007
invariants. Several choices below can move the size of the P2 region. They are fixed here a priori and
are not tuned after seeing results. No choice is made because it makes P2 more likely.

## Decision
1. **Error law exactly as spec section 2 / ADR-0017.**
   e_ij = sigma_i ( sqrt(theta) b_i z_j + sqrt(1 - theta) ( sqrt(rho_i) C_j + sqrt(1 - rho_i) U_ij ) ),
   b_i = sqrt(rho_i) Bbar + sqrt(1 - rho_i) Btilde_i. A: (sigma_A, rho_A); H: (sigma_H, rho_H = 0), same
   theta. corr(b_1, b_2) = rho_A if both banks adopt, else 0. Total error variance is sigma_i^2 for every
   theta, so accuracy_gain = sigma_H - sigma_A (ADR-0007) keeps its meaning.
2. **beta_j distribution [ASSUMPTION]: two-point.** beta_j = beta + delta z_j with z_j = +1 or -1 with
   probability 1/2, independent of x_j, eta_j and all scoring errors. delta = `beta_spread`. Reason: z_j
   is then exactly standardized (mean 0, variance 1), beta_j stays inside [0, 1) without truncation (a
   normal spread would need truncation and would no longer be standardized), and the integral over z is
   an exact two-term sum. Grid delta in {0, 0.1, 0.2} around beta = 0.3 (beta_j in [0.1, 0.5]); base 0.1.
   delta = 0 is a **control**: z_j is then a risk-irrelevant +/-1 feature, the weaker channel of ADR-0017
   (realized accuracy luck shared by adopters, no cyclical tilt).
3. **Large-pool limit (m -> infinity).** Given M and b_i, bank i's loss rate is deterministic:
   L_i = LGD E[D A_i | M, b_i] / a, where the rank cut-off tau_i(|b_i|) solves
   (1/2) sum_z Phi((tau - sigma_i sqrt(theta) b_i z) / sqrt(1 + sigma_i^2 (1 - theta))) = a.
   The borrower-level part (C_j, U_ij) enters only through the approval kernel's noise
   w_i = sigma_i sqrt(1 - theta); its cross-bank correlation does not matter in the limit (theory note
   Prop. 3). rho_A therefore acts **only** through corr(b_1, b_2). No granularity channel (ADR-0017 pt 5).
4. **Numerics (semi-analytic, deterministic).** x-integral: the 6400-node composite Gauss-Legendre grid
   of `two_bank`. b-integral: composite Gauss-Legendre on [-7.5, 7.5] (mass outside < 1e-13).
   Fixed M (`macro_sd` = 0): the failure set {b : L(b) > k} is found as a union of intervals (sign changes
   on the b-grid, refined by bisection on the exact L); P_i and P_12 are then exact normal and
   bivariate-normal rectangle probabilities (`two_bank.bvn_cdf`). Random M (`macro_sd` > 0): L is strictly
   increasing in M, so F_i = 1[M > M_i*(b_i)]; M*(b) is solved exactly on the b-grid; P_i is a 1-D integral
   and P_12 = E[Phibar((max(M_1*(b_1), M_2*(b_2)) - mu_M) / s_M)] a 2-D integral over (b_1, b_2) with M_2*
   interpolated by a cubic spline. This replaces the Gauss-Hermite average of failure indicators, which is
   inaccurate when L given M is (nearly) deterministic (see G55). Expected losses use 48-node
   Gauss-Hermite over M as in `two_bank`.
5. **Unchanged from ADR-0013:** rank rule with fixed approval share, private cost J_i = E[L_i] + lambda
   P(F_i) with lambda = 0 in the scan (upper bound on P2; cells with P_A > P_H counted), social loss W with
   kappa = 0, alpha in {0, 1/2, 1}, all pure Nash equilibria, conservative ties (alpha* = largest
   minimiser within 1e-9; a tie never counts as P2), the same volatility benchmarks. theta does not change
   Var(e_1 + e_2) (E[b_1 b_2] z^2 averages to rho), so the volatility region is the one of ADR-0013.
6. **Grid fixed in advance** (config file): theta in {0, 0.05, 0.1, 0.2, 0.3, 0.5} x accuracy_gain
   0.05-0.75 (15) x rho_A 0-1 (21) x convexity {0.5, 1, 2, 3} x failure_cost {0.5, 2, 5} x beta_spread
   {0, 0.1, 0.2} x macro_sd {0, 0.5} x capital_ratio {0.035, 0.05, 0.065}; other values copy the
   `two_bank.yaml` base. The (gain, rho_A) cells and the convexity, failure_cost, macro_sd and
   capital_ratio values are those of `theory_two_bank_v1` so the two scans are comparable. Every scenario
   is reported, including empty ones; theta = 0 is always shown.
7. **theta* rule.** For each (scenario without theta, accuracy_gain, rho_A) cell: theta* = the smallest
   grid theta at which the cell is in P2; "none" if it is in P2 for no grid theta. Resolution is the grid;
   no interpolation. A cell is **non-monotone** if it is in P2 at some theta but not at a larger grid
   theta; such cells are counted and reported, never hidden. Primary values (ADR-0017 pt 4): theta = 0 and
   theta = 0.2 ([ASSUMPTION] "moderate"); conclusions that need theta >= 0.3 are labelled as such.
   theta* maps (gain x rho_A) are printed for the base scenario (convexity 2, failure_cost 0.5, macro_sd 0,
   capital_ratio 0.05) at each beta_spread; the base is copied from `two_bank.yaml`, not chosen by P2.
8. **Monte Carlo cross-check** (explicit borrowers, independent code path, m = 20,000 finite pool, common
   random numbers across profiles, seed and draws in the config). Cells checked, rule fixed here:
   (a) for every (theta > 0, beta_spread) slice with a non-empty P2 region, its max-EXT P2 cell (first in
   scan order on ties); (b) for every theta, the base-scenario cell at beta_spread 0.1, the smallest
   accuracy gain and rho_A = 1, in P2 or not. Reported: semi-analytic vs MC W(1) - W(alpha_alt) with
   alpha_alt = alpha* if alpha* < 1 else 1/2, MC standard error and z; P_A. The finite pool re-introduces
   a small granularity term, so agreement is expected up to O(m^-1/2), not exactly.

## Consequences
- theta is reported as a threshold, never estimated (ADR-0017 pt 4). A P2 statement names its theta.
- If P2 stays empty for every grid theta, or appears only at theta = 0.5, that is the finding.
- The two-bank results remain mechanism statements about a stylized model, not estimates for any bank.
