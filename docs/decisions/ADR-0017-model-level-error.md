# ADR-0017 Error structure for the engine: model-level misestimation of cyclical sensitivity (closes G46)
Date: 2026-10-03. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Numbering: ADR-0016 is reserved for the network reconstruction task (branch m2-reconstruction).

## Context
The two-bank theory (ADR-0013, theory note Prop. 3) shows that with only a borrower-level common error
(spec section 2) and a fixed approval share, rho_A acts through portfolio granularity and the P2 region
is empty in the large-pool limit. Swiss bank mortgage books are large, so an engine built on that error
structure would get any P2 result only from granularity or from the amplification channels. G46 asks for
an a priori decision, taken without looking at whether P2 appears.

## What kind of shared error can matter (derivation, not a result)
Under the rank rule (spec section 2) bank i finances the share a of borrowers with the lowest estimates.
- A uniform shift of all estimates (a bank-wide bias) changes nothing: the ranking is unchanged.
- An error b_i * z_j on a borrower feature z_j that is unrelated to default risk is, given b_i, independent
  across borrowers, so its first-order effect diversifies. It still leaves a second-order effect: the
  realized ranking noise depends on b_i^2, so the bank's loss level in a large pool depends on b_i (a
  random realized accuracy). Adopters of one model share b and hence share that luck. This channel does
  not depend on M and is weaker.
- An error that is correlated with the borrower's exposure to the systematic factor M does not diversify
  at first order: it tilts the whole portfolio towards (or away from) cyclically sensitive borrowers.
  When several banks share the model, they share the tilt, so their losses move together in a downturn,
  also for large pools.
So under the spec's lending rule a shared model-level coefficient error survives diversification, and
its strongest form is a misestimation of borrowers' cyclical sensitivity (it contains both effects).
This is also the case the external evidence describes:
- Bank of England FPC (Apr 2025, opened, 09): "common weaknesses in widely used models cause many firms
  to misestimate certain risks and so misprice and misallocate credit".
- FSB (Nov 2024, opened, 09): firms using the same models and data can behave "as if it were a single
  institution".
- Huang, Menkveld & Yu (2026, AI "Errors", PDF abstract opened, 09 pass 3): AI outputs show "markedly lower
  dispersion" and, for complex tasks, are "systematically shifted relative to the human benchmark".
  (Empirical-research tasks, not credit scoring: supporting analogy only.)

## Decision
1. **Spec section 2 is extended** (text in 01_SCIENCE_SPEC section 2, "Model-level error"):
   borrowers have heterogeneous cyclical sensitivity beta_j (default index x_j + sqrt(beta_j) M + ...),
   and the scoring error gets a model-level component that misprices that sensitivity:

       e_ij = sigma_i * ( sqrt(theta) * b_i * z_j + sqrt(1 - theta) * ( sqrt(rho_i) C_{g(i),j} + sqrt(1 - rho_i) U_ij ) )

   with z_j the standardized cyclical sensitivity of borrower j and b_i ~ N(0, 1) the model's coefficient
   error, b_i = sqrt(rho_i) Bbar_g + sqrt(1 - rho_i) Btilde_i (shared part for adopters of provider g,
   independent part otherwise). theta in [0, 1) is the share of error variance that is model-level.
2. **Symmetry (conservative).** In-house models get the same model-level error with the same theta
   (rho_H = 0, so their b_i are independent across banks). The shared model is not assumed to be worse at
   cyclical risk; its errors are only shared. The sign of b is symmetric: a shared model may as well tilt
   all adopters *away* from cyclical borrowers. The accuracy definition is unchanged: total error
   variance stays sigma_i^2, so accuracy_gain (ADR-0007) keeps its meaning.
3. **Nesting and invariants.** theta = 0 is exactly the current spec and the two-bank model. ADR-0007
   invariants still hold (alpha = 0 -> rho_A irrelevant; sigma_A = sigma_H and rho_A = 0 -> alpha
   irrelevant), because both technologies have the same error law in those cases. Tests must check this.
4. **theta is not chosen; it is reported as a threshold.** theta is unobserved (like rho, ADR-0003). The
   main object is the boundary theta*(accuracy_gain, rho_A, ...) above which P2 holds, reported over the
   full range theta in {0, 0.05, 0.1, 0.2, 0.3, 0.5}. theta = 0 is always shown. A P2 statement must name
   the theta it needs. This mirrors how Sahoo & Sahoo report a correlation threshold, but includes default
   losses. ADR-0008 primary cells are evaluated at theta = 0 and theta = 0.2; 0.2 is labelled
   [ASSUMPTION] "moderate", and conclusions that hold only for theta >= 0.3 are reported as such.
5. **No granularity crutch.** The engine evaluates the borrower-level part in the large-pool limit
   (conditional on M and on b) unless a test needs finite pools. P2 in the engine must therefore come from
   the model-level error or from amplification channels, not from small portfolios.
6. **beta_j distribution** [ASSUMPTION]: a two-point or normal spread of cyclical sensitivity around the
   segment's calibrated beta, with the spread swept in robustness; documented in assumptions.yml when
   implemented (M3 `credit.decisions`).
7. **Theory first.** Before the engine uses it, the two-bank model is extended with theta (semi-analytic,
   large-pool limit): show for which theta the P2 region is non-empty for large pools, with tests and the
   same pre-fixed grid discipline as ADR-0013 (build plan M2 theory task).

## Consequences
- The engine has one more latent parameter (theta), reported as a threshold, never estimated.
- If P2 needs a large theta, that is the finding. If P2 is empty for all theta, that is the finding.
- The AI-signal channel (spec 5, item 5) remains a separate mechanism and is ablated separately.
- Hostile-referee answer to "your P2 comes from an assumed error": the error type is derived from the
  lending rule (a shared coefficient error survives diversification; cyclical misestimation is its
  strongest form), supported by external
  evidence, applied symmetrically to in-house models, nested at theta = 0, and reported as a threshold.

## Amendment 2026-10-04 (after the theta scan; changes no decision)
The derivation above called the shared realized-accuracy channel (b_i^2, independent of M) "weaker" than
the cyclical tilt. The two-bank theta scan (theory note section 7.4 point 5, run
`theory_two_bank_theta_v1`) found the opposite ranking: with beta_spread = 0 (no tilt) the P2 region at
theta = 0.2 already has 104 cells, against 129 and 223 with spread 0.1 and 0.2. So the shared model-level
error matters mainly because adopters share one realized model quality; the cyclical tilt enlarges the
region. The error law, symmetry, nesting and threshold reporting are unchanged. Consequence for the
engine: the beta spread is reported as a separate sensitivity (G57), and the paper must not describe the
mechanism as "shared misestimation of cyclical risk" alone.
