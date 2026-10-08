# ADR-0083 Rest-node basis by category scope (closes G152): SNB group-basis aggregate where the sample has a group-scope bank
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Local session (no credit). Written after the v2 build showed the problem (ADR-0081 result) and before any engine run
on v2; the rule is chosen for consistency of scope, not for any outcome, and v1 is left as it is.

## Context
A rest node is the SNB category aggregate minus the sample banks of that category (ADR-0014). The aggregate used so far
is the parent-company one (`babilpobgua`), while several sample banks are at group scope (their KM1 basis). With 10
banks the group-scope excess was absorbed by large rest nodes (flag `scope_mix`, G45). In sample 2025_v2 (21 cantonal
banks) the excess exceeds what remains of the category, and the cantonal rest node became negative in six fields
(G152). The SNB also publishes the same categories on a group basis (`babilpobgka`, already in the snapshot and
already shown in the reconciliation report).

## Decision
1. **Rule (`rest_basis: by_scope`, set in the sample file).** For a category with at least one group-scope sample
   bank, the rest node is the SNB group-basis aggregate minus the sample banks; otherwise the parent-company aggregate
   minus the sample banks. The canton room of the regional mortgage split uses the same aggregate. Reason: a
   group-scope bank must be subtracted from an aggregate on the same basis; parent-scope sample banks are banks
   without consolidated subsidiaries, for which group and parent figures coincide.
2. **Big banks (G15) keep the parent basis** in v2 by the rule (the sample bank there is parent scope). The group basis
   would be wrong there: it eliminates the intragroup interbank positions of a group whose other entities are not in
   the sample (group basis gives a negative rest of -52,168 CHF mn in interbank liabilities).
3. **v1 keeps `rest_basis: parent`** (the default without the key), so its bank table and every result built on it
   stay identical (digest pinned in a test). The two bases are not mixed within one sample.
4. **Reporting.** The reconciliation records the basis per category and the aggregate used (`snb_used`); the A30
   totals in the manifest compare the nodes with the aggregates actually used; `scope_mix` is flagged only where a
   group-scope bank is subtracted from a parent aggregate.

## Result (v2, before any engine run)
Categories on the group basis: cantonal (G10), regional (G20), Raiffeisen (G25); all others parent. No negative rest
node remains except the Raiffeisen equity residual of -94.8 CHF mn that v1 already has. Node totals equal the
aggregates used (tested).

## Consequences
- G152 closed. v2 is usable by the engine; the first v2 pilot needs its own design ADR and a config key for the
  sample (ADR-0081 pt 3).
- System totals of v2 equal the SNB group-basis totals in G10 / G20 / G25, so v1 and v2 differ in system size by
  construction as well as by sample; any v1-v2 comparison states this.
