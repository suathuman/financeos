# ADR-0014 Bank table build: field map, rest-of-system nodes, regional mortgage split
Date: 2026-10-03. Status: ACCEPTED (Claude, under delegation). Implements ADR-0010 points 4, 5, 7 and
ADR-0012 point 7; spec `docs/03_DATA_SPEC.md` section 7.

Context. The 10 verified extracts (ADR-0012) carry 17 fields; the `bank` schema asks for more (deposit
split, corporate loans, securities, mortgages by region) and a rest-of-system node so totals match SNB.
Each choice below can move results, so it is recorded here. Nothing is typed by hand: every number in
the table is a verified extract cell, an SNB cube value, or a rule applied to them.

Decision.
1. Inputs only through `load_verified`; a field that did not pass the page check is `missing`. SNB files
   are checked against `provenance.json` sha256 before use.
2. Proxies [ASSUMPTION]. `corporate_loans` <- `due_from_customers` (FINMA line "amounts due from
   customers": all non-mortgage customer loans, incl. Lombard, consumer and public-sector loans; an upper
   bound for corporate loans). `securities` <- `financial_investments` (excludes trading portfolio).
   Both have status `proxy` and are listed in `imputed_fields`. Reason: the nearest published line; the
   alternative (leave missing) would drop most non-mortgage credit from the engine.
3. Deposit split is not published per bank: `deposits_retail` and `deposits_wholesale` are NaN (status
   `missing`); the verified total is kept as `customer_deposits`. No split share is invented (Hard Rule
   1); GAP G46.
4. Rest-of-system nodes, one per SNB category (ADR-0010 point 4): SNB parent cube (babilpobgua) minus
   the sample banks in that category; equity = total liabilities minus third-party liabilities. The
   parent cube is used even for group-scope banks (ADR-0010 point 4); the mismatch is shown in the
   reconciliation report, not corrected (G45). A field missing for any sample bank of a category makes
   the rest value missing. Negative residuals are kept and flagged.
5. Regional mortgages [ASSUMPTION]. babilhypisdpua has canton x bank-category values only up to 2022
   (2023-2025: totals over all banks only; checked in this snapshot). Category room in canton k =
   share_{c,k} x SNB_c mortgages, with shares from the latest year with category data (2022 here).
   Cantonal sample banks: home canton first (canton from the SNB bank list, ADR-0010 point 5), capped at
   the cantonal-bank room in that canton; the excess is spread over the other cantons in proportion to
   the room left after all home allocations (order-independent). Reason: the literal "100% home canton"
   rule gave negative rest-of-system mortgages in three cantons (a bank cannot lend more in a canton than
   its whole category does there); capping is the smallest change that keeps every canton non-negative.
   Other sample banks use their category's shares. Rest node = remaining room, so canton values sum to
   the node's mortgages. Categories without category shares (private bankers, branches of
   foreign banks) have `mortgage_by_region` missing. Liechtenstein is excluded from the shares.
6. Anonymous labels: `label_public` = "B-" + 4 hex of sha256("financeos:" + bank_id); rest nodes
   "ROS-<SNB code>". Outputs and reports use labels only (Hard Rule 6).

Consequences. The rest-of-cantonal node is understated by the subsidiaries that group-scope cantonal
banks consolidate from other SNB categories (listed in the report), and the other categories are
overstated by the same amounts. Fix path: extract parent-company (Stammhaus) figures for group-scope
banks in a local session (G45). Rest nodes carry no capital or liquidity ratios until a source exists.
