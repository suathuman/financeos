# Gap register (every known unknown, with owner and next action)

Personal items (G01-G04, G16, G26-G29, G31) are tracked in `private/` and are not part of this repo.

Owner: S = Suat, C = Claude Code. Status: OPEN / IN PROGRESS / CLOSED (with evidence).

| ID | Gap | Impact | Owner | Next action | Due | Status |
| --- | --- | --- | --- | --- | --- | --- |
| G05 | "CFMR 2026 AI & supervision conference" not found | Medium | C | Removed from all docs | — | CLOSED |
| G06 | rho not observable | Science | C | Latent parameter + interval mapping (ADR-0003) | M3 | OPEN |
| G07 | L_sys definition | Science | C | Fixed in 01_SCIENCE_SPEC section 7 | — | CLOSED |
| G08 | Contagion engine roles (EN vs DebtRank) | Science | C | ADR-0002 | — | CLOSED |
| G09 | Bilateral interbank data unavailable | Science | C | Maxent + min-density + ensemble implemented 2026-10-03 (ADR-0016, spec 03 section 5); remaining: every engine result reported as a band over benchmarks + draws (engine.run, M2) | M2 | IN PROGRESS |
| G10 | Which SNB fields are bank-level | Data | C | Audit 2026-10-03: none (group level only); per-bank data from annual reports + Pillar 3; plan in ADR-0010 | — | CLOSED |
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
| G34 | Related-work items came from an AI-assisted dossier | Credibility | C | Pass 2 (local, 2026-10-03): all 2026 items exist; titles/authors corrected; 3 OPENED, journals DOI-verified via Crossref; FSB 'lending' claim not on press page, BIS WP1194 'herding' not found -> flagged in 09 | — | CLOSED |
| G35 | Config loader missing (`extends`, dotted grid keys, unknown-key rejection) | Delivery | C | Done 2026-10-03: `financeos.config` (spec section 12, ADR-0011); all 6 repo configs load; 81 contract tests in tests/test_config.py | — | CLOSED |
| G36 | Toy P1 compares credit losses only; spec J_i also has own-failure cost; no best-response yet | Science | C | Done 2026-10-03: `theory/two_bank.py` has J_i = E[L_i] + lambda P(F_i), pure-Nash enumeration and social optimum (ADR-0013) | — | CLOSED |
| G37 | preregistration kappa | Science | C | ADR-0008: kappa = 0 primary, {0.5, 1} secondary | — | CLOSED |
| G38 | Sahoo & Sahoo (2026) close to our mechanism | Science/Credibility | C | Full PDF read; ADR-0009: P2 not claimed as new; contribution = net effect incl. accuracy benefit + contagion + Swiss calibration | — | CLOSED |
| G39 | Cloud egress proxy blocks scholarly/regulator hosts | Delivery | C | Rule: web verification and data downloads run in local sessions (free); cloud sessions do code only | — | CLOSED (workaround) |
| G40 | Database-specific searches (SSRN, arXiv q-fin, NBER, central-bank WPs, Scholar) not yet run | Credibility | C | Run in a local session before the theory note; log queries | M1 | OPEN |
| G41 | FSB full report and SNB FSR 2026 read | Credibility/Data | C | Done 2026-10-03: FSB lending-correlation quote confirmed (p. 1); SNB has no numeric scenarios -> shock sizes are [ASSUMPTION] with robustness sweep; calibration targets added | — | CLOSED |
| G42 | Shock magnitudes (+200bp, -15% housing) have no public SNB numeric source | Science | C | Treat as assumptions; sweep (rate 100-300bp, housing 10-25%) in robustness.yaml; cite historical episodes only if verified | M3 | OPEN |
| G43 | Per-bank extraction from PDFs is manual and error-prone | Data | C | Schema + page check + column review (ADR-0012); 10 banks done 2026-10-03, 170/170 verified; extend to 20-30 banks in M2 | M2 | PARTLY CLOSED |
| G44 | SNB terms: non-commercial use only | Legal | S | Fine for research; any commercial use needs SNB permission (ADR-0010 point 8) | — | OPEN (watch) |
| G45 | Parent vs group consolidation mismatch between bank reports and SNB cubes | Data | C | Report exists (`docs/reports/bank_reconciliation_2025.md`, ADR-0014): 6 of 10 banks are group scope, subtracted from the parent cube; two group-scope cantonal banks consolidate SNB-listed banks of other categories (G35, G45); G25 equity residual negative (group equity above the SNB figure). Next: extract parent-company (Stammhaus) figures for group-scope banks (LOCAL), then rebuild | M2 | OPEN (reported) |
| G46 | With borrower-level common errors and a fixed approval share, rho_A acts only through portfolio granularity; the rho channel vanishes for large pools (theory note Prop. 3) | Science | C | ADR before M3 `credit.decisions`: decide on a priori grounds (not on P2) whether the engine models granular portfolios, a segment/model-level shared error, or relies on the AI-signal channel; report the choice as a result-moving assumption. External a priori evidence for a model-level common error: Huang, Menkveld & Yu (2026), see 09 pass 3 | — | CLOSED 2026-10-03 by ADR-0017 (model-level misestimation of cyclical sensitivity, theta reported as threshold, symmetric for in-house models, nested at theta = 0) |
| G47 | Mapping of the Sahoo & Sahoo (2026) volatility threshold to our notation not re-checked against the PDF (cloud has no web) | Credibility | C | Done 2026-10-03 (local): eq. 4, 7, 8 and the p. 12 quote checked against the PDF; theory note section 5 corrected (their W does contain the accuracy benefit as misallocation k1, not as default losses) | — | CLOSED |
| G48 | `one_factor` tests failure as float `loss > capital_ratio`; exact ties (k n / LGD integer) count as failures | Quality | C | Low impact; compare integer default counts in a future toy change (would change toy outputs, so do it with a CHANGELOG note); scan configs avoid integer ties meanwhile | M2 | OPEN |
| G49 | Retail/wholesale deposit split not published per bank | Data | C | `deposits_retail`/`deposits_wholesale` NaN, total kept as `customer_deposits` (ADR-0014 point 3). Next: Pillar 3 LIQ1 outflow rows (retail vs unsecured wholesale) as a sourced split (LOCAL extraction) | M2 | OPEN |
| G50 | Rest-of-system nodes have no CET1/RWA/HQLA/LCR/NSFR; ROS-G25 is empty (total assets 0, negative equity residual; see report) | Data/Science | C | Engine (M2) must define how rest nodes fail (or treat them as non-failing absorbers) in an ADR before use; drop or merge ROS-G25 | M2 | OPEN |
| G51 | Regional mortgage split uses 2022 canton x category shares (SNB stopped category detail) and a home-canton-first rule; 3 cantonal banks capped at the category canton total (see report section 4) | Data | C | [ASSUMPTION] ADR-0014 point 5; sensitivity (category shares for all banks) when housing feedback is built | M2 | OPEN |
| G52 | Anonymous labels plus SNB category and size can re-identify a bank (e.g. the only sample bank in a category) | Ethics | C | Outputs about simulated failures report groups or suppress cells with fewer than 3 banks; check in docs/11 E3 | M4 | OPEN |
| G53 | Interbank totals do not match: in the 2025 bank table liabilities to banks exceed claims on banks (likely because the lines include foreign banks and banks outside the 19 nodes [VERIFY]); `interbank_marginals` rescales liabilities by the factor returned by `reconcile_totals` (0.5186 on table digest fca009f7, printed by `scripts/reconstruct_interbank_example.py`) | Science/Data | C | Decided by ADR-0018: domestic shares per SNB category, creditor side exact, excess and foreign liabilities owed to an external creditor node EXT; code task in M2 | M2 | DECIDED (code open) |
| G54 | Minimum-density algorithm written without re-reading Anand, Craig & von Peter (2015) (cloud has no access, G39): value function, penalty weights and restart scheme are [VERIFY] | Credibility | C | Paper read locally 2026-10-03 (Bundesbank DP 02/2014, Algorithm 1): differences listed in ADR-0016 amendment; ACvP-prior variant added as M2 task | — | CLOSED |
