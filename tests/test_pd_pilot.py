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


def test_diagnostic_rows_equal_the_same_rows_run_in_full(tmp_path):
    """ADR-0060 pt 10: a `diagnostic_of` variant computed from its parent's runs equals the same variant run
    in full, bit for bit, for every outcome it stores (floors off / changed, requirement view minimum); the
    others (losses, economic measure) equal the parent's by construction."""
    shutil.copy(ROOT / "experiments/configs/base.yaml", tmp_path / "base.yaml")
    sweep = {"alpha": [1.0], "providers": [1, 2], "theta": [0.2]}
    diag = {"no_sectoral": {"mortgage_floor": None}, "no_output": {"output_floor": None},
            "req_min": {"requirement_view": "minimum"}, "floor725": {"mortgage_floor": 0.725,
                                                                     "output_floor": 0.725}}
    rows = [{"name": "main", "sweep": sweep}]
    rows += [{"name": f"{k}_full", "pd_bias": v, "sweep": sweep} for k, v in diag.items()]
    rows += [{"name": k, "diagnostic_of": "main", "pd_bias": v, "sweep": sweep} for k, v in diag.items()]
    cfg = {"extends": "base.yaml", "n_banks": 10, "channels": {"ai_signal": False},
           "network": {"method": "ensemble", "draws": 1}, "shock": {"type": "combined"}, "seeds": 2,
           "variants": rows,
           "experiment": {"run_id": "pd_diag", "role": "exploratory", "label": "test", "seed_start": 11,
                          "network_seed": 1, "bootstrap": {"resamples": 20, "seed": 1},
                          "mc_applicants": {"m": 10, "seed": 1}, "unsourced": []}}
    path = tmp_path / "pd_diag.yaml"
    path.write_text(yaml.safe_dump(cfg))
    c = load_config(path)
    cells, *_ = PD.execute(c, workers=1)
    by = {(x.variant, x.params["providers"]): x.runs for x in cells}
    assert len(cells) == 2 * (1 + 2 * len(diag))
    for k in diag:
        for g in (1, 2):
            a, b = by[(k, g)], by[(f"{k}_full", g)]
            assert set(a.values) == set(PD.DIAG_OUTCOMES) and set(a.values) <= set(b.values)
            for o in a.values:
                assert np.array_equal(a.values[o], b.values[o], equal_nan=True), (k, g, o)
            for o in set(b.values) - set(a.values):  # not stored: the parent's
                assert np.array_equal(by[("main", g)].values[o], b.values[o], equal_nan=True), (k, g, o)


def test_diagnostic_rows_are_refused_unless_pure_diagnostics(tmp_path):
    import pytest

    shutil.copy(ROOT / "experiments/configs/base.yaml", tmp_path / "base.yaml")
    sweep = {"alpha": [1.0], "providers": [1], "theta": [0.2]}
    for bad in ({"pd_bias": {"trigger_view": "true"}}, {"credit": {"rho_A": 0.5}}):
        rows = [{"name": "main", "sweep": sweep},
                {"name": "d", "diagnostic_of": "main", "sweep": sweep, **bad}]
        cfg = {"extends": "base.yaml", "n_banks": 10, "channels": {"ai_signal": False},
               "network": {"method": "ensemble", "draws": 1}, "shock": {"type": "combined"}, "seeds": 1,
               "variants": rows,
               "experiment": {"run_id": "x", "role": "exploratory", "label": "t", "seed_start": 1,
                              "network_seed": 1, "bootstrap": {"resamples": 2, "seed": 1},
                              "mc_applicants": {"m": 10, "seed": 1}, "unsourced": []}}
        path = tmp_path / "x.yaml"
        path.write_text(yaml.safe_dump(cfg))
        with pytest.raises(ValueError, match="differs"):
            PD.diagnostics_of(load_config(path))


def test_floor_report_on_a_tiny_pilot(tmp_path):
    """experiments.pdreport (ADR-0061 pt 6) on a tiny config with diagnostic rows: the checks hold, every
    table and figure is written, no bank label appears (Hard Rule 6). Seeds and values are test values."""
    from financeos.experiments import pdreport

    shutil.copy(ROOT / "experiments/configs/base.yaml", tmp_path / "base.yaml")
    rows = [{"name": "main", "sweep": SWEEP},
            {"name": "off_check", "channels": {"pd_bias": False}, "sweep": {**SWEEP, "theta": [0.2]}},
            {"name": "trigger_true", "pd_bias": {"trigger_view": "true"}, "sweep": SWEEP}]
    for name, pb in (("qc_no_sectoral", {"mortgage_floor": None}), ("qc_no_output", {"output_floor": None}),
                     ("qc_req_minimum", {"requirement_view": "minimum"}),
                     ("floor_0725", {"mortgage_floor": 0.725}),
                     ("of_0725", {"output_floor": 0.725})):
        rows.append({"name": f"main__{name}", "diagnostic_of": "main", "pd_bias": pb, "sweep": SWEEP})
    cfg = {"extends": "base.yaml", "n_banks": 10, "channels": {"ai_signal": False},
           "network": {"method": "ensemble", "draws": 2}, "shock": {"type": "combined"}, "seeds": 3,
           "variants": rows,
           "experiment": {"run_id": "pd_rep", "role": "exploratory", "label": "test", "seed_start": 7,
                          "network_seed": 1, "bootstrap": {"resamples": 20, "seed": 1},
                          "mc_applicants": {"m": 10, "seed": 1}, "unsourced": []}}
    path = tmp_path / "pd_rep.yaml"
    path.write_text(yaml.safe_dump(cfg))
    c = load_config(path)
    cells, nets, seeds, wall, hashes = PD.execute(c, workers=1)
    run_dir = tmp_path / "results" / "pd_rep"
    PD.write_raw(run_dir, c, path, cells, nets, seeds, wall, 1, hashes, "test", "now")
    out = tmp_path / "docs"
    rep = pdreport.report(run_dir, out, resamples=20, seed=1)
    text = (out / "report.md").read_text()
    assert "**yes**" in text and "**NO**" not in text
    assert "Q-C containment" in text and "does not show that provider concentration is" in text
    for name in rep["report"]["tables"] + rep["report"]["figures"]:
        assert (out / name).exists()
    for label in ("B-E708", "B-6064", "B-EA72", "B-9BF4", "bcv", "zkb", "raiffeisen", "ubs"):
        assert label not in text
