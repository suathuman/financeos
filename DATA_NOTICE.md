# Data notice (bundled inputs)

The FinanceOS code is under Apache-2.0 (see LICENSE). That licence does **not** cover the input data. The installed
package carries copies of these input files at their repository paths (ADR-0094):

- `data/external/snb/2026-10-03/`: data of the Swiss National Bank (SNB) from data.snb.ch and snb.ch, retrieved
  2026-10-03. The SNB terms are at https://www.snb.ch/en/srv/disclaimer_copyright, quoted in that folder's
  `provenance.json`. They allow saving, transmitting and using the data "for non-commercial purposes, compatible with
  the purpose of such information or data", with reference to the source. Any use of these files must follow those
  terms. FinanceOS has no connection with the SNB.
- `data/external/banks/`: values for individual figures, read from the banks' public annual reports and Pillar 3
  disclosures. Each value names its document (URL and sha256) and page. The reports themselves are not included.
- `experiments/`: model configurations and the seed registry of this project (Apache-2.0).

The data describe 31 December 2025. Model outputs are exploratory simulations, not statements about any real bank.
