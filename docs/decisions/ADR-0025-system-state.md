# ADR-0025 System state: balance-sheet mapping from the bank table and the network
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` section 4.1. Code: `financeos.engine.state`.

## Context
The engine needs one balance sheet per node that (i) reproduces every reported line of the bank table
(03 section 7) and the interbank split of ADR-0018/0021/0022, (ii) separates what can be paid out at par
(liquidity buffer), what is sold at fire-sale prices and what is illiquid, and (iii) gives Eisenberg-Noe
clearing its inputs (external assets net of senior liabilities, p_bar with EXT). The table has no
asset-class composition of securities, no HQLA for rest nodes and no deposit split (G49, G50).

## Decision
1. **Immutable state.** `SystemState` is a frozen dataclass with read-only float arrays (copies of the
   inputs); updates return a new state (`SystemState.replace`). No RNG anywhere in the state, fire-sale,
   liquidity or failure modules, so equal inputs give bit-identical outputs.
2. **Buffer = HQLA at par.** Sample banks: reported HQLA (Pillar 3 LIQ1, after haircuts). Rest nodes:
   liquid assets (cash + central-bank sight deposits, a Level-1 component) [ASSUMPTION: no HQLA source for
   rest nodes]. Cash of a sample bank above its reported HQLA is not in the buffer (it stays in other
   assets at book): it is treated as not available (reserve requirements, encumbrance, or the LIQ1 average
   differing from the year-end balance) [ASSUMPTION, conservative for liquidity]. The buffer is paid out
   at par and not price-impacted (Level-1/Level-2 assets after haircuts).
3. **Marketable non-HQLA securities = holdings.** securities - clip(HQLA - liquid assets, 0, securities)
   (sample banks; the HQLA beyond cash is assumed held in securities, any excess beyond securities comes out
   of other assets) and securities (rest nodes). One common asset class in the main build ("securities"),
   because no per-bank composition is published [ASSUMPTION, G64]; the modules work with K classes.
   Units at t = 0 are CHF mn at price 1.
4. **Residual lines by identity.** other_assets and other_liabilities are residuals, so book equity at t = 0
   equals reported equity for every node and every marginals method, and nothing reported changes. Under
   `debtor_exact` the reclassified claims come out of other_assets (ADR-0021 point 4); under
   `proportional` the deleted borrowing becomes other liabilities (robustness row only). Negative residuals
   are kept and listed by `residual_flags`, never clipped (03 section 7.2 rule). A value of magnitude at
   most 1e-9 x the largest balance sheet counts as zero for sign checks only (float noise of the rest-node
   subtraction, e.g. ROS-G25); it is not changed.
5. **Seniority.** Deposits and other liabilities are senior to interbank and EXT obligations in clearing
   [ASSUMPTION, as in ADR-0024 point 4]; e_i = non-network assets - deposits - other liabilities.
6. **RWA fixed** over the horizon [ASSUMPTION; only matters for f_E > 0 and the run trigger].
7. **LCR data.** `lcr_outflow` = HQLA / LCR (the reported 30-day stressed net outflow) for sample banks;
   used for the LCR proxy diagnostic (buffer / lcr_outflow equals the reported LCR at t = 0).
8. **Inputs checked, not repaired.** Labels of table and marginals must agree; X must be non-negative with
   zero diagonal and reproduce the marginals (rtol 1e-9); a missing value in a needed field is an error.

## Why
Point 4 keeps Hard Rule 1 and 03 ("reconcile, never change reported lines"). Point 2 uses the regulatory
measure the user asked for (HQLA, LCR) where it exists and the most conservative published proxy where it
does not. One asset class is the minimum that needs no invented composition; more classes need data.

## Consequences
`docs/reports/system_state_2025.md` (`scripts/system_state_report.py`) shows the t = 0 state per node
(anonymous labels), the HQLA/liquid-assets differences and residual flags. G64 (asset classes), G69 (HQLA
vs cash timing/scope) opened; G50 partly closed by ADR-0028.
