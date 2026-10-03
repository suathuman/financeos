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
| G19 | License and IP | Legal | S | ADR-0004 accepted: Apache-2.0 code / CC-BY-4.0 docs; repo stays private | — | CLOSED |
| G20 | "UZH" in project name | Reputation | C | Never used (Hard Rule 5) | — | CLOSED |
| G21 | Compute feasibility of full grid | Delivery | C | Pilot timing first | M3 | OPEN |
| G22 | Licensed data (e.g., Wüest Partner) | Legal | S | Prefer FSO/SNB indices | M3 | OPEN |
| G23 | sigma ranges (scorecard performance) | Science | C | Find published AUC/Gini ranges | M3 | OPEN |
| G24 | EN/DE proofreading person | Outreach | S | Identify one fluent reader | Jan | OPEN |
| G25 | Old dossier Appendix A has overclaims and Turkish notes | Outreach | S | Never send; archive only | — | CLOSED |
| G30 | Department GBL software license/architecture | Product | C | Check uzh-bf repos before building on them | M6 | OPEN |
| G15 | Cloud credits (250 USD) expire 5 Nov 2026 08:59 CET (usage page; earlier docs said 4 Nov) | Delivery | S/C | Front-load M0-M3; log spend per session in STATUS 'Budget' | 5 Nov | OPEN |
| G32 | Cloud sessions may have restricted network access (SNB/FINMA downloads) | Delivery | C | Try in first cloud session; else fetch raw data locally and commit provenance only | M1 | OPEN |
| G33 | P2 decision rule liberal + alpha* selection bias | Science | C | ADR-0008: primary cells, cross-fitting, Holm | — | CLOSED |
| G34 | Related-work 2026 preprints (Sahoo&Sahoo, Kikuchi, Frimpong, Ex Machina) came from an AI-assisted dossier | Credibility | C/S | 2026-10-03: WebFetch blocked for all 19 URLs (egress proxy), all tagged [UNVERIFIED]; WebSearch found all 2026 items to exist (metadata only). Open originals from a session with network access or by Suat; fix Sahoo & Sahoo title and Ex Machina URL | M1 | IN PROGRESS |
| G35 | Config loader missing (`extends`, dotted grid keys, unknown-key rejection) | Delivery | C | `financeos.config` with schema tests | M1 | OPEN |
| G36 | Toy P1 compares credit losses only; spec J_i also has own-failure cost; no best-response yet | Science | C | Implement with theory/two_bank.py | M1 | OPEN |
| G37 | preregistration kappa | Science | C | ADR-0008: kappa = 0 primary, {0.5, 1} secondary | — | CLOSED |
| G38 | Sahoo & Sahoo (2026) snippet describes a model close to ours (shared model: error correlation up, variance down; destabilising when correlation rises proportionally more than variance falls). Novelty and positioning of P2 unverified | Science/Credibility | C/S | Read the original before M1 theory note; state differences (equilibrium adoption, clearing amplification, policy) only after reading; no novelty claims | M1 | OPEN |
| G39 | Cloud egress proxy blocks all scholarly and regulator hosts (WebFetch); extends G32 | Delivery | S | Ask Suat whether the environment allowlist can add these hosts (see docs); else Suat opens URLs locally | M1 | OPEN |
