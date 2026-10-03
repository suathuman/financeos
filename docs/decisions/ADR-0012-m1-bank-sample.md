# ADR-0012 M1 bank sample and extraction rules
Date: 2026-10-03. Status: ACCEPTED (Claude, under delegation). Implements ADR-0010 points 2, 3, 7.

Decision.
1. M1 sample (10 banks, the largest domestic mortgage lenders across SNB bank groups): UBS Switzerland AG
   (big banks; the Swiss legal entity, not UBS Group, whose balance sheet is mostly foreign), Zürcher
   Kantonalbank, Raiffeisen Group, PostFinance, Banque Cantonale Vaudoise, Luzerner Kantonalbank, Berner
   Kantonalbank, St.Galler Kantonalbank, Basler Kantonalbank, Migros Bank. Further banks in M2 (G43).
   Reason: the mechanism runs through domestic credit (mortgages are 90% of domestic-focused banks'
   loans, SNB FSR 2026); wealth-management banks matter mainly for the interbank layer and come in M2.
2. Consolidation: use the scope at which the bank publishes its Pillar 3 disclosure (group if the bank
   reports a consolidated group, otherwise the legal entity), and take balance-sheet lines at the same
   scope. Recorded per bank in `consolidation`; scope mismatches with SNB cubes are a G45 item.
3. Fields (`financeos.data.bank_extracts.FIELDS`): balance-sheet lines from the annual report under the
   Swiss accounting rules (FINMA AO / RelV-FINMA line names), capital and liquidity from Pillar 3 KM1 at
   31.12.2025. LCR and HQLA are the Q4 2025 averages reported in KM1 (rows 15-17). A field not published
   is `value: null` with a reason; nothing is estimated in the extraction files.
4. Verification: label and cell must appear on one line of the cited PDF page (`pdftotext -layout`),
   the cell must parse to the stored value, and CET1 capital / RWA must match the CET1 ratio within
   0.05 pp. A "weak" match (same page, not one line) needs a `manual_check` note. Only verified fields
   enter the model (`load_verified`).

Consequences. The sample covers the big-bank domestic entity and four SNB groups; results about the
"rest of system" node depend on the SNB aggregates (ADR-0010 point 4).

Amendment (same day, after review of the 10 extracted files).
5. Column review. Numbers grouped with spaces are ambiguous at text level (`654 593` inside `1 654 593`,
   where `1` is a note reference), and label + cell on one row cannot tell 2025 from 2024. Every value was
   therefore reviewed with `scripts/bank_extract_columns.py`: header order (2025 first, or 2024 first at
   PostFinance, Raiffeisen, SGKB) and, where printed, the change column (2025 minus 2024) confirm the
   2025 column for all balance-sheet lines. The page check requires the cell as a whole number.
6. Liquidity basis. HQLA and LCR are the Q4 2025 averages. KM1 is used where it is documented as the
   Q4 average (footnote, LIQ1 match or report text); otherwise LIQ1 4th quarter (BEKB: KM1 shows the
   31.12 value 141.9%, LIQ1 Q4 average 145.1%, LIQ1 used).
7. Line-item conventions. `due_from_banks` / `due_to_banks` are the FINMA lines without securities
   financing transactions (reverse repo / repo are separate lines; collateralised, handled later as a
   separate exposure class if needed). `cet1_capital` is KM1 row 1 as printed (Raiffeisen: standard
   regime; PostFinance: incl. CET1 used for gone-concern requirements; both noted in the files).
   `total_equity` includes reserves for general banking risks; where the balance sheet has no total,
   it is the closing total of the statement of changes in equity (noted per bank). A printed "–" is a
   nil line and parses to 0. A line printed only as separate lines (ZKB bonds and mortgage-bond loans) is
   stored as `parts`, each part cited and checked; the value is their sum.
8. Result (2026-10-03): 10 banks x 17 fields = 170 values, all verified (169 row matches, 1 manual
   check: ZKB leverage ratio, row label wraps; rows 14 and 14b print the same 7.1%).
