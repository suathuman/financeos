# ADR-0081 Bank sample switch: named samples (10-bank v1, 30-bank v2), every run records which one
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8; scope: ADR-0059 pt 4,
ADR-0080). Suat can reverse any point. Local session (no credit). Written before any engine run with the 30 banks;
the design is chosen so that every result already in `docs/results/` stays reproducible, not for any effect.

## Context
ADR-0080 staged 20 page-checked extracts; PR #29 staged their SNB entries, KM1 requirements and SA-only evidence;
ADR-0082 checks them against each other. `data.build` reads every YAML in `data/external/banks/2025/`, so moving the
files changes the bank table, the rest nodes and with them every golden test and every registered pilot's input.

## Decision
1. **Named samples.** `data/external/banks/samples/2025_v1.yaml` lists the 10 banks of ADR-0012 and
   `2025_v2.yaml` the 30 banks (v1 + ADR-0080). All 30 extracts live in `data/external/banks/2025/`; the sample
   file decides which of them are sample banks. A sample file is part of the build inputs (sha256 in the
   manifest), so a run records the sample it used.
2. **Build.** `data.build.build(..., sample=)`: the extracts of the listed banks only; a listed bank without an
   extract, SNB entry, IRB coverage entry or requirement entry fails the build (as today). Rest nodes = SNB category
   aggregate minus the listed banks of that category, so the v2 rest nodes are smaller and the reconciliation
   report is regenerated per sample. Default `sample` = v1, so every existing call, golden file and registered
   pilot is unchanged bit for bit (tested).
3. **Experiments.** A config key for the sample (default `2025_v1`) is added with the first v2 pilot and its ADR,
   not here: until G152 is resolved v2 is not usable by the engine, and adding a required key now would change
   every registered config's hash for nothing. `runner.load_state` / `load_coverage` / `pdreport` use the default.
4. **Data merge.** The staged files are merged into the committed ones (`snb_list_2025.yaml`,
   `irb_coverage_2025.yaml` with `approach: sa_only`, evidence and OV1 total; `capital_requirements_2025.yaml`
   with the KM1 entries; extracts and `verification.json` into `2025/`); `staging/` is emptied. The requirement
   r_i of the 20 banks is KM1 12e with `lower_bound: true` (no Pillar 2 add-on stated at any of them; ADR-0058
   pt 1). FINMA category: stated where stated, else the `inferred` value of ADR-0082 (labelled).
5. **Checks before any v2 run** (tests): the v2 build passes every existing build check (SNB list, partition, rest
   nodes reported per category and field, intragroup structural zeros incl. Baloise Bank's parent pair),
   `data.floors` C1-C5 unchanged (IRB banks are the same three), ADR-0082
   checks pass, and v1 reproduces the current bank-table digest.
6. **Labels.** The 20 banks get the same anonymised public labels as the first ten (hash labels, Hard Rule 6); no
   output names a bank.

## Result (appended 2026-10-08, after the build, before any engine run)
- v1 reproduces the bank-table digest of main 9a057f2 (`5739e2db...`, pinned in a test); v2 builds with 30 banks;
  `data.floors` C1-C5 and the ADR-0082 checks pass.
- Valiant: the SNB lists Valiant Bank AG with highest group entity Valiant Holding AG, while the extract is the
  holding's consolidated group. New SNB-list key `scope_uid` (the UID whose consolidated accounts the extract
  covers): when it equals the highest group entity and the extract is group scope, the parent pair is a
  structural zero (tested; without the key the build rejects the structural zero as before). Baloise Bank: no
  highest group entity in the SNB list, so its structural zero passes unchanged.
- **Not as expected (G152): the v2 rest node "cantonal banks" is negative** (total assets -4,628.4, equity -1,587.3,
  mortgages -4,252.7, corporate loans -743.8, customer deposits -3,659.1, liquid assets -2,578.3 CHF mn). v2 holds
  21 cantonal banks, several at group scope, while the SNB category aggregate is parent-company: the group-scope
  excess (subsidiaries, some in other SNB categories) is now larger than the three cantonal banks outside v2. v2
  is therefore not used by the engine until an ADR fixes the scope basis (parent-company figures for group-scope
  cantonal banks, or a stated alternative); nothing is clipped.

## Consequences
- G43: v2 builds and passes its checks; usable after G152. The first v2 pilot (cloud) needs its own design ADR.
- A rest node that becomes negative for some field in v2 is a data fact to report (it would mean the sample
  exceeds the SNB category aggregate on that field, e.g. through scope differences of group-scope banks); it is
  not clipped silently.
