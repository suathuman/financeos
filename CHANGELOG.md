# Changelog
All notable changes. Semantic versioning. Dates in ISO format.

## [0.0.2] - 2026-10-03
- Tooling: uv lockfile, Python 3.12 pin, ruff/mypy/pytest config (strict markers, warnings as errors),
  GitHub Actions CI with private-data guard, cloud SessionStart setup hook.
- engine.clearing: scale-free active-set Eisenberg-Noe solver + `picard_clearing` reference; tests.
- network.reconstruct: `reconcile_totals`, `check_feasible`; no silent rescaling; property tests.
- ADR-0007: corrected neutrality invariants; `accuracy_gain` = sigma_H - sigma_A; L_sys default costs
  switchable. Theory invariant tests added.
- Docs: personal items moved to private/; new gaps G32-G37; skeleton ablations/robustness configs.

## [0.0.1] - 2026-10-02
- Project kit: CLAUDE.md, specs, build plan, gap register, ADRs.
- Working code: theory toy model (one-factor shared-AI credit errors), Eisenberg-Noe clearing,
  linear DebtRank (diagnostic), maximum-entropy network reconstruction; 10 tests green.
