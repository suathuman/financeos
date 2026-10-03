# 09 — Related work (verification status)

Verification pass 2: 2026-10-03, local session (open network). Status definitions:
- **OPENED**: the page or PDF itself was retrieved and the cited content checked (date = 2026-10-03).
- **DOI-VERIFIED**: bibliographic record confirmed via Crossref (api.crossref.org); content not yet read.
  Fine to list in a bibliography; read the original before relying on a specific claim from it.
- **EXISTS**: only a search-index hit (title/authors); page not retrievable (e.g. SSRN 403). Do not cite yet.
- **VERIFY**: not checked.
Pass 1 (cloud, egress-blocked) is in `related_work_search.md`.

## Core and closest related

| Reference | Use | Status | Verified record / note | URL |
| --- | --- | --- | --- | --- |
| Sahoo, D. R. & Sahoo, V. D. (2026, preprint, posted 23 Sep 2026) "Measuring Algorithmic Monoculture in Credit Intermediation: Supply-Chain Concentration, Decision Convergence, and the Case for Reference-Portfolio Supervision", Research Square | **Closest related** — see ADR-0009 | OPENED (full PDF read) | DOI 10.21203/rs.3.rs-10928394/v1; CC-BY-4.0 | https://www.researchsquare.com/article/rs-10928394/v1 |
| Kleinberg, J. & Raghavan, M. (2021) "Algorithmic monoculture and social welfare", PNAS 118(22) | Accuracy vs monoculture | DOI-VERIFIED (pnas.org returns 403) | DOI 10.1073/pnas.2018340118 | https://doi.org/10.1073/pnas.2018340118 |
| Wagner, W. (2010) "Diversification at financial institutions and systemic crises", JFI 19(3):373-386 | Private diversification raises joint failure; social < private optimum | DOI-VERIFIED (new) | DOI 10.1016/j.jfi.2009.07.002 | https://doi.org/10.1016/j.jfi.2009.07.002 |
| Wagner, W. (2011) "Systemic liquidation risk and the diversity-diversification trade-off", JF 66(4):1141-1175 | Same, liquidation channel | DOI-VERIFIED (new) | DOI 10.1111/j.1540-6261.2011.01666.x | https://doi.org/10.1111/j.1540-6261.2011.01666.x |
| Ibragimov, R., Jaffee, D. & Walden, J. (2011) "Diversification disasters", JFE 99(2):333-348 | Excess homogeneity under heavy tails | DOI-VERIFIED (new) | DOI 10.1016/j.jfineco.2010.08.015 | https://doi.org/10.1016/j.jfineco.2010.08.015 |
| Bommasani, R., Creel, K., Kumar, A., Jurafsky, D. & Liang, P. (2022) "Picking on the same person: Does algorithmic monoculture lead to outcome homogenization?", NeurIPS 35:3663-3678 | Shared foundation model does not reliably homogenize outcomes -> provider share is not rho (ADR-0009) | DOI-VERIFIED (new) | DOI 10.52202/068431-0265 | https://doi.org/10.52202/068431-0265 |
| Rhee, K. & Dogra, K. (2024) "Stress tests and model monoculture", JFE 152 | Monoculture induced by supervisory models (different channel) | EXISTS (search: RePEc/SSRN) (new) | — | https://ideas.repec.org/a/eee/jfinec/v152y2024ics0304405x23002003.html |
| Hedden, B. & Raghavan, M. (2026, arXiv 2604.06047) "Algorithmic Monoculture and its Critics" | Counter-view: monoculture less problematic than claimed | OPENED (abstract) (new) | submitted 7 Apr 2026, v. 26 Sep 2026 | https://arxiv.org/abs/2604.06047 |
| Kikuchi, T. (2026, arXiv 2602.02607) "The Innovation Tax: Generative AI Adoption, Productivity Paradox, and Systemic Risk in the U.S. Banking Sector" | Empirical "algorithmic coupling" (809 US banks) | OPENED (abstract); single-author preprint, cite cautiously | submitted 2 Feb 2026 | https://arxiv.org/abs/2602.02607 |
| Meng, S. & Chen, X. (2026, arXiv 2604.03272) "Artificial Intelligence and Systemic Risk: A Unified Model of Performative Prediction, Algorithmic Herding, and Cognitive Dependency in Financial Markets" | Market herding, not bank credit | OPENED (abstract) (new) | submitted 23 Mar 2026 | https://arxiv.org/abs/2604.03272 |
| Frimpong (2026) "Model Monoculture Risk", SSRN 6583923 | Qualitative index | EXISTS (SSRN 403 to automated access) | — | https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6583923 |
| Anand, K., Kazinnik, S., Leonello, A. & Panetti, E. (2026, version 25 Mar 2026) "Ex Machina: Financial Stability in the Age of Artificial Intelligence" | AI investors (Q-learning, LLM) in fund-redemption game | OPENED (PDF title page + abstract) | Also CEPR DP20681 / ECB WP (pass 1, not opened) | https://prodcd.isb.edu/media/jnmf2gjd/ex-machina-financial-stability-in-the-age-of-artificial.pdf |

