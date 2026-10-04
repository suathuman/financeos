# ADR-0029 `engine.run`: deterministic loop, order within a step, stop rule, outputs, network band
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 4.2, 6.1 and 7. Code: `financeos.engine.run`. Config keys: ADR-0030.
Nesting test: ADR-0031.

## Context
Spec 6 lists the order of one run (losses -> housing -> AI reactions -> deposit flows -> fire sale ->
clearing -> failure checks, "for t = 1..T until convergence") but leaves open: how the run trigger gets a
net worth before this step's clearing (ADR-0027 says "NW from the latest clearing"), when the funding shock
is applied (ADR-0027 point 2), what a failed bank does afterwards (spec 4.2), what the public distress
signal is (5.4), when the loop stops, and what a run returns. The AI channel and the credit layer are M3,
so the shock enters as direct credit losses for now.

## Decision
1. **Signature.** `run(config, state, network, shock, seed, *, data_hashes=None) -> RunResult`. `config` is
   one `ModelConfig` (a grid cell); `state` a t = 0 `SystemState` (bookkeeping zero, no failure flag);
   `network` one reconstructed network X (X[i, j] = i lends to j, the reconstruction convention) that must
   reproduce the state's network marginals (rtol 1e-9 of the largest balance sheet), be non-negative and
   have a zero diagonal; it replaces the state's network (so one state serves every band network; balance
   sheets do not change). The number of sample banks must equal `n_banks`, and rest nodes must be present
   iff `include_rest_of_system` (a manifest that says 25 banks for a run on 10 would be false).
2. **Shock input.** A protocol `ShockInput` with `last_step` and `credit_losses(t, state, rng) ->
   (mortgage, corporate)` in CHF mn per node. M2 implementation `DirectLossShock(mortgage_loss,
   corporate_loss)`: arrays of shape (n,) (all at step 1) or (S, n) (row s at step s + 1). M3's credit layer
   implements the same protocol (draws through `rng`). The funding shock is fixed by the shock type
   (ADR-0011 point 6): `liquidity` and `combined` -> `funding_drop` x customer deposits for every node at
   step 1 (ADR-0027 point 2); `rate` and `housing` -> credit losses only (their magnitudes `size_bp`,
   `housing_drop` enter through the credit layer in M3 and are only recorded here); a `liquidity` shock with
   non-zero credit losses is an error.
3. **Order within step t** (one pass): (a) book the step's credit losses; (b) clearing as valuation, giving
   the run trigger NW after this step's losses (no state change); (c) deposit flows = funding shock (t = 1)
   + runs (sample banks with NW / RWA < tau_run lose omega x deposits), capped at deposits; (d) buffer ->
   fire-sale round on the remaining need -> unmet need (ADR-0027 waterfall); (e) clearing after the
   mark-to-market; (f) failure checks (solvency on NW from (e), liquidity on this step's unmet need vs its
   outflow), absorbing; deadweight costs for first-time failures (ADR-0028). This is spec 6's order with
   one added valuation pass; housing and AI reactions slot in after (a) in M3. With T = 1 it is the
   test-only `one_step` of PR #11 (tested equal).
4. **One pass per step, no within-step rounds.** A bank pushed below tau_run by this step's fire sale is
   run on in the next step: one step (weekly, `time.steps`) is the reaction lag [ASSUMPTION]. "Maximum
   number of rounds" = T = `time.steps`; no second cap (two keys for one clock could disagree). Within-step
   rounds would add amplification inside the horizon and need a rule for repeated runs per step that no
   source gives.
5. **Failed banks.** No resolution action is modelled: a failed bank keeps clearing (pro-rata payments) and
   stays subject to the same deposit and fire-sale rules; the lending stop comes with the credit layer (M3).
   A resolution rule that freezes the balance sheet was rejected: then a slightly larger shock that fails a
   bank one step earlier would stop its fire sales and could lower L_sys, and it needs an unsourced
   behavioural rule (G72).
6. **Public distress signal.** Not set in this version (no node is flagged); runs come only from the
   capital trigger. No sourced definition exists; the common signal of spec 5.5 arrives with the AI-signal
   channel (M3, G71). This is the less amplifying choice.
