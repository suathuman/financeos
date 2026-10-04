"""Reference outputs of the PR #15 engine (commit 54179fd) for the housing-channel-off identity test.

ADR-0040 pt 10. `python tests/golden_pr15.py` writes tests/data/golden_pr15.json. It was run ONCE on the
PR #15 code, before `credit.housing` existed, and committed separately; regenerating it with later code
defeats its purpose, so the writer refuses to overwrite the file unless `--force` is given. Every parameter
value in the cases is a TEST VALUE (engine_helpers), not a sourced number, and no output here is a result
(Hard Rules 1, 2).

Cases: the PR #13 cases (AI-signal channel off) and AI-signal cases (channel on: price and failures
observable, public-signal run row, several providers, loss_steps > 1, the 2025 state). Stored per case:
everything `golden_pr13.snapshot` stores plus the PR #15 outputs (dCredit, S path, lending and reaction
records, misreadings, per-step AI fields), as exact float reprs. The test compares to 1e-12 (the same OS/arch
label does not fix the floating-point environment, tests/test_engine_aisignal.py).
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "data" / "golden_pr15.json"

RESULT_ARRAYS_PR15 = ("public_signal", "lending", "ai_reacted", "ai_misreading")
RESULT_SCALARS_PR15 = ("d_credit",)
RECORD_FIELDS_PR15 = ("signal_read", "lending", "ai_reacted", "ai_target", "lending_capacity")


def platform_key() -> str:
    return f"{platform.system()}-{platform.machine()}"


def _plain(x: Any) -> Any:
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    return x


def cases() -> list[tuple[str, Any, Any, Any, int]]:
    """(name, config, state, shock, seed): the PR #13 cases plus AI-signal runs (test values)."""
    from engine_helpers import ai_config, random_state
    from golden_pr13 import cases as pr13_cases

    from financeos.credit.decisions import CreditShock

    out = list(pr13_cases())
    active = dict(theta=0.2, alpha=0.6, funding_drop=0.1, size_bp=60.0, housing_drop=0.05)
    variants = (
        ("ai_price_0", dict(), 0),
        ("ai_failures_publicrun_1", dict(observable="failures", public_run=True, signal_threshold=0.05,
                                         size_bp=150.0, ai={"reaction_threshold": 0.05}), 1),
        ("ai_providers_2", dict(providers=3, assignment="random", macro_sd=0.5, loss_steps=2,
                                ai={"reaction_threshold": 0.05}), 2),
        ("ai_housing_type_3", dict(shock_type="housing", ai={"securities_sale": 0.6}), 3),
    )
    for name, kw, seed in variants:
        s = random_state(40 + seed, 7, k=2, n_rest=2)
        cfg = ai_config(s, **{**active, **kw})
        out.append((name, cfg, s, CreditShock.from_config(cfg), 200 + seed))
    try:
        from financeos.data import build as B
        from financeos.engine.state import build_state
        from financeos.network.reconstruct import maximum_entropy
        sys.path.insert(0, str(HERE))
        from conftest import COMMITTED_BANKS

        bb = B.build(COMMITTED_BANKS, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)
        mg = bb.interbank["creditor_exact"]
        s25 = build_state(bb.table, mg, maximum_entropy(mg.assets, mg.liabilities))
        cfg = ai_config(s25, theta=0.2, alpha=0.5, depth=20_000.0, steps=5, funding_drop=0.03, size_bp=50.0,
                        housing_drop=0.05, macro_sd=0.4, ai={"reaction_threshold": 0.001})
        out.append(("ai_2025_combined", cfg, s25, CreditShock.from_config(cfg), 3))
    except FileNotFoundError:  # pragma: no cover - data are committed
        pass
    return out


def snapshot(result: Any) -> dict[str, Any]:
    """`golden_pr13.snapshot` plus the PR #15 outputs (no manifest: it carries the git hash and config)."""
    from golden_pr13 import snapshot as pr13_snapshot

    snap = pr13_snapshot(result)
    snap["arrays_pr15"] = {f: _plain(getattr(result, f)) for f in RESULT_ARRAYS_PR15}
    snap["scalars_pr15"] = {f: _plain(getattr(result, f)) for f in RESULT_SCALARS_PR15}
    snap["records_pr15"] = [{f: _plain(getattr(r, f)) for f in RECORD_FIELDS_PR15} for r in result.records]
    return snap


def main(argv: list[str]) -> int:
    from financeos.engine.run import run

    if GOLDEN.exists() and "--force" not in argv:
        print(f"{GOLDEN} exists; it holds the PR #15 reference and must not be regenerated with later code "
              "(--force overrides)")
        return 1
    data: dict[str, Any] = {"generated_with": "PR #15 engine, commit 54179fd (before credit.housing)",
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
