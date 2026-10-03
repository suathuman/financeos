# 09 — Related work (verification status)

Status: OPENED = page opened in Oct 2026 research; SECONDARY = from a secondary listing; VERIFY = must
open the original before citing; [UNVERIFIED] = G34 pass of 2026-10-03: WebFetch of the URL failed
(host blocked by the cloud egress proxy), so the page was NOT opened by this project's tooling. A column
"Search index (2026-10-03)" records whether WebSearch returned the same URL and metadata; that is
existence evidence only, not verification of content. Nothing in this table may be cited as read until
Suat or a session with network access opens the original and changes the tag. Details: `related_work_search.md`.

| Reference | Use | Status | Search index (2026-10-03) | URL |
| --- | --- | --- | --- | --- |
| Kleinberg & Raghavan (2021) Algorithmic monoculture and social welfare, PNAS | Accuracy vs monoculture | [UNVERIFIED] (was OPENED) | URL returned; PNAS 118(22), May 2021 | https://www.pnas.org/doi/10.1073/pnas.2018340118 |
| Battiston et al. (2012) DebtRank, Scientific Reports | Contagion diagnostic | [UNVERIFIED] (was OPENED) | URL returned; Sci Rep, 2 Aug 2012 | https://nature.com/articles/srep00541 |
| Eisenberg & Noe (2001) Systemic risk in financial systems, Mgmt Sci | Clearing | [UNVERIFIED] (SECONDARY) | URL returned; Mgmt Sci 47(2):236-249, 2001 | https://pubsonline.informs.org/doi/abs/10.1287/mnsc.47.2.236.9835 |
| Anand, Craig & von Peter (2015) Filling in the blanks, Quant Finance | Network reconstruction | [UNVERIFIED] (SECONDARY) | URL returned; Quant Finance 15(4):625-636, 2015 | https://econpapers.repec.org/article/tafquantf/v_3a15_3ay_3a2015_3ai_3a4_3ap_3a625-636.htm |
| Upper & Worms (2004) | Max entropy | VERIFY | not searched | — |
| Battiston et al. (2015) DebtRank stress-test framework | Engine reference | VERIFY | not searched | — |
| Bardoscia et al. (2015) linear DebtRank | Algorithm | VERIFY | not searched | — |
| Cifuentes, Ferrucci & Shin (2005) | Fire sales | VERIFY | not searched | — |
| Greenwood, Landier & Thesmar (2015) Vulnerable banks | Fire-sale rule | VERIFY | not searched | — |
| Rogers & Veraart (2013) | Default costs | VERIFY | not searched | — |
| Egloff, Leippold & Vanini (2007) A simple model of credit contagion, JBF | Credit contagion | SECONDARY | not searched | — |
| Blöchlinger & Leippold (2006) Economic benefit of powerful credit scoring | Value of accuracy | SECONDARY | not searched | — |
| Sahoo & Sahoo (2026, preprint) Algorithmic monoculture in credit intermediation | Closest related | [UNVERIFIED] (was OPENED) | URL returned; title differs, see note 1 | https://www.researchsquare.com/article/rs-10928394/v1 |
| Kikuchi (2026, preprint) The Innovation Tax | Provider-overlap coupling | [UNVERIFIED] (was OPENED (cite cautiously)) | abs page returned (arxiv.org/abs/2602.02607); see note 2 | https://arxiv.org/pdf/2602.02607 |
| Frimpong (2026) Model Monoculture Risk, SSRN | Qualitative index | [UNVERIFIED] (was OPENED) | URL returned; SSRN, 5 Mar 2026; also preprints.org 202603.0393 | https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6583923 |
| Anand, Kazinnik, Leonello, Panetti (2026) Ex Machina | AI and fund runs | [UNVERIFIED] (was OPENED) | URL NOT returned; paper found at CEPR DP20681, SSRN 5543139, ECB WP; see note 3 | https://prodcd.isb.edu/media/jnmf2gjd/ex-machina-financial-stability-in-the-age-of-artificial.pdf |
| BIS WP 1194 (2024) | Model herding | [UNVERIFIED] (was OPENED) | URL returned; June 2024; title see note 4 | https://www.bis.org/publ/work1194.pdf |
| FSB (Nov 2024) Financial stability implications of AI | Motivation | [UNVERIFIED] (was OPENED) | URL returned; report dated 14 Nov 2024 | https://www.fsb.org/2024/11/fsb-assesses-the-financial-stability-implications-of-artificial-intelligence/ |
| BoE FPC Financial Stability in Focus (Apr 2025) | Motivation | [UNVERIFIED] (was OPENED) | URL returned; FSiF published 9 Apr 2025 | https://www.bankofengland.co.uk/financial-stability-in-focus/2025/april-2025 |
| FINMA AI survey (24 Apr 2025) | Swiss adoption | [UNVERIFIED] (was OPENED) | URL returned; 24 Apr 2025 | https://www.finma.ch/en/news/2025/04/20250424-mm-umfrage-ki/ |
| FINMA guidance 08/2024 (via Pestalozzi summary) | Passport mapping | [UNVERIFIED] (SECONDARY) | URL NOT returned (no Pestalozzi hit); guidance itself found via other sources (18 Dec 2024) | https://pestalozzilaw.com/en/insights/news/legal-insights/finma-guidance-on-governance-and-risk-management-when-using-ai/ |
| SNB Financial Stability Report 2026 | Shocks | [UNVERIFIED] (was OPENED) | landing-page URL NOT returned; report published 2 Jul 2026 (snb.ch press release pre_20260702) | https://www.snb.ch/en/particular/landing-pages/fsb-2026 |
| BIS Project Danu | Differentiation | [UNVERIFIED] (was OPENED) | URL returned | https://www.bis.org/project/danu |
| Vasicek / Basel IRB ASRF | Exposition analogy | VERIFY | not searched | — |

## Notes from the 2026-10-03 pass (search snippets only, originals not read)
1. Sahoo & Sahoo: the Research Square page title returned by search is "Measuring Algorithmic Monoculture in
   Credit Intermediation: Supply-Chain Concentration, Decision Convergence, and the Case for
   Reference-Portfolio Supervision". The title in this table was a paraphrase; fix when the original is read.
   The snippet describes a signal-extraction model in which shared-model dependence raises error correlation and
   lowers error variance, destabilising when the proportional rise in correlation exceeds the proportional fall
   in variance. This is close to our mechanism (G38): read the original before writing any positioning text.
2. Kikuchi: empirical US-bank study (SEC 10-Q + Fed data, 809 institutions, ChatGPT release as shock). Author
   affiliation and results are from the snippet only; keep "cite cautiously".
3. Ex Machina: the prodcd.isb.edu PDF was not returned; alternate locations found: CEPR DP20681,
   SSRN abstract 5543139, ECB WP 20263225 (repec). Prefer one of these once opened.
4. BIS WP 1194 is "Intelligent financial system: how AI is transforming finance" (Aldasoro, Gambacorta, Korinek,
   Shreeti, Stein; June 2024). Table "Use" says model herding; confirm the passage in the original.
5. Entries tagged VERIFY with no URL (Upper & Worms; Battiston 2015; Bardoscia 2015; Cifuentes et al.;
   Greenwood et al.; Rogers & Veraart; Vasicek/ASRF) were not searched in this pass.
