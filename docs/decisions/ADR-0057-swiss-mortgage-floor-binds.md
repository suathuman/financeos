# ADR-0057 The Swiss sectoral mortgage floor binds at all three IRB banks: SA-equivalent RWA from CMS2, floors in both views
Date: 2026-10-07. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Local session (no credit), after the review of PR #26. Every value below is copied from the banks' Pillar 3
disclosures (`data/external/banks/irb_floor_2025.yaml`, page per cell) or from the CAO; ratios are computed from those
cells. Written before any engine run with these settings; no pilot output informed the choices (the `pd_pilot_v1`
result, no breach in any run, does not depend on them, pt 5). Amends ADR-0054 pt 4; narrows G127.

## Context
ADR-0054 pt 4 applies no floor under the main anchoring (`reported_data`): the reported RWA are the data and already
contain the floors. The true view had no floor ("the truth has no floor"). G127 left the SA-BIZ risk weights null, to
be read from the CAO annexes (LTV-band weights, which would need each book's LTV distribution). Each IRB bank's
Pillar 3 report, however, discloses the SA-BIZ recalculation of its IRB books (table CMS2) and the sectoral floor
adjustment (OV1 line 5a), so the SA equivalent per book is observed directly.

## Observed (31.12.2025)
| | ZKB | Raiffeisen | BCV |
| --- | --- | --- | --- |
| OV1 5a sectoral floor adjustment, CHF mn | 10,153 | 28,516 | 1,685 |
| mortgage RWA under IRB before the floor, CHF mn | 11,006 (CR6) | 24,411 (CMS2 a) | 1,885 (CMS2 a) |
| mortgage RWA recalculated under SA-BIZ (CMS2 b) | 25,992 | 75,622 | 7,270 |
| IRB / SA, mortgages | 0.4234 | 0.3228 | 0.2593 |
| IRB / SA, other corporate F-IRB (before floor) | 0.5446 (CR6 7,613 / 13,980) | 0.6617 (6,066 / 9,167) | 0.5260 (2,217 / 4,215) |
Bank names appear here only as the data source of a regulatory fact (published disclosures), not as a risk statement.
CAO Art. 77 para 2: IRB RWA of mortgage-backed exposures in Switzerland at least 72.5% of SA-BIZ; Art. 148e: 60% from
1.1.2025, 65% from 2026, 70% in 2027. Consistency: ZKB's floored mortgage RWA (CMS2 a 15,702) is 0.604 of SA, the 2025
phase-in value; Raiffeisen's floored total exceeds 60% (it applies an 80% output floor voluntarily, OV1 line 26).
**The sectoral floor binds at all three IRB banks.** A bank's IRB mortgage risk weight would have to rise by a factor
1.417 / 1.859 / 2.314 (ZKB / Raiffeisen / BCV) at 60%, 1.712 / 2.246 / 2.796 at 72.5%, before the floor stops binding.
Because the IRB risk weight is concave in PD, the PD factor needed is larger still.

## Decision
1. **Data.** `irb_floor_2025.yaml` holds the CMS2 and OV1 cells; SA-equivalent RWA per book = CMS2 column b (closes
   the SA-weight part of G127 for the three IRB banks; the CAO annex LTV bands are no longer needed for them).
2. **Floors in both views (amends ADR-0054 pt 4).** The requirement that a supervisor and a bank face is floored
   whatever the PD: RWA^v_mort = max(IRB^v_mort, f_m SA_mort) for v in {reported, true}; the output floor likewise at
   the total. The IRB part of each view is anchored at the bank's pre-floor IRB RWA of the book (CR6 / CMS2 a before
   5a), the floor at CMS2 b. Under `reported_data` and theta = 0 this reproduces the reported RWA up to the data's own
   rounding and the share of non-Swiss mortgages (both recorded by a reconciliation check in the implementation).
3. **Floor value.** Main: the value in force at the data's reporting date, f_m = 0.60 (Art. 148e let. a), because the
   reported RWA were computed with it; rows 0.65, 0.70 and 0.725 (final). The output floor at the bank's applied value
   (OV1 line 26: 72.5% / 80% / BCV's value to be copied in the implementation) with 0.725 as a row.
4. **Two true-view measures.** `regulatory` (floored, pt 2): the main definition of RG, HS, TS^true and the detection
   lag. `economic` (unfloored, as in `pd_pilot_v1`): kept as a diagnostic row and labelled as such, so the pilot's
   numbers stay comparable.
5. **`pd_pilot_v1` reading.** Its RG / HS were computed unfloored (economic). The stated result (no breach in either
   view in any run) is unchanged by pt 2. Where the floor binds in the data (reported mortgage RWA = floor F), the
   economic true RWA is F + Delta with Delta = IRB_true - IRB_rep, the regulatory one max(IRB_rep + Delta, F); for
   Delta > 0 the regulatory value is at most F + Delta (since IRB_rep <= F), for Delta <= 0 it equals F, the reported
   value. So the regulatory true RWA never exceeds max(economic, reported), neither of which breached; the main loss
   path is untouched. Its RG magnitudes (mean -0.98% to -0.32% of RWA, p99 up to 2'346.5 CHF mn at theta 0.2)
   are economic, not regulatory: with the floor binding, the mortgage part of the regulatory gap is 0 unless a true
   mortgage risk weight exceeds the floor (pt 6).
6. **Stated in advance for the next run with pt 2:** the regulatory RG from mortgages is exactly 0 in every run in
   which the true IRB mortgage RWA of a bank stays below f_m SA_mort (factor table above), so the regulatory channel runs
   through the corporate books (no sectoral floor, IRB / SA 0.53-0.66) and the output floor at the total; the
   regulatory RG is therefore expected to be well below the economic RG of `pd_pilot_v1`.
7. **Implementation** (cloud, with G130): `data.build` reads `irb_floor_2025.yaml` into the bank table
   (`rwa_irb_<s>_prefloor`, `rwa_sa_<s>`, `sectoral_floor_adj`, status observed / derived), `credit.pdbias` floors per
   pt 2-3, outcomes carry both measures, tests: theta = 0 reproduces the data, floors are a no-op in both views when
   not binding, the factor table above is reproduced from the data.

## Why
The requirement that hides or reveals a shortfall is the regulatory one, and the Swiss rule floors it; measuring it
unfloored attributed to a shared PD model a requirement change that the floor removes. The SA equivalent comes from
the banks' own disclosure of the same books, which is better evidence than a pool-level LTV assumption. A floor is a
policy lever (Q3): the data show it already binds, which is an answer to Q3 that needs no engine run (the floor
neutralises the mortgage part of the capital channel of a shared PD model at these banks, at the 2025 calibration).

## Consequences
- G127: SA-weight part closed for the three IRB banks (per-bank provision basis and Behn Table V still open).
- G128 partly explained: the data's `rwa_irb` (OV1 3 + 5) is pre-floor, the 5a adjustment sits on top.
- STATUS Opportunities 15 gets its first data answer; `docs/PARAMETER_SOURCES.md` section 8 gets the CMS2 row.
