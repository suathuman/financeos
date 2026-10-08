# ADR-0087 Research program: observed shared credit models, measured model-error comovement, a reusable research platform
Date: 2026-10-08. Status: ACCEPTED. Scope: Suat's instruction of 2026-10-08 (the project must become a research
programme that university researchers want to take up and develop; ADR-0059 standing scope approval). Claude decides
the design under delegation; Suat can reverse any point. Written before any data of the lines below is analysed;
the P2 test, its pre-registration path and every result so far are unchanged. Nothing here is chosen for its effect
on P2 or on whether a risk is found.

## Context
The weakest point of the project so far: the shared model is a mechanism parameter (alpha, rho_A latent, Hard Rule 3),
and with the Swiss IRB banks' floors the PD capital channel is largely contained (ADR-0057, pd_pilot_v2). Two
public-source facts found on 2026-10-08 change the research position:
1. **An observed shared credit model in Swiss banking.** Several sample banks state in their 2025 annual reports that
   they rate corporate / SME clients with a rating system developed by one provider owned by three cantonal banks,
   with PDs calibrated on a common data pool (exact quotes and pages: `model_network_2025.yaml`, being read). Model
   sharing is then a data fact per bank, not only a parameter, and it runs mostly through standardised-approach
   banks, i.e. through lending decisions and provisions rather than IRB capital.
2. **Public data for measuring model errors across banks.** The Pillar 3 template CR9 (PD back-testing: average PD
   vs observed default rate per exposure class) is published by IRB banks, in machine-readable form for EU banks via
   the EBA Pillar 3 Data Hub since 2026 [VERIFY: coverage, history]; an EBA staff paper (Casellina et al., EBA Staff
   Paper 24/2026) runs system-wide PD back-testing on supervisory data and notes that CR9 allows replication. Related
   evidence on PD consistency across banks: Firestone and Rezende (JFSR 2016) [VERIFY: final citation details].

## Decision: three research lines, each with its own ADR before analysis
1. **R1 Model-sharing map (data).** Per bank and year: rating model provider, segments, shared calibration pool,
   statements on AI / machine learning in credit, each with document, page and verbatim quote; "not stated" is never
   turned into "own". Extended to every Swiss bank with public reports and to EU pooled-model networks [VERIFY]. Output:
   a dataset others can cite and extend.
2. **R2 Model-error comovement (empirics).** Do banks that share a model show more correlated PD errors (observed
   default rate minus PD, CR9 and provision data) than banks that do not, after common macro shocks (country x year
   effects)? Estimand, test and power written in an ADR before any CR9 panel is assembled; the result, positive or
   null, is reported with equal weight. This replaces the latent rho_A by an estimated range where the data allow.
3. **R3 Systemic consequences on the observed network (engine).** Run the engine with the observed membership
   (shared-model group = the banks that state the shared system) next to the synthetic alpha grid, through the
   lending-decision and provision channels, and measure the containment by rules (Q-C, ADR-0059). Hard Rule 6: no
   bank or provider is named in a result; groups of at least 3 (G52).
4. **R4 Research platform.** What a research group needs to take the project up: documented data layer (schemas,
   provenance, checks), engine API with examples, reproducible results with manifests, a list of open questions sized
   as theses (each with data, method and the gap it closes), and an onboarding guide. Built alongside R1-R3.

## Neutrality
The provider and the banks are named only as data sources of public statements (as for the Pillar 3 cells). Sharing
a model is not presented as a fault: pooling data can improve calibration for small banks (the trade-off this project
models, sigma down vs rho up). No "first" claim (Hard Rule 4).

## Consequences
- Gaps: G153 (R1 map), G154 (R2 design and data), G155 (R3 observed-membership assignment), G156 (R4 platform).
- `pd_pilot_v3` (ADR-0086, running) is unaffected; its synthetic alpha grid brackets the observed share.
