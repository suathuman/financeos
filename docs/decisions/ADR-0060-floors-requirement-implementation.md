# ADR-0060 Implementation of ADR-0057 (floors in both views) and ADR-0058 (requirement view): anchors, delta form, two measures, diagnostic rows
Date: 2026-10-07. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Written with the spec change (docs/01_SCIENCE_SPEC.md 2.2.5, 2.2.5a, 2.2.10, 2.2.11) and the tests, before any
engine run with these settings; the golden file of the unchanged engine (`tests/golden_pr27.py`, 2d3b9ac) was
committed and pushed alone first. Where ADR-0057 / ADR-0058 left a choice open, the choice below is the one that
keeps the main specification's loss path and theta = 0 exactly nested, and otherwise the data-faithful one. No
choice is made for its effect on P2 or on whether a hidden shortfall appears.

## Decision
1. **Bank-table fields** (`data.build`, from `irb_floor_2025.yaml` and `capital_requirements_2025.yaml`, both
   sha256 in the build inputs). Per IRB bank and model segment s in {mortgage, corporate}:
   `rwa_irb_<s>_prefloor` = IRB RWA of the book before the sectoral floor: the CR6 subtotal where the file gives
   one (CR6 is pre-floor by construction), else the CMS2 column a class row where the bank shows the floor outside
   the class rows (`cms2_class_rows_prefloor: true`, recorded per bank from the notes already in the file:
   Raiffeisen, note "class rows of column a are before the sectoral floor"; BCV, floor in row 18 "Autres");
   `rwa_sa_<s>` = CMS2 column b of the same rows. The model's corporate segment is F-IRB "other corporate" plus
   F-IRB specialised lending (the CR6 corporate EAD of `irb_coverage_2025.yaml`); supervisory slotting is not IRB
   for the channel (ADR-0053 pt 2), so BCV's corporate is "other corporate" only. Single cells `observed`, sums
   `derived`. `sectoral_floor_adj` = OV1 5a (`observed`); `rwa_pre_output_floor` = KM1 4a (`observed`);
   `rwa_sa_total` = KM1 4a + CMS2 total (d - c) (`derived`: RWA with the credit-risk part fully under SA-BIZ, the
   output-floor base; other risk types are unchanged between c and d); SA-only banks: `rwa_sa_total` = rwa
   (`derived`, the disclosure states SA-BIZ only) and the book fields missing; `output_floor_applied` = OV1 line
   26 (ZKB 0.725, Raiffeisen 0.80) and, for BCV, the p. 5 text recorded in `irb_coverage_2025.yaml` ("output
   floor 72.5% applied directly"; the OV1 line 26 cell was not copied because the PDF is not in the cloud
   container: G135). Requirement (ADR-0058 pt 1): `capital_requirement` (decimal) = the bank's full going-concern
   requirement where stated (BCV 14.0 text incl. the Pillar 2 add-on; ZKB 13.84 footnote, the table's 13.8 is
   the same number rounded; Raiffeisen 14.602; UBS CH 15.26), else KM1 12e with
   `capital_requirement_lower_bound` = true (bekb, bkb, lukb, migros, sgkb); PostFinance missing (counted as
   missing). `total_capital_ratio` (KM1 row 7 / going-concern capital) for the disclosed headroom (ADR-0058 pt 3).
2. **Cross-table checks (G133, first step)** in `data.build`, failing the build beyond 2 CHF mn (two rounded
   cells): (C1) CMS2 total a = OV1 lines 3 + 5 (`rwa_irb`) + supervisory slotting (CMS2 slotting row a, BCV) +
   OV1 5a; (C2) CMS2 c - a = d - b (the SA part is the same in both columns); (C3) where both CR6 and CMS2 class
   rows are given, the class differences CMS2 a - CR6 sum to OV1 5a (ZKB); (C4) the two books' pre-floor IRB RWA
   do not exceed the OV1 IRB lines (the remainder is other IRB classes, held fixed); (C5) KM1 row 4 =
   the total RWA of the verified extract for every sample bank. Reported, not failing: (R1) OV1 28 vs KM1 4 - 4a
   and the output-floor identity rwa = max(KM1 4a, f_OF rwa_sa_total); (R2) the theta = 0 reconciliation of pt 4.
   A full CR6 total is not in the file for every bank, so "CR6 RWA = OV1 IRB lines" is checked as C3 / C4.
