.PHONY: setup check validate verify-banks data crosscheck state-report pilot figures docs
UV := $(shell command -v uv 2>/dev/null)
RUN := uv run

setup:
ifndef UV
	$(error uv not found. Install: brew install uv  (or: pip install uv))
endif
	uv sync --all-extras
check:
	$(RUN) ruff check src tests experiments scripts && $(RUN) mypy src && $(RUN) pytest -q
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
pilot:
	@echo "financeos.experiments CLI not built yet (build plan M3)"; exit 1
figures:
	@echo "financeos.experiments figures not built yet (build plan M4)"; exit 1
docs:
	@echo "mkdocs.yml not created yet (build plan M6)"; exit 1
