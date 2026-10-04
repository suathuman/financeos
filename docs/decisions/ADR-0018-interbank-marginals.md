# ADR-0018 Interbank marginals: domestic shares and an external creditor node (closes G53)
Date: 2026-10-03. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.

## Facts (SNB cube babilpobgua, snapshot data/external/snb/2026-10-03, year 2025, CHF mn)
`INLANDAUSLAND` splits amounts due from banks (FBA) and due to banks (VBA) into domestic (I) and foreign
(A) counterparties per bank category. All banks in Switzerland (A30):

| line | domestic | total |
| --- | ---: | ---: |
| due from banks (FBA) | 114,150 | 201,845 |
| due to banks (VBA) | 164,371 | 389,216 |

So (a) a large part of both lines is foreign, and (b) even the domestic parts do not match: reported
domestic interbank liabilities exceed reported domestic interbank claims by 50,221 (44%), although the
reporting population covers all banks in Switzerland. The mismatch is a reporting asymmetry, not a
modelling error. (Values read from the committed CSV with the dimension codes above; the engine code
must read them from the cube, not from this table.)

## Decision
1. **Domestic only.** The interbank network contains only domestic interbank positions. A bank's
   domestic claims / liabilities are its reported due_from_banks / due_to_banks times its SNB category's
   domestic share (FBA I/T, VBA I/T) [ASSUMPTION: same share for every bank in a category]. Rest-of-system
   nodes use their category's domestic values directly.
2. **Foreign claims** are external assets of the bank (not interbank). Foreign banks are not shocked in
   the model; their claims are valued at book unless a scenario says otherwise.
3. **Creditor side is exact; the excess goes to an external creditor node.** The network is built on the
   creditors' reported domestic claims (total T_A). Each bank's domestic liabilities are split
   proportionally: the part l_j * T_A / T_L is owed inside the network (marginals for reconstruction),
   the rest is owed to one external creditor node `EXT` (no balance sheet, never defaults, receives its
   clearing payments). Foreign liabilities are also owed to `EXT`. So every bank keeps its full reported
   obligations (clearing p_bar includes EXT), and every bank keeps its reported claims (no exposure is
   invented or deleted). The old proportional rescaling (ADR-0016 pt 6) deleted 48% of borrowing from
   the balance sheets; it is replaced.
4. **Robustness.** (a) Liabilities-side exact (claims scaled up, an external debtor absorbs the missing
   claims), (b) no EXT node with proportional rescaling (old placeholder). Both reported in the
   robustness section; the main specification is point 3.
5. **Provenance.** The build writes the category shares, T_A, T_L and the EXT amounts per bank to the
   manifest and the reconciliation report.

## Why
- Point 3 does not change any reported balance-sheet number, which the data spec requires
  (03_DATA_SPEC: "Reconcile to SNB aggregates"; Hard Rule 1).
- Contagion through the network runs from debtors to creditors through claims; using reported claims as
  the network volume keeps creditors' exposures as reported. Excess obligations still bind the debtor
  in clearing, so solvency is not flattered.
- Choosing one side to be exact is unavoidable when the data disagree; the alternative is a robustness row.

## Consequences
Code change (cloud task): `interbank_marginals` returns domestic marginals and EXT liabilities;
`engine.clearing` gets an external creditor column; tests: totals, no balance-sheet change, clearing
with EXT equals clearing of the augmented matrix.

Implemented 2026-10-04 (ADR-0021): `domestic_shares`, `interbank_marginals(method=...)`, EXT column in
`engine.clearing`, provenance in the bank-table manifest and report section 6.
