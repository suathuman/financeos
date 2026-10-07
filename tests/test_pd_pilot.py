"""financeos.experiments.pdpilot on a tiny config (2025 state, 3 seeds, 2 ensemble draws). Smoke test of the
machinery and of the identities the pilot report checks (ADR-0056 pt 9); seeds and values are test values, no
output here is a result."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import yaml

from financeos.config import load_config
from financeos.experiments import pdpilot as PD

ROOT = Path(__file__).resolve().parents[1]
SWEEP = {"alpha": [0.0, 1.0], "providers": [1], "theta": [0.0, 0.2]}


def _config(tmp: Path) -> Path:
    shutil.copy(ROOT / "experiments/configs/base.yaml", tmp / "base.yaml")
    rows = [{"name": "main", "sweep": SWEEP},
            {"name": "off_check", "channels": {"pd_bias": False}, "sweep": {**SWEEP, "theta": [0.2]}},
            {"name": "trigger_true", "pd_bias": {"trigger_view": "true"}, "sweep": SWEEP},
            {"name": "reference_constant", "pd_bias": {"anchor": "reference_data", "capital_response":
                                                       "constant_ratio", "output_floor": None,
                                                       "mortgage_floor": None}, "sweep": SWEEP}]
    cfg = {"extends": "base.yaml", "n_banks": 10, "channels": {"ai_signal": False},
           "network": {"method": "ensemble", "draws": 2}, "shock": {"type": "combined"}, "seeds": 3,
           "variants": rows,
           "experiment": {"run_id": "pd_test", "role": "exploratory", "label": "test", "seed_start": 7,
                          "network_seed": 1, "bootstrap": {"resamples": 20, "seed": 1},
                          "mc_applicants": {"m": 10, "seed": 1}, "unsourced": []}}
    path = tmp / "pd_test.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def test_pd_pilot_runs_and_reports(tmp_path):
    path = _config(tmp_path)
    cfg = load_config(path)
    cells, nets, seeds, wall, hashes = PD.execute(cfg, workers=1)
    assert len(cells) == 4 + 2 + 4 + 4 and seeds == (7, 8, 9)
    run_dir = tmp_path / "results" / "pd_test"
    PD.write_raw(run_dir, cfg, path, cells, nets, seeds, wall, 1, hashes, "test", "now")
    meta, raw, manifest = PD.load_raw(run_dir)
    by = {PD._key(m): raw[m["index"]] for m in meta}
    main, off = by[("main", 0.2, 1.0, 1)], by[("off_check", 0.2, 1.0, 1)]
    for o in PD.EXISTING:
        assert np.array_equal(main.values[o], off.values[o]), o
    for v in ("trigger_true", "reference_constant"):
        for o in PD.EXISTING:
            assert np.array_equal(by[(v, 0.0, 1.0, 1)].values[o], by[("main", 0.0, 1.0, 1)].values[o]), (v, o)
    assert np.all(by[("main", 0.2, 1.0, 1)].values["n_irb"] == 3.0)
    out = tmp_path / "docs"
    rep = PD.report(run_dir, out, resamples=20, seed=1)
    text = (out / "report.md").read_text()
    assert "**yes**" in text and "**NO**" not in text
    for name in rep["report"]["tables"] + rep["report"]["figures"]:
        assert (out / name).exists()
    for label in ("B-E708", "B-6064", "B-EA72", "bcv", "zkb", "raiffeisen"):
        assert label not in text  # no bank label in any output (Hard Rule 6)
