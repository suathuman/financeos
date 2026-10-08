# FinanceOS for researchers: what is here and how to use it

FinanceOS (working title) is a research platform on one question: **when do banks' shared credit models make a banking
system fragile, and how much of that risk do capital rules contain?** Switzerland is the first setting. Everything
below is public data, open methods and reproducible code; nothing is a forecast about a real bank, and no output names
a bank as a failure candidate.

## 1. Three things you can use today
| Asset | Where | What it gives you |
| --- | --- | --- |
| **Swiss bank data layer** (30 banks, 31.12.2025) | `data/external/banks/` | Balance sheet, capital, liquidity (17 fields per bank), KM1 requirements and regulatory capital, IRB vs SA RWA per book (CMS2 / OV1 / CR6), sectoral-floor scope, SNB category links. Every cell carries document, PDF page and the verbatim cell text; scripts re-check them against the PDFs (`scripts/verify_bank_extracts.py`, `scripts/pillar3_checks.py`). |
| **Model-sharing map** and **loss panel** | `data/external/banks/model_network_2025.yaml`, `data/external/banks/history/loss_panel_2015_2024.yaml` | Which bank states which rating-model provider and shared default-data pool, with page and quote (ADR-0087 R1). Model sharing becomes an observed variable. |
| **Systemic engine** | `src/financeos/` | Interbank clearing (Eisenberg-Noe / DebtRank), fire sales, deposit runs, housing feedback, an AI-signal channel and a PD-bias channel with the Swiss sectoral and output floors; 900+ tests incl. the invariants of `CLAUDE.md` section 6. |

Results so far (each generated from raw arrays with a manifest: git hash, config, seeds, data hashes):
`docs/results/pd_pilot_v1/`, `docs/results/pd_pilot_v2/` (10 banks), `docs/results/pd_pilot_v3/` (30 banks), and
the first empirical test of the model-sharing hypothesis on Swiss loss data, `docs/results/r2a_v1/` (2016-2024, null).

What the evidence says so far, in one paragraph: one rating-model provider is named by 13 of 30 sample banks; in a
decade of low credit losses their losses did not move together more than other banks' losses; in simulation the Swiss
sectoral and output floors contain most of a shared PD error in the base scenario, while in the most severe stress
corner containment depends on whether the sectoral floor reaches corporate mortgage-backed exposures, which public
disclosures identify for one bank only. Each statement links to a generated report with its manifest.

## 2. Reproduce in four commands
```bash
make setup && make check                                   # environment and the full test suite
uv run python -c "from financeos.data import build as B; print(B.build(B.DEFAULT_BANKS_DIR, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST, sample='2025_v2').table.head())"
uv run python -m financeos.experiments pd-pilot run experiments/configs/pd_pilot_v3.yaml --workers 8   # about 1 h
uv run python -m financeos.experiments pd-pilot report results/pd_pilot_v3 --out docs/results/pd_pilot_v3
```

## 3. How the project works (read in this order)
1. `docs/01_SCIENCE_SPEC.md`: the model (economics and math). Code follows the spec; the spec changes first.
2. `docs/decisions/`: one ADR per result-relevant choice, written before the run it affects; "stated in advance"
   sections are checked against the raw arrays in every report.
3. `docs/03_DATA_SPEC.md` and `docs/PARAMETER_SOURCES.md`: every data source and parameter with its source.
4. `docs/GAP_REGISTER.md`: every known open problem with an owner and a next step.
5. `docs/research/OPEN_QUESTIONS.md`: questions sized as theses or papers.

## 4. Rules that keep it credible
No fabricated numbers; every number from code with a recorded config, seed and data snapshot; latent mechanism
parameters are never presented as measurements; no "first" claims without a documented search; pilot seeds are never
reused in a confirmatory run; group results only for at least three banks. Details: `CLAUDE.md` section 3,
`docs/11_RESEARCH_STANDARDS.md`.
