# ADR-0036 Public distress signal (G71): definition, and runs not linked to it in the main specification
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 5.4, 5.5.1, 6.1, 12. Code: `financeos.engine.aisignal`,
`financeos.engine.run`, `financeos.engine.liquidity.run_outflow` (its `signal` mask, ADR-0027 pt 3).
Closes G71. Related: ADR-0027, ADR-0029 pt 6, ADR-0035.

## Context
Spec 5.4: "flighty deposits leave when E_i/RWA_i falls below threshold or when a public distress signal
fires". ADR-0029 pt 6 set no signal (runs only from the capital trigger) until the AI-signal channel defines
the common signal (G71). G71 asks which observable flags which banks, with an ADR before any run with it. The
build-plan instruction for this task: if the signal is linked to the run trigger, the less amplifying option is
the main specification and the alternative a robustness row.

## Decision
1. **Definition.** The public distress signal is the public stress index S_{t-1} of ADR-0035 pt 1 (same
   `public_signal.observable`, same one-step lag): one public number per step that every depositor and every
   bank sees.
2. **Main specification: runs are not linked to it.** `deposit_run.on_public_signal: false` (base.yaml): runs
   come only from the capital trigger NW / RWA < tau_run, as in ADR-0029. Reasons: no source says at which
   level of a system-wide index depositors leave, or which banks they leave; the trigger is an OR, so a link
   can only add outflows (the less amplifying option is no link); and the capital trigger already responds to
   the bank-level consequences of the same stress.
3. **Robustness row (implemented).** `deposit_run.on_public_signal: true` with `deposit_run.signal_threshold`
   s_run > 0 (no source, G85): when S_{t-1} > s_run every sample bank is flagged in step t and loses
   omega x deposits (the run outflow of ADR-0027 pt 3, capped at deposits with the other outflows). This is
   the literal reading of spec 5.4 ("when a public distress signal fires") and an upper bound: all banks are
   flagged, failed ones included (they stay subject to the deposit rules, ADR-0029 pt 5); rest nodes never run
   (ADR-0027 pt 3). Variant `public_signal_runs` in `experiments/configs/robustness.yaml`. A bank-specific
   link (depositors of banks that share a provider with a failed bank, or of banks seen cutting credit) would
   need public provider identities (RQ1) or a disclosure rule without source; G85.
4. **Independent of the AI-signal channel.** The link works with `channels.ai_signal` off (it needs no
   technology), and the AI channel does not flag banks for runs. With `channels.run` off neither trigger
   produces outflows. `engine.run` refuses `on_public_signal: true` with `channels.run` on and a null
   `signal_threshold` (G85). `signal_threshold` is required and nullable (ADR-0030); null in base.yaml.
5. **Off = PR #13.** With `on_public_signal: false` the run trigger is called exactly as before (no mask); the
   bit-identity test of ADR-0035 pt 9 covers it.

## Why
Point 2 is the less amplifying option and the one that needs no unsourced parameter; point 3 keeps the
spec's literal rule available as a robustness row so its effect can be reported, not assumed away.

## Consequences
G71 closed (definition and main choice). G85 opened (s_run, flagged set). Results with the link on are
robustness rows and must say so.
