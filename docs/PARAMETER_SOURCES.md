# Parameter sources for the engine's unsourced parameters (G64-G67, G76, G77)

Evidence file, not a decision (the mapping is ADR-0038). It records which published values exist for the parameters that are null in
`assumptions.yml` and `experiments/configs/base.yaml`. The mapping to model units and the chosen base values and
sweep ranges are ADR-0038 (2026-10-04), which set the base values in `assumptions.yml` and `base.yaml`.

Search date: 2026-10-04 (local session, no cloud credit). Status per row:
- **CHECKED**: Claude downloaded the document in the local session and found the quoted text on the stated
  page (PDF page = page index of the file, printed page where noted).
- **OPENED**: a research sub-agent opened the document and reported the quote; not re-checked line by line.
  To be re-checked before the values are used in a result.
- **UNVERIFIED**: search snippet or secondary source only. Not to be used.

Translations: Fedlex English texts of Swiss ordinances are unofficial ("has no legal force"); the German text
is authoritative.

## 1. Fire-sale price impact and market depth (G64)

| Source | Form and depth definition | Values | Location | Status |
| --- | --- | --- | --- | --- |
| Greenwood, Landier & Thesmar (2015), "Vulnerable banks", JFE 115(3). https://www.hbs.edu/ris/Publication%20Files/vulnerable%20banks%20jfe_6542a41e-b149-44b9-b1bf-599613e6e12d.pdf | linear, return per currency unit of net sales, same for all assets | 1e-13 per EUR: "€10bn of trading imbalances lead to a price change of 10 basis points"; may understate impact for less liquid assets such as whole loans | PDF p. 21 | CHECKED |
| Cont & Schaanning (2016 rev.), "Fire sales, indirect contagion and systemic stress-testing". https://www.systemicrisk.ac.uk/sites/default/files/images/1.Eric%20Shaanning%20paper.pdf | depth D = c ADV sqrt(tau) / sigma; exponential impact with a price floor | c = 0.4 ("one standard deviation price move for 40% of average daily trading volume"), tau = 20 days, floor B at 50% of the price | PDF p. 17 (c), p. 19 (floor); Table 3 depths per sovereign bond market | CHECKED (c, floor); Table 3 OPENED |
| Duarte & Eisenbach, "Fire-sale spillovers and systemic risk", NY Fed SR 645 (rev. 2019). https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr645.pdf | linear, relative impacts only | relative to Treasuries = 1: agency 3, ABS 7, equities 11, residential RE loans 12, C&I/CRE/consumer loans 15; corporate bonds 7.5 bp per USD 10bn (citing Ellul et al. 2011) | Table 4 (p. 25), fn. 11 | OPENED |
| Mirza, Moccero, Palligkinis & Pancaro, ECB WP 2491 (2020). https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2491~9c8deab24b.en.pdf | linear; equities by Amihud ratio | corporate bonds 1e-13 per EUR; Amihud 1e-12 means EUR 10bn of sales lower the price by 1% | pp. 22-23 | OPENED |
| Coen, Lepore & Schaanning, BoE SWP 793 (2019) | Cont-Schaanning depth, c = 0.3, tau = 5 days | median asset: -0.6% per GBP 1bn over 5 days (2017 calibration) vs -4% (2008 calibration); "main results ... based on the 2008 calibration" | PDF p. 23 (EBA workshop copy) | CHECKED |
| Caccioli, Ferrara & Ramadiah, BoE SWP 878 (rev. 2022) | 0.5 (1 - exp(-beta / (0.5 delta))), 50% floor | delta in GBP bn: equities 338.75, corporate bonds 55.46, government bonds 338.75 | Table 10, p. 23 | OPENED |
| Cifuentes, Ferrucci & Shin, BoE WP 264 (2005) | p = exp(-alpha sum s_i) | alpha set so that selling all illiquid assets of banks halves the price | eq. 5, p. 19 | OPENED |

Swiss evidence: no published CHF price-impact or depth parameter was found (SNB Financial Stability Reports
discuss fire sales qualitatively). A CHF depth would have to be built with the Cont-Schaanning formula from
SIX turnover and volatility data (not yet collected).

## 2. Deposit runs (G65)

