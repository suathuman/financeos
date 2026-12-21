# Quickstart

Only the research API (Python 3.11 or newer, base dependencies numpy, scipy, pandas and pyyaml):

```bash
pip install "git+https://github.com/suathuman/financeos"
```

The package carries the configurations, the seed registry and the bank and SNB inputs the API reads (ADR-0094;
see `DATA_NOTICE.md` for the data terms). The demo, the experiment CLI and the test suite need the repository:

```bash
git clone https://github.com/suathuman/financeos && cd financeos
make setup        # uv sync --all-extras (Python 3.12, pinned in .python-version)
make check        # ruff + mypy + the full test suite
make demo         # interactive dashboard on http://localhost:8501
```

Ten lines with the research API (exploratory runs, never results of the study):

```python
from financeos import api

out = api.run_scenario(shock="combined", rho=0.8, alpha=0.7, network="maximum_entropy", n_seeds=10)
o = out["per_network"]["maxent"]
print(out["label"], out["units"])                 # exploratory label, CHF mn
print(o["L_sys_mean"], o["failed_banks_mean"])    # mean systemic loss, mean failed sample banks
band = api.run_scenario(n_seeds=5, severity=1.4)  # default network="ensemble": one row per network
print(band["range"]["L_sys_mean"])                # min / max over the reconstructed networks
eq = api.equilibrium(accuracy_gain=0.05, rho_A=1.0, convexity=3.0, n_borrowers=500)
print(eq["equilibria"], eq["alpha_star"], eq["in_p2"], eq["ext"])
```

Next: [Research API](api.md) for every argument and output field, [Demo](demo.md) for the dashboard and
the static page.
