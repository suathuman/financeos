# STATUS (update at the end of every session)

**Date:** 2026-10-03 · **Milestone:** M0 · **Version:** 0.0.2 (+ unreleased docs)

## Done
- 2026-10-02: kit, specs, ADR-0001..0006, theory toy, EN clearing, linear DebtRank, maxent RAS.
- 2026-10-03 bootstrap audit (local session, no cloud credit used):
  - Environment: uv + `uv.lock`, Python pinned to 3.12, `make setup` = `uv sync --all-extras`.
  - `make check` was actually red before (ruff E741/E702); now green: 23 tests (ruff, mypy, pytest).
  - Clearing: scale-free active-set solver with Picard fallback (the old absolute tolerance 1e-12 could
    fail at CHF-mn scale); property test vs Picard reference; scale-invariance regression test.
  - Maxent: no more silent rescaling of totals (`reconcile_totals` returns the factor for provenance);
    zero-diagonal feasibility check with a clear error.
  - Spec fix ADR-0007: the old invariant "rho=0 and alpha=0 identical" was wrong; replaced by two
    correct neutrality invariants (tested). `accuracy_gain` defined as sigma_H - sigma_A.
  - CI workflow (ruff/mypy/pytest + private-data guard). Private repo github.com/suathuman/financeos;
    first CI run green on a clean clone (run 37117715368) -> M0 acceptance met for CI/lockfile.
  - Cloud SessionStart hook installs the environment automatically in cloud sessions.
  - Skeleton configs: ablations.yaml, robustness.yaml. Personal items moved to private/.
- Smoke check (not a result): toy sweep shows an interior adoption optimum only for gamma = 3 with the
  smaller accuracy gain; linear and quadratic costs give argmin alpha = 1. Re-derive in M1.
- 2026-10-03 cloud session: `make check` green (23 tests), SessionStart hook environment OK. Related-work pass 1
  (branch m0-related-work): WebFetch blocked by egress proxy for all 19 URLs -> all tagged [UNVERIFIED];
  WebSearch confirmed existence/metadata only; searches logged. Database-specific queries not run.

## Next
M0 remainder: open the originals (Suat locally, or a session with the hosts allowed; G34, G39) and run the five
database queries. Then M1, starting with the config loader (G35). Read Sahoo & Sahoo before the theory note (G38).

## Blockers / decisions for Suat
- Network: scholarly/regulator hosts are blocked in cloud sessions (G39). Allow them in the environment, or open the URLs in docs/09 yourself.
- Otherwise none open. Decided under delegation (2026-10-03), reversible by Suat: ADR-0004 license,
  ADR-0007 invariants/accuracy_gain, ADR-0008 P2 inference rule + kappa.
- Publishing the repo stays Suat's decision.

## Budget (cloud credit 250 USD, expires 2026-11-05 08:59 CET)
| Date | Session / task | Spent (USD) | Remaining (USD) |
| --- | --- | --- | --- |
| 2026-10-03 | Local bootstrap (not cloud) | 0 | 250 |
| 2026-10-03 | Cloud: related-work pass 1 | not shown in session [UNKNOWN] | [UNKNOWN] |

## Weak points (hostile referee)
1. P2 may be read as "convexity assumed". Plan: show EXT -> 0 without convex channels.
2. rho/sigma not observed. Plan: interval mapping + full sweep.
3. Network reconstruction uncertainty. Plan: ensemble bands.
4. Closest related work (Sahoo & Sahoo 2026) may already state the correlation-vs-variance condition; unread (G38).
