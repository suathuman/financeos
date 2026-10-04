# ADR-0034 Lending stop, static book, and the shock-input check in `engine.run`
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 2.1, 4.2, 6.1, 7. Code: `financeos.credit.decisions`,
`financeos.engine.run`. Completes ADR-0029 pt 5 ("the lending stop comes with the credit layer").

## Context
ADR-0029 pt 5 left the lending stop of a failed bank to M3. Spec 6 step 2 puts all approvals at t = 0, and
the engine has no loan origination, maturity or roll-over over the horizon (12 weekly steps). The credit
layer also needs a realization that is drawn once per run but booked over several steps, through the
`ShockInput` protocol `credit_losses(t, state, rng)`.

## Decision
1. **Lending stop.** A failed bank (solvency or liquidity flag, absorbing) originates no new loans from the
   step after its failure. Its existing book stays on the balance sheet and keeps taking the scheduled
   credit losses (a loan does not stop defaulting because its lender failed). With the static book of
   ADR-0032 pt 1 no bank originates anything in this version, so the rule has no balance-sheet effect yet;
   the credit layer records per step which sample banks may lend (`lending[t]` = not failed at the start
   of step t). That record is the input of dCredit (outcome task) and of the AI-signal channel's lending
   cut (spec 5.5). An origination rule (rate, scoring of the new cohort, funding) has no source and is not
   added here (G81).
2. **One realization per run.** `CreditShock.credit_losses` draws the realization at t = 1 from the run's
   generator (ADR-0033 pt 4) and keeps it for the later steps of the same run; a call for t > 1 with another
   generator, or before t = 1, is an error. The object holds only the latest run's realization, so one
   instance serves `run_band` (sequential runs with the same seed) but must not be shared between threads.
   `CreditShock.realize(state, rng)` returns the same realization outside a run (used by tests and later by
   the experiment CLI to store adopters, model draws and loss rates).
3. **Protocol check.** `ShockInput` gains `check_run(config, state)`, called by `engine.run` before step 1:
   `CreditShock` refuses a config whose credit, adoption or shock sections differ from the ones it was built
   from, or a state without exactly `n_banks` sample banks; `DirectLossShock` checks the node count. Without
   it a run could record config Y in its manifest while its losses came from config X.

## Why
Point 1 is the only lending stop that needs no unsourced behaviour and cannot change any result now; it is
written down so the next tasks cannot forget it. Points 2 and 3 keep the ADR-0029 protocol and make
mismatches loud.

## Consequences
dCredit stays undefined until origination exists (G81). ADR-0029 pt 5 is complete.

Follow-up 2026-10-04: dCredit is defined as the change in new-lending capacity vs the no-shock run (ADR-0037,
G81 closed); the lending stop and the AI-signal lending cut (ADR-0035 pt 6a) move it; still no balance-sheet
effect (G88). `CreditShock.technology_profile()` gives the AI-signal channel the realized technology.
