# 03 — Data specification

MVP uses public institutional data and synthetic decision data only. Every field carries provenance:
source URL, retrieval date, file hash, unit, transformation, missingness, imputation flag.

## 1. Sources

| Source | Content | Use | Status |
| --- | --- | --- | --- |
| SNB data portal (data.snb.ch) | Banking statistics by bank GROUP only (verified 2026-10-03, ADR-0010); cantonal mortgages (babilhypisdpua) | Rest-of-system node, reconciliation, mortgage regions | Snapshot in data/external/snb/2026-10-03 |
| SNB "Banks in Switzerland" | Discontinued June 2020; bank list has per-bank totals to 2020 only | Bank master list (verzbankenkonzern) | Verified |
| SNB Financial Stability Report 2026 (2 Jul 2026) | Stress scenarios, mortgage/real-estate vulnerabilities | Shock calibration | Verified exists |
| Bank annual reports + Pillar 3 (KM1, LIQ1, CR4) | The ONLY per-bank source for CET1, RWA, HQLA/LCR, NSFR, mortgages, due from/to banks, deposits | Bank table | Per bank, 31.12.2025, extraction rules ADR-0010 |
| FINMA AI survey (24 Apr 2025) | Adoption shares, GenAI share, external providers | alpha prior, context | Verified |
| FINMA guidance 08/2024 | AI governance expectations | Passport mapping | Verified (secondary summary; read original) |
| Annual reports, job ads, press, vendor case studies | AI provider/model mentions | RQ1 proxies (PC, DC) | Biased; label confidence |
| FSO/BFS, SNB real-estate indices; Wüest Partner (licensed) | Regional house prices | Housing feedback | Prefer free sources; check licenses |
| BAFU / MeteoSwiss hazard maps | Natural hazards by region | Climate layer | [VERIFY] |
| Public CS 2023 record (SNB/FINMA reports, expert group, parliamentary inquiry report) | Event timeline, public balance-sheet data | Time Machine diagnostic | [VERIFY each document] |

## 2. Bank sample (MVP 20-30)

Candidates: UBS (post-integration snapshot); cantonal banks ZKB, BCV, LUKB, BEKB, SGKB, AKB, TKB, BLKB,
BCGE, GKB, Basler KB; Raiffeisen (group), PostFinance, Migros Bank, Bank Cler; Julius Bär, Vontobel,
EFG, LGT (CH); Valiant, Bank WIR, Hypothekarbank Lenzburg. Include only if minimum fields exist:
total assets, equity/CET1, RWA, LCR or HQLA proxy, mortgage share, interbank assets and liabilities,
deposits. Plus a "rest of system" aggregate node so totals reconcile with SNB aggregates.

## 3. Tables (Parquet, versioned)

| Table | Fields | Rules |
| --- | --- | --- |
| bank | bank_id, label_public (anonymized), group, snapshot_date, total_assets, equity, cet1_ratio, rwa, hqla, lcr, nsfr, mortgages, mortgage_by_region{}, corporate_loans, securities, interbank_assets, interbank_liabilities, deposits_retail, deposits_wholesale, imputed_fields[] | Reconcile to SNB aggregates within pre-set tolerance |
| interbank_edge | from, to, exposure, method {maxent, mindensity, ensemble}, draw_id | Estimated; never "observed" unless sourced |
| ai_system | ai_id, bank_id, provider (or "unknown"), model_family, decision_type, adoption_share, data_sources[], evidence_url, confidence {high, medium, low} | Unknown is allowed; never infer as fact |
| decision_passport | see schemas/decision_passport.schema.json | Synthetic in MVP |
| asset_class | asset_id, type, region, hqla_level, haircut, market_depth | Fire-sale parameters with sources |
| shock | shock_id, type, magnitude, region, duration, source | Scenario library |
| run | run_id, git_hash, config_hash, seed, network_draw, outputs{} | Every run reproducible |

## 4. Provenance file (per raw snapshot)

```json
{"source": "SNB data portal", "url": "...", "retrieved": "2026-10-15", "sha256": "...",
 "license": "...", "fields": {"...": {"unit": "CHF mn", "transform": "...", "notes": "..."}}}
```

## 5. Interbank network uncertainty

5.1 Maximum entropy (implemented): spreads exposures, tends to understate contagion.
5.2 Minimum density (Anand, Craig & von Peter 2015): sparse, tends to overstate contagion. [M2]
5.3 Ensemble: draw K admissible networks between the two (e.g., fitness-model / random sparse patterns
rescaled by RAS). Report every result as a band over draws; the two benchmarks are the band edges.

## 6. RQ1 provider-dependency pipeline (Extension A)

PDF/HTML -> text (PyMuPDF) -> entity matching against a curated vendor/model list -> human review
queue -> `ai_system` rows with evidence URLs and confidence. Never auto-accept. Report coverage and bias.
