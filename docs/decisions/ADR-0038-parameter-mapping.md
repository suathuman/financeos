# ADR-0038 Parameter mapping: from published values to base values and sweep ranges (G64-G67, G76, G77)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Evidence: `docs/PARAMETER_SOURCES.md` (every input below is CHECKED there). Derived numbers:
`scripts/calibrate_parameters.py`, recomputed by `tests/test_parameter_mapping.py`.
Written before any engine result with these values exists; no choice below was made by looking at P2, and no
engine run was made to choose between options.

## Context
ADR-0030 and ADR-0032 left the fire-sale, run, deadweight and credit-segment parameters null because no
source was in the repo. The local session of 2026-10-04 collected published values. None of them is in model
units: each needs a stated mapping. Where the sources disagree by orders of magnitude, the base value follows
one stated rule and the others become robustness rows; the band is reported, never averaged.

## Decision

### A. Fire-sale price impact (G64)
1. **Form.** Only theta / depth enters exp(-theta Q / depth) (ADR-0026), so theta = 1 and the calibration
   sits in depth (CHF mn).
2. **Base: depth = H / ln 2 = 345,809 CHF mn**, H = 239,696 CHF mn = marketable non-HQLA holdings of all
   nodes in the 2025 state. Rule of Cifuentes, Ferrucci & Shin (2005): the price halves if all holdings of the
   banking system are sold. Reason for the base: it is the only rule that needs no foreign-currency market
   data; published depths are for EUR, GBP or USD markets of single asset classes, and our one class
   aggregates every non-HQLA security of Swiss banks (ADR-0025 pt 3), so no published depth refers to it.
3. **Rows** (each a sweep value, not a base):
   - liquid end: Greenwood, Landier & Thesmar (2015), 10 bp per EUR 10bn -> depth = 1e7 CHF mn (currency units
     treated as equal, an order-of-magnitude mapping);
   - illiquid end: Coen, Lepore & Schaanning (BoE SWP 793), median asset under the 2008 calibration, 4% per
     GBP 1bn over 5 days -> depth = 1000 / -ln 0.96 = 24,497 CHF mn (a single median asset, so an extreme for
     an aggregate class; 5 trading days = our weekly step).
   The two rows differ by a factor of about 400. Every fire-sale result is reported with the three depths.
4. No price floor is added (Cont-Schaanning use 50%): with the base depth, selling every unit gives price 0.5,
   so the floor would not bind; it can bind only in the illiquid row (recorded, G89).

### B. Deposit runs (G65)
5. **Outflow share omega per weekly step.** The 30-day run-off rates of the Liquidity Ordinance (Annex 2) are
   converted at a constant rate: omega = 1 - (1 - r)^(7/30). Base r = 10% (retail less stable deposits,
   Annex 2 item 1.1.2) -> omega = 0.024284. Rows: r = 5% (stable), 20% (retail above CHF 1.5m), 40%
   (non-financial corporates, not fully insured). The customer-deposit split by category is not published
   (G49), so one rate applies to all customer deposits. Credit Suisse lost about CHF 92bn in October 2022,
   "roughly" the LCR-modelled 91bn (FINMA 2023, PDF p. 63): the LCR rates are a published stress calibration
   that one observed Swiss run matched.
6. **Trigger tau_run = 0.08 of RWA**: the minimum total capital ratio of CAO Art. 42(1)(b); below it a bank is
   "deemed non-compliant" (Art. 42(3)), a supervisory event. Rows: 0.105 and 0.128 (minimum plus the Annex 8
   buffer for categories 5 and 1-2). Our NW is model net worth, not regulatory capital: a proxy.
7. **Evidence against the trigger form, stated with every run result.** Credit Suisse lost deposits at a CET1
   ratio of 14.1%. No source gives a capital-ratio run threshold. Runs triggered by a capital ratio are
   therefore a *lower bound* on run activity; the public-signal row (ADR-0036) is the alternative and gets its
   threshold s_run only when a source exists (G85).

### C. Failure (G66, G67)
8. **`regulatory_minimum` = 0.08** (CAO Art. 42(1)(b), total capital 8% of RWA). Our NW is total equity, so
   the total-capital ratio, not the CET1 ratio (4.5%, Art. 42c), is the matching measure. The main
   specification keeps f_E = 0 (ADR-0028 pt 2); 0.08 is the robustness row G66 asked for.
