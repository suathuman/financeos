# ADR-0054 PD-bias channel: implementation decisions (data wiring, draw timing, triggers, floors, gap bound, outcomes, suppression)
Date: 2026-10-06. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Implements spec 2.2 (ADR-0052 as amended by ADR-0053). Written with the code and before any pilot run with the
channel; no engine run with a P2 gap or a pilot cell informed any point. Where the design left a choice open, the
choice below is the one that keeps the main specification and theta = 0 exactly nested, and otherwise the less
amplifying or the data-preserving one.

## Decision
1. **Data.** `data.build` reads `data/external/banks/irb_coverage_<year>.yaml` (sha256 in the inputs). Every sample
   bank needs an approach in {irb, sa_only, unknown}; each stated total RWA must equal the verified extract (else
   the build fails). Bank-table fields: `irb_approach`; `irb_share_<s>` = clip(CR6 IRB EAD / book, 0, 1) with status
   `derived` (irb), 0 `derived` (sa_only: stated in the disclosure), 0 `assumption` (unknown -> standardised,
   ADR-0052 pt 9); `rwa_irb` `observed` / 0 `derived` / missing; `provision_basis` = `incurred`, status
   `assumption`, for every bank until the provisioning notes are read (G127). Rest nodes: missing. Two corporate
   shares are clipped to 1 because CR6 corporate EAD (incl. specialised lending and converted off-balance items)
   exceeds the on-balance corporate proxy book (`docs/reports/bank_reconciliation_2025.md` section 7); recorded
   with the raw ratios, never rescaled. `credit.pdbias.IRBCoverage.from_table` carries the fields to the engine;
   `engine.run(..., irb=...)` refuses the channel without it.
2. **Draw timing.** With the channel on, `engine.run` calls the shock input's `credit_losses(1, ...)` before the
   t = 0 clearing (the capital response changes t = 0 equity) and uses those losses in step 1. It is the first use
   of the same generator on the same state (no failure flag, same books), so the 2.1 draws, the lending record and
   every loss are those of the channel-off run; the level draws come from SeedSequence(seed, spawn_key=(2,)).
3. **Triggers.** The trigger view's RWA replaces `SystemState.rwa` of the sample banks, which only the failure
   check and the run trigger read. In the main specification (reported_data, reported trigger, no capital
   response) the state is not touched at all, so the run executes exactly the operations of the channel-off run.
   The other view is a diagnostic: breach flags NW_i(t) <= f_E RWA^v_i after each step's clearing, both views.
4. **Floors.** Under `reported_data` the reported RWA is the data, which contain the floors binding at the
   reporting date (ADR-0053 pt 3), so no floor is applied again (applying it would alter a reported number).
   Under `reference_data` the mortgage floor acts on the mortgage risk weight (max(RW, f_m sa_m)) of both the
   reported and the reference PD, the output floor on the reported total (max(RWA^rep, f_OF RWA^SA)); the truth
   has no floor and is measured against the unfloored reference, so theta = 0 nests exactly. With a floor set and
   an SA weight null the engine refuses (G127). **Consequence:** rows with `reference_data` run with both floors
   null and are labelled "floors not applied (SA weights G127)": a floor can only limit a fall of the reported
   RWA, so these rows are upper bounds of the capital released by a lower model RWA.
5. **Gap bound (G128).** Risk weights are >= 0, so neither view's IRB RWA can be negative: each gap is bounded
   below by minus the IRB part of the reported RWA (`rwa_irb`; all of RWA under `irb_source: all`). The bound is a
   physical constraint, an exact no-op when a gap is 0 (theta = 0 nesting kept), flagged per run (`n_gap_bound`).
   Check before any run (base.yaml, theta 0.2, b = 0 and 200,000 draws of (b, y), `credit.pdbias` only): the
   pool-PD IRB RWA of the three IRB banks is 0.6-1.2 times their reported `rwa_irb`, and the unbounded true RWA
   would be <= 0 with probability 2.5e-4 per run for one bank at sigma_H, 0 at sigma_A. G128 records that the
   pool-PD risk weight is not reconciled to each bank's reported IRB RWA. A true-view trigger with a non-positive
   RWA after the bound is refused (`n_rwa_true_nonpos` counts it in the diagnostics).