3. **Delta form, regulatory measure (ADR-0057 pt 2).** Per sample bank and view v in {rep, true} the book changes
   D^v_s against the data: `reported_data`: D^rep = 0, D^true_s = EAD_s [RW_s(PD^true) - RW_s(PD^rep)];
   `reference_data`: D^v_s = EAD_s [RW_s(PD^v) - RW_s(PD^0)]. For a bank with book anchors (P_s = pre-floor IRB RWA,
   S_s = SA equivalent, X_0 = KM1 4a, A = `rwa_sa_total`):
       B_m(D) = max(max(P_m + D, 0), f_m S_m),   B_c(D) = max(P_c + D, 0),
       X(D) = X_0 + sum_s [B_s(D_s) - B_s(0)],   F(D) = max(X(D), f_OF A),
       RWA^v_reg = rwa + F(D^v) - F(0).
   So the reported view under `reported_data` is the data bit for bit (F(0) - F(0) = 0), theta = 0 nests exactly
   in both anchorings, and the floors decide how much of a book change reaches the requirement: a true mortgage
   increase passes only above f_m S_m (the ADR-0057 factor table), any total increase only above f_OF A. The
   book IRB RWA cannot be negative (the gap bound of ADR-0054 pt 5 at book level, flagged). The other IRB
   classes, the part of a floor adjustment sitting on corporate classes (ZKB, pt 4) and every SA line are held
   at the data. Banks without book anchors (SA banks in the `irb_source: all` row; random test states): one book
   anchored at rwa with the ADR-0054 total bound (-`rwa_irb`, all of rwa under `all`), no sectoral floor (no SA
   equivalent per book), the output floor only where A is known (SA banks: A = rwa, f_OF = `output_floor_default`
   0.725, CAO Art. 45a, because they apply none today; UBS CH `unknown`: A unknown, no floor).
4. **Theta = 0 reconciliation (ADR-0057 pt 2, reported, never hidden).** The engine never replaces the data by
   its reconstruction (pt 3), but `data.build` reports, per IRB bank, the model's floor adjustment max(0, f_m S_m -
   P_m) against OV1 5a and the rebuilt total max(KM1 4a - 5a + model adjustment, f_OF A) against rwa
   (`docs/reports/bank_reconciliation_2025.md` section 8). ADR-0057 expected agreement up to rounding and the
   non-Swiss mortgage share. Where the deviation is larger, it is a data fact about where the bank books its floor
   (e.g. ZKB spreads OV1 5a over mortgage, specialised and other corporate classes, CMS2 a - CR6) and is recorded
   as G134 with the numbers of the report; the main choice (floor at f_m x CMS2 b, ADR-0057 pt 2) is not
   recalibrated to the deviation.
5. **Economic measure (ADR-0057 pt 4).** RWA^v_econ = rwa + sum_s D^v_s with the ADR-0054 total bound: exactly
   the `pd_pilot_v1` definition (tested against the golden file: every `_econ` outcome equals the 2d3b9ac outcome
   of the same name, 1e-12). Outcome names: the existing names are the regulatory measure (main definition of RG,
   HS, TS^true, F_n_true, HF, detection lag, Req, group values); `<name>_econ` the economic diagnostic.
6. **Floor values.** `pd_bias.mortgage_floor` main 0.60 (CAO Art. 148e let. a, the value in force at 31.12.2025),
   rows 0.65 / 0.70 / 0.725, null = off; `pd_bias.output_floor` main `bank` (each bank's applied value, pt 1;
   banks without one: `output_floor_default`), a number = that value for every bank (row 0.725), null = off.
   Under `reported_data` a floor row holds the reported RWA at the data and changes only how much of a book change
   reaches the true requirement (pt 3): the rows measure the containment of the PD error, not the level effect
   of a higher floor on today's requirement (that effect is a data fact, reported in the reconciliation report).
   `pd_bias.sa_risk_weight` is removed: the SA equivalents come per bank and book from CMS2 (ADR-0057 pt 1).
