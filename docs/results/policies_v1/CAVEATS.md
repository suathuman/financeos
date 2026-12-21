# policies_v1: caveats added after the run

- **Report re-rendered after the run.** `report.md` and `band.csv` were rebuilt from the unchanged
  `summary.csv` with `experiments.policies.rerender` at commit c605ee2 (the run itself is commit 2d9741f in
  `manifest.json`). Changes: dCredit labelled as a decimal share of new-lending capacity (it was labelled CHF mn);
  identity checks added (no-failure row: change in L_sys = change in direct credit loss; book split linear in s;
  cap 0.25 below the largest bank's asset share = alpha 0); a note that the direct credit loss carries the
  housing feedback and that ES_0.95 is descriptive. No value changed.