7. **Stop rule.** After step t the loop stops if t >= `last_step`, no bank failed for the first time, and
   the step's credit losses + outflows <= `time.convergence_tol` x max t = 0 total assets. With tolerance 0
   (base.yaml) that is an exact fixed point: nothing changed in step t, so every later step repeats it and
   the outputs equal those of a run to T (tested). Otherwise the loop runs to T; reaching T is not an error
   (`stationary = False`, e.g. a persistent run drains deposits geometrically and never stops exactly).
8. **Outputs (spec 7).** `RunResult`: L_sys components (shareholders of banks / rest nodes, EXT, senior
   creditors, deadweight) relative to the t = 0 clearing of the input state in the same clearing mode, direct
   credit losses, mark-to-market losses, F_n, F_a (t = 0 assets of failed banks / of all sample banks),
   failures by trigger and step, TTF, LiqShort and unmet need per step, price path, final payments and net
   worth, clearing shortfall, `ros_insolvent`, steps run, `stationary`, per-step records (channel
   bookkeeping for attribution), the final state and a manifest. Never collapsed to one number. dCredit (needs
   lending) and Tail (over seeds x networks) are not run outputs. Monotonicity: direct losses are monotone in
   the shock; with one step L_sys, failures and prices are monotone, and over several steps with fire sales
   and runs off L_sys and failures are monotone (all tested). Over several steps with fire sales on,
   monotonicity of L_sys is not guaranteed by construction: units sold earlier escape later price falls and
   that loss falls on outside buyers (two sales of Q/2 book less mark-to-market loss than one sale of Q;
   tested on the fire-sale module), so a larger shock that makes a bank sell earlier could lower measured
   mark-to-market losses. No proof and no counterexample in the engine yet: G74. It is a property of the
   mark-to-market accounting, not a bug.
9. **Determinism and seed.** No global RNG. `np.random.default_rng(seed)` is created per run and handed to
   the shock input (unused by `DirectLossShock`, so in M2 outputs do not depend on the seed; tested). Same
   inputs -> bit-identical outputs (tested on every array).
10. **Manifest.** `git` (short hash, `-dirty` if src/scripts/data changed; `financeos.provenance`), the
   config as a mapping, the seed, the engine parameters, sha256 of the state arrays, the network and the shock
   arrays, and caller-supplied data hashes (bank-table digest, snapshot). No runtime in `RunResult` (it would
   break bit-identity); the experiment CLI (M3) adds runtime when it writes `results/<run_id>/manifest.json`.
11. **Network band.** `band_for_config(config, assets, liabilities, seed)` returns the networks of
   `band_networks` the config's `network.method` asks for (ensemble: maxent, ACvP, greedy and `draws`
   ensemble draws; a single method: that benchmark only). `run_band(config, state, networks, shock, seed)`
   runs each and returns, per scalar outcome, min and max over the band with the network names at the ends
   and every single result. No network is preferred and none is averaged in silently (spec 03 section 5.4,
   docs/05 section 4).

## Why
Point 3 keeps the spec order and gives the run trigger the information it needs without changing state.
Points 4-6 choose the option with no new parameter and the least amplification that a referee can check,
except where that would break a sanity property (point 5). Point 7 makes early stopping exact by default.

## Consequences
`engine.run` refuses `base.yaml` as is (fire-sale, run and deadweight channels on with null parameters,
housing and AI-signal channels on, n_banks 25 vs 10 sample banks): G64, G65, G67, G73. Gaps opened: G71
(public distress signal), G72 (resolution regime), G73 (base config vs data), G74 (multi-step L_sys
monotonicity).

Follow-up 2026-10-04 (M3 `engine.aisignal`): point 3's slot after (a) now holds the AI-signal reactions (step
(a'), ADR-0035 pt 7); point 6 is decided by ADR-0036 (the public distress signal is the public stress index;
runs stay capital-triggered in the main specification, the link is a robustness row; G71 closed); point 8's
dCredit is defined by ADR-0037 (G81 closed). With both channels off the loop is unchanged (tested bit for bit).
