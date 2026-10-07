"""Reference outputs of the engine at main c60facb (PR #25) for the PD-bias channel identity tests.

ADR-0052 pt 13 / pt 17 step 1. `python tests/golden_pr25.py` writes tests/data/golden_pr25.json. It was run
ONCE on the c60facb code, before `credit.pdbias` existed and before any engine change of the PD-bias
implementation, and committed separately; regenerating it with later code defeats its purpose, so the writer
refuses to overwrite the file unless `--force` is given. Every parameter value in the random-state cases is a
TEST VALUE (engine_helpers), not a sourced number; the 2025 cases use base.yaml (ADR-0038 / ADR-0039 values)
with test values only where base.yaml is null (tau_AI). No output here is a result (Hard Rules 1, 2).

Cases: the PR #15 cases (which include the PR #13 cases), housing-channel cases (with and without the AI
signal), cases under the main failure rule f_E = regulatory_minimum (ADR-0051 pt 1) with capital-triggered
runs and solvency failures, and the 2025 state under base.yaml (combined and rate). Stored per case:
everything `golden_pr15.snapshot` stores plus the housing outputs (index path, horizon index, per-step
housing records) and the full outcome vector, as exact float reprs. The test compares to 1e-12
(cross-platform bit identity is not expected; tests/test_engine_aisignal.py).
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "data" / "golden_pr25.json"

RESULT_ARRAYS_PR25 = ("hpi_path",)
RESULT_SCALARS_PR25 = ("hpi_horizon",)
RECORD_FIELDS_PR25 = ("hpi", "mortgage_lgd", "credit_growth")
TEST_TAU_AI = 0.001  # TEST VALUE for the null tau_AI of base.yaml (G83), not a sourced number


def platform_key() -> str:
    return f"{platform.system()}-{platform.machine()}"


def _plain(x: Any) -> Any:
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    return x


def state_2025() -> Any:
    """The 2025 state on the maximum-entropy network (committed data)."""
    from financeos.data import build as B
    from financeos.engine.state import build_state
    from financeos.network.reconstruct import maximum_entropy
    sys.path.insert(0, str(HERE))
    from conftest import COMMITTED_BANKS

    bb = B.build(COMMITTED_BANKS, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)
    mg = bb.interbank["creditor_exact"]
    return build_state(bb.table, mg, maximum_entropy(mg.assets, mg.liabilities))


def base_config_2025(state: Any, **over: Any) -> Any:
    """base.yaml with n_banks / rest from the state and `over` deep-merged (sections)."""
    import yaml

    from financeos.config.loader import deep_merge
    from financeos.config.schema import ModelConfig, build

    base = yaml.safe_load((HERE.parent / "experiments/configs/base.yaml").read_text())
    d = deep_merge(base, {"n_banks": int(state.is_bank.sum()),
                          "include_rest_of_system": bool(state.is_rest.any())})
    return build(ModelConfig, deep_merge(d, over))


def cases() -> list[tuple[str, Any, Any, Any, int]]:
    """(name, config, state, shock, seed)."""
    from engine_helpers import TEST_AI, credit_config, housing_config, random_state
    from golden_pr15 import cases as pr15_cases

    from financeos.credit.decisions import CreditShock

    out = list(pr15_cases())
    active = dict(theta=0.2, alpha=0.6, funding_drop=0.1, size_bp=60.0, housing_drop=0.3, loss_steps=3)
    housing_variants = (
        ("housing_noai_0", dict(), 0),
        ("housing_ai_1", dict(ai_on=True, ai={"reaction_threshold": 0.05}), 1),
        ("housing_providers_2",
         dict(providers=2, assignment="random", macro_sd=0.5, shock_type="housing"), 2),
    )
    for name, kw, seed in housing_variants:
        s = random_state(60 + seed, 8, k=2, n_rest=2)
        cfg = housing_config(s, **{**active, **kw})
        out.append((name, cfg, s, CreditShock.from_config(cfg), 300 + seed))
    # main failure rule (ADR-0051 pt 1) with capital-triggered runs: solvency failures and runs occur
    reg = {"failure": {"solvency_threshold": "regulatory_minimum"},
           "deposit_run": {"capital_threshold": 0.12, "outflow_share": 0.15}}
    reg_variants = (
        ("regmin_combined_0", dict(size_bp=150.0, theta=0.2, alpha=0.6, providers=2), 0),
        ("regmin_rate_ai_1", dict(size_bp=200.0, theta=0.3, alpha=0.8, shock_type="rate",
                                  ai={"reaction_threshold": 0.02}), 1),
        ("regmin_theta0_2", dict(size_bp=120.0, theta=0.0, alpha=0.4, macro_sd=0.3), 2),
    )
    for name, kw, seed in reg_variants:
        s = random_state(80 + seed, 9, k=2, n_rest=2)
        kw = dict(kw)
        ai = kw.pop("ai", None)
        chans = {"ai_signal": ai is not None, "housing": False}
        cfg = credit_config(s, channels=chans, ai_signal={**TEST_AI, **(ai or {})}, steps=6,
                            **{"shock_type": "combined", "funding_drop": 0.05, "housing_drop": 0.1,
                               **kw, **reg})
        out.append((name, cfg, s, CreditShock.from_config(cfg), 400 + seed))
    try:
        s25 = state_2025()
        for name, stype, seed, extra in (
                ("base2025_combined", "combined", 5, {}),
                ("base2025_rate_theta02", "rate", 6, {"credit": {"theta": 0.2, "providers": 2}}),
                ("base2025_combined_ai", "combined", 7,
                 {"channels": {"ai_signal": True}, "ai_signal": {"reaction_threshold": TEST_TAU_AI},
                  "credit": {"theta": 0.2, "macro_sd": 0.5}})):
            over = {"shock": {"type": stype}, "channels": {"ai_signal": False}, **extra}
            if "channels" in extra:
                over["channels"] = extra["channels"]
            cfg = base_config_2025(s25, **over)
            out.append((name, cfg, s25, CreditShock.from_config(cfg), seed))
    except FileNotFoundError:  # pragma: no cover - data are committed
        pass
    return out


def snapshot(result: Any) -> dict[str, Any]:
    """`golden_pr15.snapshot` plus the housing outputs and the full outcome vector (no manifest)."""
    from golden_pr15 import snapshot as pr15_snapshot

    snap = pr15_snapshot(result)
    snap["arrays_pr25"] = {f: _plain(getattr(result, f)) for f in RESULT_ARRAYS_PR25}
    snap["scalars_pr25"] = {f: _plain(getattr(result, f)) for f in RESULT_SCALARS_PR25}
    snap["records_pr25"] = [{f: _plain(getattr(r, f)) for f in RECORD_FIELDS_PR25} for r in result.records]
    snap["outcomes_all"] = result.outcomes()
    return snap


def main(argv: list[str]) -> int:
    from financeos.engine.run import run

    if GOLDEN.exists() and "--force" not in argv:
        print(f"{GOLDEN} exists; it holds the c60facb (PR #25) reference and must not be regenerated with "
              "later code (--force overrides)")
        return 1
    data: dict[str, Any] = {"generated_with": "engine at main c60facb (PR #25), before credit.pdbias",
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
