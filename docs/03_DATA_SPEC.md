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
| FINMA guidance 08/2024 | AI governance observations (no risk-class scale) | Passport mapping (ADR-0100) | Verified: original EN PDF read 2026-12-22, sha256 d54ff306...c3dd97 (`financeos.passport.mapping.SOURCE`) |
| Annual reports, job ads, press, vendor case studies | AI provider/model mentions | RQ1 proxies (PC, DC) | Biased; label confidence |
| FSO/BFS, SNB real-estate indices; Wüest Partner (licensed) | Regional house prices | Housing feedback | Prefer free sources; check licenses |
| BAFU / MeteoSwiss hazard maps | Natural hazards by region | Climate layer | [VERIFY] |
| Public CS 2023 record (SNB/FINMA reports, expert group, parliamentary inquiry report) | Event timeline, outflows, liquidity support | Time Machine diagnostic (ADR-0101) | Verified 2026-12-22: FINMA 19 Dec 2023, PUK 17 Dec 2024, Federal Council 10 Apr 2024, SNB FSR 2023, CS AR 2022 and 4Q22 release, SNB release 19 Mar 2023; URLs, sha256, pages and quotes in `data/external/history/cs2023/facts.yaml`; 2022 balance sheets not yet in the repository (G168) |

## 2. Bank sample (MVP 20-30)

Candidates: UBS (post-integration snapshot); cantonal banks ZKB, BCV, LUKB, BEKB, SGKB, AKB, TKB, BLKB,
BCGE, GKB, Basler KB; Raiffeisen (group), PostFinance, Migros Bank, Bank Cler; Julius Bär, Vontobel,
EFG, LGT (CH); Valiant, Bank WIR, Hypothekarbank Lenzburg. Include only if minimum fields exist:
total assets, equity/CET1, RWA, LCR or HQLA proxy, mortgage share, interbank assets and liabilities,
deposits. Plus a "rest of system" aggregate node so totals reconcile with SNB aggregates.

## 3. Tables (Parquet, versioned)

| Table | Fields | Rules |
| --- | --- | --- |
| bank | node_type {bank, rest_of_system}, bank_id, label_public (anonymized), group, snb_category, scope {group, parent, snb_parent_aggregate}, snapshot_date, total_assets, equity, cet1_ratio, rwa, hqla, lcr, nsfr, mortgages, mortgage_by_region{}, corporate_loans, securities, interbank_assets, interbank_liabilities, deposits_retail, deposits_wholesale, customer_deposits, liquid_assets, cet1_capital, leverage_ratio, PD-channel fields (irb_*, rwa_irb, provision_basis; floor and requirement fields of 7.1, ADR-0060), field_status{}, imputed_fields[] | Built by `data.build` (section 7, ADR-0014). Totals over all nodes reconcile to SNB aggregates (parent cube) within rtol 1e-9; consolidation differences reported, not hidden |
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

Bilateral exposures are not observed (G09); they are reconstructed from each node's interbank assets
a_i (row sums) and liabilities l_j (column sums), CHF mn. X[i, j] = lending from i to j. Every method
(`financeos.network.reconstruct`, ADR-0016) returns X >= 0 with zero diagonal and both marginals exact
(up to RAS tolerance 1e-10 x total). A reconstruction is never presented as observed exposures.

5.0 Inputs and feasibility (ADR-0018, ADR-0021). `interbank_marginals(bank table, shares, method)` takes
every row of the section 7 table (sample banks and rest-of-system nodes, table order, anonymous labels)
and errors on a missing value (no node is dropped silently). The network holds **domestic** interbank
positions only:
- `shares = financeos.data.snb.domestic_shares(babilpobgua.csv, year)`: per SNB category the domestic
  share of amounts due from banks (FBA, INLANDAUSLAND I / T) and due to banks (VBA, I / T), read from the
  committed cube with consistency checks. Node i (category c): domestic claims a_i = due_from_banks_i x
  FBA_c I/T, domestic liabilities l_i = due_to_banks_i x VBA_c I/T [ASSUMPTION: one share per category];
  for a rest node this equals the category's domestic value minus the sample banks' estimates.
  T_A = sum a_i, T_L = sum l_i (2025: T_A < T_L, report section 6); T_A > T_L raises.
