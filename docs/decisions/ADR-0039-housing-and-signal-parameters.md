# ADR-0039 Parameter mapping for the housing and AI-signal channels (G11, G83, G84, G95, G96)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Evidence: `docs/PARAMETER_SOURCES.md` sections 6 and 7 (every input below is CHECKED there). Derived numbers:
`scripts/calibrate_parameters.py`, pinned by `tests/test_parameter_mapping.py`. Pattern: ADR-0038.
Written before any engine result with these channels on exists; no engine run was made to choose an option.

## Context
ADR-0040 (housing) and ADR-0035 (AI signal) left their parameters null. A second local search collected
published values. As in ADR-0038, each base value follows one stated mapping; other sources become rows.

## Decision

### Housing channel (spec 5.3.1, ADR-0040)
1. **eta = 0.12** (`housing.credit_elasticity`): Favara & Imbs (2015, AER; WP p. 24), instrumented elasticity
   of house-price growth to mortgage-credit growth, "remarkably stable, at 0.12". Row: 0.2 (their peak
   response after two years). US county data; no Swiss credit-to-price elasticity was found (Basten & Koch
   estimate the reverse direction).
2. **o = 0.000565 per weekly step** (`housing.origination_rate`): net growth of Swiss domestic mortgage claims
   of all banks in 2025, 1,242,446 / 1,206,991 - 1 = 2.94% (SNB data cube `babilhypisdpua`, fetched
   2026-10-04), divided by 52. Net growth is a **lower bound** on gross new lending (repayments and
   refinancing are missing), so the base is the least amplifying sourced value. Row: (2.94% + 15.3%) / 52,
   adding the share of the Pfandbriefzentrale cover pool with residual maturity below one year (refinancing a
   bank that has stopped lending also needs a new lender). A trade-press figure of CHF 60bn yearly new
   business is not used (secondary source).
3. **LTV distribution** (`housing.ltv`, `housing.ltv_weights`): Pfandbriefzentrale der schweizerischen
   Kantonalbanken, cover pool at 30.09.2025, section 3.8, volume by LTV bucket (CHF 121,701m; weighted LTV
   59.4%). Buckets at their midpoints; the open top bucket ">= 80 %" is closed at 90% by the SBVg minimum down
   payment of 10% (SNB FSR 2026, footnote 13). A cover pool is a selected set of loans eligible as Pfandbrief
   collateral, not a whole bank book [ASSUMPTION: representative of Swiss mortgage books, G91]. Row: bucket
   upper bounds (more amplifying).
4. **c = 0.28** (`housing.sale_cost`): Campbell, Giglio & Pathak, NBER WP 14866 (2009, abstract; published
   AER 2011): "Foreclosure discounts are particularly large on average at 28% of the value of a house". US
   evidence; no Swiss forced-auction study was found (G91). Row: c = 0. With these values S(1) = 0.0137 <
   LGD_m = 0.21, so the ADR-0040 consistency condition holds (tested).
5. **Consequence stated in advance.** With o at its lower bound, the credit-growth feedback moves the index by
   at most eta x o = 6.8e-5 per step when every bank stops lending; the housing channel then acts almost only
   through the scenario's own fall h. This follows from the sources, not from a choice about P2.

### AI-signal channel (spec 5.5.1, ADR-0035)
6. **kappa = 0.2838** (`ai_signal.noise_scale`): the misreading exp(kappa sigma_i e_i) of in-house banks has
   the cross-bank coefficient of variation of internal market-risk models on the same portfolio, 23% with
   equal supervisory multipliers (BCBS RCAP 2013, Table 2): sqrt(exp((kappa sigma_H)^2) - 1) = 0.23 at
   sigma_H = 0.8. An analogy: RCAP measures model dispersion in capital, not in reading a stress index
   [ASSUMPTION, G92]. Row: 31% (multipliers as set by supervisors).
7. **k_cut = 0.082** (`ai_signal.lending_cut`): Puri, Rocholl & Steffen (NBER WP 16967, p. 20; JFE 2011),
   difference-in-differences: banks hit by a shock reduced consumer lending by 8.2% relative to unaffected
   banks. A supply effect of a distressed bank relative to others is what a reaction models. Rows: 0
   (Switzerland: "credit standards remained almost unchanged ... for most of 2008", SNB FSR 2009 p. 18); 0.36
   (Ivashina & Scharfstein 2010: median bank cut monthly originations by 36%, a gross fall that includes
   demand).
8. **s_sell = 0** (`ai_signal.securities_sale`): no source shows net selling of securities by banks in a stress
   episode; Abbassi, Iyer, Peydró & Tous (WP p. 4) find that German trading banks *raised* securities from 19%
   to 23% of assets in the crisis, and the selling in March 2020 was by non-banks (FSB 2020). Rows: 0.05, 0.10,
   labelled as unsourced sweep values.
9. **tau_AI stays null** (G83): no published drawdown at which banks de-risk exists (the only hard trigger
   found, the Basel backtesting zones, counts model exceptions). `engine.run` keeps refusing the AI-signal
   channel in base.yaml. A run with the channel needs an explicit, labelled sweep of tau_AI in its config;
   s_run (G85) likewise.
10. **Consequence stated in advance.** With s_sell = 0 the AI-signal channel has no fire-sale effect at the
    base; it acts through k_cut on lending capacity (dCredit) and, through o, on the house-price index. Any P2
    result that needs AI-driven selling depends on the unsourced sweep values and must be reported as such.

## Why
Same rules as ADR-0038: checked sources, one mapping per value, least amplifying sourced value where sources
differ in kind, and the expected consequences written down before any run.

## Consequences
- assumptions.yml and base.yaml get the values of points 1-4 and 6-8; tau_AI and s_run stay null.
- Gaps: G11, G95, G96 closed (sourced with mapping); G84 closed (k_cut, s_sell); G83 narrowed to tau_AI.
  Opened: G91 (representativeness of the cover-pool LTV table and US foreclosure discount for Switzerland),
  G92 (RCAP dispersion as an analogy for misreading a stress index).
- The Swiss evidence that banks barely cut lending in 2008 and 2020 is a finding against a strong AI-reaction
  channel in Switzerland; it goes into the paper's discussion, not into a parameter choice.
