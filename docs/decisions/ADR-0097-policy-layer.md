# ADR-0097: Policy layer in the engine (adoption cap, fallback book split, override alias; add-on and reference portfolio deferred)

- Status: accepted (Claude, 2026-12-21; reversible by Suat)
- Spec: `docs/01_SCIENCE_SPEC.md` new section 2.3 "Policy layer"; RQ3 / P3 (section 9). Code: `credit.decisions`
  (cap and book split), `financeos.experiments.policies` (run command).
- Build plan M4: "Policies: adoption cap, fallback model, reference portfolio, capital add-on, override".

## Context

The config schema has five policy types whose parameters were placeholders "until M4 defines them in the spec"
(`config.schema`, `experiments/configs/policies.yaml`). No engine code reads `ModelConfig.policy`. Spec 2.2 gives
the concentration add-on its meaning (a buffer: requirement coverage and `constant_ratio` equity, never the
failure rule). The engine has a static book (spec 2.1): the t = 0 approvals are the books and no loan is
originated over the horizon, so a policy that acts on later lending has nothing to act on. P3 (spec 9) is defined
inside the P2 region; `equilibrium_v1` found no such region in the rows run so far (EXT = 0 by identity). These
choices move results, so they are fixed here before any policy run.

## Decision

1. **Where a policy acts.** Every implemented policy acts on t = 0 book quality through the credit layer (spec
   2.1): who adopts, and which model scores which part of an adopter's book. No policy adds, removes or reorders a
   random draw (ADR-0033 pt 4). `policy: none` takes the unchanged code path (a branch, not zero weights) and is
   bit-identical to the engine before this ADR; every policy run is paired with `none` on the same draws.
2. **Adoption cap** (`adoption_cap`, `max_provider_share` c in (0, 1]). Measured like PC (8.2): the share of
   sample-bank t = 0 total assets scored by one provider. Adopters are taken in the row's adoption order and spread
   round robin over the G providers as before. Adoption stops at the first adopter whose provider would then
   exceed c: that bank and every later one stay in-house (the longest prefix of the adoption order within the
   cap; no bank outside the row's adopters is added). Prefix, not skip-and-continue: with skipping, a lower cap
   can exclude a large bank and fill up with small ones while a higher cap keeps it, so the levels would change
   who adopts, not only how much (checked on the pd_pilot_v3 sample: cap 0.25 then picked other banks than cap
   0.5). With the prefix rule the adopter sets are nested in c, so the levels are a dose. Consequence, stated in
   the report: a cap below the largest sample bank's asset share means nobody adopts under by-size order (in
   `policies_v1` cap 0.25 realises no adoption). [ASSUMPTION] the cap
   is applied to the row's assignment: banks do not re-optimise (no equilibrium under the cap here). The realised
   adopter count and asset share are reported next to the nominal alpha. Neutral: c = 1. With
   `assignment: profile` the cap applies to the named adopters in by-size order (the profile's provider order).
   Test oracle: a capped run equals the `profile` run with the adopters the cap selects, bit for bit.
3. **Fallback as a book split** (`fallback_model`, `crosscheck_share` s in [0, 1]). Each adopter scores a share s
   of each segment book with its in-house model (sigma_H, the bank's own draw Btilde_is, the draw it would use as
   an in-house bank) and 1 - s with the shared model; each part follows the rank rule on its own, so
   LR_is = (1 - s) LR(M_s, b_A; sigma_A) + s LR(M_s, Btilde_is; sigma_H). It is a within-bank book split, not the
   fallback capacity or cross-check of Sahoo & Sahoo (ADR-0009 pt 3): a two-model approval rule (approve only
   when both models approve, or switch on disagreement) has no closed form in this layer (G161), so
   `disagreement_threshold` must be 0 and any other value is refused in `CreditShock.check_run`. Neutral: s = 0;
   at s = 1 every adopter is an in-house bank, bit for bit equal to alpha = 0 (tested). [ASSUMPTION, G160] reusing
   Btilde makes the two parts of one bank correlated (sqrt(1 - rho_A)); across banks the in-house parts are
   independent either way, so the reuse only raises within-bank loss variance and, if anything, understates the
   split's benefit. PC and the technology profile stay those of the assignment (the split is reported as s, not
   folded into PC); the AI-signal reading keeps the shared technology (the channel is off in every row here).