| Source | Values | Location | Status |
| --- | --- | --- | --- |
| Liquidity Ordinance (LiqO, SR 952.06), Annex 2, status 1 Jan 2025. https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2012/883/20250101/en/html/fedlex-data-admin-ch-eli-cc-2012-883-20250101-en-html-1.html | 30-day outflow rates: retail stable 5%, retail less stable 10%, retail deposits above CHF 1.5m 20%; small business 5 / 10%; operational 5% (fully insured) / 25%; non-financial corporates and sovereigns 20 / 40%; financial institutions 100% | Annex 2, items 1.1-2.6 | CHECKED |
| FINMA, "Lessons Learned from the CS Crisis", 19 Dec 2023. https://www.finma.ch/en/~/media/finma/dokumente/dokumentencenter/myfinma/finma-publikationen/cs-bericht/20231219-finma-bericht-cs.pdf | Oct 2022 outflows "around CHF 92 billion", roughly the LCR-modelled CHF 91bn; Q4 2022 total deposit outflows CHF 138bn; March 2023 daily outflows CHF 1.6bn (13 Mar), 2.7bn (14 Mar), 13.2bn (15 Mar), then about 17.1bn and 10.1bn (17 Mar) | PDF p. 63; pp. 36-37 | CHECKED |
| Credit Suisse 4Q22 earnings release, SEC Exhibit 99.1, 9 Feb 2023 | end-4Q22 CET1 ratio 14.1%, average LCR 144% | release text | OPENED |
| Federal Reserve (Barr), Review of the supervision of SVB, 28 Apr 2023. https://www.federalreserve.gov/publications/files/svb-review-20230428.pdf | "On March 9, SVB lost over $40 billion in deposits"; expected over $100bn more on 10 March, about 85% of the deposit base | PDF p. 18 | OPENED |
| Egan, Hortaçsu & Matvos (2017), AER 107(1) | uninsured deposit demand falls with distress; no run threshold on a capital ratio | abstract | OPENED |

Finding: no source gives a capital-ratio run trigger tau_run. Credit Suisse lost deposits while its CET1 ratio
was 14.1%, well above every minimum: the observed Swiss run was not triggered by a capital ratio. This is
evidence against the trigger form of spec 5.4, not only a missing number; it goes into the ADR.

## 3. Swiss capital minimum (G66)

Capital Adequacy Ordinance (CAO, SR 952.03), status 24 Jan 2025.
https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/2012/629/20250124/en/html/fedlex-data-admin-ch-eli-cc-2012-629-20250124-en-html-2.html

| Rule | Value | Status |
| --- | --- | --- |
| Art. 42(1) | Tier 1 capital 3% of total exposure; capital 8% of total RWA | CHECKED |
| Art. 42c | CET1 at least 4.5% of RWA, Tier 1 at least 6% | CHECKED |
| Annex 7 No 2 | sectoral countercyclical buffer 2.5% of risk-weighted Swiss residential mortgage exposures | CHECKED |
| Art. 43, Annex 8 | capital buffer by category: 4.8% (cat. 1-2), 4.0% (3), 3.2% (4), 2.5% (5) | OPENED |
| Art. 129(2), Art. 130(1) | systemically important banks: going-concern base 12.86% RWA and 4.5% leverage ratio plus Annex 9 surcharges; minimum 8% RWA / 3% LR | OPENED |
| SNB, CCyB note 13 Feb 2025 | the Swiss sectoral CCyB "remains at 2.5%" | OPENED |

## 4. Deadweight cost of bank failure (G67)

| Source | Measure (denominator: assets at failure) | Value | Location | Status |
| --- | --- | --- | --- | --- |
| Bennett & Unal, FDIC CFR WP 2014-04 (publ. FMII 24(5), 2015). https://www.fdic.gov/analysis/cfr/working-papers/2014/2014-04.pdf | receivership expense (of which direct expense) | 12.02% (3.49%) | PDF p. 4 | CHECKED |
| same | total resolution cost incl. loss on asset disposition | 33.18% | PDF p. 4 | CHECKED |
| Aikman et al. (RAMSI), BoE WP 372 (2009). https://www.bankofengland.co.uk/-/media/boe/files/working-paper/2009/funding-liquidity-risk-in-a-quantitative-model-of-systemic-stability.pdf | default cost following James (1991) | "costs equivalent to 10% of its remaining assets" | PDF p. 25 | CHECKED |
| FDIC (2017), Crisis and Response, Table 6.4 | cost to the FDIC, 2008-13 | 10.6% weighted, 24.9% mean | pp. 200-201 | OPENED |
| Granja, Matvos & Seru (2017), JF 72(4) | cost to the FDIC of sold failed banks, 2007-13 | about 28% | NBER WP 20410 p. 3 | OPENED |
| James (1991), JF 46(4) | loss on assets about 30%, direct expenses about 10% | abstract | UNVERIFIED (cross-referenced by Bennett-Unal and RAMSI) |

