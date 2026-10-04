# ADR-0022 Intragroup interbank positions are removed from the contagion network (closes G59)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Numbering: ADR-0021 is the EXT implementation note of PR #9.

## Facts (checked locally against the source PDF)
- UBS Switzerland AG standalone financial statements 2025 (sample file `ubs_ch`, doc `ar`), Note 28
  "Related parties", printed page 33 (PDF page 35), table "Related parties", column 31.12.25, CHF m:
  "Qualified shareholders" (footnote 1: UBS Group AG and UBS AG), "of which: due from / to banks":
  amounts due from **1,443**, amounts due to **76,119**. Subsidiaries (footnote 2): due from / to banks
  4,957 / 685. Affiliated entities (footnote 3): 358 / 240.
- The same bank reports due from banks 10,109 and due to banks 82,622 (bank table, ADR-0012). So 92% of its
  interbank liabilities are owed to its parent bank. UBS Group AG is a holding company, not a bank, so the
  "due to banks" line of qualified shareholders is with UBS AG [ASSUMPTION, stated in the note's footnote
  only as "qualified shareholders"]. UBS AG is a bank in the SNB big-bank category (G15), the same
  category as UBS Switzerland AG.
- SNB big-bank category 2025 (babilpobgua): domestic due from banks 82,419, domestic due to banks 119,697.
  The parent-subsidiary pair alone (1,443 + 76,119 = 77,562 in each direction, counted once by each entity)
  is 94% of the category's domestic claims. This is why one rest node held 0.987 of the network volume
  (G59, PR #9).
- The other nine sample banks have no parent bank in Switzerland (cantonal banks, a cooperative group
  reported consolidated, banks owned by non-bank companies). The SNB bank list (`verzbanken.en.xlsx`) has a
  column "UID of the highest" (ultimate parent) that identifies parent links for all banks.

## Decision
1. **Main specification: positions between a bank and its parent bank are not interbank contagion
   exposures and are removed from the network.** A group is supervised and resolved as a group (FINMA
   consolidated supervision, too-big-to-fail regime); a default of the subsidiary on its parent is not the
   bilateral contagion channel the network is meant to measure, and leaving it in turns the Swiss domestic
   network into a single intragroup link.
2. **What is removed.** For a sample bank b whose parent is a bank in Switzerland (identified from the SNB
   list's ultimate-parent UID, confirmed by the related-party note): p_b^A = "qualified shareholders, of
   which due from banks", p_b^L = "... due to banks" (related-party note, verified with the page check of
   ADR-0012). [ASSUMPTION] both are domestic positions with the parent, and the parent reports the mirror
   positions in its own due to / due from banks. With parent category c':
   - bank b: claims a_b - p_b^A, liabilities l_b - p_b^L enter the domestic split;
   - category c' domestic and total values (FBA and VBA alike) are reduced by p_b^A + p_b^L (b's own
     position and the parent's mirror position, both in the category when c' = c; if c' != c, b's side
     is removed from c and the mirror side from c');
   - domestic shares are recomputed from the netted category values (ADR-0018 point 1 otherwise unchanged);
   - rest-of-system nodes are netted category values minus the sample banks' netted estimates.
   Any negative intermediate value is an error, not clipped.
3. **No balance-sheet number changes.** The removed claims stay as external assets valued at book (the
   parent is not shocked through the network); the removed liabilities are owed to `EXT` (ADR-0018 point 3)
   and bind the subsidiary in clearing. Group support (parent capital injections) is not modelled
   [ASSUMPTION]; this is conservative for the subsidiary.
4. **Subsidiaries and affiliated entities stay in the main network**, because their SNB category is not
   identified from the note. Robustness rows: (a) intragroup kept (PR #9 behaviour, ADR-0018 only); (b) also
   remove subsidiary and affiliated bank positions, counterpart in the bank's own category.
5. **Provenance.** p_b^A, p_b^L with page, label and cell go into the bank extract (verified locally like
   every other field) and into the manifest and reconciliation report section 6.

## Expected effect (arithmetic from the facts above, not a model result)
Big-bank category domestic claims fall from 82,419 to 4,857 and domestic liabilities from 119,697 to
42,135; all-bank T_A from 114,150 to 36,588 and T_L from 164,371 to 86,809. The network becomes smaller
and much less dominated by one node.

## Consequences
Code (cloud task): extract schema gets optional fields `parent_bank_due_from_banks`,
`parent_bank_due_to_banks` (values above for `ubs_ch`, 0 with reason "no parent bank in Switzerland" for
the others); `domestic_shares` and `interbank_marginals` take the netting; tests: netted category sums,
no balance-sheet change, robustness rows (a) and (b), error on negative values. Local: page-check the new
fields and confirm the "no parent bank" reason for the nine other banks from the SNB list column.

Implemented 2026-10-04 (ADR-0023): extract fields, parent link and c' from the SNB list, netting, robustness
rows. Main T_A / T_L reproduce the expected 36,588 / 86,809 (rounded); row (b) is refused by point 2
(negative big-bank domestic claims, G61). Page check of the new fields pending (G63).

## Amendment 2026-10-04 (closes G61, G62; local check of the SNB list, no model result involved)
Robustness row (b) (point 4) is dropped; row (a) "intragroup kept" is the only intragroup robustness row.
Reason, from data only:
- SNB list `verzbankenkonzern.en.xlsx`, sheet 2025_Banks_group_entities: the banks in Switzerland whose
  highest group entity is UBS Group AG are UBS AG (Big banks), UBS Switzerland AG (Big banks), BANK-now AG
  (Other banking institutions) and the Swiss branch of UBS Europe SE (Branches of foreign banks). Of the
  subsidiaries in Note 28 footnote 2 only BANK-now AG is a bank in the list; the other affiliated entities
  that are banks are mostly outside Switzerland, so their positions are not domestic.
- Even with the subsidiary pair placed correctly, the sample bank's own side does not fit the category:
  its parent, subsidiary claims (1,443 + 4,957) plus the parent's mirror claim (76,119) are 82,519, more
  than the big-bank category's reported domestic claims (82,419). The note's "due from banks" and the
  SNB domestic split are not on the same basis for these positions, so any row (b) would rest on a guessed
  allocation. The robustness value of row (b) is small (6,240 CHF mn of 36,588 after the main netting).
The `group_removed` option stays in the code and its refusal stays tested; the config row is removed. The
nine other banks' related-party rows (G62) are therefore not needed.
