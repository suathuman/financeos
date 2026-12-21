# ADR-0095: Best-response equilibrium, social optimum and EXT in the engine

- Status: accepted (Claude, 2026-12-21; reversible by Suat)
- Spec: `docs/01_SCIENCE_SPEC.md` section 3 and 3.1 (new). Code: `financeos.counterfactual.adoption`, the
  `profile` assignment in `financeos.credit.decisions`.
- Build plan M4: "Best-response equilibrium + social optimum + EXT with bootstrap CIs".

## Context

Spec 3 defines each bank's private cost J_i, the private equilibrium alpha_priv computed by best-response
iteration, the planner's alpha* and EXT = W(alpha_priv) - W(alpha*). So far the engine had only shares alpha
with a fixed assignment rule. ADR-0033 pt 2 deferred explicit profiles to this task. The two-bank theory
(ADR-0013) fixed J_i = E[L_i] + lambda P(F_i) with c_A = c_H and lambda = 0 as an upper bound on the P2 region.
Several of the choices below can move results. They are fixed here, before any equilibrium is computed, and
are not tuned afterwards.

## Decision

1. **Profiles.**
   - `adoption.assignment: profile` with `adoption.profile`: one boolean per sample bank, in table order.
   - `alpha` must equal k / n in the sense of ADR-0033 pt 1, i.e. `adopter_count(alpha, n) == sum(profile)`.
     A manifest never shows an alpha the run did not use.
   - Adopters are ordered by size, as under `by_size`, before the round-robin provider split.
   - The permutation is still drawn.
   - So the profile of the k largest banks is the `by_size` run bit for bit (tested).

2. **Private cost** (CHF mn, sample banks only): C_is = CL_is + ell x E0_i x F_is.
   - CL_is is the cumulative direct credit loss of bank i (sum of the step records). With the housing channel
     on, the mortgage LGD follows the house-price path, so CL_is can depend on the other banks' choices.
     That is why best responses are iterated, not assumed dominant.
   - E0_i is t = 0 book equity; F_is is the final failure flag (solvency or liquidity).
   - c_A = c_H: they cancel (G158).
   - ell = 0 is the main specification, consistent with ADR-0013 pt 4. It is the upper bound on the P2 region,
     because own failure costs can only make adoption less attractive where adopters fail more.
   - ell = 1 is a row. It assumes failure costs the owners their t = 0 equity (G157).
   - Other choices that would make J_i depend on fire-sale or interbank losses are not in spec 3 and are not
     added.

3. **Best-response iteration.**
   - Gauss-Seidel over the sample banks in table order.
   - Bank i switches only if the other technology lowers J_i by more than `TIE_RTOL x max(1, |J_i|)`
     (`metrics.inference.TIE_RTOL`, 1e-12). Ties keep the current choice.
   - Two starts: all adopt and none adopt. Stop after a sweep without a switch, which is a pure Nash equilibrium
     for these seeds and this network, or after n_banks sweeps ("no pure equilibrium found").
   - Profiles evaluated once are cached, keyed by the profile.
   - All profiles use the same seeds, network and state: common random numbers (ADR-0033 pt 4).

4. **Statistical robustness of an equilibrium.**
   - Each bank's deviation gain D_i = J_i(deviate) - J_i(eq) is a paired mean over seeds. Its percentile
     bootstrap 95% CI resamples seed indices (B = 9,999, fixed generator seed).
   - Reported: how many banks have a lower bound <= 0, i.e. their best response is not statistically
     distinct from deviating.
   - The equilibrium is a statement about these seeds, not about the population of shocks.

5. **Planner, EXT and inference.**
   - alpha grid {0, 0.1, ..., 1} under `by_size`, kappa = 0 (ADR-0008).
   - alpha* is the largest minimiser of W on seed half A (`metrics.inference.select_alpha`, `halves`).
   - EXT is estimated on half B only: EXT = W_B(equilibrium profile) - W_B(alpha*).
   - This is the single-split design of ADR-0048 pt 1. Selecting the minimum and estimating it on the same
     seeds would bias EXT upward, which favours P2. The in-sample gap is reported as secondary.
   - CI: percentile bootstrap of the paired per-seed differences on half B.
   - EXT is also reported as % of the t = 0 book equity of all nodes.
   - With several equilibria, EXT is reported for each.

6. **Networks.** The computation runs per network of the band (`engine.run.band_for_config`). The band reports
   the extremes over networks; there is no average over networks (ADR-0041).

7. **Outputs and rules.**
   - Only aggregates are written: alpha_priv, number of adopters, sweeps, the count of fragile deviations,
     W, alpha*, EXT and CIs.
   - No profile, no bank label, no per-bank cost or failure probability (G52, Hard Rule 6). Equilibrium
     profiles exist only in memory.
   - Seeds come from a new exploratory block. A run is exploratory and never a P2 decision.

8. **First run** (`experiments/configs/equilibrium_v1.yaml`, exploratory): the pd_pilot_v3 model (30 banks,
   combined scenario, AI signal off). Rows:
   - main;
   - stress corner;
   - each of those with ell = 1;
   - theta 0 and 0.2.

   Seed count and networks are set from measured runtime and written in the config before the run.

## Consequences

- The M4 task is implemented on the engine. Results will say whether the engine's private equilibrium is
  full adoption (P1) and how large EXT is, with CIs, per network.
- G157 (ell) and G158 (c_A - c_H) are opened.
- The cost of a run grows with sweeps x n_banks x seeds, which bounds the first run locally.
