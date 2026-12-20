# ADR-0091 Demo and presentation layer: dashboard, static showcase, labelled live runs
Date: 2026-12-20. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8; implements the
"Streamlit demo v0" part of build plan M4 and `docs/06_PRODUCTS.md` sections 1-2 as far as results exist).
Suat can reverse any point. Changes no model, data, config of a past run or committed result.

## Context
The engine, data layer and pilots exist (`docs/results/`), but nothing showed them to a reader who does not run
Python: `apps/dashboard/` was empty and `make figures` exited 1. Suat asked for a demo-ready version with analyses
and charts that he can show in applications.

## Decision
1. **One package, two front ends.** `financeos.showcase` reads committed artifacts (`sources`), solves the two-bank
   theory on request (`theory_lab`), runs labelled live engine scenarios (`live`) and draws every figure
   (`figures`). `apps/dashboard/app.py` (Streamlit, `make demo`) and `python -m financeos.showcase export`
   (`make showcase`, alias `make figures`) use the same code, so the interactive and the static view cannot drift.
2. **Numbers from code only (Hard Rule 2).** Every displayed number is read from a committed file (result tables,
   manifests, bank data, gap register, ADR folder) or computed at display time; text that states a result formats
   the number it reads. The static page writes `docs/showcase/manifest.json` (git, seeds, scenario inputs, sha256 of
   the source tables).
3. **Live runs are exploratory, never results.** Base model = `pd_pilot_v3.yaml` model with the PD-bias channel off
   (no IRB input needed), maximum-entropy network of the 2025_v2 state, failure rule 8% of RWA. `severity` multiplies
   both macro loadings of both segments (1 = base calibration), the pattern of `scripts/audit_2026_10_06.py`.
   Seeds: new block `demo_live` (9,100,000 + 200, role exploratory) in `experiments/seed_registry.yaml`, so they can
   never enter a confirmatory run. Every live screen carries the label "Exploratory live run, not a result".
4. **No per-bank outcome (Hard Rule 6, G52).** Live runs return aggregates per seed only (L_sys and components,
   number of failed sample banks), and the re-identification rule of ADR-0045 pt 10 applies per live scenario: if
   any run has 1 or 2 failed banks, the deadweight cost and every L_sys component it can be recovered from are
   suppressed (at the base model this happens near severity 1.05; tested). Banks appear only with reported facts
   and under `label_public`; bank groups with fewer than 3 sample banks are shown as "Other banks" so a group label never identifies a bank (tested). Provider
   names appear only as the source of public statements (ADR-0087).
5. **Latent parameters labelled (Hard Rule 3).** rho_A and theta are labelled "latent" on every control and axis.
6. **Theory panels fixed before looking.** Static panels and slider defaults use the theory note Figure 1 grid
   (gamma x m, ADR-0015) with every other key at the scan base (phi 0.5), plus gamma 1 for Prop. 1; an earlier
   draft (commit 0b53025) defaulted to phi 5 after seeing P2 counts; corrected in a0e05e4, before the branch was pushed.
7. **Honest framing.** The demo states what the reports show (narrow theory region, null comovement test,
   containment by the floors in the base scenario and less in the stress corner, small adoption effect at the base
   calibration). The `docs/06` closing line is not shown: no confirmatory result supports it.
8. **Not built, shown as planned:** Shapley attribution, policy frontier, Time Machine, Passport explorer, Flight
   Simulator, indices screen. They need results that do not exist yet; the demo lists them under "Planned, not
   built yet" instead of mocking them.

9. **The research question on screen.** The live page shows the paired adoption effect L_sys(alpha) - L_sys(0)
   on the same seeds with a 95% interval over seeds, and a sentence formatted from it; at the base model the
   interval lies below zero (the more accurate shared model lowers loss), and the page says so.

10. **Traceability survives squash merges.** The page and manifest cite the git tree id of `src/financeos`
    (content-addressed) next to the commit id; the manifest also holds sha256 hashes of every input (result
    tables, configs, bank and SNB data) and the repository counts shown, and a test fails when any differs from
    the repository. The PDF is the same page printed by headless Chrome.

## Consequences
- `make check` lints `apps/`; tests: `tests/test_showcase.py` (readers, anonymity, live invariants alpha = 0 ->
  no rho dependence and monotone direct loss, theory Prop. 1 / Prop. 3 and P2 in at most 8 of 315 cells, the re-identification rule, every shock type, export self-contained and
  free of bank names) and `tests/test_dashboard_app.py` (every page renders headless; every control value exercised).
- `docs/showcase/index.html` is a generated file (about 5 MB, plotly.js inlined so it opens offline); regenerate
  with `make showcase` after any result change.
