# Systematic related-work search log
Rule: no "first/only/nobody" claim without this log supporting it.

| Date | Database | Query | Hits screened | Relevant (refs) | Notes |
| --- | --- | --- | --- | --- | --- |
| 2026-10-02 | web (research tour) | AI monoculture credit systemic; AI contagion banks | — | Sahoo&Sahoo 2026; Kikuchi 2026; Frimpong 2026; Ex Machina 2026; BIS WP1194 | Not systematic yet |
| | SSRN | "algorithmic monoculture" credit | | | |
| | arXiv q-fin | shared AI model systemic risk bank | | | |
| | NBER | AI adoption financial stability | | | |
| | BIS/ECB/Fed/IMF WP | AI concentration contagion | | | |
| | Google Scholar | "model monoculture" "interbank" | | | |

## Pass 1 log, 2026-10-03 (cloud session; WebSearch + WebFetch only)
Scope limit: only generic web search was available. No SSRN, arXiv, NBER, BIS/ECB/Fed/IMF or Scholar
database-specific query was run, so the five database rows above stay PENDING and this log supports
NO "first/only/nobody" claim (Hard Rule 4).

### A. URL verification (G34)
WebFetch on all 19 URLs in docs/09 failed with EGRESS_BLOCKED (host denied by the egress proxy; not retried or
routed around). Hosts: pnas.org, nature.com, pubsonline.informs.org, econpapers.repec.org, researchsquare.com,
arxiv.org, papers.ssrn.com, prodcd.isb.edu, bis.org (3 URLs), fsb.org, bankofengland.co.uk, finma.ch,
pestalozzilaw.com, snb.ch. Result: every URL is tagged [UNVERIFIED] in docs/09.

### B. Existence checks via WebSearch (snippets only; originals not read)
| Query | Hits screened | Outcome |
| --- | --- | --- |
| Kleinberg Raghavan Algorithmic monoculture and social welfare PNAS 2021 | 9 | Found, PNAS 118(22), DOI 10.1073/pnas.2018340118 |
| Sahoo Sahoo Algorithmic monoculture in credit intermediation 2026 | 10 | Research Square page found; actual title differs (09 note 1); mechanism close to ours |
| Kikuchi "The Innovation Tax" arXiv 2602.02607 | 9 | arXiv abs page found |
| Frimpong Model Monoculture Risk SSRN 2026 | 9 | SSRN page found; also preprints.org |
| Anand Kazinnik Leonello Panetti Ex Machina | 9 | Found at CEPR/SSRN/ECB; table URL (isb.edu) not returned |
| BIS Working Paper 1194 AI model herding | 10 | Found; title "Intelligent financial system: how AI is transforming finance" |
| Battiston DebtRank too central to fail 2012 | 8 | Found, Sci Rep, URL matches |
| Eisenberg Noe Systemic risk in financial systems 2001 | 9 | Found, Mgmt Sci 47(2) |
| Anand Craig von Peter Filling in the blanks 2015 | 10 | Found, Quant Finance 15(4):625-636 |
| FSB financial stability implications of AI Nov 2024 | 9 | Found, report 14 Nov 2024 |
| FINMA survey AI Swiss financial institutions 24 Apr 2025 | 9 | Found |
| BIS Project Danu | 10 | Found (digital twin, climate/nat-cat focus) |
| SNB Financial Stability Report 2026 | 9 | Report published 2 Jul 2026; table's landing-page URL not returned |
| BoE Financial Stability in Focus April 2025 AI | 9 | Found, published 9 Apr 2025 |
| FINMA guidance 08/2024 governance risk management AI Pestalozzi | 10 | Guidance found (18 Dec 2024); Pestalozzi page not returned |

### C. Relevant new items surfaced (candidates, NOT screened or read)
Rhee & Dogra, Stress Tests and Model Monoculture (SSRN 3208233); "Artificial Intelligence and Systemic Risk: A
Unified Model of Performative Prediction, Algorithmic Herding, and Cognitive Dependency in Financial Markets"
(arXiv 2604.03272); "Algorithmic Monoculture and its Critics" (arXiv 2604.06047); "Picking on the Same Person"
(arXiv 2211.13972). Titles come from search results; relevance unjudged.

### D. Next
Re-run section A from a session with network access (or by Suat), open each original, then update tags.
Run the five database rows with documented queries before any novelty claim.

## Pass 2 log, 2026-10-03 (local session, open network)
Method: WebFetch on each URL; where blocked (403/redirect), Crossref API (api.crossref.org) for the DOI
record; Research Square full PDF downloaded and read (CC-BY-4.0); Ex Machina PDF read (title page and abstract).
| Item | Method | Result |
| --- | --- | --- |
| pnas.org, nature.com, informs, econpapers | WebFetch 403/redirect/refused | DOI-VERIFIED via Crossref |
| Sahoo & Sahoo | PDF | OPENED; posted 23 Sep 2026; positioning in ADR-0009 |
| Kikuchi, Meng & Chen, Hedden & Raghavan | arXiv abs | OPENED (abstracts) |
| Frimpong (SSRN) | WebFetch + curl: 403 | EXISTS only |
| Ex Machina (isb.edu PDF) | PDF | OPENED; version 25 Mar 2026; fund-redemption setting |
| FSB, BoE, FINMA, Pestalozzi, SNB, BIS WP1194, Danu | WebFetch | OPENED; see 09 notes (two claims downgraded to [VERIFY]) |
| Wagner 2010/2011, Ibragimov et al. 2011, Bommasani et al. 2022 | Cited in Sahoo & Sahoo -> Crossref | DOI-VERIFIED, added |
| VERIFY-tagged methods refs | Crossref (journal-article filter) | DOI-VERIFIED, years corrected (Battiston et al. 2016, not 2015) |
| Rhee & Dogra 2024 | WebSearch | EXISTS (JFE 152) |
Database-specific searches still not run (G40); no novelty claim is supported.
