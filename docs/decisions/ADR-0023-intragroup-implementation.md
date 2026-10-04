# ADR-0023 Implementing ADR-0022: extract fields, parent link from the SNB list, netting, robustness rows
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Implements ADR-0022 (code part of G59); spec `docs/03_DATA_SPEC.md` section 5.0, `docs/02_ARCHITECTURE.md`.
Only choices ADR-0022 leaves open are decided here. ADR-0022 itself is unchanged.

## Decision
1. **Extract fields.** Optional field pairs in the bank extract schema (CHF mn, related-party note, "of
   which: due from / to banks"): `parent_bank_due_from_banks` / `parent_bank_due_to_banks` (ADR-0022 p_b^A,
   p_b^L), and for robustness row (b) `subsidiary_*` and `affiliated_*`. Given in pairs. A bank without such a
   counterpart may state `value: 0` with a `reason` and no source ("structural zero"); only intragroup
   fields may do this, and only with value 0. `ubs_ch`: 1,443 / 76,119 (parent), 4,957 / 685 (subsidiaries),
   358 / 240 (affiliated), doc `ar`, PDF page 35, values as in ADR-0022 "Facts". The nine other banks:
   parent pair 0 with reason "no parent bank in Switzerland"; subsidiary and affiliated pairs not extracted
   (absent; G62).
2. **Verification stays strict.** The page check writes status `structural-zero` for a structural zero (no
   page to check); `load_verified` uses a field only if it is cited and passed, or is a structural zero with
   that status, for the very file hash. The fields were added after `verification.json` was written and the
   PDFs are local only, so every committed extract is "changed since verification" until the local page
   check is re-run (G63). **No unverified path was added to `src`.** Consequences until then: `make data`
   stops with "not verified"; the tests use a test-only copy (`tests/conftest.py`) after proving that each
   committed YAML minus the marked ADR-0022 block has exactly the sha256 recorded in the committed
   `verification.json` (so all 170 verified values are unchanged); the clearing cross-check report uses the
   page-checked text (same proof, done by `load_verified` itself) and therefore only row (a). Label and cell
   text of the new `ubs_ch` fields follow ADR-0022 and must pass the page check like every other field.
3. **Parent link and category c' from the SNB list.** The column "UID of the highest group entity in
   Switzerland" and the column "Bank category of highest group entity" are in `verzbankenkonzern.en.xlsx`
   (sheet 2025_Banks_group_entities). `verzbanken.en.xlsx` (2014-2020 sheets) has no such column, so it is
   not used. A bank has a parent link if that UID differs from its own; c' = that column's category. 2025:
   `ubs_ch` -> highest group entity UBS Group AG, category "Big banks" (G15) (a financial group, not a bank;
   ADR-0022 [ASSUMPTION] that the due-to-banks positions are with UBS AG, also G15, is consistent with
   this); eight banks are their own highest group entity; Raiffeisen has no UID in the list (snb_list reason).
   Checks (`BuildError`): a cited parent position for a bank without a link; a structural zero for a bank
   with a link. A missing or unverified parent value makes the main marginals unavailable
   (`interbank_error`, ADR-0021 point 7), never 0.
4. **Netting.** Per position: the bank's reported claims / liabilities lose due_from / due_to; the rest node
   of c' loses the mirror (claims due_to, liabilities due_from). Category FBA and VBA values (domestic and
   total) lose the sums over their nodes, A30 the totals (`data.snb.net_intragroup`); this is ADR-0022
   point 2 for both c' = c and c' != c. Shares are recomputed; each node's domestic estimate = netted
   reported value x netted share, so a rest node = netted category value - the sample banks' netted
   estimates. Any negative netted node value, category value or removal raises (never clipped). Removed
   liabilities are added to `ext_liabilities`; removed claims stay in external assets at book
   (`intragroup_assets`); the balance-sheet identity is tested.
5. **Methods.** Netting applies to `creditor_exact` (main) and `debtor_exact`. The `proportional`
   placeholder (ADR-0018 4b) has no EXT, so removed liabilities would vanish; it stays without netting and
   the config requires `network.intragroup: kept` with it.
6. **Robustness rows** (ADR-0022 point 4), built with `creditor_exact`: `intragroup_kept` (a) = no
   position removed, bit-identical to PR #9 (tested on the same verified inputs); `intragroup_group_removed`
   (b) = parent + subsidiary + affiliated positions, counterpart category = the bank's own category, with
   the pairs that are extracted (missing pairs listed in the manifest and report, not removed). Config:
   required key `network.intragroup` (`parent_removed` main, `kept`, `group_removed`); robustness.yaml
   rows `network_intragroup_kept`, `network_intragroup_group_removed`.
7. **Provenance.** Manifest `intragroup` (positions per mode, SNB-list check per bank, missing pairs,
   variants and their errors) and report section 6.1-6.3.

## Results on the 2025 table (test-only copy of the pending fields; `tests/test_intragroup.py`)
- Main: T_A = 36,587.57, T_L = 86,809.03 CHF mn, i.e. 36,588 / 86,809 after rounding: equal to ADR-0022
  "Expected effect". Big-bank category domestic claims 4,857, liabilities 42,135 (as expected). EXT total
  352,629. Largest node share of the network volume: claims 0.218, liabilities 0.441 (G59: 0.987 before).
- Row (b) is **refused**: removing the subsidiary and affiliated pairs as G15 positions takes the big-bank
  category's domestic claims to -1,383 CHF mn (82,419 - 83,802). ADR-0022 point 2 makes this an error. The
  positions cannot all be domestic G15 positions; most likely part of them is foreign or in other
  categories [VERIFY]. Recorded as G61; ADR-0022 is not changed on the basis of this result.

## Consequences
G59 code part done; G61-G63 opened. Before any engine result: local page check (G63), then
`make verify-banks && make data && make crosscheck` regenerates both reports from verified inputs.
