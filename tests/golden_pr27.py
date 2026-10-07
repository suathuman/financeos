"""Reference outputs of the engine at main 2d3b9ac (PR #27) for the ADR-0057 / ADR-0058 implementation tests.

`python tests/golden_pr27.py` writes tests/data/golden_pr27.json. It was run ONCE on the 2d3b9ac code, before
any change of the floors-in-both-views (ADR-0057) and requirement-view (ADR-0058) implementation, and was
committed separately; regenerating it with later code defeats its purpose, so the writer refuses to overwrite
the file unless `--force` is given. Every parameter value in the random-state cases is a TEST VALUE
(engine_helpers, `coverage_test`), not a sourced number; the 2025 cases use base.yaml and the committed bank
table. No output here is a result (Hard Rules 1, 2).

Cases: every CreditShock case of `golden_pr25.cases` plus 2025-state cases of the PD pilot design (combined
scenario, theta 0.2 / 0.037, providers 1-3, alpha 0 / 0.6 / 1, the q0.9999 severity row). Stored per case and
PD row (main, trigger_true, reference_none, reference_partial, reference_constant; every row with both floors
null, as in `pd_pilot_v1`): the scalar outcome vector, the PD outcomes (spec 2.2.10 as implemented at 2d3b9ac:
the unfloored measures that ADR-0057 pt 4 calls `economic`), the views' RWA / equity change / gap-bound flags,
the failure flags; for the main row of the new 2025 cases also the full `golden_pr25.snapshot` (losses, paths,
records; the other cases' snapshots are in golden_pr25.json, and main = off bit for bit is tested). The tests
compare to 1e-12 (cross-platform bit identity is not expected).
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "data" / "golden_pr27.json"

NO_FLOORS = {"output_floor": None, "mortgage_floor": None}
PD_ROWS = {  # name -> pd_bias overrides (every row with both floors null, as pd_pilot_v1)
    "main": {"anchor": "reported_data", "trigger_view": "reported", "capital_response": "none"},
    "trigger_true": {"anchor": "reported_data", "trigger_view": "true", "capital_response": "none"},
    "reference_none": {"anchor": "reference_data", "trigger_view": "reported", "capital_response": "none"},
    "reference_partial": {"anchor": "reference_data", "trigger_view": "reported",
                          "capital_response": "partial_ratio"},
    "reference_constant": {"anchor": "reference_data", "trigger_view": "reported",
                           "capital_response": "constant_ratio"},
}
# q0.9999 severity row of ADR-0038 pt 14 (pilot_v2.yaml stress_rows; scripts/calibrate_parameters.py)
SEVERITY_Q9999 = {"mortgage": {"macro_per_bp": 0.009297541214, "macro_per_housing_drop": 12.39672162},
                  "corporate": {"macro_per_bp": 0.009297541214, "macro_per_housing_drop": 12.39672162}}


def platform_key() -> str:
    return f"{platform.system()}-{platform.machine()}"


def _plain(x: Any) -> Any:
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    return x


def coverage_test(state: Any, seed: int = 0, full: bool = False) -> Any:
    """Random IRB coverage (TEST VALUES), identical to `test_engine_pdbias.coverage` at 2d3b9ac: about half
    the sample banks covered (all with full=True), EAD of each segment at most 15% of the bank's RWA,
    rwa_irb = 0.4 RWA where covered; rest nodes 0."""
    from financeos.credit.pdbias import IRBCoverage

    rng = np.random.default_rng(5000 + seed)
    bank = state.is_bank
    on = rng.uniform(size=state.n) < 0.6 if not full else np.ones(state.n, bool)
    books = np.column_stack([state.mortgages, state.corporate_loans])
    cap = np.where(books > 0, 0.15 * np.nan_to_num(state.rwa)[:, None] / np.where(books > 0, books, 1.0), 0.0)
    share = np.where((bank & on)[:, None], np.minimum(1.0, cap * rng.uniform(0.3, 1.0, (state.n, 2))), 0.0)
    rwa_irb = np.where(bank, np.where(on, 0.4, 0.0) * np.nan_to_num(state.rwa), np.nan)
    basis = tuple(("expected_loss" if rng.uniform() < 0.5 else "incurred") if b else None for b in bank)
    return IRBCoverage(labels=state.labels, share=share, rwa_irb=rwa_irb, provision_basis=basis)


def table_2025() -> Any:
    from financeos.data import build as B
    sys.path.insert(0, str(HERE))
    from conftest import COMMITTED_BANKS

    return B.build(COMMITTED_BANKS, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST).table


def with_rows(cfg: Any, rows: dict[str, Any]) -> Any:
    """cfg with the PD-bias channel on, provisions / limits off, g_sys 0, both floors null, and `rows`."""
    import dataclasses

    pb = dataclasses.replace(cfg.pd_bias, **NO_FLOORS, **rows, systematic_shift=0.0,
                             uses=dataclasses.replace(cfg.pd_bias.uses, capital=True, provisions=False,
                                                      limits=False))
    return dataclasses.replace(cfg, pd_bias=pb, channels=dataclasses.replace(cfg.channels, pd_bias=True))


def base_cases() -> list[tuple[str, Any, Any, int, str]]:
    """(name, config, state, seed, coverage kind) with a CreditShock: the golden_pr25 credit cases and the
    2025 PD-pilot cases."""
    from golden_pr25 import base_config_2025, cases, state_2025

    from financeos.credit.decisions import CreditShock

    out = []
    for name, cfg, s, shock, seed in cases():
        if isinstance(shock, CreditShock):
            out.append((name, cfg, s, seed, "table" if name.startswith("base2025") else "random"))
    s25 = state_2025()
    for theta in (0.2, 0.037):
        for g in (1, 2, 3):
            for alpha in (0.0, 0.6, 1.0):
                for seed in (4000000, 4000001):
                    cfg = base_config_2025(s25, shock={"type": "combined"}, channels={"ai_signal": False},
                                           credit={"theta": theta, "providers": g, "accuracy_gain": 0.3,
                                                   "rho_A": 0.8, "beta_spread": 0.1},
                                           adoption={"alpha": alpha})
                    out.append((f"pd2025_t{theta}_g{g}_a{alpha}_s{seed}", cfg, s25, seed, "table"))
    for g in (1, 3):
        cfg = base_config_2025(s25, shock={"type": "combined"}, channels={"ai_signal": False},
                               credit={"theta": 0.2, "providers": g, "accuracy_gain": 0.3, "rho_A": 0.8,
                                       "beta_spread": 0.1, **SEVERITY_Q9999},
                               adoption={"alpha": 1.0})
        out.append((f"pd2025_q9999_g{g}", cfg, s25, 4000002, "table"))
    return out


def pd_snapshot(r: Any) -> dict[str, Any]:
    v = r.pd_bias.views
    return {"outcomes": r.outcomes(), "pd": r.pd_outcomes(),
            "rwa_rep": _plain(v.rwa_rep), "rwa_true": _plain(v.rwa_true), "gap": _plain(v.gap),
            "equity_change": _plain(v.equity_change), "gap_bound": _plain(v.gap_bound),
            "failed_solvency": _plain(r.failed_solvency), "failed_liquidity": _plain(r.failed_liquidity),
            "breach_rep": _plain(r.pd_bias.breach_rep), "breach_true": _plain(r.pd_bias.breach_true)}


def main(argv: list[str]) -> int:
    from golden_pr25 import snapshot

    from financeos.credit.decisions import CreditShock
    from financeos.credit.pdbias import IRBCoverage
    from financeos.engine.run import run

    if GOLDEN.exists() and "--force" not in argv:
        print(f"{GOLDEN} exists; it holds the 2d3b9ac (PR #27) reference and must not be regenerated with "
              "later code (--force overrides)")
        return 1
    cov25 = IRBCoverage.from_table(table_2025())
    data: dict[str, Any] = {"generated_with": "engine at main 2d3b9ac (PR #27), before ADR-0057 / ADR-0058 "
                                              "code", "platform": platform_key(), "numpy": np.__version__,
                            "cases": {}}
    for name, cfg, s, seed, kind in base_cases():
        cov = cov25 if kind == "table" else coverage_test(s, full=True)
        case: dict[str, Any] = {}
        for row, over in PD_ROWS.items():
            c = with_rows(cfg, over)
            try:
                r = run(c, s, s.network.T.copy(), CreditShock.from_config(c), seed, irb=cov)
            except ValueError as exc:  # e.g. a true-view trigger with RWA <= 0 (G128)
                case[row] = {"error": str(exc)}
                continue
            snap = pd_snapshot(r)
            if row == "main" and name.startswith("pd2025"):  # golden_pr25 holds the others' snapshots
                snap["full"] = snapshot(r)
            case[row] = snap
        data["cases"][name] = case
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(data, sort_keys=True))
    print(f"wrote {GOLDEN} ({len(data['cases'])} cases, platform {data['platform']})")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    raise SystemExit(main(sys.argv[1:]))
