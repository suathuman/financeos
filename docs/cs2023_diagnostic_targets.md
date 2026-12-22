# CS 2022-2023 diagnostic: targets and event window (frozen before any fitting)

Status: frozen 2026-12-22 (ADR-0101). This page and `data/external/history/cs2023/facts.yaml` are pinned by
sha256 in `tests/test_cs2023_targets.py`; any later change goes to the amendment log at the end, dated and with a
reason, never into the frozen text. Written before any `financeos.history.cs2023` code exists and before any
model run on 2022-2023 data. Validation section 6: the model "is never required to reproduce the crisis".

Scope: a diagnostic of whether the engine's liquidity and run mechanics, fed the documented outflows, give the
documented qualitative outcomes. It is not a calibration target set for the run parameters (G65, G114): the
figures here are candidate sources for those, and using them so needs its own ADR after this freeze.

## 1. Event window

- Window: 1 October 2022 (social-media rumours start the first run episode, FINMA23 p. 33) to 19 March 2023
  (merger announced 7.30 pm, FINMA23 p. 39). Later events (liquidity draws on 20 March, repayment by August
  2023, completion 12 June 2023) are context, not targets.
- Two episodes, as SNBFSR23 p. 38 names them: early October 2022 and mid-March 2023 (13-17 March).
- Model time: the engine steps are weekly (spec section 0). Episode 1 spans about a month (several steps);
  episode 2 is one business week, 13-17 March 2023, so its five daily figures enter as one weekly step. The
  daily path inside that week cannot be a target.

## 2. Inputs (shocks), not targets

The outflows are what the diagnostic feeds in (validation section 6: "a calibrated outflow shock"). All come
from `facts.yaml`; ranges are run at both ends, and a target must hold at both ends to count as met.

- Starting state: deposits at end-Q3 2022 (`deposits_end_q3_2022`, FINMA23 p. 34) and the liquidity buffer =
  average HQLA in Q3 2022 (`hqla_avg_q3_2022`, FINMA23 p. 63; an average, not an end-of-quarter level, used
  because no end-Q3 level is documented).
- Episode 1 = the Q4 2022 deposit outflow (`outflow_q4_2022`, CSER4Q22 p. 6). This is the amount FINMA23 p. 34
  says the buffer absorbed. Path over the 13 weekly steps of Q4: the October amount (`outflow_oct_2022`, both
  ends: FINMA's figure and PUK's lower bound) spread evenly over the first 4 steps, the rest of the Q4 total
  spread evenly over the remaining 9.
- Between the episodes (January to 12 March 2023): no outflow and no rebuilding of the buffer. Outflows
  continued (SNBFSR23 p. 35) and some buffer was rebuilt (FINMA23 p. 36), but neither has a documented size;
  setting both to zero is the stated rule, not an estimate.
- Episode 2 = the sum of the five daily outflows of 13-17 March 2023 (`outflow_daily_march_2023`, FINMA23
  pp. 36-37, PUK24 p. 404), as one weekly step, starting from the buffer the model holds at the end of
  episode 1.
- The outflows are imposed on the bank as an exogenous per-step outflow path; the engine's own run trigger is
  switched off for the bank in the diagnostic (section 4). The input path is a new engine input and gets its
  own ADR before the diagnostic code; it must not change any existing run.

## 3. Targets (outcomes the model must produce)

Engine quantities (spec 5.4): in each step the bank's funding need is paid first from its buffer at par; the
remainder is its fire-sale demand v_i; the unmet part u_i triggers a liquidity failure. "External liquidity
need" below is v_i, the part of the step's outflow the buffer does not cover (the engine has no central bank,
so v_i is what would have to come from asset sales or outside support).

T1. Episode 1 is absorbed by own liquid assets: in every step of episode 1, v_i = 0 and the bank has no
    liquidity failure. Source: FINMA23 p. 34 ("was able to absorb this high level of withdrawals", said of the
    Q4 2022 outflow).

T2. Episode 2 is not absorbed: in the episode-2 step, v_i > 0. Source: SNBFSR23 p. 39 ("insufficient to cover
    the second episode ... making central bank support necessary"); FINMA23 p. 37 (insolvent by midday
    17 March without ELA+). The report also gives the break-even buffer: the smallest buffer at the start of
    episode 2 for which v_i = 0, computed in code, next to the model's buffer at that point.

T3. Size of the need (reported, not scored): the model's v_i in episode 2 next to the support inside the window,
    CHF 48bn on 16 March (FINMA23 p. 37) and CHF 20bn more on 17 March (SNBFSR23 p. 25). The CHF 168bn
    effective by end-March (FINMA23 p. 40) includes draws after the window and is context only.

Pass rule: the diagnostic passes if T1 and T2 hold at both ends of every input range. Anything else is reported
as a miss with the step and quantity that differ. No parameter is tuned to turn a miss into a pass; a later
change of inputs or rule is an amendment.

Expected before any run (stated so neither result is a surprise later): with one group-level balance sheet and
the outflows imposed, both targets are decided by arithmetic on `facts.yaml` alone. The starting buffer exceeds
the episode-1 outflow, so T1 holds by construction; the buffer left after episode 1 under the rule of section 2
is larger than the episode-2 week, so T2 is missed at group level. The group-level diagnostic is therefore an
accounting check of the liquidity waterfall, not evidence that the engine reproduces the episodes; it becomes
informative only with a state that the arithmetic does not settle (legal entities, other calls, G168). The documents locate the March shortfall at legal-entity
level (SNBFSR23 p. 39; the parent bank's LCR fell from 131% to 108% overnight, PUK24 p. 364) and in calls the
engine does not model (counterparties, payment systems, SNBFSR23 p. 23). A group-level miss of T2 is reported as
that, with the break-even buffer, and is not repaired by choosing a buffer.

## 4. Known mismatches (stated before any run)

- Trigger. The engine's endogenous run starts when a capital ratio crosses tau_run (G65). The documents
  describe a confidence run accelerated by digital channels (FINMA23 p. 7) while the group's LCR and NSFR
  requirements were met in Q4 2022 (CSAR22 p. 67). The engine will not start these runs by itself; the
  diagnostic imposes the outflows. It tests the liquidity mechanics, not the run trigger.
- Level. The engine holds one balance sheet per bank; the March shortfall was at legal-entity level (section 3).
- Time. Weekly steps against daily data (section 1); no daily path inside the episode-2 week is a target. The
  window needs more steps than the engine's default horizon (T = 12 weekly steps, spec notation): episode 1
  alone uses 13, so the diagnostic sets its own horizon.
- Scope. One bank's deposit outflows. The engine has no regional dimension (the Q4 2022 outflow was 24% in
  Switzerland and 81% in the Americas, FINMA23 p. 63), no counterparty or payment-system calls, no AT1 layer.
- State. The repository holds 2025 bank data only; Credit Suisse is not in the sample. The diagnostic needs a
  2022 state of that bank and of the system around it from public data first (G168).

## 5. No contagion target

None of the documents read (FINMA23, PUK24, FC24, SNBFSR23, CS reports, SNB / FINMA releases) states whether
other Swiss banks had deposit outflows or inflows in October 2022 or March 2023. Whether the engine spreads the
run to other banks is therefore reported as model output with no documented counterpart, with anonymised labels for any other
bank (Hard Rule 6); it is not a target (G169).

## 6. Counterfactuals after the diagnostic

AI-adoption counterfactuals (RQ5) run only after the diagnostic is reported, labelled "counterfactual
simulation", with rho and theta latent (Hard Rule 3). They never say what AI would have done in 2023.

## Amendment log

(empty)
