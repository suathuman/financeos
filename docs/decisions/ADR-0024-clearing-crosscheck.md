# ADR-0024 Clearing cross-check against NEVA and an LP/MILP reference (docs/11 C1)
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.

## Context
docs/11 C1 and build plan M2 require `engine.clearing` (Eisenberg-Noe with the external creditor EXT,
ADR-0018/0021) to be cross-checked against an independent open implementation on shared test networks.
The session instruction was: try NEVA first; if it cannot be installed, write Eisenberg-Noe as an
independent LP and document which was used.

## Decision
1. **NEVA was installed and is the primary reference.** Source: github.com/marcobardoscia/neva (the code
   URL in docs/09), cloned in the cloud session on 2026-10-04, pinned to commit
   6ced7f709a99e219db6861dd79e1c79d64f2a548 (2020-06-02, "Updated references and version"; package version
   0.3). Not on PyPI. It is an optional extra `crosscheck` (`[tool.uv.sources]` pin, `uv.lock`), imported
   only by `financeos.engine.crosscheck`, the tests and the report script, never by the engine. License
   LGPLv3: used unmodified as a separate test dependency, not vendored or redistributed with our
   Apache-2.0 code (ADR-0004).
2. **Mapping.** NEVA's Eisenberg-Noe valuation function treats external liabilities pari passu with
   interbank ones (Lbar = interbank + external). EXT is mapped (a) as NEVA external liabilities
   (`neva_clearing`) and (b) as an explicit NEVA bank with no liabilities that holds the EXT claims
   (`augmented=True`). Payments are p_i = V(E_i) x pbar_i. NEVA iterates from book equity until the summed
   relative equity change is below 1e-14 (max 1e6 iterations; hitting the cap is an error).
3. **Second, method-independent reference.** NEVA, like the engine's fallback, iterates a fixed-point map
   from the top, so an optimisation reference was added: the greatest clearing vector is the unique
   maximiser of sum(p) over post-fixed points p <= Phi(p) (Tarski; our derivation, the Eisenberg & Noe 2001
   optimisation statement is [VERIFY]). LP for e >= 0 (scipy `linprog`, HiGHS, feasibility tolerance 1e-10
   on inputs scaled to <= 1); with negative external assets an exact MILP with one binary per such bank
   (`milp`, MIP gap 0), then the LP with the MILP's zero-payers fixed (the MILP's default feasibility
   tolerance alone gave differences up to 7.5e-7 in a pilot).
4. **Shared test networks** (`financeos.engine.crosscheck`): 8 hand-made networks with answers derived by
   hand (incl. a ring with non-unique clearing vectors, a defaulter cycle with EXT, negative external
   assets); random networks (Hypothesis in the tests, 500 seeded draws in the report; scale 1-1e6, EXT,
   negative external assets); 2025 networks (maxent, ACvP-prior, greedy, ensemble draws) for the main
   specification and row (a), with uncalibrated shock scenarios that only create defaults (no shock;
   uniform loss 2 / 5 / 10 % of non-network assets; each node's equity plus 5 % of its non-network assets).
   External assets in the 2025 cases are net of senior non-bank liabilities (e = equity + reported due to
   banks - network claims), so a node defaults without a shock only if its equity is negative.
5. **Tolerance.** max_i |p_engine - p_ref| <= 1e-9 x max(max pbar, 1) (`CROSSCHECK_RTOL`). The binding
   bound is the engine's own acceptance of a fixed-point residual of 1e-9 x max pbar; NEVA's stopping rule
   and the LP tolerance are far inside it. Failing it fails `make check` (tests) and `make crosscheck`.

## Result (report docs/reports/clearing_crosscheck.md; tests/test_clearing_crosscheck.py)
All references agree with the engine to at most 1.1e-14 relative to max pbar on every network family; the
hand-made answers are reproduced to 3e-17. One hand derivation in the first draft of the test cases was
wrong (negative external assets case); all four implementations agreed with each other against it, the
derivation was corrected. Main-specification 2025 networks: max differences 2.6e-16 (NEVA) and 4.4e-16
(LP/MILP) over 132 cases in the test-only copy (ADR-0023 point 2); the committed report shows row (a) until
the local page check.

## Consequences
docs/11 C1 met for the clearing step as implemented (EN with EXT, no default costs, no fire sales). When
the engine adds deadweight default costs (Rogers-Veraart) or other valuation functions, extend the
cross-check (NEVA has a Rogers-Veraart valuation function) before using them for results.
