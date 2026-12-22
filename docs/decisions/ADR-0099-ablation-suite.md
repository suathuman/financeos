# ADR-0099: Ablation suite as one-at-a-time differences of the channel game

- Status: accepted (Claude, 2026-12-22; reversible by Suat)
- Spec: `docs/01_SCIENCE_SPEC.md` 8.3 (channel game), `docs/05_VALIDATION_AND_EXPERIMENTS.md` section 5
  (ablations) and figure F7. Code: `counterfactual.shapley` (ablation summaries), `experiments.ablation`.
- Build plan M4: "Ablation suite".

## Context

Validation section 5 asks "what drives the result?" by turning off one channel at a time: AI correlation
(rho_A = 0), housing, fire sale, clearing, run, AI-signal channel. ADR-0096 already runs the exact channel game
v(S) over 2^5 coalitions of the first five with common random numbers; every one-at-a-time ablation is a
difference of two of its coalitions. A separate model is not needed, and a separate code path would be a
second implementation of the same switches (a source of silent disagreement).

## Decision

1. **Two ablations per channel k, per seed, on the same draws as the game.** Leave-one-out
   LOO_k = v(N) - v(N \ {k}) (what switching k off removes from the full model) and add-one
   ADD_k = v({k}) - v(empty) (what k does alone). Outcomes L_sys and F_n, as the Shapley values. LOO_k and ADD_k
   are the marginals of k at the full and at the empty coalition; LOO_k - ADD_k measures how much k's effect
   depends on the other channels. Shapley phi_k is a weighted average of all marginals of k and need not lie
   between LOO_k and ADD_k. All three are reported side by side, with no ranking beyond what the CIs support.
   Only the 12 coalitions these need are run (empty, full, the five singletons, the five complements).
2. **Uncertainty.** Mean over seeds per network with a 95% percentile bootstrap over seeds (the ADR-0096
   resample count and seed scheme, a separate bootstrap seed per channel and ablation); networks as a band
   (min..max with the networks at the ends), never pooled (ADR-0041). A difference that is exactly 0 on every
   seed carries the `null_identity` flag, as in ADR-0096, so a [0, 0] interval reads as "the switch does nothing
   here", not as a precise estimate. The intervals are per comparison (5 channels x 2 ablations x 2 outcomes x
   rows) and descriptive; no multiple-comparison correction is applied and no test is claimed.
3. **AI-signal channel not ablated.** It is off in every row of the base (`pd_pilot_v3`; its trigger tau_AI has
   no source, G-register, ADR-0046); switching off a channel that is off is the identity. Its effect is the
   labelled unsourced sweep `pilot_ai_unsourced`. Stated in the report.
4. **Rows and seeds: those of `shapley_v1`, reused by design.** The ablation is a second summary of the same
   game, so its config `ablation_v1.yaml` has the same rows, network band and seeds (9300000, 200), registered
   as its own block `ablation_v1` with that start (precedent: `pilot_v1_exploratory`). The `ablations.yaml`
   skeleton (cells from a P2 region) stays untouched. Check: the per-network mean of every coalition run equals
   the archived `shapley_v1` coalition mean within relative 1e-9 (absolute 1e-6 CHF mn); a mismatch means the
   engine changed since that run (for example the clearing fallback of #52) and is reported as a finding in the
   report, with the affected rows and networks, never hidden by a looser tolerance. This is not a new test of
   anything; it adds seed CIs and the one-at-a-time view.
5. **The EXT expectation of section 5 is not testable here.** "EXT shrinks toward 0 when the convex channels are
   off" presumes EXT > 0; `equilibrium_v1` found EXT = 0 in every row (ADR-0095). An ablation of EXT would be
   an equilibrium run per coalition; it is not run and the report says why.
6. **Exploratory.** Role exploratory, never a P2 decision; the report states that the rows were fixed by
   ADR-0096 before either run.

## Consequences

- F7 (ablation bars) becomes computable from a registered run; the showcase can show LOO next to phi.
- If the CI of LOO_k excludes 0 while phi_k's covers 0 (or the reverse), that is an interaction, reported as
  such and not as a contradiction.
