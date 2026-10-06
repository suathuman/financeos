# ADR-0051 Decisions after the 2026-10-06 audit: failure rule, PD-bias channel scope, freeze on hold
Date: 2026-10-06. Status: ACCEPTED. Pt 1: Claude under delegation (CLAUDE.md section 8). Pt 2: scope addition
approved by Suat on 2026-10-06 ("devam evet"). Suat can reverse either.
Input: `docs/AUDIT_2026-10-06.md`. Written before any run with these settings. No choice below uses a gap
W(1) - W(alpha); every pilot run so far that informs them had alpha = 0 or is archived with its own caveats.

## Context
The audit found no code error and a base calibration consistent with the SNB's qualitative stress results, and
traced the pilot's "no credit-driven failure, small AI effect" to modelling choices: failure at zero net worth,
an AI model that acts only on accept / reject at a 97% approval share, and a sample of the 10 largest banks. The
literature (checked) names a different main channel for shared credit models: common misestimation of default
risk, which sets capital (IRB risk weights), provisions (IFRS 9 ECL) and limits of all adopters together. Suat
asked that FinanceOS end up answering a question banks and supervisors actually have, and allowed continuous
improvement of the plan on that basis.

## Decision
1. **Main failure rule: f_E = `regulatory_minimum` = 0.08 of RWA** (was 0). CAO Art. 42(1)(b) and 42(3): below the
   minimum total capital ratio a bank is "deemed non-compliant"; supervisors act long before equity is zero
   (Credit Suisse was resolved at a CET1 ratio of 14.1%, ADR-0038 pt 7). f_E = 0 becomes the robustness row
   `zero_equity_failure_threshold`. Consequences stated in advance: failures start at a milder scenario (audit
   section 3: factor 3.4 instead of 4.5 at alpha = 0); the run trigger tau_run = 0.08 now equals the failure
   threshold, so a capital-triggered run starts when the bank fails (the tau_run rows 0.105 / 0.128 start runs
   before). NW is model net worth, a proxy for regulatory capital (ADR-0038 pt 6). Archived pilots keep f_E = 0
   (their manifests record it); new runs use 0.08.
2. **New channel (scope approved): PD-bias channel.** The bank's credit model also produces the default
   probabilities that drive its regulatory capital, provisions and limits. A shared model's misestimation is then
   common to all adopters. Requirements for the design (to be written as spec + ADR before any code):
   a. **One error law.** The PD error comes from the existing model-level error (b_i, theta; spec 2,
      ADR-0017) wherever possible, so the ADR-0007 neutralities (alpha = 0: rho_A irrelevant; sigma_A =
      sigma_H, rho_A = 0: alpha irrelevant) and theta = 0 nesting hold by construction. Any new parameter needs
      a source and a mapping ADR, or an `unsourced` label.
   b. **Calibration targets (CHECKED, `docs/AUDIT_2026-10-06.md`):** Behn, Haselmann & Vig (JF 2022): IRB PDs
      below realised default rates by 0.5-1.1 pp on base rates of 2-3%, capital 76% too low; Rajan, Seru & Vig
      (2010 WP): defaults underpredicted by about 55% for a stress vintage. These anchor the size of the
      model-level error (theta), which until now was latent; rho_A stays latent (Hard Rule 3).
   c. **Uses, each switchable for ablation:** (i) regulatory capital: IRB risk weights from the model PD for
      banks on IRB only (bank-level flag from Pillar 3 disclosures; banks without a verified IRB flag are on the
      standardised approach, where model PDs do not move risk weights); the Basel III output floor limits the
      reduction [VERIFY: Swiss implementation and phase-in]; (ii) provisions and loss recognition (IFRS 9 / ECL
      or the Swiss accounting equivalent [VERIFY]); (iii) limits / exposure on the existing book (Khandani, Kim &
      Lo 2010: 6-25% of losses).
   d. **Supervisor's view vs true state.** Failure and run triggers act on the reported ratio NW / RWA_reported;
      the true ratio NW / RWA_true is reported next to it. The question the channel answers: how much capital and
      provisions are understated at the same time when many banks use one model, and how late does the
      supervisor see it.
   e. **Ex-ante capital.** Whether adopters' t = 0 capital responds to their (lower) model RWA is decided
      explicitly in the design ADR (a capital-target rule needs a source; otherwise it is a labelled row and the
      main specification keeps t = 0 capital from the data).
   f. **Outputs useful to banks and supervisors** (docs/06_PRODUCTS.md to be updated with them): (Q1) capital and
      provision shortfall in a stress as a function of the share of banks on one provider; (Q2) the
      concentration at which systemic loss starts to rise; (Q3) which policy shrinks it (provider diversity,
      capital add-on for shared models, output floor). Each answer comes from the engine with a manifest
      (Hard Rule 2).
   The work goes in two cloud sessions: design (spec + ADR + test plan, no engine code) reviewed locally first,
   then implementation and a pilot.
3. **Pre-registration freeze and G116 on hold** until pt 2 and the bank-table extension (G43) are done. The
   `pilot_v2_f0625` selection (one combined stress cell) is recorded but not adopted; the ADR-0048 pt 3 rule is
   re-run on the final model before the freeze. The single-split test (ADR-0049) stays.
4. **Continuous improvement.** After every step the review records gaps, opportunities and proposed additions in
   STATUS ("Opportunities"); additions that move results get an ADR before any run, and none is chosen because
   it makes P2 look supported.

## Why
Pt 1 replaces the least realistic choice of the main specification by the regulatory definition, keeping the
old one as a row. Pt 2 adds the channel that the literature and the FSB name as the main risk of shared models,
with published magnitudes to calibrate it, so the result (positive or negative) answers a question that
supervisors and banks have. Pt 3 prevents freezing a design that the audit showed to be too narrow.

## Consequences
- base.yaml and assumptions.yml: `failure.solvency_threshold: regulatory_minimum`; robustness row renamed.
- New gaps: G117 (PD-bias channel design and calibration), G118 (IRB flag per bank and output floor in
  Switzerland), G119 (accounting standard for provisions of Swiss banks). G116 on hold.
- Next cloud task: the design session of pt 2. Numbering for it: ADR-0052+, G120+.

## Correction (ADR-0053 pt 4)
Pt 2b: Behn et al.'s IRB PD vs realised default gap is 0.31-1.52 pp (Table II, 2008-2012), not "0.5-1.1 pp";
the paper attributes it mainly to strategic under-reporting. Rajan, Seru & Vig's 55% is relative to actual defaults
over 24 months.
