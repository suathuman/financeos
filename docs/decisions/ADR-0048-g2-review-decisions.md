# ADR-0048 Decisions after the pilot (G99, G110, G111, G112, G114)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Inputs: `docs/results/pilot_v1/report.md`, `docs/results/g99_size_v1/report.md` (ADR-0045..0047, PR #20).
No choice below uses a pilot gap W(1) - W(alpha): the G99 choice uses null-size runs only, and the primary-cell rule
of pt 3 uses runs at alpha = 0 only, where no bank adopts and no gap exists.

## Context
The pilot (`pilot_v1`) found no failure that responds to the credit draws at the sourced base calibration (G112):
capital set at the Basel 99.9% level absorbs a 99.9% factor scenario, which is what it is designed to do. A P2
test in a region with no credit-driven failures has no power (Prop. 1 needs convex failure costs). The size check
(`g99_size_v1`) found the pre-registered cross-fitted bootstrap liberal (0.064-0.082 per network at a nominal
0.05) and the single-split variant at size (0.042-0.054). The only failure in the pilot, one liquidity failure at
step 1 in every liquidity and combined run, comes from `shock.funding_drop` = 0.20 of customer deposits in one
weekly step, a value without a source.

## Decision
1. **P2 test: single split (G99, amends ADR-0043 pts 2-5).** alpha* = the largest minimiser of W on half A (the
   first n / 2 confirmatory seeds; ties to the larger alpha, as now); T = W(1) - W(alpha*) on half B only;
   one-sided paired bootstrap over the seeds of half B with alpha* fixed; p = (1 + #{T* - T >= T}) / (B + 1),
   B = 9999. Holm per network, the 80% share over the draws, ties against P2 and the pilot-seed refusal are
   unchanged. Reason: it is the only variant whose size held on the engine null; validity of a test comes before
   its power, and the change lowers power (it works against P2, not for it). Power is recovered by seeds, not by
   the test: the primary cells run with **1,000** confirmatory seeds (500 per half); the rest of the rq2 grid keeps
   200. The cross-fitted statistic stays in the code as a reported secondary statistic, never the decision.
   Before the freeze: `metrics.inference` changed with tests, the size check re-run with the new code (it must
   stay within 0.05 + 2 SE), and the operational rule in `docs/preregistration.md` edited.
2. **Theta of the primary cells (G111).** Each primary cell is tested at theta = 0.2 only; theta = 0 is reported
   as the reference (in the large-pool engine it has no rho channel, Prop. 3). A cell counts once in Holm.
3. **Where the primary cells sit (G112).** Two tiers, both pre-registered, both reported whatever they show:
   - **Base tier (secondary, reported first):** set A of ADR-0045 pt 8 (gain 0.3, rho_A 0.8, theta 0.2,
     beta_spread 0.1; rate, housing, combined) at the sourced base calibration, with the same test. The pilot
     suggests no credit-driven failure there; that is a finding about the Swiss system under sourced values and
     is stated as such.
   - **Stress tier (primary, Holm family):** the same three technology cells on a stressed calibration chosen by
     a rule that sees runs at **alpha = 0 only**. A second pilot `pilot_v2` (own registered seed block, 50
     seeds, pilot band) runs alpha = 0 on the product of the sourced rows of ADR-0038: severity {99.9%, 99.99%}
     (pt 14), approval share {0.97, 0.75, 0.5} (pt 12), fire-sale depth {base, illiquid 24,497} (pt 3), run-off
     r {10%, 20%, 40%} (pt 5), run trigger {0.08, 0.105, 0.128} (pt 6); c_dw stays 0.10. For each credit shock
     type the stressed calibration is the row vector with the **fewest non-base rows** whose share of runs with
     at least one solvency failure lies in [0.10, 0.90] (median over the ensemble draws); ties go to the
     lexicographically smallest row-index vector in the order severity, approval, depth, run-off, trigger. If no
     row vector qualifies, that shock type has no stress cell and this is reported (the most severe corner's
     failure share is printed). Reason for the band [0.10, 0.90]: P2 is a claim about systems near the margin of
     failure; both ends are excluded so that neither "nothing fails" nor "everything fails" decides the test.
   - The rule is fixed here, before `pilot_v2` runs; `pilot_v2` must not compute gaps (alpha = 0 only).
4. **rq2 grid (G110).** `rq2_confirmatory.yaml` gets theta {0, 0.2}; beta_spread stays a separate sensitivity
   (not crossed with the full grid; the primary cells are also run at beta_spread 0 and 0.2 and reported). It
   gets its `experiment:` section at the freeze: a confirmatory seed block disjoint from
   `experiments/seed_registry.yaml` and a network seed different from the pilot's.
5. **Funding shock (G114, new).** `shock.funding_drop` = 0.20 per weekly step has no source; it is about eight
   times the weekly rate implied by the LiqO 30-day rate for less stable retail deposits (10%, ADR-0038 pt 5:
   omega = 0.0243). It now decides every failure of the pilot. Until a mapping ADR exists, every result of a
   liquidity or combined cell is reported with the label "funding_drop unsourced (G114)", and the stress-tier
   selection of pt 3 counts **solvency** failures only, so this value cannot pick the primary cells.
6. **Re-identification (G52).** The liquidity failure is the same sample bank in every run. ADR-0045 pt 10
   suppresses the outcomes that would identify it; in addition no text, figure or talk may describe which bank or
   what kind of bank it is. The failure is a property of an unsourced shock size applied to a model without a
   central-bank liquidity facility, not a statement about any real bank (Hard Rule 6).

## Why
The pilot answered the question it was for: at the sourced base the P2 test has no power, and the pre-registered
test was liberal. Both are fixed before any confirmatory seed is used, by rules that cannot see a gap. Keeping the
base tier as a reported test prevents the stressed design from hiding the base result.

## Consequences
- Next cloud task: implement pt 1 (with the size re-check), pt 4 (config), run `pilot_v2` per pt 3, write the
  preregistration edits for Suat's freeze. Numbering: ADR-0049+, G115+.
- Gaps: G99 closed by pt 1 (after the re-check), G111 closed by pt 2, G112 closed by pt 3 (after `pilot_v2`),
  G110 narrowed by pt 4; G114 opened.
