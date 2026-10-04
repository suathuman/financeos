# ADR-0044 Funding-shock size: from observed deposit outflows to a weekly share (G114)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Evidence: `docs/PARAMETER_SOURCES.md` section 2 (every input below is CHECKED there). Derived numbers:
`scripts/calibrate_parameters.py`, pinned by `tests/test_parameter_mapping.py`. Pattern: ADR-0038.
Written after `pilot_v1` (which used the unsourced 0.20, ADR-0048 pt 5) and before any run with the new value;
the choice follows the ADR-0038 rule (least amplifying sourced value as base) and does not use any pilot gap.

## Context
`shock.funding_drop` f is the share of customer deposits that leaves every node at step 1 of a `liquidity` or
`combined` scenario (spec 5.4, ADR-0027 pt 2). The value 0.20 was an assumption without a source; in `pilot_v1`
it decided every failure (G114). The model has no central-bank liquidity facility, so f acts on the HQLA buffer
and fire sales only.

## Decision
1. **Base f = 0.0625** (0.06251448845): the Credit Suisse outflow of October 2022, the only Swiss deposit run with
   a published amount and base. FINMA (2023): about CHF 92bn in October (p. 63) on client deposits of about CHF
   370bn at end Q3 2022 (p. 34), r = 92 / 370 = 24.86% in 31 days. Converted to one weekly step at a constant
   rate, as the run-off rates of ADR-0038 pt 5: f = 1 - (1 - r)^(7/31). FINMA notes that the October outflow
   roughly matched the LCR-modelled 30-day outflow (CHF 91bn), so the base is also the LCR stress calibration
   that one observed Swiss run matched.
2. **Why the least amplifying form.** The October outflow was front-loaded ("a large part being withdrawn in
   October", p. 34), so a constant rate understates the first week. It is still the base because (a) the shock
   hits **every** node at once, while the Credit Suisse run hit one bank whose Swiss outflow (24% in Q4 2022)
   was the lowest of its regions (p. 63); a system-wide run at the rate of the most-run Swiss bank is already a
   severe scenario; and (b) ADR-0038 sets the base at the least amplifying sourced value where sources differ.
3. **Rows** (each a sweep value, labelled with its source):
   - 0.0750: Credit Suisse, 13-15 March 2023: CHF 1.6bn + 2.7bn + 13.2bn = 17.5bn in three days (FINMA p. 36) on
     customer deposits of CHF 233,235m at end 2022 (1Q23 release); three days counted as the week, a lower
     bound for that week.
   - 0.2311: SVB, 9 March 2023: "over $40 billion" in one day (Fed review, PDF p. 18) on total deposits of USD
     173,109m at end 2022 (10-K); one day counted as the week. A US bank with concentrated, uninsured,
     networked depositors: an extreme row, not a Swiss calibration.
   The former value 0.20 is dropped (no source). The DFPI figure of USD 42bn is not used (UNVERIFIED).
4. **Consequence stated in advance.** At f = 0.0625 every sample bank's buffer exceeds the step-1 outflow in the
   2025 state (the lowest buffer / customer-deposit ratio of any node with deposits is about 0.15, more than
   twice 0.0625; checked locally, no bank named), so the liquidity
   failure of `pilot_v1` does not occur at the base; liquidity failures can come only from later runs or from
   the 0.2311 row. This follows from the sources, not from a choice about P2.
5. **Pilot outputs already run with 0.20** (`pilot_v1`, `pilot_v1_ai_unsourced`, and `pilot_v2` if it was
   started before this ADR) keep their label "funding_drop unsourced (G114)"; the stress-tier selection of
   ADR-0048 pt 3 is re-run with f = 0.0625 before the freeze if `pilot_v2` used 0.20 (it is alpha = 0 only and
   cheap, it can run locally).

## Why
One checked Swiss episode with a stated amount and base, one stated conversion (the one ADR-0038 already uses),
the more severe episodes as rows. A hostile referee can recompute every number from the two cited pages.

## Consequences
- `assumptions.yml` and `base.yaml`: `funding_drop` 0.0625144884 with the source in the comment; the rows go to
  `experiments/configs/robustness.yaml` with the M4 task.
- Gaps: G114 closed (sourced with mapping). G42 now covers only the rate and housing magnitudes.
