"""Helpers of experiments/theory_two_bank_figure.py (ADR-0015): grid, boundaries, panel selection."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("theory_two_bank_figure",
                                               ROOT / "experiments" / "theory_two_bank_figure.py")
assert _spec is not None and _spec.loader is not None
fig = importlib.util.module_from_spec(_spec)
sys.modules["theory_two_bank_figure"] = fig
_spec.loader.exec_module(fig)


def _cells() -> pd.DataFrame:
    rows = []
    sid = 0
    for gamma in (2.0, 3.0):
        for phi in (0.5, 5.0):
            for g in (0.05, 0.10, 0.15):
                for rho in (0.0, 0.5, 1.0):
                    p2 = gamma == 3.0 and phi == 5.0 and g == 0.05 and rho >= 0.5
                    rows.append({"scenario": sid, "convexity": gamma, "failure_cost": phi,
                                 "accuracy_gain": g, "rho_A": rho, "in_p2": p2,
                                 "ext": 0.1 if p2 else 0.0, "equilibria": "1"})
            sid += 1
    return pd.DataFrame(rows)


def test_grid_edges_equally_spaced() -> None:
    np.testing.assert_allclose(fig.grid_edges(np.array([0.0, 0.5, 1.0])), [-0.25, 0.25, 0.75, 1.25])
    with pytest.raises(ValueError):
        fig.grid_edges(np.array([0.0, 0.1, 0.5]))
    with pytest.raises(ValueError):
        fig.grid_edges(np.array([0.0]))


def test_pivot_orientation_and_uniqueness() -> None:
    sub = _cells().query("scenario == 3")
    gains, rhos, z = fig.pivot(sub, "ext")
    np.testing.assert_allclose(gains, [0.05, 0.10, 0.15])
    np.testing.assert_allclose(rhos, [0.0, 0.5, 1.0])
    assert z.shape == (3, 3)
    np.testing.assert_allclose(z[:, 0], [0.0, 0.1, 0.1])     # column = accuracy gain 0.05
    np.testing.assert_allclose(z[:, 1:], 0.0)
    with pytest.raises(ValueError, match="not unique"):
        fig.pivot(_cells().query("convexity == 3.0"), "ext")
    with pytest.raises(ValueError, match="incomplete"):
        fig.pivot(sub.iloc[1:], "ext")


def test_label_boundaries_constant_labels_have_none() -> None:
    e = np.array([0.0, 1.0, 2.0])
    assert fig.label_boundaries(np.ones((2, 2)), e, e) == []


def test_label_boundaries_single_cell() -> None:
    lab = np.zeros((3, 3))
    lab[1, 1] = 1.0
    e = np.arange(4.0)
    segs = fig.label_boundaries(lab, e, e)
    assert len(segs) == 4                                      # the four edges of the centre cell
    assert set(segs) == {((1.0, 1.0), (2.0, 1.0)), ((1.0, 2.0), (2.0, 2.0)),
                         ((1.0, 1.0), (1.0, 2.0)), ((2.0, 1.0), (2.0, 2.0))}
    with pytest.raises(ValueError):
        fig.label_boundaries(lab, e[:-1], e)


def test_private_alpha_takes_largest_equilibrium() -> None:
    assert fig.private_alpha("1") == 1.0
    assert fig.private_alpha("0 1") == 1.0
    assert fig.private_alpha("0.5") == 0.5
    with pytest.raises(ValueError):
        fig.private_alpha("")


def test_base_panel_uses_base_values_only() -> None:
    cells = _cells()
    base = {"convexity": 2.0, "failure_cost": 0.5}
    keys = ["convexity", "failure_cost"]
    bp = fig.base_panel(cells, base, keys, ("convexity", 3.0), ("convexity", 3.0))
    assert set(bp["scenario"]) == {2}                          # gamma = 3, phi at base 0.5: no P2 here
    assert not bp["in_p2"].any()
    with pytest.raises(ValueError, match="need 1"):
        fig.base_panel(cells, {"convexity": 2.0, "failure_cost": 9.0}, keys, ("convexity", 3.0),
                       ("convexity", 3.0))


def test_p2_counts_over_remaining_scenarios() -> None:
    cnt, n_scen = fig.p2_counts(_cells(), ("convexity", 3.0), ("convexity", 3.0))
    assert n_scen == 2
    assert int(cnt["n_scen_p2"].sum()) == 2
    assert int(cnt["n_scen_p2"].max()) == 1


def test_config_requires_base_scenario(tmp_path: Path) -> None:
    cfg = fig.load_config(fig.DEFAULT_CONFIG)
    assert cfg["fixed"] == "from_base"
    bad = (fig.DEFAULT_CONFIG.read_text()).replace("fixed: from_base", "fixed: {failure_cost: 5.0}")
    p = tmp_path / "bad.yaml"
    p.write_text(bad)
    with pytest.raises(ValueError, match="from_base"):
        fig.load_config(p)
