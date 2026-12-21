# FinanceOS (working title)

Research platform: **when do banks' shared credit models make a banking system fragile, and how much of that
risk do capital rules contain?** Public-data model of the Swiss banking system (30 banks, page-referenced
Pillar 3 data, an observed map of rating-model sharing) with interbank clearing, fire sales, deposit runs,
housing feedback, an AI-signal channel and a PD-bias channel under the Swiss sectoral and output floors.

Status: exploratory results (`docs/results/`); nothing here is a forecast about real banks.
**Researchers start here: `docs/research/FOR_RESEARCHERS.md` and `docs/research/OPEN_QUESTIONS.md`.**
Not affiliated with or endorsed by any university or authority.

```bash
pip install "git+https://github.com/suathuman/financeos"   # research API only (docs/quickstart.md)
make setup && make check
make demo        # interactive dashboard (http://localhost:8501): data layer, theory lab, live engine, results
make showcase    # static one-file demo report -> docs/showcase/index.html (opens offline in any browser)
make showcase-pdf  # the same page as a printable PDF -> docs/showcase/FinanceOS_demo.pdf (needs Chrome)
```

**Demo:** open `docs/showcase/index.html` for the one-page overview with every chart; `make demo` for the interactive
version (ADR-0091). Live engine runs in the demo are labelled exploratory and never results.

Docs: `docs/00_PROJECT_BRIEF.md` (start here), `docs/01_SCIENCE_SPEC.md`, `docs/04_BUILD_PLAN.md`.
License: Apache-2.0 (code), CC-BY-4.0 (docs) — ADR-0004.

<sub>Developed with the support of Claude Code.</sub>
