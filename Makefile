.PHONY: setup check demo showcase showcase-pdf validate verify-banks data crosscheck state-report pilot pd-pilot pd-pilot-v2 size-check timing figures docs
UV := $(shell command -v uv 2>/dev/null)
RUN := uv run

setup:
ifndef UV
	$(error uv not found. Install: brew install uv  (or: pip install uv))
endif
	uv sync --all-extras
check:
	$(RUN) ruff check src tests experiments scripts apps && $(RUN) mypy src && $(RUN) pytest -q
verify-banks:  ## local only: needs the bank PDFs (downloaded into data/raw, git-ignored)
	$(RUN) python scripts/verify_bank_extracts.py
	$(RUN) python scripts/bank_extract_columns.py > /dev/null
data:  ## offline: bank table + reconciliation report from committed inputs (ADR-0014)
	$(RUN) python scripts/build_bank_table.py
crosscheck:  ## offline: engine.clearing vs NEVA and LP/MILP (docs/11 C1, ADR-0024)
	$(RUN) python scripts/clearing_crosscheck.py
state-report:  ## offline: t = 0 system state, residual flags, no-shock check (ADR-0025, ADR-0028)
	$(RUN) python scripts/system_state_report.py
validate:
	$(RUN) pytest -q -m "invariant or calibration"
pilot:  ## pilot grid + labelled unsourced AI sweep (ADR-0045/0046) -> results/ (raw) + docs/results/ (committed)
	$(RUN) python -m financeos.experiments run experiments/configs/pilot_grid.yaml $(ARGS)
	$(RUN) python -m financeos.experiments run experiments/configs/pilot_ai_unsourced.yaml $(ARGS)
	$(RUN) python -m financeos.experiments archive results/pilot_v1
	$(RUN) python -m financeos.experiments archive results/pilot_v1_ai_unsourced
pd-pilot:  ## PD-bias exploratory pilot (ADR-0056) -> results/pd_pilot_v1 (raw) + docs/results/pd_pilot_v1 (committed)
	$(RUN) python -m financeos.experiments pd-pilot run experiments/configs/pd_pilot_v1.yaml $(ARGS)
	$(RUN) python -m financeos.experiments pd-pilot report results/pd_pilot_v1
pd-pilot-v2:  ## PD pilot after ADR-0057 / ADR-0058 (ADR-0061) -> results/pd_pilot_v2 + docs/results/pd_pilot_v2
	$(RUN) python -m financeos.experiments pd-pilot run experiments/configs/pd_pilot_v2.yaml $(ARGS)
	$(RUN) python -m financeos.experiments pd-pilot report results/pd_pilot_v2
size-check:  ## G99: size / power of the P2 test on the ADR-0007 neutral null (ADR-0047, ADR-0049)
	$(RUN) python -m financeos.experiments size-check $(ARGS)
	$(RUN) python -m financeos.experiments archive results/g99_size_v2
timing:  ## seconds per run on this machine + confirmatory extrapolation (writes nothing)
	$(RUN) python -m financeos.experiments timing experiments/configs/pilot_grid.yaml
demo:  ## interactive dashboard on http://localhost:8501 (ADR-0091; committed results + labelled live runs)
	$(RUN) streamlit run apps/dashboard/app.py --browser.gatherUsageStats false
showcase:  ## static, self-contained HTML demo -> docs/showcase/index.html + manifest.json (ADR-0091)
	$(RUN) python -m financeos.showcase export $(ARGS)
showcase-pdf: showcase  ## the static page printed to docs/showcase/FinanceOS_demo.pdf (needs Chrome/Chromium)
	$(RUN) python -m financeos.showcase pdf
figures: showcase  ## every demo figure, from committed results (paper figures stay per run: docs/results/*/)
docs:  ## build the MkDocs site into site/ (strict)
	$(RUN) python scripts/gen_decisions_index.py
	$(RUN) python scripts/gen_docs_theme.py
	$(RUN) mkdocs build --strict -d site
