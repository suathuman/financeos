# ADR-0058 Requirement view: each bank's disclosed going-concern requirement as a diagnostic threshold (G130)
Date: 2026-10-07. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Local session (no credit). Values from `data/external/banks/capital_requirements_2025.yaml` (page and cell per value;
spot-checked). Written before any engine run with it; the choice is made for realism (the threshold banks and FINMA
act on), not for its effect, and it changes no failure, run or loss.

## Context
The failure rule and the PD channel's hidden shortfall use the 8% minimum (ADR-0051 pt 1). Banks and the
supervisor act earlier: a bank below its capital target faces restrictions and FINMA action well before 8% (the
targets of CAO Annex 8 for categories 3-5; the going-concern requirement for systemically important banks). In
`pd_pilot_v1` nothing came near 8%, so Q1 had no threshold at which a hidden gap would matter.

## Observed (31.12.2025, % of RWA)
Total requirement: bcv 13.0 (KM1 12e; 14.0 incl. a 1.0 FINMA Pillar 2 add-on stated in the text, p. 5), bekb 13.46,
bkb 13.1, lukb 13.21, migros 13.73, sgkb 13.3 (KM1 12e); raiffeisen 14.602, zkb 13.84, ubs_ch 15.26 (going-concern
tables); postfinance null (its systemic-relevance disclosure is a separate document not in the repo). Total capital
ratios (KM1 row 7 / going-concern capital): 18.1 to 28.10.

## Decision
1. **Threshold.** `requirement_view: total_requirement`: r_i = the bank's total going-concern requirement as the bank
   states it in full (including a stated Pillar 2 add-on, so bcv 14.0); where only KM1 12e is available it is used
   and labelled a lower bound (add-ons may sit outside 12e, as at bcv). Missing (postfinance): the row is not computed
   for that bank and the bank is counted as missing (it is SA only, so the PD channel does not move its RWA).
2. **Use: diagnostic only.** TS^v_req(t) = max(0, r_i RWA^v_i(t) - NW_i(t)) and the breach / detection-lag counts at
   r_i, both views (reported, regulatory true per ADR-0057). The failure rule (8%), the run trigger and every loss stay
   as they are; the main specification's outcomes are unchanged.
3. **Capital proxy caveat.** NW is model net worth (book equity), not regulatory total capital (ADR-0038 pt 6); the
   distance r_i to NW / RWA is therefore read as approximate. Reported next to it: each bank's disclosed total capital
   ratio minus r_i (the disclosed headroom), as a data fact.
4. **Stated in advance.** With the floors of ADR-0057 in both views, the regulatory true RWA moves through the
   corporate IRB books only; a breach of r_i that the reported view misses needs a true corporate requirement increase
   larger than the bank's headroom. Expected: rare at theta <= 0.2 in the base combined scenario; more likely in the
   stress rows. Whatever the result, it is reported with this statement.

## Consequences
- G130 data part done (9 of 10 banks; postfinance open). Implementation (cloud, with ADR-0057): load the file in
  `data.build` (`capital_requirement`, status observed, `lower_bound` flag), outcomes TS_req / breaches / lag per view.
