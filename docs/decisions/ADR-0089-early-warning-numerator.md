# ADR-0089 Correction: the early-warning count compares both thresholds on one numerator; pd_pilot_v3 re-run
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Amends ADR-0084 pt 4. A definition error found by a check stated in advance, not a choice made for a result.

## What happened
ADR-0084 moved the requirement view to regulatory capital K = NW + (KREG - E) but kept the 8% part of
`HB_min_undetected` on book NW. The first `pd_pilot_v3` run (git 3f180b2, 4,512,600 runs) failed ADR-0086 pt 6.1
/ the report's check 2: `HB_min_undetected` was non-zero at theta = 0 in 18 cells of each `stress_q9999` row and
of `stress_corner__qc_req_minimum`. At theta = 0 the views coincide, so a non-zero count can only come from the two
numerators: a bank whose K exceeds NW by more than r_i - 8% of RWA breaches 8% on NW while staying above r_i on K.
Every other outcome of that run, all losses, failures and every pre-stated check except this one, were as stated.

## Decision
1. `HB_min_undetected` counts banks with a true 8% breach measured on K (the same numerator as the reported r_i
   breach); with `book_equity` the offset is 0, which is the `pd_pilot_v2` definition. The failure rule (8% on NW),
   `DL_*` and `F_n_true` are unchanged.
2. Test: at theta = 0 under q0.9999 stress on the 30-bank state, `HB_min_undetected` = 0 for both numerators while
   true 8% breaches occur (fails on the old definition, passes on the new).
3. `pd_pilot_v3` is re-run unchanged in design, config and seeds (ADR-0086) on the corrected code; the first run's
   raw arrays are kept outside the repo (results/pd_pilot_v3_run1) and its failed check is recorded here and in
   STATUS. The design statements of ADR-0086 are read against the re-run.
