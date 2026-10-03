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
| bank | node_type {bank, rest_of_system}, bank_id, label_public (anonymized), group, snb_category, scope {group, parent, snb_parent_aggregate}, snapshot_date, total_assets, equity, cet1_ratio, rwa, hqla, lcr, nsfr, mortgages, mortgage_by_region{}, corporate_loans, securities, interbank_assets, interbank_liabilities, deposits_retail, deposits_wholesale, customer_deposits, liquid_assets, cet1_capital, leverage_ratio, field_status{}, imputed_fields[] | Built by `data.build` (section 7, ADR-0014). Totals over all nodes reconcile to SNB aggregates (parent cube) within rtol 1e-9; consolidation differences reported, not hidden |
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

## 7. Bank table build (`financeos.data.build`, ADR-0014)

Inputs (offline, committed): `data/external/banks/<year>/*.yaml` read **only** through `load_verified`
(a field that did not pass the page check is missing), `data/external/banks/snb_list_<year>.yaml`
(bank_id -> UID in the SNB bank list) and the SNB snapshot `data/external/snb/<date>/` (every file is
checked against the sha256 in `provenance.json` before use). Units: CHF mn, ratios as decimals.

7.1 Field map (sample banks). `field_status` records for every field one of `observed` (verified line,
same concept), `proxy` (verified line, nearest concept; ADR-0014), `assumption` (rule-based split,
[ASSUMPTION]), `derived` (SNB aggregate minus sample) or `missing` (NaN). `imputed_fields` = all fields
whose status is not `observed`, sorted.

| bank field | source | status |
| --- | --- | --- |
| total_assets, rwa, hqla, cet1_ratio, lcr, nsfr, liquid_assets, cet1_capital, leverage_ratio | same-named extract field | observed |
| equity | total_equity | observed |
| mortgages | mortgage_loans | observed |
| interbank_assets / interbank_liabilities | due_from_banks / due_to_banks (repo lines excluded, ADR-0012 point 7) | observed |
| customer_deposits | customer_deposits | observed |
| corporate_loans | due_from_customers (all non-mortgage customer loans) | proxy |
| securities | financial_investments (excludes trading portfolio) | proxy |
| deposits_retail, deposits_wholesale | split not published | missing |
| mortgage_by_region | ADR-0010 point 5 as amended by ADR-0014 | assumption |

7.2 Rest-of-system nodes: one per SNB bank category (G10, G15, G20, G25, G35, G45, A10, G65, G70; their
sum equals A30 "Banks in Switzerland"). Value = SNB parent-company cube (babilpobgua, year = snapshot
year, domestic + foreign) minus the sample banks of that category. Equity = total liabilities minus
liabilities to third parties (VBA, WFG1, VKE, HGE1, WBW1, FFV1, KOB, APF, REA1, SON1, RUE). If any sample
bank of the category lacks a field, the rest value of that field is missing (never a partial subtraction).
CET1, RWA, HQLA, LCR, NSFR, leverage and the deposit split are missing for rest nodes (no SNB source).
Negative residuals are kept and flagged, never clipped.

7.3 Reconciliation report (G45): per category and item: SNB parent, SNB group (babilpobgka), sample sum,
rest, group minus parent, scopes of the sample banks, and flags `scope_mix` (a group-scope bank is
subtracted from a parent aggregate), `negative_rest`. Plus every SNB-listed bank whose highest group
entity is a group-scope sample bank but whose SNB category differs (its balance sheet is inside the
sample bank's figures and also inside another category's aggregate). Written to
`docs/reports/bank_reconciliation_<year>.md` by `scripts/build_bank_table.py`.

7.4 Anonymity (Hard Rule 6): `label_public` = "B-" + first 4 hex of sha256("financeos:" + bank_id),
upper case; stable when the sample grows. Rest nodes: "ROS-<SNB code>". Reports use labels only.

7.5 Determinism: rows sorted (banks by bank_id, then rest nodes in SNB category order); `table_digest`
(sha256 of a canonical JSON serialisation) is recorded in `data/processed/bank/<year>/manifest.json`.
