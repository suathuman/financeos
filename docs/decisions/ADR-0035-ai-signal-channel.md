# ADR-0035 `engine.aisignal`: public stress index, model reading, reactions, placement, draws, config keys
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 5.5 (5.5.1 added), 6.1, 12. Code: `financeos.engine.aisignal`,
`financeos.engine.run`, `financeos.engine.firesale`, `financeos.engine.liquidity`, `financeos.credit.decisions`.
Related: ADR-0007 (neutralities), ADR-0026 (fire-sale round), ADR-0029 pt 3 (placement), ADR-0033 (adoption),
ADR-0034 (lending record), ADR-0036 (public distress signal and runs, G71), ADR-0037 (dCredit, G81).
Written before any engine result with the channel exists; no choice below was made by looking at P2.

## Context
Spec 5.5 says: each step banks read a market signal (prices, spreads, peer distress) through their model;
r_i(t) = 1[signal_i(t) > threshold] with signal_i = common market signal + model error (shared for adopters,
idiosyncratic otherwise); a reacting bank cuts new lending by k_cut and sells securities by s_sell. It leaves
open which observable is the "common market signal", who reads it, with which lag, how the model error is
scaled, what "sell by s_sell" means over several steps, where the step happens, and how the draws keep the
ADR-0007 neutralities exact. No number for any of these exists in the repo.

## Decision
1. **Public stress index S_t (dimensionless, in [0, 1]).** Computed at the end of step t (after the failure
   checks) from one public observable, S_0 = 0. Config `public_signal.observable`:
   - `price` (main): drawdown of the market value of the t = 0 system portfolio of marketable securities,
     S_t = 1 - (H0 . P_t) / (H0 . P_0), H0[k] = units of class k held by all nodes at t = 0 (one class in the
     main build: S_t = 1 - P_t). Spec 5.5 names prices first; it is the only market price the engine has, it
     is observable every step, and it needs no weight or new parameter.
   - `failures` (robustness): F_a(t), the t = 0 total assets of failed sample banks / those of all sample
     banks (failures are public events).
   Not used: credit losses (published quarterly, not weekly) and the state of banks on the same provider
   (provider identity is not public, RQ1; and a provider-peer signal would make A and H differ when
   sigma_A = sigma_H and rho_A = 0, breaking ADR-0007). Both are G86 rows. A weighted or max combination of
   observables would need weights without a source.
2. **Who reads.** Sample banks not failed at the start of the step (the lending set of ADR-0034). Rest nodes do
   not react: they are aggregates without a bank-level decision, as for runs (ADR-0027 pt 3) [ASSUMPTION, less
   amplifying; the fractional reaction of an aggregate is a G86 row]. Failed banks do not react: no voluntary
   decision is modelled after failure and their lending has stopped [ASSUMPTION, less amplifying].
3. **Lag.** Reactions in step t read S_{t-1} (end of the previous step): one step is the reaction lag, as for
   runs (ADR-0029 pt 4). So nobody reacts at step 1, and with T = 1 the channel is inert.
4. **Model reading.** reading_i(t) = S_{t-1} x exp(kappa sigma_i e_i), e_i = sqrt(rho_i) Cbar_{g(i)} +
   sqrt(1 - rho_i) U_i, with (sigma_i, rho_i) the technology of spec 2 (A: sigma_A, rho_A; H: sigma_H, 0),
   Cbar_g, U_i independent N(0, 1), one draw per run [ASSUMPTION: a model's persistent misjudgment of stress
   severity, like the model draw b of ADR-0017; per-step draws would need an autocorrelation without source].
   kappa = `ai_signal.noise_scale` >= 0 maps the error scale to the log misreading (no source, G83).
   - Multiplicative, so S = 0 gives reading 0 and no reaction: a model cannot react to stress that no
     observable shows, and the no-shock invariant (CLAUDE.md section 6) holds. An additive error would let
     models "see" stress at S = 0 and sell into a calm market: more amplifying, rejected. The median reading is
     the true S.
   - The technology's own (sigma, rho): the shared model is more accurate and shared at reading stress too
     [ASSUMPTION, G86]. This keeps accuracy_gain's meaning (ADR-0007) and makes the neutralities exact (pt 8).
   - The draws are independent of the credit model draws b (separate stream, pt 8) [ASSUMPTION, less
     amplifying than misjudgments correlated with the credit tilt; G86].
5. **Reaction.** r_i(t) = 1[reading_i(t) > tau_AI], tau_AI = `ai_signal.reaction_threshold` > 0 (no source,
   G83), recomputed every step (no memory). Computed in logs (S > 0 and kappa sigma_i e_i > log tau_AI -
   log S), so no overflow.
