"""Policy runs (ADR-0097): config checks, worker independence, aggregate-only outputs, computed checks."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from financeos.experiments import policies as POX
from financeos.experiments.registry import check_bootstrap_seed, check_seeds, load_registry

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "experiments" / "configs" / "policies_v1.yaml"


def _small(tmp_path: Path, **over: object) -> Path:
    d = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    d.update({"seeds": 3, "networks": ["maxent"], "resamples": 99, "levels": [d["levels"][0], d["levels"][4]],
              "rows": [d["rows"][1]]})
    d.update(over)
    d["base"] = str(CONFIG.parent / d["base"])
    p = tmp_path / "po.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    return p


@pytest.mark.parametrize("path", sorted(CONFIG.parent.glob("policies_*.yaml")), ids=lambda p: p.name)
def test_committed_config_loads_and_uses_its_registered_block(path: Path) -> None:
    run = POX.load(path)
    blocks = load_registry()
    check_seeds(run.role, list(run.seed_range), blocks)
    check_bootstrap_seed(POX.PO.BOOTSTRAP_SEED, blocks)
    for row in run.rows:
        ref = POX.model_for(run, row)
        assert ref.policy == "none" and not ref.channels.pd_bias and not ref.channels.ai_signal
        for lv in run.levels:
            m = POX.model_for(run, row, lv)
            assert m.policy != "none" and m.policy.name in ("adoption_cap", "fallback_model")


@pytest.mark.parametrize("bad", [
    {"role": "confirmatory"}, {"seeds": 1}, {"extra": 1},
    {"levels": [{"label": "rp", "policy": {"name": "reference_portfolio", "detection_lag_steps": 2}}]},
])
def test_bad_configs_are_refused(tmp_path: Path, bad: dict) -> None:
    with pytest.raises(Exception):  # noqa: B017 - ValueError from load, CreditConfigError from the engine
        path = _small(tmp_path, **bad)
        run = POX.load(path)
        from financeos.credit.decisions import CreditShock

        for lv in run.levels:  # an unimplemented policy is refused before any run
            m = POX.model_for(run, run.rows[0], lv)
            CreditShock.from_config(m).check_run(m, POX._state(str(path))[0])


@pytest.mark.slow
def test_small_run_is_worker_independent_and_aggregate_only(tmp_path: Path) -> None:
    path = _small(tmp_path)
    one, hashes, nets = POX.execute(path, workers=1)
    two, _, _ = POX.execute(path, workers=2)

    def strip(rs):
        return [{k: v for k, v in r.items() if k != "seconds"} for r in rs]

    assert strip(one) == strip(two)
    out = tmp_path / "out"
    POX.write(out, path, one, hashes, nets, "test", "now", 0.0, 1)
    for f in ("summary.csv", "band.csv", "report.md", "manifest.json"):
        assert (out / f).exists()
    summary = pd.read_csv(out / "summary.csv")
    assert set(summary["level"]) == {"cap_0.25", "split_0.25"}
    assert "label" not in summary.columns and "bank" not in " ".join(summary.columns)  # aggregates only (G52)
    cap = summary[summary["level"] == "cap_0.25"]
    assert (cap["adopters_asset_share"] <= 0.25 + 1e-12).all()
    assert cap["reference_asset_share"].to_numpy() == pytest.approx(1.0, rel=1e-12)
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "P3 is not tested here" in report and "Checks (computed from the outputs)" in report
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["adr"] == "ADR-0097" and m["bootstrap"]["seed"] == POX.PO.BOOTSTRAP_SEED
    POX.rerender(out, path)
    assert (out / "report.md").read_text(encoding="utf-8") == report
