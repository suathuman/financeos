# ADR-0026 Fire-sale round: uniform-price clearing, vertical slice, liquidity motive
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` section 5.2. Code: `financeos.engine.firesale`.

## Context
Spec 5.2 fixes the price-impact form P_k = P_k(0) exp(-theta_k Q_k / depth_k) but not who sells how much,
at which price a round executes, or how a seller splits sales across classes. No sourced value of theta_k
or depth_k exists in the repo (assumptions.yml `firesale.depth: null`).

## Decision
1. **Demand in value.** A round takes v_i >= 0, the amount node i must raise (CHF mn). Main specification:
   v = liquidity need after the HQLA buffer (spec 5.2 motive b, ADR-0027). Motive (a), sales to restore a
   leverage target (Greenwood-Landier-Thesmar type [VERIFY]), is not implemented: it needs a target
   leverage per bank that we cannot source, and adding it raises amplification. It is a robustness variant
   to add before the robustness runs (G68). The AI-signal sales of 5.5 (M3) enter the same demand vector.
2. **Vertical slice.** A seller sells the same fraction phi_i of each holding [ASSUMPTION]; it is short of
   cash only if it sold everything.
3. **Uniform price.** All sales of a round execute at the round's clearing price P'_k (the inverse-demand
   reading of the impact function: P'(Q) is the price at which the market absorbs Q). Fixed point
   P'_k = P_k exp(-theta_k sum_i phi_i(P') h_ik / depth_k), phi_i(P') = min(1, v_i / sum_k h_ik P'_k).
   The map is increasing in P', so the greatest fixed point exists (Tarski) and monotone iteration from
   P' = P converges to it; it is selected (least sales, the same "greatest" convention as Eisenberg-Noe).
   Stop when the largest price change is <= 1e-14 x the price; after the stop phi is evaluated at the final
   price and the price is recomputed from those sales, so P_k(t) = exp(-theta_k sold_k / depth_k) holds to
   rounding. Not converged after 10^6 iterations = error (only possible at an exact tangency).
   Independent reference in the tests for K = 1: the least fixed point in quantity space solved piece by
   piece with the Lambert W function.
4. **Accounting.** Proceeds go to the buffer (cash). Every holder books sum_k h_ik (P_k - P'_k) as a
   mark-to-market loss (sellers on the units they sold too), recorded in `cum_mtm_loss`. Holdings are in
   units, so prices carry all revaluation.
5. **Parameters.** `FireSaleParams(impact, depth, enabled)`: impact theta_k >= 0, depth_k > 0, finite, one
   per class, no defaults (G64). theta/depth enters only as a ratio with quantities in CHF mn, so scaling all
   amounts and depth by the same factor leaves prices unchanged (tested).
6. **Ablation.** `enabled=False` = no price impact: sales execute at the current price, no
   mark-to-market loss. Liquidity needs are still met by selling at that price.

## Why
Uniform price and greatest-price selection are the conventions that make the round a well-defined
function of its inputs with the least amplification among equilibria; picking the larger-sales equilibrium
would raise losses by construction. Liquidity-only sales keep unsourced behavioural parameters out of the
main specification (CLAUDE.md section 8: the conservative option a referee accepts).

## Consequences
G64 (theta, depth, classes) and G68 (leverage motive) opened. The engine cannot run with the fire-sale
channel on until G64 has at least a documented sweep range in assumptions.yml.

Follow-up 2026-10-04 (ADR-0035 pt 6b): the AI-signal target sales enter the round as a minimum sale fraction per
seller, phi_i(P') = min(1, max(f_i, v_i / h_i . P')); without it the round is unchanged (bit for bit).
