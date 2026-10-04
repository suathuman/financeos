# ADR-0021 Implementing ADR-0018: share reader, debtor-exact variant, EXT in clearing
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Implements ADR-0018 (closes the code part of G53); spec `docs/03_DATA_SPEC.md` section 5.0,
`docs/02_ARCHITECTURE.md`. Only choices ADR-0018 leaves open are decided here.

## Decision
1. **Shares from the cube, checked.** `financeos.data.snb.domestic_shares(babilpobgua.csv, year)` reads
   FBA and VBA for INLANDAUSLAND I, A and T, every category and A30. It refuses the cube if a value is
   missing, if I + A != T, if I > T or I < 0, or if the categories do not add up to A30 (relative
   tolerance 1e-9). No share is typed into code or config. A category with zero total gets share 0
   (every node of it then has a zero position).
2. **Rest-of-system nodes.** A rest node's reported value is the category aggregate minus the sample
   banks, so rest value x share = category domestic value - sum of sample banks' domestic estimates.
   This is the ADR-0018 rule "rest nodes use their category's domestic values directly"; tested on the
   2025 table, together with: the nodes of a category add up to the SNB domestic value.
3. **Direction.** Both main and debtor-exact methods need T_L >= T_A (true in the data: 164,371 >= 114,150
   CHF mn, 2025, report section 6). If a future snapshot has T_A > T_L, `interbank_marginals` raises; the
   other case needs its own ADR (no silent switch).
4. **ADR-0018 point 4(a) "liabilities-side exact, claims scaled up, an external debtor absorbs the
   missing claims"** is read as: every domestic liability stays in the network (volume T_L); each bank's
   domestic claims are scaled by T_L / T_A; the added claims (`asset_reclass` = a_i (T_L / T_A - 1)) are
   moved out of the bank's non-interbank assets, i.e. claims on an external debtor become interbank
   claims, so total assets and equity do not change. The engine must subtract `asset_reclass` from
   external assets under this method. Foreign liabilities are still owed to EXT; foreign claims stay
   external. Note: creditor-exact and debtor-exact network marginals are scalar multiples of each other,
   so every reconstruction method gives the same pattern and relative weights under both; they differ
   only in network volume, EXT amounts and the reclassification.
5. **ADR-0018 point 4(b)** is the old function unchanged (`method="proportional"`, reported totals,
   liabilities rescaled, no EXT); tested to give the old marginals and networks.
6. **Clearing.** `eisenberg_noe` / `picard_clearing` take `external_liabilities`: EXT is a column of the
   liability matrix without a row (owes nothing, holds nothing, never defaults). p_bar includes EXT, so a
   bank's EXT obligations bind it in clearing and EXT receives its pro-rata share
   (`external_payments`). Tested equal to clearing the matrix augmented with an explicit EXT node, and
   bit-identical to the old solver when EXT amounts are zero or absent.
7. **Default and provenance.** `interbank_marginals` defaults to `creditor_exact` and needs the shares
   (no silent fallback to the old method). `data.build` builds all three methods; `write_outputs` writes
   `manifest.json["interbank"]` (method, T_A, T_L, factor, category shares with values, per-node network
   marginals, foreign positions, EXT amounts, reclassification) and report section 6. If the marginals
   cannot be built (e.g. a missing interbank value), the table is still built and the reason is written to
   the manifest (`interbank_error`) and the report; nothing is filled in.
8. **Config.** `network.marginals` is a required key (ADR-0011: no hidden defaults); base.yaml sets
   `creditor_exact`; robustness.yaml gains `network_marginals_debtor_exact`, `network_marginals_proportional`
   and `network_acvp_only`.

## Consequences
G53 closed (code). The 2025 network volume is 114,150 CHF mn and 275,067 CHF mn of liabilities to banks
are owed to EXT (report section 6). The engine (M2 `SystemState`) must use `ext_liabilities` in p_bar and,
under debtor-exact, `asset_reclass` in external assets.
