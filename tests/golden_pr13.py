"""Reference outputs of the PR #13 engine (commit 5dc2742) for the AI-signal-off bit-identity test.

ADR-0035 pt 9. `python tests/golden_pr13.py` writes tests/data/golden_pr13.json. It was run ONCE on the PR #13
code, before `engine.aisignal` existed; regenerating it with later code defeats its purpose, so the writer
refuses to overwrite the file unless `--force` is given. Every parameter value in the cases is a TEST VALUE
(engine_helpers), not a sourced number, and no output here is a result (Hard Rules 1, 2).

Stored per case: the scalar outcomes, the final arrays of RunResult, every field of the final SystemState and
of every StepRecord, all as exact float reprs (JSON round-trips float64 exactly). Floating-point results can
differ in the last bits across CPU architectures and math libraries, so the platform is stored with the
values; the test compares to 1e-12 because one OS/arch label does not fix the floating-point environment
(tests/test_engine_aisignal.py).
"""
from __future__ import annotations

import dataclasses
import json
import platform
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "data" / "golden_pr13.json"

RESULT_ARRAYS = ("is_bank", "failed_solvency", "failed_liquidity", "failure_step", "unmet", "price_path",
                 "payments", "p_bar", "net_worth", "initial_total_assets")
RESULT_SCALARS = ("direct_credit_loss", "mtm_loss", "steps", "horizon", "stationary")
RECORD_FIELDS = ("step", "credit_loss", "net_worth_pre", "run_triggered", "funding_outflow", "run_outflow",
                 "outflow", "paid_buffer", "sale_demand", "proceeds", "sold", "mtm_loss", "unmet", "prices",
                 "payments", "net_worth", "newly_failed", "deadweight")
STATE_FIELDS = ("buffer", "holdings", "prices", "mortgages", "corporate_loans", "other_assets",
                "ext_interbank_assets", "network", "ext_liabilities", "deposits", "other_liabilities", "rwa",
                "lcr_outflow", "sold", "cum_credit_loss", "cum_mtm_loss", "failed_solvency",
                "failed_liquidity")


def platform_key() -> str:
    return f"{platform.system()}-{platform.machine()}"


def _plain(x: Any) -> Any:
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    return x


def _fractions(seed: int, n: int, steps: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(10_000 + seed)
    return rng.uniform(0.0, 0.025, (steps, n)), rng.uniform(0.0, 0.04, (steps, n))


def cases() -> list[tuple[str, Any, Any, Any, int]]:
    """(name, config, state, shock, seed): DirectLossShock and CreditShock runs on random states with every
    channel on (test values), one with clearing off, and the 2025 state with the credit layer."""
    from engine_helpers import credit_config, model_config, random_state

    from financeos.credit.decisions import CreditShock
    from financeos.engine.run import DirectLossShock

    out = []
    for seed in (0, 1, 2):
        s = random_state(seed, 6, k=2, n_rest=1)
        m, c = _fractions(seed, s.n, 3)
        shock = DirectLossShock(m * s.mortgages, c * s.corporate_loans)
        cfg = model_config(s, steps=5, shock_type="combined", funding_drop=0.08)
        out.append((f"direct_combined_{seed}", cfg, s, shock, seed))
    s = random_state(7, 5, k=1, n_rest=1)
    m, c = _fractions(7, s.n, 2)
    out.append(("direct_noclearing_7", model_config(s, steps=4, shock_type="liquidity", clearing=False,
                                                   funding_drop=0.15), s,
                DirectLossShock(np.zeros_like(m), np.zeros_like(c)), 7))
    out.append(("direct_rate_7", model_config(s, steps=4, shock_type="rate"), s,
                DirectLossShock(m * s.mortgages, c * s.corporate_loans), 7))
    variants = (("random", "combined", 2), ("by_size", "housing", 1), ("random", "rate", 3))
    for seed, (assignment, stype, providers) in enumerate(variants):
        s = random_state(20 + seed, 7, k=2, n_rest=2)
        cfg = credit_config(s, theta=0.2, alpha=0.6, assignment=assignment, shock_type=stype,
                            providers=providers, macro_sd=0.5, loss_steps=2, steps=6, funding_drop=0.1,
                            size_bp=60.0, housing_drop=0.05)
        out.append((f"credit_{stype}_{seed}", cfg, s, CreditShock.from_config(cfg), 100 + seed))
    try:
        from financeos.data import build as B
        from financeos.engine.state import build_state
        from financeos.network.reconstruct import maximum_entropy
        sys.path.insert(0, str(HERE))
        from conftest import COMMITTED_BANKS

        bb = B.build(COMMITTED_BANKS, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)
        mg = bb.interbank["creditor_exact"]
        s25 = build_state(bb.table, mg, maximum_entropy(mg.assets, mg.liabilities))
        cfg = credit_config(s25, theta=0.2, alpha=0.5, shock_type="combined", depth=20_000.0, steps=4,
                            funding_drop=0.03, size_bp=50.0, housing_drop=0.05,
                            macro_sd=0.4)
        out.append(("credit_2025_combined", cfg, s25, CreditShock.from_config(cfg), 3))
    except FileNotFoundError:  # pragma: no cover - data are committed
        pass
    return out


def snapshot(result: Any) -> dict[str, Any]:
    """Everything a PR #13 run returned except the manifest (it carries the git hash and the config dict)."""
    from financeos.engine.run import SCALAR_OUTCOMES

    outcomes = result.outcomes()
    return {
        "outcomes": {k: outcomes[k] for k in outcomes if k in SCALAR_OUTCOMES or k.startswith("price_")},
        "loss": dataclasses.asdict(result.loss),
        "arrays": {f: _plain(getattr(result, f)) for f in RESULT_ARRAYS},
        "scalars": {f: _plain(getattr(result, f)) for f in RESULT_SCALARS},
        "ros_insolvent": list(result.ros_insolvent),
        "state": {f: _plain(getattr(result.final_state, f)) for f in STATE_FIELDS},
        "records": [{f: _plain(getattr(r, f)) for f in RECORD_FIELDS} for r in result.records],
    }


def main(argv: list[str]) -> int:
    from financeos.engine.run import run

    if GOLDEN.exists() and "--force" not in argv:
        print(f"{GOLDEN} exists; it holds the PR #13 reference and must not be regenerated with later code "
              "(--force overrides)")
        return 1
    data: dict[str, Any] = {"generated_with": "PR #13 engine, commit 5dc2742 (before engine.aisignal)",
                            "platform": platform_key(), "numpy": np.__version__, "cases": {}}
    for name, cfg, state, shock, seed in cases():
        r = run(cfg, state, state.network.T.copy(), shock, seed)
        data["cases"][name] = snapshot(r)
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(data, sort_keys=True))
    print(f"wrote {GOLDEN} ({len(data['cases'])} cases, platform {data['platform']})")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    raise SystemExit(main(sys.argv[1:]))