7. **Requirement view (ADR-0058).** `pd_bias.requirement_view`: `total_requirement` (main; r_i from pt 1) or
   `minimum` (r_i = f_E for every bank: the Q-C row "requirement element off"). Diagnostic only: TS^v_req(t) =
   sum over banks with r_i of max(0, r_i RWA^v_i - NW_i(t)), v in {rep, true (regulatory)}, at t = 0 and T;
   HS_req; breach flags NW_i(t) <= r_i RWA^v_i; F_n_req_rep / F_n_req_true, hidden requirement breaches
   (true without a reported one, `DL_req_never_reported`), the summed lag; `n_req_missing`. And the early-warning
   count of ADR-0059 Q-C: `HB_min_undetected` = banks with a true breach of the 8% minimum and no reported breach
   of r_i at or before that step. The failure rule, the run trigger and every loss are unchanged.
8. **Capital response.** `constant_ratio` / `partial_ratio` use the regulatory reported RWA (the requirement
   the bank faces). With both floors null the regulatory and economic reported RWA differ only where a book
   bound binds; for banks without book anchors (pt 3) they are equal, so the reference rows with floors null
   reproduce the 2d3b9ac outputs (tested on the golden random states).
9. **ADR-0057 pt 5 qualified.** Per floored book, the regulatory true RWA never exceeds max(economic, reported)
   (max is monotone and 1-Lipschitz). At the bank total this holds when the books' changes do not have opposite
   signs; with D_m < 0 < D_c and a binding mortgage floor the floor removes the mortgage decrease and the
   regulatory true RWA can exceed both (bound: RWA^true_reg <= rwa + max(0, max(D_m, 0) + max(D_c, -P_c))). The
   `pd_pilot_v1` statement "no breach in either view, so none in the regulatory one" therefore did not follow
   at the total; `pd_pilot_v2` reports the regulatory view directly. Tested as property tests (book form; total
   form under same signs; the general bound).
10. **Diagnostic rows** (`experiments.pdpilot`): a variant marked `diagnostic_of: <variant>` may differ from its
    parent only in `pd_bias.mortgage_floor`, `output_floor`, `output_floor_default` and `requirement_view`, and
    the parent must be a main view (reported data, reported trigger, no capital response): then the loss path is
    the parent's by construction (the state is untouched) and the row's PD outcomes are computed from the
    parent's runs (`RunResult.pd_outcomes(views=...)`, breach flags from the recorded net-worth path). Tested:
    a diagnostic row equals the same row run in full, bit for bit. This pairs each Q-C row with the main
    specification run by run at no engine cost.
11. **Breach flags** are computed after the loop from the recorded post-clearing net worth (the same arrays and
    the same comparison as the in-loop flags of ADR-0054, which they replace); tested equal to the golden flags.

## Why
The delta form keeps every reported number at the data (ADR-0032 pt 1) while letting the floors act on the
change a PD error causes, which is what ADR-0057 asks; book anchors from the banks' own CMS2 / CR6 cells keep the
floor thresholds data-based; the economic measure keeps `pd_pilot_v1` comparable; diagnostic rows make the Q-C
containment rows exact pairs of the main specification.

## Consequences
- Gaps: G134 (where each IRB bank books its sectoral floor adjustment; the theta = 0 reconciliation deviations),
  G135 (BCV output floor applied: OV1 line 26 cell to copy locally). G127 SA part implemented; G130 implemented
  (postfinance still missing); G133 first step (checks C1-C5) done, module still open.
- Spec 2.2.5 / 2.2.5a / 2.2.10 / 2.2.11 / section 9 config keys changed with this ADR.
