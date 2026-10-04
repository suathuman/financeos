# ADR-0028 Failure rules, rest-node treatment, deadweight costs and L_sys accounting
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 4.2 and 7. Code: `financeos.engine.failure`.

## Context
Spec 4 gives two failure triggers; spec 7 defines L_sys as "total equity loss across banks + deadweight
default costs" and requires L_sys = sum of direct credit losses with every channel and default costs off.
With limited liability that invariant fails as soon as a loss exceeds a bank's equity (the excess is borne
by its creditors, not its shareholders), so the accounting has to say where those losses are counted.
G50 asks how rest nodes fail before the engine uses them.

## Decision
1. **Clearing.** `clear(state, enabled)` runs `engine.clearing.eisenberg_noe` with the EXT column
   (ADR-0021) on e_i and p_bar_i of spec 4.1; `enabled=False` (ablation) = every node pays p_bar.
   NW_i = e_i + sum_j Pi_ji p_j - p_bar_i.
2. **Solvency failure** NW_i <= f_E x RWA_i with f_E = `failure.solvency_threshold` (number >= 0).
   `regulatory_minimum` raises until a sourced value is recorded with an ADR (G66).
3. **Liquidity failure** u_i > 1e-9 x need_i (ADR-0027 point 4).
4. **Absorbing flags; only sample banks fail.** Rest nodes clear like any node (an aggregate that cannot pay
   in full pays pro rata [ASSUMPTION: this hides member-level defaults inside a category and understates
   contagion]), never run and never fail liquidity; NW_i <= 0 is reported as `ros_insolvent`. They are not
   counted in F_n / F_a. Treating them as non-failing absorbers that always pay in full was rejected: it
   would create value in clearing (someone outside would pay their shortfall). ROS-G25 (empty node,
   negative equity residual) is kept: it owes nothing in the network and its residual is in the baseline.
5. **Deadweight costs** (`channels.default_costs`): c_dw x book total assets at t = 0 for each bank in the
   step it first fails; a separate component of L_sys, not propagated through clearing in this version.
   Assets at t = 0, not at failure: with assets at failure a loss passing through a chain of defaulters
   lowers several measured balance sheets at once, so L_sys could fall when the shock grows (for c_dw > 1/2
   in a two-link chain); with t = 0 assets the costs grow with the set of failed banks. Rogers-Veraart propagation (spec 5.1 alternative) comes with
   the ADR-0024 cross-check extension. c_dw has no sourced value (G67); 0 <= c_dw <= 1.
6. **L_sys accounting (spec 7 clarified).** Losses are counted once, at whoever bears them, relative to the
   no-shock initial state in the same clearing mode: shareholders max(NW0, 0) - max(NW, 0) (sample banks and
   rest nodes reported separately), EXT ext_i (p_bar_i - p_i) / p_bar_i, senior creditors
   max(-NW_i, 0) - (p_bar_i - p_i), plus deadweight costs. Components are always returned with the total.

## Why
Point 6 is the only reading under which the spec 7 invariant holds with limited liability; it is also the
standard conservation property of Eisenberg-Noe without default costs (clearing redistributes losses).
"Total equity loss across banks" alone would make L_sys smaller exactly when banks fail, which hides the
losses the paper is about. Point 4 resolves G50 for failures without inventing rest-node capital ratios.

## Consequences
Tests: L_sys = direct credit losses + mark-to-market losses for every random state with deadweight costs
off, with clearing on or off. G66, G67 opened; G50 partly closed (failure treatment decided; rest-node
capital data still missing).

Follow-up 2026-10-04: what a failed bank does afterwards is fixed by ADR-0029 point 5 (no resolution action; it
keeps clearing and stays subject to the deposit and fire-sale rules; G72). `engine.run` computes L_sys against the
t = 0 clearing of the input state in the run's clearing mode, as point 6 requires.
