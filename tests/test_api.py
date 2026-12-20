"""Contract of the research API (docs/06 section 5, docs/02 `api`, ADR-0092)."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from financeos import api


def test_run_scenario_contract() -> None:
    out = api.run_scenario(network="maximum_entropy", n_seeds=3)
    assert json.loads(json.dumps(out)) == out  # plain JSON types only
    assert out["label"].startswith("Exploratory")
    assert out["units"] == "CHF mn"
    assert out["seeds"] == {"start": api.DEFAULT_SEED, "count": 3, "block": "demo_live"}
    assert list(out["per_network"]) == ["maxent"]
    o = out["per_network"]["maxent"]
    assert set(o) >= {
        "L_sys_mean",
        "L_sys_p95",
        "L_sys_max",
        "failed_banks_mean",
        "amplification",
        "components",
    }
    assert out["range"]["L_sys_mean"]["min"] == out["range"]["L_sys_mean"]["max"] == o["L_sys_mean"]
    assert set(out["provenance"]) >= {"base_config", "base_config_sha256", "code_tree", "seed_registry"}


def test_run_scenario_is_deterministic() -> None:
    a = api.run_scenario(network="maximum_entropy", n_seeds=2, severity=1.4)
    b = api.run_scenario(network="maximum_entropy", n_seeds=2, severity=1.4)
    assert a == b


def test_no_per_bank_output() -> None:
    out = api.run_scenario(network="maximum_entropy", n_seeds=2, severity=2.0, per_seed=True)
    rows = out["per_network"]["maxent"]["runs"]
    assert len(rows) == 2
    for r in rows:  # aggregate keys only (Hard Rule 6)
        assert set(r) <= {
            "seed",
            "L_sys",
            "failed_banks",
            "failed_solvency",
            "failed_liquidity",
            "direct_credit_loss",
            "shareholders_banks",
            "shareholders_rest",
            "external_creditors",
            "senior",
            "deadweight",
            "suppressed",
        }


def test_suppression_rule_applies() -> None:
    out = api.run_scenario(network="maximum_entropy", n_seeds=6, severity=1.05)
    o = out["per_network"]["maxent"]
    assert out["suppressed"] is True and o["suppressed"] is True
    assert o["components"] is None and o["amplification"] is None and o["direct_credit_loss_mean"] is None
    assert math.isfinite(o["L_sys_mean"])


def test_seeds_must_lie_in_an_exploratory_block() -> None:
    with pytest.raises(api.SeedRegistryError):
        api.run_scenario(network="maximum_entropy", seed=3_000_000, n_seeds=2)  # pilot_v2 (pilot role)
    with pytest.raises(api.SeedRegistryError):
        api.run_scenario(network="maximum_entropy", seed=api.DEFAULT_SEED + 199, n_seeds=2)  # past the end


@pytest.mark.parametrize(
    "kwargs",
    [
        {"shock": "liquidity_only"},
        {"alpha": 1.5},
        {"rho": -0.1},
        {"severity": 0.0},
        {"network": "random"},
        {"n_seeds": 0},
    ],
)
def test_invalid_inputs_are_refused(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        api.run_scenario(**{"network": "maximum_entropy", "n_seeds": 1, **kwargs})  # type: ignore[arg-type]


def test_policies_are_not_built_yet() -> None:
    with pytest.raises(NotImplementedError):
        api.run_scenario(network="maximum_entropy", n_seeds=1, policy="adoption_cap")


def test_alpha_zero_does_not_depend_on_rho() -> None:
    a = api.run_scenario(network="maximum_entropy", n_seeds=3, alpha=0.0, rho=0.0, severity=1.6)
    b = api.run_scenario(network="maximum_entropy", n_seeds=3, alpha=0.0, rho=1.0, severity=1.6)
    assert a["per_network"] == b["per_network"]


def test_demo_uses_the_same_network_as_the_api() -> None:
    from financeos.engine.run import band_for_config

    mc = api.model_config(network="maximum_entropy")
    state = api.system_state()
    nets = band_for_config(mc, state, api.network_seed())
    np.testing.assert_allclose(nets["maxent"], state.network.T, rtol=1e-8)  # same RAS fit, solver tolerance


def test_demo_explorer_delegates_to_the_api() -> None:
    from financeos.showcase import live as L

    sc = L.Scenario(severity=1.4, n_seeds=3)
    s = L.summary(L.run_scenario(sc))
    o = api.run_scenario(network="maximum_entropy", n_seeds=3, severity=1.4)["per_network"]["maxent"]
    assert s["mean_L_sys"] == o["L_sys_mean"] and s["mean_failed"] == o["failed_banks_mean"]


@pytest.mark.slow
def test_ensemble_reports_a_band() -> None:
    out = api.run_scenario(n_seeds=1, severity=1.4)
    assert out["network"]["method"] == "ensemble" and len(out["per_network"]) > 3
    r = out["range"]["L_sys_mean"]
    vals = [o["L_sys_mean"] for o in out["per_network"].values()]
    assert r["min"] == min(vals) and r["max"] == max(vals)
    assert out["per_network"][r["at_min"]]["L_sys_mean"] == r["min"]


def test_equilibrium_matches_the_theory_scan() -> None:
    from financeos.showcase import theory_lab as T

    out = api.equilibrium(accuracy_gain=0.05, rho_A=1.0, convexity=3.0, n_borrowers=500)
    assert json.loads(json.dumps(out)) == out
    panel = T.panel(3.0, 500, T.base()["failure_cost"])
    cell = panel[(panel.accuracy_gain.round(4) == 0.05) & (panel.rho_A == 1.0)]
    assert len(cell) == 1
    assert out["ext"] == pytest.approx(float(cell.ext.iloc[0]))
    assert out["in_p2"] == bool(cell.in_p2.iloc[0])
    assert set(out) >= {"equilibria", "alpha_star", "welfare", "in_volatility_region", "parameters"}


def test_equilibrium_refuses_unknown_parameters() -> None:
    with pytest.raises(ValueError):
        api.equilibrium(not_a_parameter=1.0)


@pytest.mark.slow
def test_quickstart_code_runs(capsys: pytest.CaptureFixture[str]) -> None:
    """The Python block of docs/quickstart.md is executed as written."""
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "docs" / "quickstart.md").read_text(encoding="utf-8")
    code = text.split("```python\n", 1)[1].split("```", 1)[0]
    assert len(code.strip().splitlines()) <= 10
    exec(compile(code, "quickstart.md", "exec"), {})
    assert "Exploratory" in capsys.readouterr().out
