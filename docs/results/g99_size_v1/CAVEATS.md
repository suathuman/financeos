# Caveats added after this run (not part of its manifest; the manifest's file hashes stay valid)

- **funding_drop unsourced (G114)** applies to every result of a `liquidity` or `combined` cell in this
  directory (ADR-0048 pt 5, ADR-0050 pt 8): `shock.funding_drop` = 0.20 of customer deposits in one weekly step
  has no source. The run predates the label; later runs carry it in a `caveats` column.
- The pre-registered test of this run (cross-fitted, rows without PROPOSAL) was replaced by the single split
  (ADR-0048 pt 1, ADR-0049); the re-check with the new code is `docs/results/g99_size_v2/`.
