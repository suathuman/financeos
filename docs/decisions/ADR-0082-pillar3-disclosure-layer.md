# ADR-0082 Pillar 3 disclosure layer (G133): one loader for the table readings and automatic cross-table checks
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8; scope: ADR-0059 pt 3).
Suat can reverse any point. Local session (no credit); local block ADR-0080+ (ADR-0081 is reserved for the switch of
the 20 staged banks into the sample). Engineering only: no engine number, run or result changes.

## Context
The Pillar 3 readings sit in four YAML files written by hand-checked extraction (`irb_coverage_2025.yaml`,
`irb_floor_2025.yaml`, `capital_requirements_2025.yaml`, `staging/capital_requirements_2025_additions.yaml`). Each
cell is page-checked, but nothing checks that the tables agree with each other, and units differ (CHF 1000 / CHF mn,
percent). G43 adds 20 banks and G132 a second jurisdiction; both need the same reading checked the same way.

## Decision
1. **Module `financeos.data.pillar3`.** Loads the requirement files into one record per bank (KM1 rows 4, 4a, 7,
   12a-12e, stated FINMA category; amounts in CHF mn, ratios as decimals, as in `bank_extracts`), the IRB coverage
   (OV1 total). Read-only; `data.build` is not changed here (the cloud
   session wires ADR-0057 / ADR-0058 into it and may later call this loader).
2. **Checks** (each returns bank, check, left side, right side, pass; tolerance: one unit of the printed rounding,
   0.01 percentage points for ratios, CHF 1.5 mn for amounts printed in CHF mn):
   - `km1_target_sum`: 12e = 8% + 12a + 12b (the total target is the 8% minimum plus the Annex 8 buffer plus the
     countercyclical buffers, as KM1 row 12e's label states); and 12c <= 12d <= 12e.
   - `category_from_12a`: the 12a values of banks that state their FINMA category define a map 12a -> category in
     code from the data (no category table typed in); the check fails if one 12a value maps to two stated
     categories or a stated category disagrees with the map. Banks without a stated category get the inferred one,
     labelled `inferred`.
   - `rwa_km1_ov1`: KM1 row 4 = OV1 total (irb coverage) = the bank extract's `rwa`, where each is present.
   - The CMS2 / OV1 identities of the IRB banks are not repeated here: `data.floors` checks them in the build (C1-C5,
     ADR-0060 pt 2, merged with PR #30 while this ADR was open); this module adds KM1 for sample and staged banks.
3. **Report.** `scripts/pillar3_checks.py` prints every check; the test suite runs all checks on the committed files
   (no PDFs needed, so they run in CI) and fails on any failed check. A failing check is fixed by re-reading the
   page, never by changing a tolerance.
4. **Stated in advance:** on the committed data every check is expected to pass (the first local survey found
   12e - 12a - 12b = 8.00 at all 26 banks with KM1 12a-12e); a failure is reported in STATUS, not suppressed.

## Consequences
- G133 partly closed (module and checks for KM1 and OV1 totals, next to `data.floors` C1-C5 for CMS2; going-concern tables of SIBs and CR6 later).
- The FINMA category of banks that do not state it becomes an inferred, labelled value (used by the switch ADR-0081).
