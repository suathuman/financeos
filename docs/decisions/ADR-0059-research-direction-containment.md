# ADR-0059 Research direction after the PD-channel findings: containment by regulation, a second jurisdiction, a reusable disclosure layer
Date: 2026-10-07. Status: ACCEPTED. Scope: Suat's instruction of 2026-10-07 to keep developing the project along what
is found and learned (CLAUDE.md section 8: scope additions need his approval; this is that approval for the lines
below). Claude decides the design under delegation; Suat can reverse any point.
Written before any run of the lines below. The P2 test and its pre-registration path are unchanged; nothing here is
chosen for its effect on P2.

## Context
Results so far: no credit-driven failure at the base calibration (`pilot_v1`, `pilot_v2`); the PD-bias channel moves
the requirement but no bank breaches 8% (`pd_pilot_v1`); the Swiss sectoral mortgage floor binds at all three IRB
banks (ADR-0057) and 6 of 10 sample banks are on the standardised approach. The project question "when does
privately rational AI adoption make banking fragile?" therefore has a second, policy-facing half that the data
already partly answer: how much of the risk do the rules contain, and where does it remain?

## Decision
1. **Primary question extended (Q-C, containment).** Next to P2: for each channel (accept / reject, PD-bias via
   capital, provisions, limits), the share of the shared-model effect that the Swiss rules remove (standardised
   approach, sectoral and output floors, buffers / going-concern requirements), measured as the difference between
   the outcome with and without each rule element, every element a pre-specified row. A result "the rules contain it"
   is a finding, reported with the same weight as its opposite.
2. **Second jurisdiction (scope addition).** A comparison system without the Swiss sectoral mortgage floor and with
   the EU phase-in of the output floor, built from public Pillar 3 data of EU banks. Before any code: a data ADR
   (which banks, which documents, the EU floor rules and phase-in read from the legal text [VERIFY]) and a gap entry.
   No EU number is used before it is read and checked like the Swiss data.
3. **Reusable disclosure layer.** The cell-level, page-referenced reading of Pillar 3 tables (OV1, CR6, CMS1 / CMS2,
   KM1, going-concern tables) becomes a documented module with a schema per table and automatic consistency checks
   (e.g. CMS2 total a = OV1 lines 3 + 5 + 5a; ADR-0057), so that the bank table can grow (G43) and a second
   jurisdiction reuses it. Research infrastructure: every engine number keeps its provenance (Hard Rule 2).
4. **Where the remaining risk is looked for, each with an ADR before its run:** smaller banks (G43, 20-30 banks),
   corporate books (no sectoral floor), provisions (G127, expected-loss banks), stress rows (ADR-0038 pt 14).
5. **Outputs** (docs/10_OUTPUT_DOCUMENTS.md to be updated by the next writing session): a working paper on P2 and
   Q-C; a two-page supervisor brief (containment by channel, headroom to floors and requirements, model
   concentration); figures from the engine with manifests. No real bank named as a failure candidate (Hard Rule 6).

## Why
The findings so far point to regulation as the decisive variable; measuring its containment answers a supervisor's
question whatever the sign, keeps the P2 test intact, and the second jurisdiction tests whether the Swiss result is
a property of shared models or of Swiss rules.

## Consequences
- Gaps opened: G131 (Q-C rows per rule element), G132 (EU comparison data and rules), G133 (disclosure-layer
  module). The next cloud session numbers its ADRs from ADR-0060 and its gaps from G134.
- STATUS "Opportunities" re-ranked accordingly.
