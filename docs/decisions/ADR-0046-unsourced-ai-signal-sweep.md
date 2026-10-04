# ADR-0046 Unsourced tau_AI sweep for the AI-signal channel (labelled pilot variant, G83)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Config: `experiments/configs/pilot_ai_unsourced.yaml`. Related: ADR-0035 (channel), ADR-0039 pts 6-10 (kappa,
k_cut, s_sell sourced; tau_AI stays null), ADR-0045 (pilot). **Written before any run with the channel on and
these values**; no value was chosen by looking at a public stress index path of the 2025 state.

## Context
tau_AI (`ai_signal.reaction_threshold`) is the level of a bank's reading of the public stress index S (price
drawdown of the t = 0 securities portfolio, ADR-0035 pt 1) above which it reacts. No published de-risking trigger
on a drawdown exists (ADR-0039 pt 9), so `engine.run` refuses the channel with tau_AI null. ADR-0039 asks for a
labelled sweep for any run with the channel on.

## Decision
1. **Values: tau_AI in {0.001, 0.01, 0.1}**, one per decade of drawdown (0.1%, 1%, 10% of the t = 0 portfolio
   value), labelled `unsourced` in every output row, table and figure. Reason: with no source there is no central
   value to defend; a decade grid states the order of magnitude only, spans "reacts to almost any visible stress"
   to "reacts only to a large fall", and avoids a value that looks calibrated. No result is averaged over the
   three values, and none is picked as "the" AI result.
2. **Everything else sourced or off.** kappa, k_cut, s_sell at their ADR-0039 base values (s_sell = 0: no
   AI-driven selling; the 0.05 / 0.10 rows of ADR-0039 pt 8 are not run in the pilot); runs not linked to the
   public signal (s_run null, G85); all other keys as in the main pilot.
3. **Smaller grid.** rho_A {0, 0.5, 1}, alpha {0, 0.5, 1}, gain {0.1, 0.3}, all four shock types, theta {0, 0.2},
   beta_spread 0.1 (base), tau_AI {0.001, 0.01, 0.1}: 432 cells, the same pilot seeds and network seed as the main
   pilot (paired with its cells at the same coordinates). Role `exploratory`: no primary-cell candidate comes from
   this run.
4. **Stated in advance.** S > 0 needs a price fall, i.e. a fire sale; with s_sell = 0 the only sellers are banks
   meeting liquidity needs. Where a scenario has no fire sale, S stays 0 and nobody reacts at any tau_AI, so the
   variant equals the main pilot there. Where banks react, the channel cuts lending capacity (dCredit) and, through
   the origination rate, the house-price index by at most eta x o per step (ADR-0039 pt 5).

## Why
The channel is part of the mechanism (spec 5.5) and H4, so the pilot should show what it does; doing so with an
unsourced number is only acceptable if the number is visibly a sweep and kept out of the main results.

## Consequences
G83 stays open (no source). The variant's outputs live in their own run directory with the label in every row.
