# ADR-0013 Two-bank theory model: modelling and numerical choices
Status: ACCEPTED 2026-10-03 (decided by Claude under Suat's delegation, CLAUDE.md section 8). Closes G36.
Suat can reverse any point.

Context. Build plan M1 asks for a closed-form or semi-analytic two-bank version of spec sections 2-3 that
counts the accuracy benefit in default losses and compares the result with the volatility threshold of
Sahoo & Sahoo (2026) (ADR-0009). Several choices move the size of the P2 region; they are fixed here
before the region was computed and are not tuned afterwards.

Decision.
1. **Error structure unchanged** (spec section 2, same as `theory.one_factor`): the common error C_j is
   borrower-level. No segment-level or model-level shared error is added, although such a component would
   very likely enlarge the P2 region. Consequence (theory note, Prop. 3): rho_A acts only through portfolio
   granularity and vanishes as the pool grows. This is reported as a finding and as G46 for the engine;
   any change of the error structure needs its own ADR, justified on a priori grounds, not on P2.
2. **Fixed approval share, rank rule** (as `one_factor`). Better scoring changes which borrowers are
   financed, not how many. Aggregate credit supply, the outcome of Sahoo & Sahoo, is therefore constant by
   construction; their volatility object is mapped to Var(e_1 + e_2) (point 7).
3. **Semi-analytic method.** Conditional on M every moment is a 1-D integral over x (composite
   Gauss-Legendre, 6400 nodes); the rank rule enters through the influence function of the sample quantile
   (first-order exact covariance of the two loss rates in a pool of m); loss rates are bivariate normal given
   M with a continuity correction for the integer default count; M is integrated by 48-node Gauss-Hermite.
   Validated against `one_factor` Monte Carlo (tests/test_two_bank.py). Known error: the normal tail
   underestimates failure probabilities far below the mean (relative error large when P(F) < 1e-3, absolute
   error small); every scenario with a non-empty P2 region and m <= 8000 gets a Monte Carlo check of its
   max-EXT cell in the scan.
4. **Private objective** J_i = E[L_i] + lambda P(F_i) with c_A = c_H. There is no interaction channel in the
   two-bank model (no interbank exposure, no fire sale), so J_i does not depend on the other bank's choice
   and the equilibrium is in dominant strategies. lambda = 0 in the scan: lambda > 0 can only remove
   alpha = 1 from the equilibrium set (where an adopter's failure probability exceeds an in-house bank's),
   so lambda = 0 gives an **upper bound** on the P2 region; the scan reports how many P2 cells have
   P_A > P_H and could be removed by some lambda > 0.
5. **Social loss** W = E[mean credit loss + phi (failed share)^gamma], kappa = 0 (ADR-0008), identical to
   `one_factor.simulate` so the two modules nest. Adoption costs are equal and excluded.
6. **Ties are conservative.** alpha* is the largest minimiser of W within 1e-9; P2 needs W(1) > W(alpha*) +
   1e-9. A tie never counts as P2.
7. **Volatility benchmark.** N = 2 analogue Var(e_1 + e_2) and the large-N threshold quoted in ADR-0009
   (rho_A sigma_A^2 > rho_H sigma_H^2, rho_H = 0). The exact form of their social loss was not re-read in
   the cloud session; checked against the PDF in the local review 2026-10-03 (G47 closed, theory note sec. 5).
8. **Grid fixed in advance** (`experiments/configs/theory/two_bank.yaml`): accuracy gain 0.05-0.75,
   rho_A 0-1, and a full factorial over gamma, phi, m, macro_sd and k. Every scenario is reported,
   including empty regions. Base values copy the uncalibrated `one_factor.ToyConfig` defaults.

Consequences. The two-bank results are mechanism statements about a stylized model, not estimates. The
engine (M2-M4) must either show that its contagion channels create a P2 region that survives large
portfolios, or model a non-diversifiable shared error explicitly (G46). Neither is assumed here.