## Methods (engine)

| Reference | Use | Status | Verified record | URL |
| --- | --- | --- | --- | --- |
| Eisenberg, L. & Noe, T. H. (2001) "Systemic risk in financial systems", Mgmt Sci 47(2):236-249 | Clearing | DOI-VERIFIED | DOI 10.1287/mnsc.47.2.236.9835 | https://doi.org/10.1287/mnsc.47.2.236.9835 |
| Battiston, S., Puliga, M., Kaushik, R., Tasca, P. & Caldarelli, G. (2012) "DebtRank: Too central to fail?...", Sci Rep 2:541 | Contagion diagnostic | DOI-VERIFIED | DOI 10.1038/srep00541 | https://doi.org/10.1038/srep00541 |
| Bardoscia, M., Battiston, S., Caccioli, F. & Caldarelli, G. (2015) "DebtRank: A microscopic foundation for shock propagation", PLOS ONE 10(6):e0130406 | Linear DebtRank algorithm | DOI-VERIFIED (correction: e0134888) | DOI 10.1371/journal.pone.0130406 | https://doi.org/10.1371/journal.pone.0130406 |
| Battiston, S., Caldarelli, G., D'Errico, M. & Gurciullo, S. (2016) "Leveraging the network: A stress-test framework based on DebtRank", Statistics & Risk Modeling 33(3-4):117-138 | Engine reference (was "2015") | DOI-VERIFIED | DOI 10.1515/strm-2015-0005 | https://doi.org/10.1515/strm-2015-0005 |
| Upper, C. & Worms, A. (2004) "Estimating bilateral exposures in the German interbank market: Is there a danger of contagion?", EER 48(4):827-849 | Max entropy | DOI-VERIFIED | DOI 10.1016/j.euroecorev.2003.12.009 | https://doi.org/10.1016/j.euroecorev.2003.12.009 |
| Anand, K., Craig, B. & von Peter, G. (2015) "Filling in the blanks: network structure and interbank contagion", Quant Finance 15(4):625-636 | Minimum density | DOI-VERIFIED (online 2014) | DOI 10.1080/14697688.2014.968195 | https://doi.org/10.1080/14697688.2014.968195 |
| Cifuentes, R., Ferrucci, G. & Shin, H. S. (2005) "Liquidity risk and contagion", JEEA 3(2-3):556-566 | Fire sales | DOI-VERIFIED | DOI 10.1162/jeea.2005.3.2-3.556 | https://doi.org/10.1162/jeea.2005.3.2-3.556 |
| Greenwood, R., Landier, A. & Thesmar, D. (2015) "Vulnerable banks", JFE 115(3):471-485 | Fire-sale rule | DOI-VERIFIED | DOI 10.1016/j.jfineco.2014.11.006 | https://doi.org/10.1016/j.jfineco.2014.11.006 |
| Rogers, L. C. G. & Veraart, L. A. M. (2013) "Failure and rescue in an interbank network", Mgmt Sci 59(4):882-898 | Default costs | DOI-VERIFIED | DOI 10.1287/mnsc.1120.1569 | https://doi.org/10.1287/mnsc.1120.1569 |
| Egloff, D., Leippold, M. & Vanini, P. (2007) "A simple model of credit contagion", JBF 31(8):2475-2492 | Credit contagion | DOI-VERIFIED | DOI 10.1016/j.jbankfin.2006.10.023 | https://doi.org/10.1016/j.jbankfin.2006.10.023 |
| Blöchlinger, A. & Leippold, M. (2006) "Economic benefit of powerful credit scoring", JBF 30(3):851-873 | Value of accuracy | DOI-VERIFIED | DOI 10.1016/j.jbankfin.2005.07.014 | https://doi.org/10.1016/j.jbankfin.2005.07.014 |
| Vasicek (2002) loan portfolio value / Gordy (2003) ASRF | Exposition analogy | VERIFY (Crossref did not resolve journal versions) | — | — |

