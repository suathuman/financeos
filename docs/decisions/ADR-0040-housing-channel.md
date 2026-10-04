# ADR-0040 `credit.housing`: national house-price index, credit growth, collateral LGD, placement, config keys
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 2.1, 5.3 (5.3.1 added), 6, 6.1, 7, 12. Code: `financeos.credit.housing`,
`financeos.engine.run`, `financeos.credit.decisions` (`CreditShock.mortgage_lgd`).
Related: ADR-0032 pt 5 (loss timing, constant LGD), ADR-0035 pt 6(a) (lending cut), ADR-0037 (lending capacity,
G88), ADR-0029 pt 3 (step order), ADR-0030 (nullable keys), ADR-0007 (neutralities).
Numbering: ADR-0038 and ADR-0039 and gaps G89-G94 are reserved for the local parameter-mapping session; this ADR
opens G95-G98. Written before any engine result with the channel exists; no choice below was made by looking at
P2.

## Context
Spec 5.3 gives a regional index HPI_r(t+1) = HPI_r(t) (1 + eta_ms g_credit_r(t) + shock_r(t)) and "collateral ->
LTV -> LGD_mortgage", with eta_ms "from Swiss evidence". It leaves open: the regions, what g_credit is in an
engine without origination (static book, ADR-0032 pt 1), when the scenario's house-price fall enters, the LGD
formula and how it relates to the credit layer's constant LGD_s, when a loss sees the index, and which config
keys exist. `docs/PARAMETER_SOURCES.md` has no value for eta, for an origination rate, for an LTV distribution or
for a forced-sale discount; the only mortgage LGD values there (ZKB IRB 21.0% / 20.7%) are levels of LGD_s
(G76), not inputs of this channel. So every new number stays null.

## Decision
1. **One national index** HPI_t (HPI_0 = 1, relative to the no-shock path) [ASSUMPTION]. A regional index needs
   regional shocks, elasticities and LTVs (no source) and the nodes' regional mortgage books, which the state
   does not carry (canton split from 2022 shares and a home-canton rule, G51). With one national shock and one
   eta, regions would differ only through regional credit growth. Regional rows are G97.
2. **Update.** HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t); h_1 = `shock.housing_drop` for shock types `housing`
   and `combined` (the types whose credit factor already uses housing_drop, ADR-0032 pt 4), h_t = 0 otherwise;
   g_0 = 0. The spec's "+ shock_r" is written as "- h" because `housing_drop` is a fall (>= 0). The scenario
   fall acts once, at the shock step, like the funding shock (ADR-0029 pt 2). eta =
   `housing.credit_elasticity` >= 0, the spec's eta_ms (G11).
3. **Credit growth from lending capacity.** g_t = - o sum_i M_i (1 - c_i(t)) / sum_i M_i, all nodes, M_i = t = 0
   mortgage book (residual books below 0 within the state tolerance count as 0, as in the credit layer),
   c_i(t) = l_i(t) (1 - k_cut r_i(t)) = sample bank i's lending capacity in step t (ADR-0037: lending stop and
   AI lending cut), c_i = 1 for rest nodes (aggregates without a lending decision, ADR-0037 pt 4). o =
   `housing.origination_rate` in [0, 1] = gross new mortgage lending per step / t = 0 mortgage book.
   - Why o: eta_ms in the literature is the response of house prices to mortgage credit *stock* growth; our
     capacity is a share of *new* lending. A capacity shortfall of 1 - c in a step lowers the stock by o (1 - c)
     of the book. The origination rate cancelled in dCredit (ADR-0037 pt 1) but cannot cancel here. Folding o
     into eta would hide an unsourced unit conversion in a parameter that a source would report without it.
   - g is the deviation from the no-shock path: the no-shock run has no failure and no reaction, so g = 0 and
     the index stays 1 (CLAUDE.md section 6 no-shock invariant, tested).
   - No substitution: borrowers refused by a failed or cutting bank do not borrow elsewhere [ASSUMPTION, G97].
     This is what ADR-0037's capacity measures; perfect substitution would remove the lending stop's effect
     altogether. Neither has a source; the substitution row is G97.
   - eta o < 1 is a config constraint, so 1 + eta g >= 1 - eta o > 0 and HPI stays positive. Since g <= 0 and
     h >= 0, HPI is non-increasing over the steps and lies in (0, 1].