6. **Responses.**
   (a) Lending cut k_cut = `ai_signal.lending_cut` in [0, 1]: a reacting bank's new-lending capacity in step t
   is (1 - k_cut) of its no-shock capacity (dCredit, ADR-0037). With the static book (ADR-0032 pt 1) the cut
   has no balance-sheet effect in this version; it becomes the credit-growth input g_credit of the housing
   channel (spec 5.3) when `credit.housing` exists. Credit-line drawdowns ("limit tightening") are not
   modelled.
   (b) Securities: s_sell = `ai_signal.securities_sale` in [0, 1]. A reacting bank reduces its marketable
   holdings to at most (1 - s_sell) x its t = 0 holdings (target in units; every sale is a vertical slice,
   ADR-0026, so holdings stay proportional to t = 0 and the target is one fraction per bank). Target fraction
   phi_T = max(0, 1 - (1 - s_sell) / c_i), c_i = current / t = 0 units. The sale executes in the step's single
   fire-sale round with the liquidity sales, at one uniform price (ADR-0026 pt 3; ADR-0026 already said the
   5.5 sales enter the same demand vector): seller i sells phi_i(P') = min(1, max(phi_T,i, v_i / h_i . P')) of
   every holding, v_i its liquidity need. Max, not sum: the cash of one sale serves both purposes, so a sum
   would sell twice for one need. The map stays increasing in P' (Tarski), the greatest fixed point is kept.
   Proceeds go to the buffer; every holder books the mark-to-market loss (ADR-0026). The target is relative to
   t = 0, so over a run the channel sells at most s_sell of a bank's t = 0 holdings, and none if liquidity
   sales already went below the target [ASSUMPTION, less amplifying than the literal reading "sell s_sell of
   current holdings every step a bank reacts", which is the G86 robustness row]. A target fraction below
   1e-12 (`TARGET_RTOL`) counts as 0: after a target sale the units equal the target only up to rounding, and
   selling that residue would keep the run from ever reaching an exact fixed point (found by the scale test).
7. **Placement (ADR-0029 pt 3).** New step (a'): after (a) credit losses, the reactions of step t are decided
   (lending capacity recorded, target fractions set); the target sales execute in (d). The rest of the order is
   unchanged. The stop rule counts the step's sale proceeds as change when the channel is on, so an exact
   fixed point still means "nothing changed" (then S and the reactions repeat, so the outputs equal a run to T).
8. **Draws and common random numbers.** The misreadings come from their own generator,
   `np.random.SeedSequence(seed, spawn_key=(1,))`, not from the shock input's generator: the credit realization
   is the same bit for bit whether the channel is on or off. Order: U (nodes), then Cbar (providers), so the
   provider count does not shift the idiosyncratic draws; always drawn in full when the channel is on, whatever
   alpha, rho_A, sigma, the assignment or the shock. Hence: alpha = 0 -> every e_i = U_i exactly (rho_A unused:
   rho_A irrelevant); sigma_A = sigma_H and rho_A = 0 -> every bank has e_i = U_i and sigma_H (alpha and the
   assignment irrelevant; the provider count still shifts the credit layer's draws, ADR-0033 pt 4, so it is not
   a neutrality dimension of the whole run). Hypothesis properties on full runs with the channel, fire sales and
   runs on.
   **alpha = 0 does not switch the channel off.** In-house banks read the index through their own models
   ("idiosyncratic otherwise", spec 5.5); alpha = 0 switches off the shared part (no bank uses Cbar), so
   reactions are independent across banks given S (tested). A rule "only adopters react" would make A and H
   differ at sigma_A = sigma_H, rho_A = 0 and break the ADR-0007 invariant of CLAUDE.md section 6; it is not
   implemented (a decision for Suat if he prefers that reading of 5.5, at the cost of that invariant).
9. **Channel off = PR #13.** With `channels.ai_signal` false the run executes exactly the floating-point
   operations of PR #13 (no generator, no extra sale term, old stop-rule sum); tested against outputs stored
   from the PR #13 code (`tests/data/golden_pr13.json`) to 1e-12, because two Linux x86-64 machines (cloud
   and CI) differed in the last bit; bit identity was checked locally against a reference regenerated from
   the PR #13 commit on the same machine (review 2026-10-04). New outputs (dCredit, lending and reaction records, S path) are added, none changed.
   With the channel on and k_cut = s_sell = 0, or an unreachable threshold, balance sheets equal the channel-off
   run (tested).
10. **Config keys (spec 12; ADR-0011, ADR-0030 pattern).** New section `public_signal` with `observable`
    (`price` | `failures`, base `price`); new section `ai_signal` with `reaction_threshold` (> 0),
    `noise_scale` (>= 0), `lending_cut` and `securities_sale` (in [0, 1]): required, nullable, null in base.yaml
    and assumptions.yml (no source: G83, G84). `engine.run` refuses `channels.ai_signal` on with a null value,
    naming the gap, and refuses it with a shock input that has no technology assignment (`DirectLossShock`):
    the channel needs the credit layer's adopters and providers (`CreditShock.technology_profile()`).
11. **Monotonicity.** Guaranteed and tested: reactions are monotone in S (given the draws); direct credit
    losses do not depend on the channel; dCredit is non-increasing in k_cut (k_cut does not change the path).
    Not guaranteed: L_sys, F_n or prices monotone in the shock, in s_sell or in tau_AI over several steps (the
    G74 mechanism plus timing: a larger shock can make a bank react, and sell, earlier, and units sold earlier
    escape later price falls): G87. `scripts/aisignal_monotonicity_search.py` (test values, seed 0, 600
    trials) finds engine cases where a larger s_sell lowers L_sys and a higher tau_AI raises it, and none where
    a larger rate shock lowers L_sys or F_n, with the channel on or off (not a proof).

## Why
Points 1-3 and 6 take, wherever two readings exist, the one with no new parameter and less amplification
(price index, no rest-node or failed-bank reaction, multiplicative error, target sale, max of motives). Point 4
reuses the technology's (sigma, rho) so that "more accurate but shared" means the same in reading stress as in
scoring borrowers, which is exactly what keeps ADR-0007 exact (point 8). Point 9 makes the extension provably
inert when off.

## Consequences
- The channel has four unsourced parameters (G83: tau_AI, kappa; G84: k_cut, s_sell): every result with the
  channel on is a sweep over them and must say so; base.yaml keeps them null, so `engine.run` refuses
  base.yaml as is (G73).
- H4 (synchronized reactions shorten TTF) can now be run as channel on vs off with common random numbers.
- Gaps opened: G83, G84, G86 (design rows), G87 (monotonicity). ADR-0036 decides G71 with the same index;
  ADR-0037 defines dCredit (G81).
