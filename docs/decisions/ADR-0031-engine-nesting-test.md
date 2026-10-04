# ADR-0031 Nesting test: the engine with every amplification channel off reproduces the two-bank toy
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` section 10 ("the full engine must reproduce the toy model's qualitative result
when all extra channels are off"); Gate G1 ("nesting test vs toy model passes"). Code: `tests/test_engine_nesting.py`.

## Context
The toy (`theory.one_factor`, `theory.two_bank`) has a reduced-form social loss W = mean credit loss + phi x
E[(failed share)^gamma]. The engine has no phi term: its failure cost is the deadweight cost c_dw x t = 0 total
assets of each failed bank (ADR-0028), linear in the number of failures, and its convexity can only come from the
amplification channels (clearing, fire sales, runs). "Qualitative result" therefore has to be fixed before the
test is written, and the mapping must not need any calibrated number.

## Decision
1. **Mapping.** Two isolated sample banks (no network, no EXT, no marketable holdings, no rest node), loan book
   Lb in mortgages, book equity k x Lb with k = the toy's `capital_ratio`, f_E = 0, T = 1, shock type `rate`
   (no funding shock), every amplification channel off, deadweight costs on at rate c. The toy's per-draw loss
   rates L_i (`one_factor.simulate`, n_banks = 2, the ToyConfig defaults that two_bank.yaml also nests) enter
   as direct credit losses L_i x Lb. Lb, buffer, deposits and c are test values; none of them affects the
   comparison beyond phi = c x A0 / Lb.
2. **What must hold.** (a) Draw by draw: engine failures = toy failures (engine NW <= 0 iff L_i >= k; the toy
   uses L_i > k; the toy cell has no exact ties because k n / lgd is not an integer, G48), and L_sys / (2 Lb) =
   toy system loss with gamma = 1 and phi = c A0 / Lb (relative tolerance 1e-12). (b) Engine W(alpha) and
   failure probabilities agree with the semi-analytic `two_bank.evaluate_profile` (gamma = 1, same phi) within
   4 Monte Carlo standard errors (400 draws, fixed seed). (c) Qualitative result = Prop. 1: with linear
   failure costs and P_A <= P_H, W(1) < W(1/2) < W(0) and alpha* = 1, so no P2 cell exists with the channels
   off.
3. **Not nested.** gamma > 1. The engine does not get a phi x (share)^gamma term to make the nesting complete:
   that would put the toy's assumed convexity into the engine and make P2 come from an assumption (referee
   question 1, docs/05 section 9). In the engine any wedge must come from the amplification channels; the
   ablation suite (M4) must show the wedge disappears when they are off. Granularity (Prop. 3) is nested only
   in the sense that the engine takes the toy's finite-pool losses as given; the engine's own credit layer
   (M3) evaluates the borrower-level part in the large-pool limit (spec 2), where the rho channel vanishes.

## Why
Draw-by-draw identity is stronger than agreement of means and needs no tolerance argument. The analytic check
ties the engine to the model the theory note's propositions are proven for. Prop. 1 is the toy's result that
survives in the engine without adding assumptions.

## Consequences
Gate G1's nesting item is met by `tests/test_engine_nesting.py`. When the credit layer exists (M3), the test
gains a second path: the same toy cell through `credit.decisions` instead of the toy's loss rates.