4. **Human override** (`human_override`, `share` h): a share h of each adopter's decisions taken by an
   underwriter with in-house error scale sigma_H, independent of the shared model's common error. In this layer
   that is the book split of point 3 with s = h; implemented as that alias, tested identical, and not reported as
   a separate policy until a human-error scale has a source (G162).
5. **Concentration add-on, deferred to its own ADR and PR.** Its semantics are fixed (spec 2.2) and it is the
   policy with a non-identity outcome (requirement coverage CR, `constant_ratio` equity), but it lives in the
   PD-bias channel: it needs the PD-bias rows of `pd_pilot_v3`, a change of the coverage outcome code and its own
   invariant tests (2.2.11: add-on 0 bit for bit). That is a separate change of a different module; it follows
   this one directly (build plan item stays open for it).
6. **Reference portfolio, not implemented.** Supervisory detection after `detection_lag_steps` can act only on
   decisions after detection; with the static book there are none (G88). A config with it is refused in
   `CreditShock.check_run` naming G163. Dropping it from the plan is Suat's call; it is on his decision list.
7. **Outcomes per policy level**, paired with `none` (same seeds and networks): change in E[L_sys], in ES_0.95
   of L_sys (spec 7 Tail, the mean of the worst 5% of seeds: 10 seeds of 200, steadier than VaR_0.99, which
   rests on two), E[F_n]; costs: accuracy cost = change in E[direct credit loss], credit-supply cost = change in
   E[dCredit]; the realised adopter count and asset share. 95% paired percentile bootstrap over seeds per
   network, band over networks (8.1). Counting rule for the report: a level "reduces" (or "raises") E[L_sys]
   when the CI is entirely below (above) zero on at least 80% of networks (spec 9 share rule); otherwise the
   report gives only the counts. Exploratory; never a P3 decision.
8. **First run `policies_v1`** (exploratory, new seed block `policies_v1`, 200 seeds, the pilot band, network seed
   1,000,000; model = the `equilibrium_v1` / `shapley_v1` base, PD-bias and AI-signal off, default costs on).
   Rows fixed before the run, not searched: main and stress corner at theta 0.2, alpha 1, providers 1. Levels
   (unsourced sweeps, G164): cap c in {0.25, 0.5, 0.75}; book split s in {0.1, 0.25, 0.5}.
   **What this run can and cannot say.** P3 is not tested: these rows have no P2 region. The committed tables
   already sign the result: W falls with adoption (`equilibrium_v1` planner.csv, W(0) - W(1) per network and
   seed half: CHF 953.7..999.1 mn main, CHF 7,828.2..13,311.8 mn corner) and removing the shared part of the
   errors moves L_sys little (`shapley_v1` coalitions.csv, all on minus all on without rho_A, per network:
   CHF 33.2 mn main, CHF -17.4..355.1 mn corner). Figures computed from those files per network, never across
   band ends. Expected before the run: both policies raise
   E[L_sys] in both rows, by an amount the run measures with its accuracy and credit cost. The report says "P3 not
   tested; this measures what the policies cost where there is no wedge". Rows where W can rise are a post hoc
   follow-up, labelled as chosen after `equilibrium_v1`.

## Post-run note (2026-12-22, after `policies_v1`)

- Pt 7 gives the change in ES_0.95 a 95% paired percentile bootstrap. With 200 seeds ES_0.95 rests on 10 tail
  seeds, so the report and the demo present it as a descriptive difference, not as a test; the CI columns stay in
  the tables for completeness. A tail statistic with a test that holds at this seed count needs its own ADR.
- dCredit is a decimal share of new-lending capacity (spec 7), not CHF mn; the report label was corrected and
  re-rendered with unchanged values (`docs/results/policies_v1/CAVEATS.md`).

## Consequences

- RQ3 gets a first measured answer in the rows run so far: the price of each policy where no wedge exists.
- G160 (Btilde reuse), G161 (two-model approval rule), G162 (human-error scale), G163 (reference portfolio under a
  static book), G164 (policy levels unsourced) opened.
- `api.simulate(policy=...)` keeps refusing until the run exists, then accepts the implemented types.
- Build plan: the policies item lists each policy's status; it stays open for the add-on.
