# ADR-0098: Concentration capital add-on in the PD-bias channel

- Status: accepted (Claude, 2026-12-22; reversible by Suat)
- Spec: `docs/01_SCIENCE_SPEC.md` 2.2 "Policy levers" and 2.2.10 (requirement coverage), 2.3 "Concentration
  add-on". Code: `credit.pdbias` (`capital_views`), `engine.run` (requirement coverage).
- Build plan M4: "Policies: ... capital add-on ..." (deferred to its own ADR by ADR-0097 pt 5).

## Context

Spec 2.2 already fixes what the add-on means: adopter i carries a CET1 buffer addon_i = c x PC, with c =
`cet1_addon_per_hhi` and PC the provider concentration of 8.2; in-house banks carry none. It is a buffer, not a
minimum: it enters the requirement coverage CR (2.2.10) and the ex-ante equity of the capital-response rows, and
it never enters the failure rule. What spec 2.2 leaves open, and what can move results, is fixed here before any
run: which PC, which RWA the buffer applies to, how the `partial_ratio` row treats it, and what is refused.

## Decision

1. **PC of the run's own assignment.** PC = HHI of model sources over the sample banks, asset-weighted at t = 0
   (spec 8.2, ADR-0042 pt 2: each provider's adopters pooled, each in-house bank its own source), computed from
   the run's realised technology assignment (`CreditRealization.provider`). The add-on is therefore set after
   adoption and does not feed back into it (banks do not re-optimise against the add-on [ASSUMPTION], as for the
   cap in ADR-0097 pt 2). Units: decimal of RWA (0.01 = one percentage point of CET1).
   PC does not vanish without sharing: each in-house bank is its own source (8.2), so even a lone adopter
   carries c x PC > 0. On the 2025 sample (asset shares, by-size adoption path) PC is 0.126 with one adopter,
   0.378 with 4, 0.549 with 8 and 1.0 with all 30 (computed from the committed bank overview; reproduced by
   `tests/test_concentration_addon.py::test_pc_along_the_by_size_path_on_the_2025_sample`). The
   spec fixes c x PC; this property is labelled here, not changed: the add-on prices concentration of the
   whole sample, not the adopters' sharing alone.
2. **Base of the buffer: the reported regulatory RWA after the floors**, RWA^rep_i (the supervisor sets the
   add-on on what it sees). Buffer amount B_i = addon_i x RWA^rep_i, CHF mn. The economic-measure coverage
   (`Req_uncovered_econ`) applies the same addon_i to the economic reported RWA, so both measures use one
   add-on rate. Scope: every adopter carries the buffer (SA adopters included), while `Req_uncovered` counts
   IRB banks only, so an SA adopter's buffer moves equity in the response rows but no coverage term.
3. **Requirement coverage.** Req^pol_i = (f_E + addon_i) RWA^rep_i, so the uncovered requirement is
   sum_i max(0, f_E RWA^true_i - Req^pol_i) over sample banks with IRB coverage (the `Req_uncovered` outcome, both
   measures). The add-on can only lower it.
4. **Equity, capital-response rows only.** With `capital_response` `constant_ratio` (k = 1) or `partial_ratio`
   (k = `pd_bias.partial_ratio`) the bank raises k x B_i of equity at t = 0 on top of the existing response,
   moved from other liabilities exactly as that response is (total assets and every asset line unchanged,
   spec 2.2 [ASSUMPTION]). Same speed k for both parts: one adjustment rule, not two. Under `capital_response:
   none` (main) the add-on changes no balance sheet: only the coverage diagnostic moves, so every loss outcome
   is bit for bit the no-add-on run (tested). Bound: if k x B_i plus the existing response exceeds the other
   liabilities of a bank carrying an add-on, there is nothing to swap and the run is refused
   (`EngineConfigError`), never clipped. The bound applies only to banks with addon_i > 0: the no-add-on response
   is unchanged by this ADR (its own missing bound is G167; no case on the 2025 sample).
5. **Never a failure or run input.** The solvency rule stays f_E on net worth and the run trigger stays as in
   5.4; the requirement view (2.2.5a) keeps the bank's own r_i (the add-on is not added to it, so the
   requirement-view diagnostics are those of the no-add-on run except through equity) [ASSUMPTION].
6. **Refusals.** The add-on needs the PD-bias channel with the `capital` use on (it lives in the capital views);
   a config with `concentration_addon` and the channel or the use off is refused before any run, as is a
   negative c (schema). c = 0 is neutral bit for bit.
7. **Invariants (tests).** c = 0 equals no policy bit for bit; alpha = 0 gives addon 0 for every bank; under the
   main view every 2.1 / 6 outcome equals the no-add-on run for any c; `Req_uncovered` is non-increasing in c;
   with a capital-response row and the amplification channels and default costs off, L_sys = sum of direct
   credit losses still holds. Alpha-neutrality with identical technologies (ADR-0007) holds only with the
   add-on at 0: for c > 0 adopters carry a buffer that in-house banks do not, so alpha moves the coverage and
   the response-row equity by design (spec 2.2.11 states this).
8. **Run.** Not part of this ADR. A run of the add-on needs its own config, labelled exploratory, with c levels
   as unsourced sweeps (gap register G166) and the capital-response rows of `pd_pilot_v3`; it is fixed in a
   follow-up ADR before it runs. In the response rows the buffer is equity swapped from other liabilities at no
   cost (no funding cost, no lending cut), so fewer failures there follow by construction; a run cannot call
   that a benefit of the add-on without a cost side, and its report must say so.

## Consequences

- The last unimplemented policy type except the reference portfolio (refused, G163) is now implemented.
- The add-on is a diagnostic under the main specification; its effect on losses exists only in the
  capital-response rows, which are reference-anchored rows of the PD-bias channel. That limits what a run can
  say, and the report must state it.
- G166 (new): no source for `cet1_addon_per_hhi`; levels are sweeps until a supervisory reference is found.
