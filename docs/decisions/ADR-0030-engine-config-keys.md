# ADR-0030 Config keys for the engine parameters: required, nullable, refused when a channel needs them
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` section 12. Code: `financeos.config.schema`, `financeos.engine.run.EngineParams`.
Extends ADR-0011.

## Context
ADR-0026..0028 made fire-sale impact and depth, the run threshold and outflow share and the deadweight cost
rate required inputs with no defaults and no sourced values (assumptions.yml: null; G64, G65, G67).
`engine.run` reads its parameters from the config, so the config needs these keys. ADR-0011 forbids hidden
defaults. The loader treated `X | None` fields as optional alternatives that may be omitted.

## Decision
1. **New keys.** `firesale.impact` (theta >= 0, dimensionless) and `firesale.depth` (> 0, CHF mn), one value
   for every asset class (the main build has one class, ADR-0025 point 3); new section `deposit_run` with
   `capital_threshold` (tau_run on NW / RWA, finite) and `outflow_share` (omega in [0, 1] per step);
   `failure.deadweight_cost_rate` (c_dw in [0, 1]); `time.convergence_tol` (>= 0, numerical, ADR-0029
   point 7). The section is named `deposit_run`, not `run`, so the bare grid key `run` keeps resolving to
   `channels.run`.
2. **Required but nullable.** The five parameter keys may be `null`, but must be written: a dataclass lists
   them in `_required_nullable`, and the loader reports them as missing when omitted. `null` means "no
   sourced value", never "use a default".
3. **base.yaml** gets the keys with `null` (the values in assumptions.yml, G64, G65, G67) and
   `convergence_tol: 0.0` (exact fixed point; a numerical setting, not an economic parameter). A test pins
   the nulls to assumptions.yml. No number is added.
4. **Refusal in `engine.run`** (`EngineParams.from_config`, `EngineConfigError`): a switched-on channel whose
   parameter is null (firesale -> impact, depth; run -> capital_threshold, outflow_share; default_costs ->
   deadweight_cost_rate); `channels.housing` or `channels.ai_signal` on (M3); `contagion: debtrank` (a
   robustness variant, never stacked on Eisenberg-Noe, ADR-0002; it needs its own loop); `price_impact_form:
   linear` (only the spec 5.2 exponential form is implemented); `regulatory_minimum` (G66). The message
   names the gap. A switched-off channel ignores its parameters, which may stay null.
5. **Ablation.** Every channel switch (`clearing`, `firesale`, `run`, `default_costs`) is read separately, so
   any on/off combination of the implemented channels runs (tested on all 16).
6. **Maximum rounds** is `time.steps` (ADR-0029 point 4); no new key.

## Why
Point 2 is the only reading of ADR-0011 under which a missing key cannot silently become "no value". Point 4
makes the refusal explicit at the place that needs the value, so loading and grid expansion of every repo
config still work (configs are valid descriptions even when the engine cannot run them yet).

## Consequences
Configs that omit the new keys fail to load (none in the repo: all extend base.yaml). Until G64, G65 and G67
have sourced sweep ranges, an engine run needs those channels off or explicit values in a test or sweep
config marked as such.

Follow-up 2026-10-04: `channels.ai_signal` is no longer refused as such; with ADR-0035 pt 10 the channel is
refused while an `ai_signal` value is null (G83, G84) or the shock input has no technology, and the
public-signal run link while `deposit_run.signal_threshold` is null (G85). Same pattern as point 2.