9. **Deadweight cost c_dw = 0.10** of t = 0 total assets (RAMSI: "costs equivalent to 10% of its remaining
   assets", following James 1991). Rows: 0.0349 (Bennett-Unal direct receivership expense) and 0.1202
   (receivership expense with overhead). Insurer loss rates (FDIC, Granja et al.: 25-33%) are **not** used:
   they contain the failed bank's pre-existing negative equity, a transfer the clearing step already books
   (`docs/PARAMETER_SOURCES.md` section 4).

### D. Credit layer (G76, G77)
10. **Factor loading beta = 2R.** Var of the default index is 2 and the correlation of two borrowers is
    beta / 2 (spec 2.1), so a Basel asset correlation R maps to beta = 2R. Mortgages: R = 0.15 (BCBS 2005) ->
    beta = 0.30. Corporates: Basel corporate R at PD 1.0% (BCBS 2005 formula, no SME adjustment) = 0.19278 ->
    beta = 0.38557. Rows: corporate with the full SME adjustment (R - 0.04); beta_spread stays 0.1 (G57).
11. **LGD** (ZKB CR6, 30.06.2025, PDF p. 56): mortgages 0.210, corporates 0.309. Rows: corporate 0.40 (Basel
    III F-IRB senior unsecured), mortgage 0.207 / corporate 0.312 (ZKB 30.06.2026, a stability check).
12. **Approval share a = 0.97** for both segments (SECO 2021: 97% of processed SME applications approved).
    For mortgages there is no source; the SME value is used [ASSUMPTION, G90]. The SECO share is conditional
    on applying (about a third of firms needing credit applied), so the population the rank rule screens is
    larger than the applicants: 0.97 is an upper bound and the screening channel is weakest at it. Rows: 0.75,
    0.5. **Consequence stated in advance:** at a = 0.97 model accuracy can only matter through the worst 3% of
    applicants, so small effects of sigma at the base are expected and are not evidence about P2 either way.
13. **Default threshold d.** IRB PDs are one-year, through-the-cycle averages of *booked* portfolios. d is the
    population threshold for which the approved pool of an in-house bank (sigma_H, theta and beta_spread of the
    base cell) has a through-the-cycle default share (M ~ N(0, 1) integrated out) equal to the reported PD:
    mortgage PD 0.4% -> d = 3.55206; corporate PD 1.0% -> d = 3.12056 (ZKB CR6 2025). d is a property of the
    borrower population, so it stays fixed when sigma, theta, alpha or a change in a sweep; then the approved
    PD changes, which is the effect under study. The scenario loss is a one-year loss (the PD horizon) booked
    at step 1 (ADR-0032 pt 5).
14. **Scenario factor (G77).** No Swiss sensitivity of default rates to rates or house prices is published.
    The scenario's severity is anchored instead to the IRB confidence level (BCBS 2005 section 5.1, 99.9%):
    the `combined` scenario (200 bp and 15% house-price fall) puts the factor at its 99.9% quantile,
    M = Phi^-1(0.999) = 3.0902, split equally between the two components: macro_per_bp = 1.5451 / 200 =
    0.0077256 per bp, macro_per_housing_drop = 1.5451 / 0.15 = 10.3008. A `rate` or `housing` scenario alone
    puts M at 1.5451 (its 93.9% quantile). The same loadings for both segments [ASSUMPTION, G90]. This is a
    severity convention, not an estimated elasticity; rows: combined at the 99% quantile (M = 2.3263) and at
    the 99.99% quantile (M = 3.7190).

### E. What stays null
AI-signal parameters (G83, G84), s_run (G85), housing parameters (G11, G95, G96): no source in the evidence
file. `base.yaml` therefore remains refused by `engine.run` while those channels are on, and also because of
n_banks (G73). A pilot config needs those channels off or sourced values (G73, G82).

## Why
Each base value comes from one checked source by one stated mapping; where several sources exist, the rule
for the base is stated before any result. The two choices with the largest expected effect (approval share,
fire-sale depth) are reported with their full rows. The capital-ratio run trigger is kept, as the spec says,
but the evidence against it is part of the decision.

## Consequences
- assumptions.yml and base.yaml get the values of points 2, 5, 6, 9-14; `failure.regulatory_minimum` resolves
  to 0.08. Engine refusal tests that relied on these nulls now override them to null explicitly.
- Robustness rows of points 3, 5, 6, 9-12, 14 go to `experiments/configs/robustness.yaml` with the M4 task.
- Gaps: G64, G65 (numbers), G66, G67, G76 closed as "sourced with mapping"; G77 closed as "severity
  convention" with the open question recorded. Opened: G89 (fire-sale floor and depth mapping), G90 (mortgage
  approval share and segment loadings without a Swiss source).
