# ADR-0092: Research API `financeos.api` (run_scenario, equilibrium)

- Status: accepted (Claude, 2026-12-20; reversible by Suat)
- Context: docs/06 section 5 and docs/02 (`api`) specify `financeos.api.run_scenario(shock, rho, alpha, policy,
  seed, network="ensemble") -> dict` and `equilibrium(...)` with MkDocs documentation. The demo explorer
  (ADR-0091) had its own engine wrapper.

## Decision

1. **One wrapper.** `financeos.api` builds the scenario config (base `pd_pilot_v3.yaml`, PD-bias channel off,
   severity multiplies both macro loadings), runs `engine.run.run` per seed and network and returns plain JSON
   types. `financeos.showcase.live` now calls it; the demo's per-seed outputs were checked identical before
   and after (12 scenarios x 6 seeds).
2. **Exploratory only.** Seeds must lie inside one registered `exploratory` block (`check_seeds`, ADR-0045
   pt 4); the default is `demo_live`. No API call can produce a confirmatory result or touch seeds a
   confirmatory run may use. Every output carries the exploratory label.
3. **Networks.** `ensemble` (default, as specified) runs every network of the reporting band built by
   `band_for_config` with the base config's `experiment.network_seed`; outcomes are given per network and as a
   min / max range with the networks at the ends, never averaged (ADR-0041). `maximum_entropy` uses the
   state's own maximum-entropy network (the demo's), equal to the band's maxent member to solver tolerance
   (relative 1e-8, tested).
4. **Aggregates only and the re-identification rule.** No per-bank output (Hard Rule 6). If any run of a
   network has 0 < failed banks < 3, deadweight, direct loss, components and amplification are `null` for it
   (ADR-0045 pt 10, as ADR-0091 pt 4).
5. **Policies refused.** `policy` must be `None` (`NotImplementedError` otherwise) until the policy layer
   (docs/06 section 2) exists; nothing pretends to apply a policy.
6. **Theory.** `equilibrium` solves one cell of the two-bank model with the `base` block of
   `experiments/configs/theory/two_bank.yaml` and named overrides (unknown names refused); it matches the
   theory-lab panel cell (tested).
7. **Docs.** MkDocs site (`make docs`, strict) with a quickstart whose code block is executed by a test.

## Consequences

- Scripts and notebooks get the engine without the experiment CLI; results still come only from registered
  experiment configs and the CLI (`results/<run_id>/manifest.json`).
- `pip install financeos` (build plan M6) is still open.
