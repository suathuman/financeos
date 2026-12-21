# ADR-0096: Exact Shapley attribution over five channels in the engine

- Status: accepted (Claude, 2026-12-21; reversible by Suat)
- Spec: `docs/01_SCIENCE_SPEC.md` section 8 (attribution bullet) and 8.3 (new). Code:
  `financeos.counterfactual.shapley`, `financeos.experiments.shapley`.
- Build plan M4: "Exact Shapley over 5 channels with efficiency check".

## Context

Spec 8 asks for an exact Shapley attribution of systemic loss over {AI correlation, housing, fire sale,
clearing, run} with 2^5 on/off runs and an efficiency check. Four players are channel switches. "AI correlation"
is not a switch, and the AI-signal channel cannot be switched on in the main specification
(`ai_signal.reaction_threshold` has no source, G83). Default costs and the PD-bias channel are switches that are
not players. These choices move the attribution, so they are fixed here.

## Decision

1. **Players and off.** clearing, firesale, housing and run are off through `channels.<name>: false`, each
   channel's own off of spec 5. ai_correlation is off through rho_A = 0, with sigma_A, alpha, assignment,
   providers and every draw unchanged. Adopters keep the accuracy gain, so the player measures the shared part of
   the errors only, not adoption (ADR-0007). It acts wherever rho_A acts: the credit draws b and the AI-signal
   reading.
2. **Held fixed.** `ai_signal`, `default_costs` and `pd_bias` keep the config's value in every coalition.
   Deadweight costs are then attributed to the channels that cause failures. To show this, the coalition table
   reports L_sys with its components (direct credit loss, mark-to-market loss, deadweight).
3. **Value and estimator.** v_s(S) is the outcome of one seed on one network (common random numbers). phi is
   the exact Shapley value per seed, with weights |S|! (n - |S| - 1)! / n!, averaged over seeds. Because the
   Shapley value is linear, this is the Shapley value of the mean game, and the per-seed values give a paired
   bootstrap. Outcomes: L_sys (main) and F_n. Tail statistics are not attributed: they are not linear and would
   need their own labelled game.
4. **Efficiency** is checked per seed to 1e-9 relative to the largest coalition value of that seed, and every
   value must be finite. A violation raises. The check verifies the computation; efficiency itself holds by
   telescoping, so it says nothing about the engine.
5. **Inference.** 95% percentile bootstrap over seeds per network, 9,999 resamples, generator seed 20,261,222.
   The band over networks follows spec 8.1. Shares are reported only when |total| > epsilon (spec 8). Negative
   phi values are kept and never clipped or renormalised (G74, G87).
6. **Identities.** At theta = 0 with the AI-signal channel off, ai_correlation is a null player bit for bit
   (Prop. 3 in the engine). The report flags a player whose phi is 0 on every seed as null by identity, not as a
   zero estimate.
7. **Output.** phi, its CI and the shares as a band per row and player. The full 2^5 coalition table goes next to
   them, because Shapley splits an interaction equally between its players and hides which interaction carries
   the loss. Aggregates only (G52, Hard Rule 6).
8. **First run `shapley_v1`** (exploratory, registered block `shapley_v1`, 200 seeds, the pilot band, network seed
   1,000,000). The model is the `equilibrium_v1` base: pd_pilot_v3 model, PD-bias off, AI-signal off, default
   costs on. Six rows:
   - main and stress corner, at theta 0 and 0.2, all with alpha 1 (the `equilibrium_v1` equilibrium);
   - main and stress corner at theta 0.2 with alpha 0.5.

   Disclosure: before points 7 and 8 were fixed, the coalition table was looked at on one network with 20
   throwaway seeds (7,000,000+, not registered, not reported). It showed:
   - no failures in the main rows;
   - in the corner, failures only with the run channel on, and a large run x fire-sale interaction.

   The rows are those of `equilibrium_v1` and were not chosen from this look. Persisting the full table
   (point 7) was decided because of it.

## Consequences

- At theta = 0 the AI player is exactly zero. With the AI-signal channel off, the AI player can only work
  through the credit draws.
- In rows without failures, clearing, fire sale and run are null by construction. The report says so.
- G159 is opened: the attribution holds default costs on and the AI-signal channel off. A row with
  `default_costs` as a sixth player, and the AI-signal channel once G83 is sourced, remain open.
