"""Equilibrium runs (ADR-0095): config checks, worker-count independence, aggregate-only outputs."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from financeos.counterfactual import adoption as A
from financeos.experiments import equilibrium as EQ
from financeos.experiments.registry import check_seeds, load_registry

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "experiments" / "configs" / "equilibrium_v1.yaml"


def _small(tmp_path: Path, **over: object) -> Path:
    d = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    d.update({"seeds": 4, "networks": ["maxent"], "resamples": 99, "rows": d["rows"][:1] + d["rows"][6:7]})
    d.update(over)
    d["base"] = str(CONFIG.parent / d["base"])
    p = tmp_path / "eq.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    return p


@pytest.mark.parametrize("path", sorted(CONFIG.parent.glob("equilibrium_*.yaml")), ids=lambda p: p.name)
def test_committed_config_loads_and_uses_its_registered_block(path):
    run = EQ.load(path)
    assert run.role == "exploratory" and run.seeds % 2 == 0
    check_seeds(run.role, list(run.seed_range), load_registry())
    assert {r.ell for r in run.rows} == {0.0, 1.0}
    models = [EQ.model_for(run, r) for r in run.rows]
    assert all(not m.channels.pd_bias and m.n_banks == 30 for m in models)


@pytest.mark.parametrize("bad", [{"role": "confirmatory"}, {"seeds": 5}, {"extra": 1}])
def test_bad_configs_are_refused(tmp_path, bad):
    with pytest.raises(ValueError):
        EQ.load(_small(tmp_path, **bad))


@pytest.mark.slow
def test_small_run_is_worker_independent_and_aggregate_only(tmp_path):
    path = _small(tmp_path)
    one, hashes, nets = EQ.execute(path, workers=1)
    two, _, _ = EQ.execute(path, workers=2)
    strip = [{k: v for k, v in r.items() if k != "seconds"} for r in one]
    assert strip == [{k: v for k, v in r.items() if k != "seconds"} for r in two]
    out = tmp_path / "out"
    EQ.write(out, path, one, hashes, nets, "test", "now", 0.0, 1)
    files = ("summary.csv", "band.csv", "planner.csv", "report.md")
    text = "".join((out / f).read_text(encoding="utf-8") for f in files)
    planner = pd.read_csv(out / "planner.csv")
    assert len(planner) == 2 * len(A.ALPHA_GRID)  # two rows x one network x the grid
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "## Checks (computed from the outputs)" in report and "## Planner curve" in report
    banks = yaml.safe_load((ROOT / "data/external/banks/samples/2025_v2.yaml").read_text(encoding="utf-8"))
    ids = [b if isinstance(b, str) else b.get("bank_id", "") for b in banks.get("banks", [])]
    assert ids and not any(i and i in text for i in ids)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seeds"] == {"start": 9_200_000, "count": 4} and manifest["adr"] == "ADR-0095"


def test_band_ignores_starts_that_did_not_converge():
    base = {
        "row": "r",
        "start": "none_adopt",
        "sweeps": 3,
        "fragile_deviations": 0,
        "W_eq": 1.0,
        "dev_gain_min": 0.5,
        "dev_gain_median": 1.0,
        "ext_identity": False,
        "alpha_star": 0.5,
        "ext_in_sample": 0.0,
        "ext_pct_equity": 0.0,
    }
    summary = pd.DataFrame(
        [
            {
                **base,
                "network": "maxent",
                "converged": True,
                "alpha_priv": 1.0,
                "ext": 2.0,
                "ext_lo": 1.0,
                "ext_hi": 3.0,
            },
            {
                **base,
                "network": "acvp",
                "converged": False,
                "alpha_priv": 0.4,
                "ext": 99.0,
                "ext_lo": 98.0,
                "ext_hi": 100.0,
            },
        ]
    )
    band = EQ.band_table(summary).iloc[0]
    assert (band["networks"], band["converged"], band["ext_max"], band["alpha_priv_min"]) == (2, 1, 2.0, 1.0)


def test_report_checks_are_computed_not_written():
    summary = pd.DataFrame(
        [
            {
                "converged": True,
                "alpha_priv": 1.0,
                "alpha_star": 1.0,
                "ext_identity": True,
                "dev_gain_min": 2.0,
            },
            {
                "converged": True,
                "alpha_priv": 0.5,
                "alpha_star": 1.0,
                "ext_identity": False,
                "dev_gain_min": 0.1,
            },
        ]
    )
    planner = pd.DataFrame(
        {
            "row": "r",
            "network": "n",
            "alpha": [0.0, 0.5, 1.0],
            "W_half_a": [3.0, 2.0, 1.0],
            "W_half_b": [3, 2, 2.0],
        }
    )
    lines = EQ.checks(summary, planner)
    assert "**yes** (2 of 2)" in lines[0] and "**no**" in lines[1]
    assert "for 1 of 2" in lines[2] and "**no**" in lines[3] and lines[4].endswith(": 0.1.")
