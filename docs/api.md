# Research API

`financeos.api` is a thin wrapper over the engine and the theory model (docs/06 section 5, ADR-0092).
Every call is **exploratory, never a result of the study**. Outputs are plain JSON types; money in CHF mn.
rho_A and theta are latent mechanism parameters, not measurements of Swiss banks.

Install: `pip install "git+https://github.com/suathuman/financeos"` (or work in a clone). With the dependency
versions of `uv.lock` an installed run gives the same numbers as a clone, bit for bit (checked in CI). With other
numpy/scipy/pandas versions the numbers agree to about 1e-11 relative (ADR-0094). `provenance.mode` says which
one ran, with `package_version` and, in a clone,
`code_tree` (the git tree id of `src/financeos`). The wheel is not on PyPI.

## `run_scenario`

```python
api.run_scenario(shock="combined", rho=0.8, alpha=0.7, policy=None, seed=9_100_000, network="ensemble",
                 *, severity=1.0, accuracy_gain=0.3, theta=0.2, n_seeds=20, per_seed=False) -> dict
```

Runs the full systemic engine (interbank clearing, fire sales, deposit runs, housing feedback) on the
committed 30-bank 2025 state, base model `experiments/configs/pd_pilot_v3.yaml` with the PD-bias channel off.

| Argument | Meaning |
| --- | --- |
| `shock` | `combined`, `rate` or `housing`; sizes from the base config |
| `rho` | error correlation among adopters rho_A, in [0, 1] (latent) |
| `alpha` | share of banks (by size) on the shared model, in [0, 1] |
| `policy` | must be `None`: the policy layer (docs/06 section 2) is not built yet |
| `seed`, `n_seeds` | seeds `seed .. seed + n_seeds - 1`; they must lie inside one registered `exploratory` block of `experiments/seed_registry.yaml`, otherwise `SeedRegistryError` |
| `network` | `ensemble` (the reporting band: `maxent`, `acvp`, `greedy` (minimum density) and the ensemble draws `draw_*`, seed `experiment.network_seed`) or `maximum_entropy` (one network, as in the demo) |
| `severity` | multiplier of both macro loadings of the credit segments; 1 = base calibration |
| `accuracy_gain` | sigma_H - sigma_A |
| `theta` | model-level error share (latent) |
| `per_seed` | also return the per-seed aggregate rows |

Output keys: `label`, `units`, `inputs`, `seeds` (start, count, registry block), `network`, `per_network`
(per network: `L_sys_mean`, `L_sys_sd`, `L_sys_p95`, `L_sys_max`, `failed_banks_mean`,
`failed_solvency_mean`, `failed_liquidity_mean`, `share_runs_with_failure`, `direct_credit_loss_mean`,
`amplification`, `components`, `suppressed`, optional `runs`), `range` (min / max over networks and the
networks at the ends, `null` when the band is flat: a band is reported, never replaced by a central value),
`band_degenerate`, `suppressed`, `provenance`
(base config path and sha256, seed registry, git tree id of `src/financeos`).

**No per-bank output** (Hard Rule 6). **Re-identification rule** (ADR-0045 pt 10): if any run of a network
has between one and two failed banks, the deadweight cost, the direct loss, the loss components and the
amplification are returned as `null` for that network; L_sys and failure counts stay.

## `equilibrium`

```python
api.equilibrium(accuracy_gain=0.05, rho_A=1.0, **overrides) -> dict
```

Solves the two-bank adoption game and the planner problem for one cell (spec section 2.1). Parameters
default to the `base` block of `experiments/configs/theory/two_bank.yaml`; `overrides` may replace any of
them (for example `convexity`, `n_borrowers`, `failure_cost`); unknown names are refused. Returns
`equilibria` (adoption shares of the pure Nash equilibria), `alpha_star` (social optimum), `welfare`
(W at alpha 0, 0.5, 1), `ext` (welfare loss of the private equilibrium), `in_p2`, `in_volatility_region`
and the full `parameters`.

## Lower-level helpers

`model_config(...)` (validated `ModelConfig` of a scenario), `system_state()` (the committed state),
`per_seed_runs(config, network, seeds)` (re-identification rule applied) and `suppress(runs)` are public for scripts that need the per-seed
table; the demo explorer (`financeos.showcase.live`) is built on them.
