"""Stress pilot `pilot_v2` (ADR-0048 pt 3, ADR-0050): config rows, alpha = 0 only (no gap can be computed),
the selection rule on hand-made shares, and an end-to-end CLI run on a small random state with every
`metrics.inference` function disabled. All states and shares are TEST VALUES."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from engine_helpers import ai_config, random_state
from financeos.config import ConfigError, deep_merge, load_config
from financeos.config.experiment import expand_cells, row_index
from financeos.config.schema import ModelConfig, build
from financeos.experiments import runner as X
from financeos.experiments import stress as STRESS
from financeos.experiments.registry import check_seeds, load_registry

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "experiments" / "configs"


@pytest.fixture(scope="module")
def v2():
    return load_config(CONFIGS / "pilot_v2.yaml")


# --- the pilot_v2 config -----------------------------------------------------------------------------------


def test_pilot_v2_is_the_main_pilot_model_at_alpha_zero_with_the_adr0038_rows(v2):
    cells = expand_cells(v2)
    assert len(cells) == 3 * 2 * 3 * 2 * 3 * 3
    assert {c.config.adoption.alpha for c in cells} == {0.0}
    assert {c.config.shock.type for c in cells} == {"rate", "housing", "combined"}
    assert [d.name for d in v2.stress_rows] == ["severity", "approval_share", "firesale_depth", "runoff_30d",
                                               "run_trigger"]
    assert [len(d.levels) for d in v2.stress_rows] == [2, 3, 2, 3, 3]
    # the model is the main pilot model with the base technology at theta 0.2 and alpha 0 (ADR-0050 pt 2)
    pilot = load_config(CONFIGS / "pilot_grid.yaml")
    want = build(ModelConfig, deep_merge(pilot.model_raw, {
        "credit": {"accuracy_gain": 0.3, "rho_A": 0.8, "theta": 0.2, "beta_spread": 0.1},
        "adoption": {"alpha": 0.0}, "seeds": 50}))
    assert v2.model == want
    assert v2.model.failure.deadweight_cost_rate == 0.10
    # d stays fixed when the approval share moves (ADR-0038 pt 13)
    cr = [c.config.credit for c in cells]
    d = {(x.mortgage.default_threshold, x.corporate.default_threshold) for x in cr}
    assert len(d) == 1
    corner = cells[-1]
    assert row_index(v2, corner.params) == (1, 2, 1, 2, 2)
    assert corner.config.firesale.depth < v2.model.firesale.depth
    assert corner.config.deposit_run.outflow_share > v2.model.deposit_run.outflow_share
    assert corner.config.deposit_run.capital_threshold == 0.128


def test_pilot_v2_seeds_are_a_registered_pilot_block_disjoint_from_all_others(v2):
    blocks = load_registry()
    st = v2.settings
    assert st is not None and st.role == "pilot" and st.network_seed == 1_000_000
    seeds = st.seeds(v2.model.seeds)
    check_seeds("pilot", seeds, blocks)
    others = {s for b in blocks if b.name != "pilot_v2" for s in b.seeds}
    assert not set(seeds) & others and len(seeds) == 50


# --- loader rules ------------------------------------------------------------------------------------------


def _write(tmp_path, data):
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(json.loads(json.dumps(data)), sort_keys=False))
    return p


def _small_raw(state, rows, *, grid=None, alpha=0.0, seeds=4):
    m = ai_config(state, network={"method": "ensemble", "draws": 2}, theta=0.2, alpha=alpha, on=False)
    d = dataclasses.asdict(m)
    d["seeds"] = seeds
    d["grid"] = grid or {"shock.type": ["rate", "combined"]}
    d["stress_rows"] = rows
    d["experiment"] = {"run_id": "stress_test", "role": "pilot", "label": "stress", "seed_start": 1000000,
                       "network_seed": 7, "bootstrap": {"resamples": 19, "seed": 3},
                       "mc_applicants": {"m": 200, "seed": 5}, "unsourced": []}
    return d, m


def _rows(m):
    a0 = m.credit.mortgage.approval_share
    c0 = m.credit.corporate.approval_share
    return {
        "approval": [{"label": "base", "set": {"credit.mortgage.approval_share": a0,
                                               "credit.corporate.approval_share": c0}},
                     {"label": "low", "set": {"credit.mortgage.approval_share": 0.5,
                                              "credit.corporate.approval_share": 0.5}}],
        "depth": [{"label": "base", "set": {"firesale.depth": m.firesale.depth}},
                  {"label": "thin", "set": {"firesale.depth": m.firesale.depth / 20.0}}],
    }


@pytest.fixture(scope="module")
def small():
    return random_state(11, 5, density=1.0)


def test_stress_rows_loader_rules(tmp_path, small):
    d, m = _small_raw(small, {})
    rows = _rows(m)
    cfg = load_config(_write(tmp_path, {**d, "stress_rows": rows}))
    assert len(expand_cells(cfg)) == 2 * 2 * 2
    bad0 = json.loads(json.dumps(rows))
    bad0["depth"][0]["set"]["firesale.depth"] = 1.0
    with pytest.raises(ConfigError, match="level 0 must equal"):
        load_config(_write(tmp_path, {**d, "stress_rows": bad0}))
    mixed = json.loads(json.dumps(rows))
    mixed["approval"][1]["set"] = {"credit.mortgage.approval_share": 0.5}
    with pytest.raises(ConfigError, match="same parameters"):
        load_config(_write(tmp_path, {**d, "stress_rows": mixed}))
    twice = {**rows, "depth2": rows["depth"]}
    with pytest.raises(ConfigError, match="already set"):
        load_config(_write(tmp_path, {**d, "stress_rows": twice}))
    in_grid = {**d, "grid": {"shock.type": ["rate"], "firesale.depth": [m.firesale.depth]},
               "stress_rows": rows}
    with pytest.raises(ConfigError, match="already set"):
        load_config(_write(tmp_path, in_grid))


def test_alpha_other_than_zero_is_refused_before_anything_runs(tmp_path, small):
    d, m = _small_raw(small, {}, alpha=0.5)
    cfg = load_config(_write(tmp_path, {**d, "stress_rows": _rows(m)}))
    with pytest.raises(STRESS.StressPilotError, match="alpha != 0"):
        STRESS.check_alpha_zero(cfg, expand_cells(cfg))
    d, m = _small_raw(small, {}, grid={"shock.type": ["rate"], "alpha": [0.0, 1.0]})
    cfg = load_config(_write(tmp_path, {**d, "stress_rows": _rows(m)}))
    with pytest.raises(STRESS.StressPilotError, match="grid key"):
        STRESS.check_alpha_zero(cfg, expand_cells(cfg))
    d, m = _small_raw(small, {})
    rows = {"adopt": [{"label": "0", "set": {"alpha": 0.0}}, {"label": "1", "set": {"alpha": 1.0}}]}
    cfg = load_config(_write(tmp_path, {**d, "stress_rows": rows}))
    with pytest.raises(STRESS.StressPilotError, match="sets alpha"):
        STRESS.check_alpha_zero(cfg, expand_cells(cfg))
    # the CLI refuses it too, before any run
    from financeos.experiments import __main__ as cli

    d, m = _small_raw(small, {}, alpha=0.5)
    p = _write(tmp_path, {**d, "stress_rows": _rows(m)})
    with pytest.raises(STRESS.StressPilotError):
        cli.main(["run", str(p), "--workers", "1", "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out" / "stress_test").exists()


def test_stress_module_does_not_import_inference():
    import ast

    tree = ast.parse((ROOT / "src/financeos/experiments/stress.py").read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("inference" in (m or "") for m in mods)
    from financeos.metrics.inference import DRAW_PREFIX

    assert STRESS.DRAW_PREFIX == DRAW_PREFIX


# --- the rule on hand-made shares ---------------------------------------------------------------------------


class _Cfg:
    """Minimal stand-in with two row dimensions of 2 and 3 levels."""

    @dataclasses.dataclass
    class _D:
        name: str
        levels: tuple

    stress_rows = (_D("a", (0, 1)), _D("b", (0, 1, 2)))


def _fmap(meds, shock="rate"):
    rows = []
    for (i, j), med in meds.items():
        rows.append({"cell_index": len(rows), "shock.type": shock, "a": i, "b": j, "row_index": f"{i},{j}",
                     "n_nonbase": int(i > 0) + int(j > 0), "median_solvency_share_draws": med,
                     "min_solvency_share_draws": med, "max_solvency_share_draws": med,
                     "in_band": 0.10 <= med <= 0.90, "caveats": ""})
    return pd.DataFrame(rows)


def test_selection_fewest_nonbase_rows_then_smallest_index_vector():
    meds = {(0, 0): 0.0, (0, 1): 0.0, (0, 2): 0.5, (1, 0): 0.95, (1, 1): 0.3, (1, 2): 0.6}
    s = STRESS.select(_fmap(meds), _Cfg(), shocks=("rate",))
    r = s.iloc[0]
    assert r["selected"] and r["row_index"] == "0,2" and r["n_nonbase"] == 1 and r["in_band_vectors"] == 3
    # two one-row vectors in band: the lexicographically smaller index vector wins
    meds2 = {**meds, (1, 0): 0.2}
    assert STRESS.select(_fmap(meds2), _Cfg(), shocks=("rate",)).iloc[0]["row_index"] == "0,2"
    meds3 = {**meds, (0, 1): 0.9}  # closed band: 0.90 is in
    assert STRESS.select(_fmap(meds3), _Cfg(), shocks=("rate",)).iloc[0]["row_index"] == "0,1"
    meds4 = {**meds, (0, 0): 0.10}  # the base vector itself qualifies first
    assert STRESS.select(_fmap(meds4), _Cfg(), shocks=("rate",)).iloc[0]["row_index"] == "0,0"


def test_selection_none_in_band_prints_the_corner():
    meds = {(i, j): (0.0 if (i, j) != (1, 2) else 0.05) for i in range(2) for j in range(3)}
    r = STRESS.select(_fmap(meds), _Cfg(), shocks=("rate",)).iloc[0]
    assert not r["selected"] and r["row_index"] == "" and "corner (1,2): median 0.05" in r["note"]


def test_failure_map_takes_the_median_over_draws_only():
    rows = []
    nets = (("maxent", 1.0), ("draw_000", 0.1), ("draw_001", 0.2), ("draw_002", 0.4), ("draw_003", 0.9))
    for net, v in nets:
        rows.append({"cell_index": 0, "shock.type": "rate", "a": 0, "b": 1, "row_index": "0,1",
                     "network": net, "solvency_failure_share": v, "liquidity_failure_share": 0.0,
                     "any_failure_share": v, "caveats": ""})
    fm = STRESS.failure_map(pd.DataFrame(rows), _Cfg())
    r = fm.iloc[0]
    assert r["median_solvency_share_draws"] == pytest.approx(0.3)  # mean of 0.2 and 0.4; maxent not counted
    assert r["solvency_share_maxent"] == 1.0 and r["n_nonbase"] == 1 and r["in_band"]
    assert (r["min_solvency_share_draws"], r["max_solvency_share_draws"]) == (0.1, 0.9)


# --- end to end ---------------------------------------------------------------------------------------------


def test_cli_stress_run_end_to_end_without_inference(tmp_path, small, monkeypatch):
    """The whole stress path runs with every inference function replaced by one that raises: no gap, no
    test."""
    from financeos.experiments import __main__ as cli
    from financeos.experiments import pilot as P
    from financeos.metrics import inference as inf

    def boom(*a, **k):
        raise AssertionError("metrics.inference called in a stress (alpha = 0) run")

    for name in ("p2_test", "cross_fit", "single_split", "p2_decision", "select_alpha", "welfare"):
        monkeypatch.setattr(inf, name, boom)
    monkeypatch.setattr(P, "p2_test", boom)
    monkeypatch.setattr(X, "load_state", lambda model: (small, {"bank_table": "test"}))
    d, m = _small_raw(small, {})
    p = _write(tmp_path, {**d, "stress_rows": _rows(m)})
    assert cli.main(["run", str(p), "--workers", "1", "--out", str(tmp_path / "out")]) == 0
    out = tmp_path / "out" / "stress_test"
    for f in ("stress_shares.csv", "stress_map.csv", "stress_selection.csv", "report.md", "manifest.json",
              "figures/stress_solvency_share_map.png", "cells.csv", "summary.csv"):
        assert (out / f).exists(), f
    assert not (out / "p2_pilot.csv").exists()
    man = json.loads((out / "manifest.json").read_text())
    assert man["stress_rule"]["gaps_computed"] is False and man["stress_rule"]["alpha"] == 0.0
    cells = pd.read_csv(out / "cells.csv")
    assert len(cells) == 8 and "alpha" not in cells.columns
    # G114 caveat on every combined row, nowhere else (ADR-0048 pt 5)
    for name in ("cells.csv", "summary.csv", "per_network.csv", "stress_shares.csv", "stress_map.csv"):
        t = pd.read_csv(out / name)
        if "shock.type" not in t.columns:
            t = t.merge(cells[["cell_index", "shock.type"]], on="cell_index")
        comb = t["shock.type"] == "combined"
        assert (t.loc[comb, "caveats"] == X.G114_LABEL).all(), name
        assert t.loc[~comb, "caveats"].isna().all(), name
    text = (out / "report.md").read_text()
    assert "no gap W(1) - W(alpha) exists" in text and X.G114_LABEL in text
    sh = pd.read_csv(out / "stress_shares.csv")
    assert sh["solvency_failure_share"].between(0, 1).all()
    assert np.allclose(sh["solvency_failure_share"] * 4 % 1, 0)  # a share of 4 seeds


def test_responsiveness_counts_cells_that_never_respond_to_the_seeds():
    sh = pd.DataFrame([
        {"cell_index": 0, "shock.type": "rate", "network": "draw_000", "solvency_failure_share": 0.0},
        {"cell_index": 0, "shock.type": "rate", "network": "draw_001", "solvency_failure_share": 1.0},
        {"cell_index": 1, "shock.type": "rate", "network": "draw_000", "solvency_failure_share": 0.5},
        {"cell_index": 1, "shock.type": "rate", "network": "draw_001", "solvency_failure_share": 0.7},
    ])
    fm = pd.DataFrame([
        {"cell_index": 0, "shock.type": "rate", "row_index": "0,0", "median_solvency_share_draws": 0.5,
         "caveats": ""},
        {"cell_index": 1, "shock.type": "rate", "row_index": "0,1", "median_solvency_share_draws": 0.6,
         "caveats": ""},
    ])
    r = STRESS.responsiveness(sh, fm, shocks=("rate",)).iloc[0]
    assert r["cells"] == 2 and r["cells_share_0_or_1_on_every_network"] == 1
    assert r["cells_median_strictly_between_0_and_1"] == 2 and r["max_median"] == 0.6
    assert r["row_vectors_at_max"] == "0,1"


def test_g114_label_only_for_an_unsourced_funding_drop():
    # ADR-0044: the sourced base and rows carry no G114 caveat; any other value (e.g. the old 0.20) does
    from financeos.config import load_config
    from financeos.experiments import runner as R

    base = load_config(Path(__file__).resolve().parents[1] / "experiments" / "configs" / "pilot_v2.yaml").model
    for shock in ("rate", "housing"):
        assert R.caveats_for(dataclasses.replace(base, shock=dataclasses.replace(base.shock, type=shock))) == ""
    for f in R.SOURCED_FUNDING_DROPS:
        cfg = dataclasses.replace(base, shock=dataclasses.replace(base.shock, type="combined", funding_drop=f))
        assert R.caveats_for(cfg) == ""
    old = dataclasses.replace(base, shock=dataclasses.replace(base.shock, type="liquidity", funding_drop=0.2))
    assert R.caveats_for(old) == R.G114_LABEL