4. **Collateral LGD with additive anchoring.** S(h) = sum_k w_k max(0, 1 - (1 - c) h / LTV_k) is the share of
   the exposure not covered by the collateral after a forced-sale discount c (`housing.sale_cost` in [0, 1)) at
   index h, for a discrete distribution of t = 0 loan-to-value ratios LTV_k (`housing.ltv`) with exposure shares
   w_k (`housing.ltv_weights`). The mortgage LGD is LGD(h) = min(1, LGD_m + S(h) - S(1)), LGD_m =
   `credit.mortgage.lgd`.
   - The credit layer's LGD_m is meant as the observed LGD at t = 0 prices (G76), which contains more than the
     collateral shortfall (e.g. workout costs); a pure collateral formula gives LGD = 0 for every bucket with
     LTV_k <= 1 - c and would contradict a positive observed LGD. Anchoring keeps LGD(1) = LGD_m exactly, so
     the channel changes the LGD only through the index; the increase S(h) - S(1) is the extra collateral
     shortfall.
   - A ratio anchoring LGD_m S(h) / S(1) was rejected: it is undefined when every bucket is covered at t = 0
     (S(1) = 0), the typical case for low LTVs.
   - Required S(1) <= LGD_m: the non-collateral part LGD_m - S(1) of the observed LGD must be >= 0; otherwise the
     config is internally inconsistent and `engine.run` refuses it (`EngineConfigError`).
   - Discrete buckets, not a parametric distribution: banks and supervisors publish LTV buckets, so a sourced
     distribution will be a bucket table; a parametric form would add an unsourced shape. One distribution for
     every node [ASSUMPTION, G96].
   - LGD(h) is non-increasing in h (each term is), capped at 1.
