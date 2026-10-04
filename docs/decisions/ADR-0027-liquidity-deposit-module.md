# ADR-0027 Liquidity and deposit module: outflows on customer deposits, HQLA-first waterfall
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` section 5.4 (and 4, 4.2). Code: `financeos.engine.liquidity`.

## Context
Spec 5.4 says flighty deposits leave below a capital threshold or on a public signal, with a per-step
outflow share; spec 6 has a funding shock ("liquidity -20% funding"); spec 4 says liquidity failure if a
funding need cannot be met after selling HQLA and eligible assets at fire-sale prices. The retail/wholesale
deposit split is not published (G49); rest nodes have no RWA, HQLA or LCR (G50).

## Decision
1. **Base = customer deposits.** Every outflow is a share of the node's current customer deposits (the only
   published deposit line) [ASSUMPTION]. Total outflow per step is capped at the deposits.
2. **Funding shock.** `funding_shock_outflow(state, f)` = f x deposits for every node (sample banks and rest
   nodes), f = `shock.funding_drop` (0.20 in base.yaml is itself [ASSUMPTION], G42). When in the run it is
   applied is decided with `engine.run`.
3. **Run.** `run_outflow(state, net_worth, RunParams(capital_threshold, outflow_share, enabled), signal)`:
   a sample bank with NW_i / RWA_i < tau_run (NW from the latest clearing), or with `signal[i]` set by the
   engine (public distress signal), loses omega x deposits per step. Rest nodes never run (no RWA; an
   aggregate of many banks is not the bank-level run of 5.4) [ASSUMPTION]. tau_run and omega have no sourced
   values (G65); no defaults. `enabled=False` = no run outflows (ablation).
4. **Waterfall.** (1) pay from the buffer at par; (2) the remaining need is the fire-sale demand of
   ADR-0026; (3) proceeds pay the need; (4) the unmet part u_i stays owed (deposits stay on the balance
   sheet) and is the node's liquidity shortfall; liquidity failure if u_i > 1e-9 x need_i (ADR-0028).
   `meet_outflows` runs the four steps in one call; each step is a separate function.
5. **LCR proxy** `lcr_proxy(state)` = buffer / lcr_outflow (sample banks): a diagnostic, equal to the reported
   LCR at t = 0 (tested); it does not trigger anything.

## Why
Customer deposits are the only deposit figure for all 19 nodes; using the LCR outflow (HQLA / LCR) as the
run base would need an imputed value for every rest node. The HQLA-first order is the regulatory premise of
the LCR and the order spec 4 states.

## Consequences
G65 opened (tau_run, omega; sourced range or a documented sweep before results). G49 stays open: a sourced
retail/wholesale split would let flighty deposits differ from stable ones.

Follow-up 2026-10-04: the timing of the funding shock (step 1, shock types `liquidity` and `combined`) and the
NW used by the run trigger (valuation clearing after the step's credit losses) are fixed by ADR-0029 points 2-3;
the public distress signal is not set yet (ADR-0029 point 6, G71).
Follow-up 2026-10-04: the public distress signal is defined by ADR-0036 (G71 closed): not linked to runs in the
main specification; robustness row `deposit_run.on_public_signal` flags every sample bank via the `signal` mask.
