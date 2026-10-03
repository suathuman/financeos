# ADR-0011 Configuration contract (loader semantics, no hidden defaults)
Status: ACCEPTED 2026-10-03 (decided by Claude under Suat's delegation, CLAUDE.md section 8). Closes G35.

Context. Every later module reads experiment configs. Silent defaults, typos accepted as new keys, or an
ambiguous grid key would change results without a trace, which breaks Hard Rule 2 (every number from a
recorded config).

Decision.
1. `extends` chains are resolved recursively; mappings deep-merge, lists and scalars replace; cycles,
   missing parents and duplicate YAML keys are errors.
2. The typed schema (frozen dataclasses, `financeos.config.schema`) has **no default values**. `base.yaml`
   states every parameter; a test pins its shock sizes, horizon, fire-sale form and solvency threshold to
   `assumptions.yml`. The sections `contagion`, `failure`, `firesale`, `time` were added to `base.yaml` for
   this reason (values copied from `assumptions.yml` and spec sections 4-5; no new numbers).
3. Unknown keys, missing keys, wrong types (bool is not an int; strings are not numbers) and values outside
   the domain constraints of spec section 12 are errors.
4. `sigma_A > 0` strictly (so `accuracy_gain < sigma_H`): a zero error scale makes rho_A meaningless and is
   outside the assumption ranges. Conservative: it rejects a degenerate corner instead of simulating it.
5. Grid keys: dotted paths, or bare names resolving to a top-level field or a unique nested scalar field.
   Cells = Cartesian product in file order, last key fastest; every cell validated as a full config.
6. Shock magnitudes: `size_bp` (rate), `housing_drop`, `funding_drop` are all required in every config, even
   when the active `type` does not use them. This keeps a grid over `shock.type` well defined; which
   magnitudes a type uses is fixed in the engine (M2), not in the loader.

Consequences. Configs that relied on unstated defaults (none existed) now fail loudly. Changing a default
means editing `base.yaml` and `assumptions.yml` together, visible in the diff. Not result-moving by itself.
