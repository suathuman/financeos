# Changelog
All notable changes. Semantic versioning. Dates in ISO format.

## [Unreleased]
- Docs: related-work pass 1 (G34). All URLs in 09 tagged [UNVERIFIED] (WebFetch blocked by egress proxy);
  WebSearch existence checks and new candidates logged in `related_work_search.md`; Sahoo & Sahoo title
  corrected note; gaps G38 (closest-related positioning) and G39 (egress) added.

- Docs: verification pass 2 (local): 09 rebuilt with OPENED / DOI-VERIFIED / EXISTS status; ADR-0009
  positioning vs Sahoo & Sahoo (2026); new contribution sentence; G34/G38/G39 closed, G40/G41 opened.

## [0.0.2] - 2026-10-03
- Tooling: uv lockfile, Python 3.12 pin, ruff/mypy/pytest config (strict markers, warnings as errors),
  GitHub Actions CI with private-data guard, cloud SessionStart setup hook.
- engine.clearing: scale-free active-set Eisenberg-Noe solver + `picard_clearing` reference; tests.
- network.reconstruct: `reconcile_totals`, `check_feasible`; no silent rescaling; property tests.
- ADR-0007: corrected neutrality invariants; `accuracy_gain` = sigma_H - sigma_A; L_sys default costs
  switchable. Theory invariant tests added.
- ADR-0004 accepted (Apache-2.0 / CC-BY-4.0, repo private); ADR-0008 P2 inference rule (kappa=0 primary,
  cross-fitting for alpha*, Holm over <=4 primary cells); CLAUDE.md section 8 decision authority.
- Docs: personal items moved to private/; new gaps G32-G37; skeleton ablations/robustness configs.

## [0.0.1] - 2026-10-02
- Project kit: CLAUDE.md, specs, build plan, gap register, ADRs.
- Working code: theory toy model (one-factor shared-AI credit errors), Eisenberg-Noe clearing,
  linear DebtRank (diagnostic), maximum-entropy network reconstruction; 10 tests green.
