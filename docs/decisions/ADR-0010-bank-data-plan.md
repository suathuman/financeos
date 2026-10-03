# ADR-0010 Bank-level data plan (closes G10)
Date: 2026-10-03. Status: ACCEPTED (Claude, under delegation).

Finding (audit 2026-10-03, verified against sources): no SNB source publishes the needed fields per bank.
data.snb.ch cubes are by bank group only; "Banks in Switzerland" was "discontinued in June 2020"; the
SNB bank list has per-bank balance sheet totals only up to 2020. Per-bank capital/liquidity come only
from each bank's Pillar 3 report (KM1, LIQ1, CR4), balance-sheet lines only from annual reports.
SNB data may be reused "for non-commercial purposes" with source reference.

Decision.
1. Snapshot date: 31 Dec 2025 (annual report 2025 + Pillar 3 at 31.12.2025) for every bank.
2. Bank fields are extracted from bank PDFs into `data/external/banks/2025/<bank_id>.yaml`, one value per
   field with PDF URL, page, table/row label, unit and the verbatim cell text. PDFs are not committed.
3. Every hand- or AI-extracted value is double-checked: a script re-reads the cited PDF page and asserts
   the cell text appears there (Hard Rule 11). Values failing the check stay [VERIFY] and are excluded.
4. Rest-of-system node = SNB aggregate (babilpobgua for parent-company figures) minus sample banks, per
   bank category; parent vs group consolidation must match (report the mismatch as a reconciliation item).
5. Cantonal mortgage split: home canton for cantonal banks, babilhypisdpua category shares otherwise;
   labelled [ASSUMPTION]. (Amended by ADR-0014 point 5: home canton capped at the category amount;
   category shares end in 2022.)
6. Bilateral interbank exposures do not exist publicly: reconstructed only (maxent / min-density /
   ensemble), stated in every output.
7. Sample: start with 10 banks (M1), extend to 20-30 (M2). In outputs about simulated failures banks are
   anonymised (Hard Rule 6).
8. Commercial use of SNB-derived data (any spin-off, paid product) requires SNB permission first.

SNB snapshot committed: `data/external/snb/2026-10-03/` with provenance.json (URLs, sha256, terms).