6. **Outcome definitions** (`RunResult.pd_outcomes`, spec 2.2.10). F_n_true / F_a_true: sample banks that failed
   in the run (any reason) or breached the true minimum at some step, so HF = F_n_true - F_n >= 0 (spec: "true
   flags conditional on the reported path"; liquidity failures count in both). Detection lag as three counts per
   run (true breaches, true breaches never breached in the reported view, summed lag over the others), so a cell
   aggregates them as ratios of sums and no run carries a NaN. Requirement coverage as two sums (Req_true,
   Req_uncovered; CR = 1 - Req_uncovered / Req_true). TS^v at t = 0 uses the t = 0 clearing's net worth (after a
   capital response). PG: the true PIT default rate is the 2.1 loss law / LGD (one code path, ADR-0052 pt 13) and
   the reported one a second path, so at theta = 0 PG is 0 to rounding, not bit for bit (with every bank
   `incurred` it is exactly 0 today). Group values RG_A / RG_H, HS_A / HS_H with the IRB-bank counts behind them.
7. **Suppression (G52).** `metrics.outcomes.suppressed_outcomes`: an aggregate over IRB banks (system, adopters,
   in-house) is suppressed in a committed table when some run of the cell has 1 or 2 banks behind it; F_a_true
   when some run has 1 or 2 true-view failures (the ADR-0045 pt 10 rule).
8. **Not implemented here.** The `concentration_addon` policy (add-on = 0; `engine.run` does not read the policy
   section, build-plan task "Policies"), the limits use (refused, G122), lifetime provisions (G125).
9. **Systematic shift.** (1 - g_sys) multiplies every sample bank's reported PD and the reference PD of
   `reference_data` (the data contain the under-reporting); only IRB-covered banks' RWA move.
10. **base.yaml `channels.pd_bias: true`** (ADR-0052 pt 16: on once G118 / G120 are closed). The main specification
    changes no existing outcome (tested), so archived results stay valid; every run of the channel needs the
    bank table's coverage, which `metrics.outcomes.run_cell` and the experiment runner pass.

## Tests (ADR-0052 pt 13)
`tests/test_credit_pdbias.py` (closed forms vs Gauss-Hermite and direct quadrature, theta = 0 bit identity,
monotonicity, Basel II Annex 5 golden risk weights, PD floor, draw stream), `tests/test_engine_pdbias.py` (channel
off and main specification on vs the golden file written before any engine change, `tests/golden_pr25.py`;
main on = off bit for bit; theta = 0 nests every anchor x trigger x response row; ADR-0007 (a), (b) for every new
outcome; `irb_source: none`; capital rows incl. the L_sys identity; RG monotone in a common level shift; gap
bound; refusals; the 2025 state), `tests/test_outcomes.py` (columns, ADR-0007 pairs give zero contrasts,
suppression), `tests/test_data_build.py` (coverage fields), `tests/test_config.py` (keys pinned to
assumptions.yml).

## Consequences
- Gap G128 opened (pool-PD IRB RWA vs reported IRB RWA). G117 implemented; G121, G122, G127 unchanged.

## Observed in `pd_pilot_v1` (appended after the run; no point above changed)
The gap bound of pt 5 binds more often than the non-positive-RWA probability checked before the run (that check was
for total RWA <= 0, a weaker condition than true IRB RWA < 0): in `pd_pilot_v1` it bound in 48 of 2,700 bank x
seed-cells at theta 0.2 under `reported_data` (main and trigger_true rows), never at theta <= 0.037 and never in the
reference rows; RWA^true <= 0 never occurred (report check 4). This is the pool-PD vs reported IRB RWA mismatch of
G128 showing in the tail of the level draw; the bound acts on the downward side only (true below reported), so it
cannot create a hidden shortfall.
