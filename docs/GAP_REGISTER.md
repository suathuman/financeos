# Gap register (every known unknown, with owner and next action)

Personal items (G01-G04, G16, G26-G29, G31) are tracked in `private/` and are not part of this repo.

Owner: S = Suat, C = Claude Code. Status: OPEN / IN PROGRESS / CLOSED (with evidence).

| ID | Gap | Impact | Owner | Next action | Due | Status |
| --- | --- | --- | --- | --- | --- | --- |
| G05 | "CFMR 2026 AI & supervision conference" not found | Medium | C | Removed from all docs | — | CLOSED |
| G06 | rho not observable | Science | C | Latent parameter + interval mapping (ADR-0003) | M3 | OPEN |
| G07 | L_sys definition | Science | C | Fixed in 01_SCIENCE_SPEC section 7 | — | CLOSED |
| G08 | Contagion engine roles (EN vs DebtRank) | Science | C | ADR-0002 | — | CLOSED |
| G09 | Bilateral interbank data unavailable | Science | C | Maxent + min-density + ensemble | M2 | IN PROGRESS |
| G10 | Which SNB fields are bank-level | Data | C | Field audit, record findings here | M1 | OPEN |
| G11 | Swiss housing elasticity range | Science | C | Literature range + sensitivity | M3 | OPEN |
| G12 | CS 2023 diagnostic moments | Science | C | Write and freeze before fitting | M5 | OPEN |
| G13 | Novelty priority | Credibility | C | Systematic search log | M0-M1 | OPEN |
| G14 | H1 is near-mechanical | Science | C | P2 is main hypothesis (ADR-0005) | — | CLOSED |
| G17 | No independent code/science reviewer | Quality | S | `/review`; find one external reader by Jan | Jan | OPEN |
| G18 | Broken citation artifacts in 2 Oct PDF | Credibility | C | Never reuse that PDF externally; regenerate outputs | — | CLOSED |
| G19 | License and IP | Legal | S | Apache-2.0 code / CC-BY docs decision before any public push | M0 | OPEN |
| G20 | "UZH" in project name | Reputation | C | Never used (Hard Rule 5) | — | CLOSED |
| G21 | Compute feasibility of full grid | Delivery | C | Pilot timing first | M3 | OPEN |
| G22 | Licensed data (e.g., Wüest Partner) | Legal | S | Prefer FSO/SNB indices | M3 | OPEN |
| G23 | sigma ranges (scorecard performance) | Science | C | Find published AUC/Gini ranges | M3 | OPEN |
| G24 | EN/DE proofreading person | Outreach | S | Identify one fluent reader | Jan | OPEN |
| G25 | Old dossier Appendix A has overclaims and Turkish notes | Outreach | S | Never send; archive only | — | CLOSED |
| G30 | Department GBL software license/architecture | Product | C | Check uzh-bf repos before building on them | M6 | OPEN |
| G15 | Cloud credits (250 USD) expire 5 Nov 2026 08:59 CET (usage page; earlier docs said 4 Nov) | Delivery | S/C | Front-load M0-M3; log spend per session in STATUS 'Budget' | 5 Nov | OPEN |
| G32 | Cloud sessions may have restricted network access (SNB/FINMA downloads) | Delivery | C | Try in first cloud session; else fetch raw data locally and commit provenance only | M1 | OPEN |
| G33 | P2 decision rule 'at least one grid cell' is liberal over ~2400 cells (multiple comparisons) | Science | S | Choose primary region/cells + Holm correction before freezing preregistration | M4 | OPEN |
| G34 | Related-work 2026 preprints (Sahoo&Sahoo, Kikuchi, Frimpong, Ex Machina) came from an AI-assisted dossier | Credibility | C | Open each URL in the M0 search pass; mark [UNVERIFIED] if not reachable | M0 | OPEN |
| G35 | Config loader missing (`extends`, dotted grid keys, unknown-key rejection) | Delivery | C | `financeos.config` with schema tests | M1 | OPEN |
| G36 | Toy P1 compares credit losses only; spec J_i also has own-failure cost; no best-response yet | Science | C | Implement with theory/two_bank.py | M1 | OPEN |
| G37 | preregistration kappa (tail weight in W) unset | Science | S | Decide kappa (or a small set) before freeze | M4 | OPEN |
