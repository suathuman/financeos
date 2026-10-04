"""experiments/theory_two_bank_theta.py (ADR-0019): config schema, theta* rule, small end-to-end scan."""
from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from financeos.theory.two_bank_theta import ThetaConfig, analyse

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("theory_two_bank_theta",
                                               ROOT / "experiments" / "theory_two_bank_theta.py")
assert _spec is not None and _spec.loader is not None
scan_mod = importlib.util.module_from_spec(_spec)
sys.modules["theory_two_bank_theta"] = scan_mod
_spec.loader.exec_module(scan_mod)

CONFIG = ROOT / "experiments" / "configs" / "theory" / "two_bank_theta.yaml"


def test_repo_config_loads_and_matches_adr_0019():
    cfg = scan_mod.load_config(CONFIG)
    sc = cfg["scenarios"]
    assert sc["theta"] == [0.0, 0.05, 0.1, 0.2, 0.3, 0.5]
    assert sc["beta_spread"] == [0.0, 0.1, 0.2] and cfg["base"]["beta_spread"] == 0.1
    assert sc["convexity"] == [0.5, 1.0, 2.0, 3.0] and sc["failure_cost"] == [0.5, 2.0, 5.0]
    assert cfg["primary_theta"] == [0.0, 0.2]


@pytest.mark.parametrize("mutate", [
    lambda c: c["scenarios"].update(theta=[0.1, 0.2]),          # theta = 0 must be shown
    lambda c: c["base"].update(theta=0.0),                       # theta never in base
    lambda c: c["scenarios"].pop("theta"),
    lambda c: c.update(extra=1),
    lambda c: c.update(primary_theta=[0.25]),
])
def test_config_violations_rejected(tmp_path, mutate):
    import yaml
    cfg = yaml.safe_load(CONFIG.read_text())
    bad = copy.deepcopy(cfg)
    mutate(bad)
    p = tmp_path / "bad.yaml"
    p.write_text(yaml.safe_dump(bad))
    with pytest.raises(ValueError):
        scan_mod.load_config(p)


def test_theta_star_rule():
    rows = []
    for th, p2a, p2b in [(0.0, False, False), (0.1, True, True), (0.2, True, False), (0.3, True, True)]:
        rows.append({"theta": th, "convexity": 2.0, "accuracy_gain": 0.05, "rho_A": 1.0, "in_p2": p2a})
        rows.append({"theta": th, "convexity": 2.0, "accuracy_gain": 0.10, "rho_A": 1.0, "in_p2": p2b})
        rows.append({"theta": th, "convexity": 2.0, "accuracy_gain": 0.15, "rho_A": 1.0, "in_p2": False})
    ts = scan_mod.theta_star(pd.DataFrame(rows), ["theta", "convexity"]).set_index("accuracy_gain")
    assert ts.loc[0.05, "theta_star"] == 0.1 and ts.loc[0.05, "monotone"]
    assert ts.loc[0.10, "theta_star"] == 0.1 and not ts.loc[0.10, "monotone"]
    assert np.isnan(ts.loc[0.15, "theta_star"]) and ts.loc[0.15, "monotone"]


def test_small_scan_end_to_end():
    cfg = scan_mod.load_config(CONFIG)
    cfg["cells"] = {"accuracy_gain": {"start": 0.05, "stop": 0.3, "num": 2},
                    "rho_A": {"start": 0.0, "stop": 1.0, "num": 2}}
    cfg["scenarios"] = {"theta": [0.0, 0.2], "beta_spread": [0.1], "convexity": [1.0, 2.0],
                        "failure_cost": [0.5], "macro_sd": [0.0], "capital_ratio": [0.05],
                        "private_failure_cost": [0.0]}
    cells = scan_mod.scan(cfg)
    assert len(cells) == 2 * 2 * 2 * 2
    # each row equals a direct call of the module (the scan only reorganises the loops)
    r = cells[(cells["theta"] == 0.2) & (cells["convexity"] == 2.0) & (cells["accuracy_gain"] == 0.05)
              & (cells["rho_A"] == 1.0)].iloc[0]
    direct = analyse(ThetaConfig(sigma_A=0.75, rho_A=1.0, **{**cfg["base"], "theta": 0.2}))
    assert r["W1"] == direct.welfare[1.0] and r["W05"] == direct.welfare[0.5]
    assert bool(r["in_p2"]) == direct.in_p2
    assert not cells[cells["theta"] == 0.0]["in_p2"].any()
    assert not cells[cells["convexity"] == 1.0]["in_p2"].any()
    ts = scan_mod.theta_star(cells, list(cfg["scenarios"]))
    summary = scan_mod.summarise(cells, list(cfg["scenarios"]))
    picks = scan_mod.select_mc_cells(cfg, cells)
    assert set(picks["rule"].str[0]) <= {"a", "b"} and (picks["rule"].str[0] == "b").sum() == 2
    cfg["mc_check"] = {"seed": 1, "n_draws": 20, "n_borrowers": 500}
    mc = scan_mod.mc_check(cfg, picks)
    md = scan_mod.markdown(cfg, cells, summary, ts, mc)
    assert "theta* map" in md and "Monte Carlo check" in md