Caution for the mapping: cost to the deposit insurer includes the negative equity the failed bank already had,
which is a transfer that the clearing step already books. Only the receivership expenses (about 3.5% direct,
about 12% with overhead) are deadweight in the sense of ADR-0028 pt 5; using 25-33% would count the hole twice.

## 5. Credit layer (G76, G77)

| Source | Values | Location | Status |
| --- | --- | --- | --- |
| BCBS (2005), An Explanatory Note on the Basel II IRB Risk Weight Functions. https://www.bis.org/publications/explanatory-note-basel-ii-irb-risk-weight-functions.pdf | residential mortgages "Correlation (R) = 0.15"; corporate R between limits 12% and 24%; SME size adjustment lowers R by up to 0.04; "The confidence level is fixed at 99.9%" (section 5.1) | PDF p. 18 (mortgages), p. 17 (corporate), p. 15 (confidence) | CHECKED |
| Zürcher Kantonalbank, Offenlegung per 30.06.2025, table CR6 (IRB). https://www.zkb.ch/media/zkb/dokumente/investor-relations/zkb_offenlegung_2025_q2_de.pdf | subtotal retail mortgages (grundpfandgesicherte Positionen): EAD CHF 75,087m, average PD 0.4%, average LGD 21.0%; corporates other financing (F-IRB): average PD 1.0%, LGD 30.9% | PDF p. 56 | CHECKED |
| same, per 30.06.2026. https://www.zkb.ch/media/zkb/dokumente/investor-relations/zkb_offenlegung_2026_q2_de_web.pdf | mortgages PD 0.4%, LGD 20.7%; corporates other PD 0.9%, LGD 31.2% | PDF p. 60 | CHECKED |
| BCBS (2017), Basel III: Finalising post-crisis reforms | F-IRB LGD 40% for senior unsecured corporate claims; LGD floor 5% for residential mortgages | paras 70-71, p. 75 | OPENED |
| SNB Financial Stability Report 2026 | credit loss expenses 0.04% and impaired loans 0.9% of outstanding loans (flows and stocks, not default rates); 75th-percentile loan-to-income 6.9 for owner-occupied property | p. 31 | OPENED |
| SECO, Finanzierung der KMU in der Schweiz 2021 | 3% of SME credit applications rejected (97% approved); 6% in 2016; only about a third of firms needing credit applied | PDF p. 43 (97%); pp. 44, 5 | CHECKED (97%) |

Not found: a published Swiss sensitivity of default rates to an interest-rate or house-price shock (G77). The
SNB describes its stress scenarios qualitatively and does not publish elasticities. The loadings
`macro_per_bp` and `macro_per_housing_drop` therefore stay unsourced; the ADR has to either derive them from
a stated mapping (e.g. affordability via loan-to-income) or keep them as an explicit sweep labelled as such.

### Mapping notes (for the ADR, not decisions)
- In our default index Y = x + sqrt(beta) M + sqrt(1 - beta) eta (spec 2.1) with independent standard normal
  terms, Var Y = 2 and the correlation of two borrowers' indices is beta / 2. Matching a Basel asset
  correlation R gives **beta = 2R** (mortgages 0.30; corporates 0.24-0.48). The formula beta = 2R / (1 + R)
  noted in G76 on 2026-10-04 is wrong for this index and is corrected here.
- The unconditional default probability is Phi(-d / sqrt 2) for both beta types (Var Y = 2 for any beta), so a
  population PD p gives d = sqrt(2) Phi^-1(1 - p). Reported IRB PDs are for booked (approved) portfolios, not
  for applicants: the ADR must fix d so that the approved pool's PD under the in-house model matches, and say so.
- IRB PDs are one-year, through-the-cycle, and floored; ZKB is a single cantonal bank in a benign period.
  Approval shares from SECO are conditional on applying (selection), so they are an upper bound.