- `creditor_exact` (main): network row sums a_i, column sums l_i x T_A / T_L. The external creditor node
  EXT (no balance sheet, never defaults) is owed l_i (1 - T_A / T_L) plus all foreign liabilities to
  banks; foreign claims on banks are external assets. Reported lines are only split, never changed.
- `debtor_exact` (robustness, ADR-0018 4a): column sums l_i, row sums a_i x T_L / T_A; the added claims
  are reclassified from the bank's non-interbank assets (`asset_reclass`); foreign liabilities -> EXT.
- `proportional` (robustness, ADR-0018 4b = old placeholder): reported totals, liabilities rescaled to
  total assets with `reconcile_totals`, no EXT.
- Intragroup positions (ADR-0022, ADR-0023; `intragroup=` positions, config `network.intragroup`): a
  sample bank whose SNB-list "UID of the highest group entity in Switzerland" (verzbankenkonzern) differs
  from its own UID has a parent link; the parent's category c' is that list's "Bank category of highest
  group entity". Its positions with the parent (extract fields `parent_bank_due_from_banks` /
  `parent_bank_due_to_banks`, related-party note, page-checked; 0 with a reason for banks without a link)
  leave the network before the domestic split: the bank's reported claims / liabilities lose due_from /
  due_to, the rest node of c' loses the mirror amounts, the category FBA / VBA values (domestic and total)
  and A30 lose the same sums (`data.snb.net_intragroup`), shares are recomputed, so each rest node =
  netted category value - the sample banks' netted estimates. Removed liabilities are owed to EXT; removed
  claims stay external assets at book; no reported line changes. Any negative netted value raises. Main
  `parent_removed`; robustness `kept` (a). `group_removed` (b: also `subsidiary_*` and `affiliated_*`
  pairs, counterpart = own category) is implemented but not a robustness row: the 2025 data do not support it
  (ADR-0022 amendment, G61). Not defined for `proportional` (needs `kept`).
`InterbankMarginals.provenance()` (method, T_A, T_L, factor, category shares incl. the netting, removed
intragroup positions, per-node EXT amounts) is written to the bank-table manifest and must be recorded with
every result. Feasible iff totals match
(rtol 1e-9) and a_i <= T - l_i, l_j <= T - a_j for every node (no node needs to lend to itself);
otherwise ValueError. Admissible pairs: i != j, a_i > 0, l_j > 0. Density = links / admissible pairs.
In clearing (`engine.clearing`, spec 01) EXT is a creditor column: p_bar_i = sum_j L_ij + ext_i.
Cross-checked against NEVA and an LP/MILP reference to 1e-9 x max p_bar (ADR-0024,
docs/reports/clearing_crosscheck.md).

5.1 Maximum entropy (Upper & Worms 2004 style): RAS/IPF from the prior a_i l_j / T on all off-diagonal
pairs. Positive on every admissible pair (density 1); spreads exposures, tends to understate contagion.

5.2 Greedy sparse benchmark `minimum_density` (second sparse benchmark; greedy in the ACvP spirit, not
the ACvP algorithm, see ADR-0016 amendment):
1. Remaining volumes r_i = a_i, s_j = l_j. Repeat: among pairs i != j with r_i > 0 and s_j > 0 book the
   largest possible exposure x = min(r_i, s_j) (ties: lowest row-major index), r_i -= x, s_j -= x. Each
   booking exhausts a row or a column, so at most (number of non-zero marginals - 1) links.
2. Diagonal repair: if the fill stops with one node k owing itself r = min(r_k, s_k) > 0, take the largest
   exposure X[i, j] with i, j != k, move d = min(X[i, j], r) to X[i, k] and X[k, j] (row i and column j
   unchanged), repeat until r = 0. Feasibility guarantees enough mass outside row/column k
   (T - a_k - l_k + r >= r), so the repair always finishes; total links <= 2 x non-zero marginals - 2.
3. Optional R restarts with an explicit seed: the pair is drawn with probability proportional to its
   possible exposure; the fill with the fewest links wins (ties keep step 1). Default R = 0 (fully
   deterministic). Exact marginals: no penalty trade-off between sparsity and marginal fit (ADR-0016).
