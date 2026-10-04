# 11 — Research standards check (run at the end of every milestone)

Purpose: hold FinanceOS to the standards of the research groups closest to it (Swiss banking and
credit, financial stability, quantitative risk management, AI in finance, financial networks). Derived on
2026-10-03 from those groups' published work (see `09_RELATED_WORK.md`, "pass 3"). Named mapping is
private. This check shapes topics, methods, framing and citations, never results (CLAUDE.md section 8).

## A. Empirical banking standard (identification with Swiss data)
- [ ] Every number in the bank table is traceable to a cited page or an SNB file with sha256 (ADR-0010,
      ADR-0012, ADR-0014). Assumptions are labelled `[ASSUMPTION]` and listed in one place.
- [ ] We never claim to estimate rho or sigma from data; calibration targets are reported with sources.
- [ ] The ML-in-credit link cites the empirical literature (Fuster et al. 2022) and states what our rank
      rule shares with it and what it omits (no pricing, fixed approval share).
- [ ] Reconciliation to SNB aggregates is shown, including mismatches (scope, negative residuals).

## B. Theory standard (axiomatic quantitative finance)
- [ ] Every proposition states its assumptions, has a proof or a clearly marked numerical result, and a
      test. `[VERIFY]` items are listed in the theory note and closed or kept visible.
- [ ] Systemic loss and capital are compared with the risk-measure literature where relevant
      (acceptance sets, model-risk capital, Farkas et al. 2020) before policy claims (P3).
- [ ] Null and boundary results are reported with the same prominence as positive ones.

## C. Network standard (balance-sheet-consistent valuation)
- [x] Clearing results are cross-checked against an independent open implementation (NEVA, Barucca et al.
      2020) on shared test networks (build plan M2). Done 2026-10-04 for EN with EXT (ADR-0024); extend
      when default costs or other valuation functions enter the engine.
- [ ] Every network result is a band over reconstructed networks (maxent, min-density, ensemble); the
      reconstruction is never presented as observed exposures.

## D. AI-in-finance standard
- [ ] The error structure (borrower-level vs model-level common error, G46) is chosen a priori with
      external evidence (e.g. Huang, Menkveld & Yu 2026: lower dispersion and systematic shifts of AI
      outputs), documented in an ADR before results, and the alternative is run as robustness.
- [ ] Provider share is never mapped to rho as if measured (ADR-0009 point 4).

## E. Reproducibility and integrity
- [ ] `make check` green; every result has a manifest (git hash, clean tree, config, seed, data digests).
- [ ] No "first/only/nobody" claims (Hard Rule 4); citations carry a verification status.
- [ ] Outputs about simulated failures use groups or suppress small cells, since anonymous labels plus
      category and size can re-identify a bank (G52, Hard Rule 6).

## Log
| Date | Milestone | Weakest items | Action |
| --- | --- | --- | --- |
| 2026-10-04 | M2 (partial) | C1 met for EN + EXT (NEVA + LP/MILP, ADR-0024); C2 band now wider after intragroup netting but its inputs await the local page check (G63); robustness row (b) infeasible (G61) | Page check G63, decide G61, then `SystemState` and default costs (extend C1 to them) |
| 2026-10-03 | M1 end | D1 decided a priori (ADR-0017); C1 NEVA and E3 still open | Theory extension with theta (M2) before engine use |
| 2026-10-03 | M1 (partial) | C1 no independent clearing cross-check; D1 G46 open; E3 re-identification | NEVA cross-check task (M2); G46 ADR before M3 with external evidence; G52 |
