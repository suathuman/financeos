# ADR-0080 Bank-table extension (G43): selection rule for 20 additional banks, staging, and what stays out
Date: 2026-10-07. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8; scope: ADR-0059 pt 4).
Suat can reverse any point. Local session (no credit). Numbering: local ADRs use the block ADR-0080+ and gaps G150+
while the cloud session of 2026-10-07 uses ADR-0060+ / G134+.
Written before any extraction of the new banks' balance sheets and before any engine run with them; the rule uses
only the SNB category, size and data availability, never an outcome.

## Context
The sample has the 10 largest domestically focused banks (ADR-0012). The SNB expects losses below the minima at "a
few smaller banks" (FSR 2026, pp. 41-42), which the sample cannot show (audit 2026-10-06, verdict 2 (iii)). A
screening of the candidates (local, 2026-10-07; each bank's 2025 annual report and 31.12.2025 Pillar 3 disclosure
opened on its own website) found every candidate on the standardised approach or in the small-bank regime.

## Decision
1. **Population.** SNB categories (bank list 2025, `verzbankenkonzern.en.xlsx`) "Cantonal banks" and "Regional and
   savings banks", the banks whose business the engine's channels describe (mortgage and SME lending funded by
   deposits). "Other banking institutions" are not added (consumer finance, WIR, subsidiaries of sample banks: Bank
   Cler is consolidated by a sample bank); the two already in the sample stay.
2. **Large stratum: the 15 largest by total assets** (KM1 consolidation basis of each bank) not in the sample:
   Aargauische KB, Valiant, Basellandschaftliche KB, Graubündner KB, Thurgauer KB, BCGE, BC Fribourg, Schwyzer KB,
   BC du Valais, BancaStato, Zuger KB, BC neuchâteloise, Schaffhauser KB, Baloise Bank, Glarner KB.
3. **Small stratum: 5 banks of FINMA category 4-5 below CHF 5 bn total assets that publish risk-weighted assets**
   (the engine needs RWA): Urner KB, BC du Jura, Regiobank Solothurn, Alpha RHEINTAL Bank, Zürcher Landbank (if its
   disclosure gives RWA; otherwise the next smallest category 4-5 bank of the screening that does). Banks in the
   small-bank regime (no RWA, simplified leverage ratio only) cannot enter a risk-weighted stress test; their
   exclusion is a data limitation (G150), not a choice about results.
4. **Scope per bank** = the basis of its KM1 (group where only group figures are disclosed: Valiant, Basellandschaftliche
   KB, BancaStato; recorded in the extract). Every cell is read like the first ten (ADR-0010, ADR-0012: page, label,
   cell, automatic page check `scripts/verify_bank_extracts.py`, column review); image-only tables (BCGE) are typed
   from the page and checked twice, flagged `manual_check`.
5. **Staging.** The new extracts go to `data/external/banks/staging/2025/` and are not read by `data.build` until a
   follow-up ADR switches the sample (with the SNB list, IRB coverage `sa_only` entries and the capital requirements
   of the new banks). Reason: a running cloud session tests bit-for-bit identity against the 10-bank state; the switch
   comes after its merge, with the rest-node reconciliation re-run.
6. **Screening limitation.** Candidates were ranked from the banks' 2025 reports, but the screen started from the SNB
   list of 2020 totals (the 2025 list has none); a bank that grew past a candidate since 2020 could be missed (G151).

## Extraction result (appended 2026-10-07, after extraction, before any engine run; no point above changed)
All 20 banks extracted to staging; `scripts/verify_bank_extracts.py data/external/banks/staging/2025`: 17/17 cited
fields pass for every bank (plus the parent pair as structural zero); three weak matches (label wrapped around the
number: regiobank_so hqla, tkb leverage_ratio, zlb total_equity) carry `manual_check` and were re-read locally. All
five small banks publish RWA, so no replacement was needed. Reading rules made uniform: leverage ratio = KM1 row 14b
(without the temporary central-bank exemption) where both are printed (equal at every bank except blkb: 9.39% vs
7.42%, 7.42% used, it equals T1 / LRD); LCR and HQLA = Q4 averages (LIQ1 where KM1 differs, ADR-0012 pt 6);
`total_equity` = closing total of the statement of changes in equity where the balance sheet has no subtotal; cash
bonds excluded from bonds; supervisory category inferred from the KM1 buffer row where not stated (noted per file).

## Consequences
- Gaps: G150 (small-bank regime banks without RWA), G151 (screening basis). G43 stays PARTLY CLOSED until the switch.
- The sample becomes 30 banks: 10 + 15 + 5; the IRB count stays 3 (all 20 new banks are on the standardised approach).