5. **Placement and timing (spec 6 order changed).** The housing update is the first operation of a step
   (6.1 (a0)), before the step's credit losses: the scenario's fall is part of the scenario that hits at step 1,
   and with the spec's former order (losses -> housing update) a `loss_steps` = 1 run would book every loss at
   HPI = 1, so the scenario fall would never reach an LGD. g_t is computed after the AI reactions (a') from the
   step's capacity and used at t + 1 (one-step lag, as runs and the AI signal).
   - Losses: the mortgage loss of node i at step t is the shock input's scheduled loss (at LGD_m) times
     LGD(HPI_t) / LGD_m. For the credit layer that is default share x LGD(HPI_t) x the step's book share. The
     loss never exceeds the book (LGD <= 1).
   - LGD of the booking step: defaults booked earlier are not re-marked when the index falls later
     [ASSUMPTION, less amplifying than re-marking provisions on defaulted mortgages to current collateral
     values; that row is G97]. Consequence, stated with every result: with `credit.loss_steps` = 1 (base) only
     the scenario fall reaches losses; the credit-growth feedback reaches losses booked at later steps
     (`loss_steps` > 1, a G78 row).
   - The index does not feed back into the default factor M (fixed at the realization, ADR-0032 pt 4)
     [ASSUMPTION, less amplifying, G97]. No link from fire sales or the public stress index to the index
     (spec 5.3 names credit growth and the shock only; any such link needs a parameter without source).
   - After the shock's last step no loss is booked, so index changes reach no balance sheet and do not block the
     stop rule (ADR-0029 pt 7). At a fixed point the lending set and reactions repeat (ADR-0035 pt 7), so g
     repeats and the index path is continued to T exactly; the outcome `HPI` is HPI_T.
6. **Shock input.** The channel needs the LGD at which the shock input's mortgage losses were computed.
   `CreditShock` exposes it (`mortgage_lgd` = `credit.mortgage.lgd`; protocol `credit.housing.CollateralSource`).
   Given losses (`DirectLossShock`) carry no LGD and are refused with the channel on.
7. **No draws; neutralities.** The channel has no random input and treats every node alike (the index, the
   LTV distribution and the LGD are national; capacity comes from failures and reactions). So the ADR-0007
   neutralities of the run carry over bit for bit (tested with the AI-signal channel, fire sales and runs on).
8. **Outputs.** `RunResult.hpi_path` (HPI_0..HPI_steps), outcome `HPI` (HPI_T; 1 with the channel off, the
   index held at its t = 0 level), `StepRecord.hpi`, `.mortgage_lgd`, `.credit_growth` (NaN for the last two
   with the channel off).
9. **Config keys** (spec 12; ADR-0011, ADR-0030 pattern). New section `housing`: `credit_elasticity` (>= 0),
   `origination_rate` (in [0, 1]), `ltv` (list, each > 0), `ltv_weights` (same length, >= 0, sum 1 within
   1e-9), `sale_cost` (in [0, 1)); eta o < 1 when both are given. Required, nullable, null in base.yaml and
   assumptions.yml (no source: G11, G95, G96). `engine.run` refuses `channels.housing` on with a null value
   (naming the gap), with a shock input without a mortgage LGD, and with S(1) > LGD_m. The former blanket refusal
   of `channels.housing` is removed. `assumptions.yml` `housing.credit_price_elasticity_range` is replaced by the
   five keys.
10. **Channel off = PR #15.** With `channels.housing` false the run executes exactly the PR #15 operations;
    tested against outputs stored from the PR #15 code in a separate commit before the change
    (`tests/data/golden_pr15.json`, PR #13 cases plus AI-signal cases) to 1e-12 (cross-platform bit identity
    is not expected, ADR-0035 pt 9). With the channel on and the index staying at 1, LGD(1) / LGD_m = 1.0
    exactly, so the run is bit for bit the channel-off run (tested).
11. **Monotonicity.** Guaranteed and tested: LGD non-increasing in h; HPI non-increasing over the steps; with
    fire sales, runs and the AI-signal channel off, the HPI path is non-increasing and direct losses, F_n and
    L_sys are non-decreasing in housing_drop, eta and o (solvency failures are monotone in the losses because
    clearing is monotone, liquidity failures do not depend on the losses without fire-sale impact and runs, and
    more failures mean less capacity and a lower index). With fire sales, runs or the AI-signal channel on this
    is not guaranteed (the G74 / G87 mechanisms now also move the index): G98, with a targeted search
    (`scripts/housing_monotonicity_search.py`).

## Why
Points 1, 3 and 5 take, where two readings exist, the one with fewer unsourced parameters and less amplification
(national index, no re-marking, no PD feedback, no stress link). Point 3 keeps the one conversion the data force
(new lending vs stock) as its own named parameter. Point 4 keeps the observed LGD level and lets the channel move
only the part collateral explains, which is what "collateral -> LTV -> LGD" asks for without contradicting
published LGDs. Point 10 makes the extension provably inert when off.

## Consequences
- Five unsourced parameters (eta: G11; o: G95; LTV buckets, weights and c: G96): every result with the channel on
  is a sweep over them and must say so. base.yaml keeps them null, so `engine.run` refuses base.yaml as is (G73).
- With `loss_steps` = 1 the channel is the scenario's LGD effect only; the feedback loop needs `loss_steps` > 1.
  This must be visible in every figure that switches the channel (ablation, Shapley).
- G88's "no balance-sheet effect until the housing channel uses credit growth" is now met for the housing
  channel: lending capacity moves the index and, through it, later mortgage losses.
- Gaps opened: G95 (origination rate), G96 (LTV distribution, sale cost), G97 (design rows), G98 (monotonicity).