## Policy and Swiss context

| Reference | Use | Status | Checked content (2026-10-03) | URL |
| --- | --- | --- | --- | --- |
| FSB (14 Nov 2024) "The Financial Stability Implications of Artificial Intelligence" | Motivation | OPENED (full PDF) | p. 1: "The widespread use of common AI models and data sources could lead to increased correlations in trading, lending, and pricing." pp. 20-21: segment using same models/data "as if it were a single institution"; relevance to "credit decisioning" | https://www.fsb.org/uploads/P14112024.pdf |
| Bank of England FPC (9 Apr 2025) "Financial Stability in Focus: Artificial intelligence in the financial system" | Motivation | OPENED | Quote: "common weaknesses in widely used models cause many firms to misestimate certain risks and so misprice and misallocate credit as a result" | https://www.bankofengland.co.uk/financial-stability-in-focus/2025/april-2025 |
| FINMA (24 Apr 2025) AI survey press release | Swiss adoption | OPENED | ~400 institutions; "Around 50% ... use AI or have initial applications in development"; "91% of respondents who use AI also use generative AI"; most also use external providers, smaller institutions often exclusively | https://www.finma.ch/en/news/2025/04/20250424-mm-umfrage-ki/ |
| FINMA Guidance 08/2024 (18 Dec 2024), via Pestalozzi summary (17 Jan 2025) | Passport mapping | OPENED (secondary summary) | Inventory, responsibilities, risk classification, data quality, training, documentation, testing/monitoring, independent review, explainability. Read FINMA original before the Passport mapping table (M5) | https://pestalozzilaw.com/en/insights/news/legal-insights/finma-guidance-on-governance-and-risk-management-when-using-ai/ |
| SNB Financial Stability Report 2026 (2 Jul 2026) | Shocks, calibration targets | OPENED (full PDF) | Scenarios narrative only, no numeric parameters, no bank-level results (p. 39); interest-rate shock most relevant for DFBs (p. 40); Table 4 p. 30 and CET1 p. 22 -> assumptions.yml calibration_targets; AI mentioned only as cyber concern (p. 38) | https://www.snb.ch/public/asset/en/www-snb-ch/publications/financial-stability-report/2026/stabrep_2026/publications0_en/stabrep_2026.en.pdf |
| BIS WP 1194 (13 Jun 2024) Aldasoro, Gambacorta, Korinek, Shreeti & Stein, "Intelligent financial system: how AI is transforming finance" | Context | OPENED (landing summary) | No "model herding" passage found in the summary; use for herding only after locating the passage in the PDF | https://www.bis.org/publ/work1194.pdf |
| BIS Innovation Hub Project Danu | Differentiation | OPENED | Digital-twin monitoring of financial-stability risks (page updated 8 Sep 2025) | https://www.bis.org/project/danu |