The minimum-link problem is NP-hard in general, so the result is a sparse upper bound on the true minimum.
Concentrates exposures; tends to overstate contagion. Favours large-large pairs.

5.2a ACvP-prior sparse benchmark `acvp_sparse` (main sparse benchmark, ADR-0020; Anand, Craig & von Peter,
Bundesbank DP 02/2014, Algorithm 1, pages [VERIFY] G58):
1. Stage 1: propose (i, j), i != j, AD_i > 0, LD_j > 0 (unallocated volumes) with probability proportional
   to max(AD_i / LD_j, LD_j / AD_i) (favours pairs of different size); book lambda x min(AD_i, LD_j); with
   probability epsilon also delete one random existing link; Metropolis acceptance on
   V = -c links - sum alpha (AD_i / T)^2 - sum delta (LD_j / T)^2; stop at stop_share of the volume.
2. Stage 2: complete the residual exactly (5.2 steps 1-2 from the stage-1 matrix). Stop reason and the
   share placed by stage 2 are reported (`acvp_sparse_details`).
3. `trials` runs from one generator seeded with `seed`; fewest links wins (ties: first). Base parameters
   `ACVP_BASE` (fixed in ADR-0020): lambda = 1, stop_share = 0.999, c = 0, theta = inf, epsilon = 0,
   alpha = delta = 1, trials = 100.

5.3 Ensemble (`ensemble(a, l, K, seed)`): K admissible networks with link counts between the benchmarks.
Draw k: stratified u_k = (k + U_k) / K, target links L_k = ceil(L_md + u_k (L_me - L_md)) where L_md =
links of 5.2 (R = 0) and L_me = admissible pairs. Support = union of random-order sparse fills (5.2 steps
1-2 with the pair drawn uniformly) until >= L_k links. Weights = RAS on that support from the prior
a_i l_j (maximum entropy given the sampled pattern). The union of exact fills carries a strictly positive
admissible matrix, so RAS converges on it. One generator seeded once per call: same marginals, K and seed
-> bit-identical draws. The benchmarks are not in the list.

5.4 Reporting. Every network-dependent result is a band: the range over maxent, the ACvP-prior sparse
benchmark, the greedy sparse benchmark and all K draws (`band_networks`, ADR-0020 point 6).
Whether the benchmarks are the extremes of an outcome is reported, not assumed (contagion need not be
monotone in density).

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
| irb_approach, irb_share_mortgage, irb_share_corporate, rwa_irb, provision_basis | `irb_coverage_<year>.yaml` (ADR-0053 pt 2, ADR-0054 pt 1) | derived / observed / assumption |
| rwa_irb_<s>_prefloor, rwa_sa_<s> (s = mortgage, corporate) | `irb_floor_<year>.yaml`: CR6 subtotal, else CMS2 a where the floor sits outside the class rows; CMS2 b (ADR-0057, ADR-0060 pt 1); IRB banks only | observed (one cell) / derived (sum) |
| sectoral_floor_adj, rwa_pre_output_floor, output_floor_applied | OV1 5a; KM1 4a; OV1 26 (BCV: p. 5 text, G135) | observed |
| rwa_sa_total | KM1 4a + CMS2 (d - c); SA-only banks: rwa | derived |
| capital_requirement, capital_requirement_lower_bound, total_capital_ratio | `capital_requirements_<year>.yaml`: full going-concern requirement as stated, else KM1 12e (flag true); KM1 7 (ADR-0058, ADR-0060 pt 1) | observed / missing |

7.1a Cross-table checks (ADR-0060 pt 2, `data.floors`; first step of the disclosure layer, G133): C1 CMS2 total a =
OV1 3 + 5 + slotting + 5a; C2 CMS2 c - a = d - b; C3 class differences CMS2 a - CR6 sum to OV1 5a where both are
given; C4 pre-floor book RWA <= OV1 IRB lines; C5 KM1 4 = extract RWA (all fail the build beyond 2 CHF mn); R1
output-floor identities and R2 the theta = 0 floor reconciliation are reported in the reconciliation report
section 8, never substituted for the data.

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
