.PHONY: setup check validate pilot figures docs
UV := $(shell command -v uv 2>/dev/null)
RUN := uv run

setup:
ifndef UV
	$(error uv not found. Install: brew install uv  (or: pip install uv))
endif
	uv sync --all-extras
check:
	$(RUN) ruff check src tests experiments && $(RUN) mypy src && $(RUN) pytest -q
validate:
	$(RUN) pytest -q -m "invariant or calibration"
pilot:
	@echo "financeos.experiments CLI not built yet (build plan M3)"; exit 1
figures:
	@echo "financeos.experiments figures not built yet (build plan M4)"; exit 1
docs:
	@echo "mkdocs.yml not created yet (build plan M6)"; exit 1
