# ADR-0086 pd_pilot_v3: the PD pilot on the 30-bank sample, with the corporate-floor and book-equity Q-C rows
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Local session (no credit). Written and committed with `experiments/configs/pd_pilot_v3.yaml` and its seed block
before the run. One timing run (main row, theta 0.2, 40 seeds of the pd_pilot_v2 block, written to a scratch
directory) measured throughput only; its outcomes were not read. Exploratory: never a P2 decision.

## Context
`pd_pilot_v2` (10 banks) found: the sectoral floor removes 70-84% of the expected upward requirement gap in the
base and nothing in the stress corner; no hidden 8% or r_i breach in the base; an r_i breach in both views at one
bank that was a book-equity artefact (G136). Since then: 20 more banks (ADR-0080, ADR-0081, rest nodes by scope
ADR-0083), the requirement view on regulatory capital (ADR-0084) and a corporate-floor row (ADR-0085). The SNB
expects losses below the minima at "a few smaller banks" (FSR 2026, pp. 41-42); the 10-bank sample could not show
small banks.

## Decision
1. **Model:** base.yaml main specification on `bank_sample: 2025_v2` (n_banks 30); every other setting, row and
   stress value as in `pd_pilot_v2` (ADR-0061 pts 2-4), so v2 and v3 differ by the sample, the rest-node basis and
   the requirement numerator only. The stress values (ADR-0038 pt 14) are kept as they were calibrated; they are
   market-level parameters, not sample sums.
2. **Rows:** the v2 grid (main, off_check, trigger_true, reference rows, systematic shift, irb_all, stress_q9999,
   stress_corner, stress_corner_true) and the v2 diagnostic rows per parent.
3. **New diagnostic rows** (exact pairs with their parent): `qc_corporate_floor` (ADR-0085, the corporate book
   floored at the data where identified) and `qc_req_book_equity` (the v2 numerator).
4. **Seeds:** 100 per cell from block pd_pilot_v3 (4,200,000); network band and bootstrap as v2, bootstrap seed
   4,290,000 (outside every block, G129).
5. **Report:** `experiments.pdreport` (extended for the two rows and the run's sample); group values below 3 banks
   suppressed (G52); no bank named (Hard Rule 6); the 20 new banks appear only in aggregates.
6. **Stated in advance** (read against the raw arrays, reported whatever the result):
   1. Main = channel off for every loss outcome, bit for bit; theta = 0 hides nothing.
   2. The 20 new banks are on the standardised approach, so the PD channel does not move their RWA: their HS and
      hidden r_i breaches are 0 in every row except `irb_all`. The regulatory upward gap comes from the same three
      IRB banks as in v2; its CHF level is of the same order as in v2 (network and rest nodes differ).
   3. With the regulatory-capital numerator no bank is below its r_i at the data, so TS_req at t = 0 is 0 in the
      main row; `qc_req_book_equity` shows the v2-type artefact (positive TS_req at t = 0).
   4. Base (main, q0.9999): no true 8% or r_i breach that the reported view misses.
   5. `qc_corporate_floor` removes a positive share of the expected upward gap where the corporate change is
      upward, bounded by ZKB's share of that gap (the only bank with an identified corporate adjustment).
   6. Stress corner: failures, if any, appear among the 30 banks through credit and liquidity losses, not through
      hidden PD gaps; small banks are reported only as a group of at least 3.

## Consequences
- Results go to `docs/results/pd_pilot_v3/` with manifest; STATUS reads them against pt 6.
- Run locally (about 715 engine runs per second on 8 workers, so about 1.5 h for a v2-sized grid): no cloud
  credit is needed for the run; the cloud budget goes to the writing session.
