"""Shapley runs (ADR-0096): config checks, worker independence, aggregate-only outputs, computed checks."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from financeos.counterfactual import shapley as SH
from financeos.experiments import shapley as SHX
from financeos.experiments.registry import check_seeds, load_registry

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "experiments" / "configs" / "shapley_v1.yaml"


def _small(tmp_path: Path, **over: object) -> Path:
    d = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    d.update({"seeds": 3, "networks": ["maxent"], "resamples": 99, "rows": [d["rows"][0], d["rows"][4]]})
    d.update(over)
    d["base"] = str(CONFIG.parent / d["base"])
    p = tmp_path / "sh.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    return p


@pytest.mark.parametrize("path", sorted(CONFIG.parent.glob("shapley_*.yaml")), ids=lambda p: p.name)
def test_committed_config_loads_and_uses_its_registered_block(path):
    run = SHX.load(path)
    assert run.role == "exploratory"
    check_seeds(run.role, list(run.seed_range), load_registry())
    models = [SHX.model_for(run, r) for r in run.rows]
    assert all(
        not m.channels.pd_bias and not m.channels.ai_signal and m.channels.default_costs for m in models
    )
    assert all(all(getattr(m.channels, p) for p in SH.CHANNEL_PLAYERS) for m in models)


@pytest.mark.parametrize("bad", [{"role": "confirmatory"}, {"seeds": 1}, {"extra": 1}])
def test_bad_configs_are_refused(tmp_path, bad):
    with pytest.raises(ValueError):
        SHX.load(_small(tmp_path, **bad))


@pytest.mark.slow
def test_small_run_is_worker_independent_and_aggregate_only(tmp_path):
    path = _small(tmp_path)
    one, hashes, nets = SHX.execute(path, workers=1)
    two, _, _ = SHX.execute(path, workers=2)

    def strip(rs):
        return [{k: v for k, v in r.items() if k != "seconds"} for r in rs]

    assert strip(one) == strip(two)
    out = tmp_path / "out"
    SHX.write(out, path, one, hashes, nets, "test", "now", 0.0, 1)
    files = ("summary.csv", "coalitions.csv", "band.csv", "coalition_band.csv", "report.md")
    text = "".join((out / f).read_text(encoding="utf-8") for f in files)
    banks = yaml.safe_load((ROOT / "data/external/banks/samples/2025_v2.yaml").read_text(encoding="utf-8"))
    assert not any(b in text for b in banks["banks"])
    coal = pd.read_csv(out / "coalitions.csv")
    assert len(coal) == 2 * 32
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "## Checks (computed from the outputs)" in report and "## Coalition table" in report
    assert "`main_theta0_a1`: ai_correlation" in report  # theta 0: null by identity
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["adr"] == "ADR-0096" and manifest["efficiency_max_error"] <= SH.EFFICIENCY_RTOL


def test_band_blanks_ties_and_counts_nulls():
    base = {"row": "r", "outcome": "L_sys", "player": "run", "share": 0.5}
    summary = pd.DataFrame(
        [
            {**base, "network": "maxent", "phi": 2.0, "lo": 1.0, "hi": 3.0, "null_identity": False},
            {**base, "network": "acvp", "phi": 2.0, "lo": 0.5, "hi": 4.0, "null_identity": True},
        ]
    )
    b = SHX.band_table(summary).iloc[0]
    assert (b["phi_min_at"], b["phi_max_at"], b["ci_lo"], b["ci_hi"], b["null_identity"]) == (
        "",
        "",
        0.5,
        4.0,
        1,
    )


def test_near_ties_are_not_located():
    base = {"row": "r", "outcome": "L_sys", "player": "housing", "share": 1.0, "null_identity": False}
    summary = pd.DataFrame(
        [
            {**base, "network": "maxent", "phi": 4268.0, "lo": 4268.0, "hi": 4268.0},
            {**base, "network": "acvp", "phi": 4268.0 * (1 + 1e-13), "lo": 4268.0, "hi": 4268.0},
        ]
    )
    b = SHX.band_table(summary).iloc[0]
    assert (b["phi_min_at"], b["phi_max_at"]) == ("", "")
