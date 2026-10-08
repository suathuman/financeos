# ADR-0085 Corporate sectoral-floor row (G134): the disclosed floor adjustment on corporate classes as a Q-C row
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Local session (no credit). Written with the spec change (2.2.5) and tests, before any run with it. The main
specification is unchanged; the row brackets the floor's containment, it is not chosen for an outcome.

## Context
`sectoral_floor_scope_2025.yaml` (G134 reading, 82 page-checked fragments): ZKB's OV1 5a (10,153) is booked over its
classes, CMS2 a - CR6 = 4,696 mortgage + 4,298 specialised + 1,159 other corporate (sums exactly); Raiffeisen and
BCV book the whole adjustment in CMS2 row 18 with no split. The model floors only the retail mortgage book, so at
ZKB a corporate PD error reaches the regulatory requirement although part of the corporate book sits at its floor:
`pd_pilot_v2`'s regulatory corporate pass-through is an upper bound there. For Raiffeisen, 0.70 x CMS2 b - a of the
mortgage class (28,524) is within 8 of OV1 5a (28,516), while 0.60 leaves 7,554: the data are consistent with an
all-mortgage floor at an effective 70% as well as with 7,554 on corporate classes, and attributing 7,554 to the
corporate book would put its floored RWA at 1.11 x its SA-BIZ value. The split is not identified.

## Decision
1. **Field `corporate_floor_adj`** (bank table): CMS2 a - CR6 summed over other corporate and specialised lending
   where both are disclosed per class (ZKB: 5,457, `derived`); else missing (Raiffeisen, BCV: not identified).
2. **Not identified = no corporate floor** in the row as well, because the floor's level is unknown and nothing in
   the data supports one; this makes the row a lower bound of the floor's corporate containment at those banks.
3. **Row `pd_bias.corporate_floor: data`** (main `none`): where a_c > 0, B_c(D) = max(max(P_c + D, 0), P_c + a_c),
   so the floor binds at the data and absorbs the first a_c of an increase; a decrease does not reach the
   requirement. Treating the whole class as floored at its post-floor level overstates how much of the class the
   floor covers (it covers the Swiss mortgage-backed part only), so at ZKB the row is an upper bound. Main and row
   bracket the corporate containment. Allowed as a diagnostic row (exact pair with the main runs).
4. The main specification, `pd_pilot_v2` and every loss are unchanged (row off = previous form, tested).

## Consequences
- G134 stays open for the Raiffeisen / BCV split (needs per-class floor disclosure or the banks' SA base of the Swiss
  mortgage-backed corporate positions); the ZKB part and the row are done.
- `pd_pilot_v3` includes the row as a Q-C diagnostic.
