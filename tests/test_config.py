"""Contract tests for financeos.config (spec section 12, ADR-0011)."""

import dataclasses
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from financeos.config import (
    ConfigError,
    expand_grid,
    expand_variant,
    load_config,
    load_raw,
    resolve_key,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "experiments" / "configs"
# Equilibrium and Shapley run files (ADR-0095, ADR-0096: a `base` model config plus `rows`) are not model
# configs; tests/test_experiments_equilibrium.py and test_experiments_shapley.py load and check them.
EQUILIBRIUM_RUNS = sorted([*CONFIG_DIR.glob("equilibrium_*.yaml"), *CONFIG_DIR.glob("shapley_*.yaml"),
                           *CONFIG_DIR.glob("policies_*.yaml"), *CONFIG_DIR.glob("ablation_*.yaml")])
ALL_CONFIGS = sorted(set(CONFIG_DIR.glob("*.yaml")) - set(EQUILIBRIUM_RUNS))


def _write(tmp_path: Path, name: str, data: object) -> Path:
    path = tmp_path / name
    path.write_text(data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False))
    return path


@pytest.fixture
def base_dict() -> dict:
    return yaml.safe_load((CONFIG_DIR / "base.yaml").read_text())


@pytest.fixture
def child(tmp_path: Path, base_dict: dict):
    """Write base.yaml into tmp_path and return a function that writes a child extending it."""
    _write(tmp_path, "base.yaml", base_dict)

    def make(overrides: dict, name: str = "child.yaml") -> Path:
        return _write(tmp_path, name, {"extends": "base.yaml", **overrides})

    return make


# --- every repo config loads -------------------------------------------------------------------


def test_repo_has_configs():
    assert len(ALL_CONFIGS) >= 6


@pytest.mark.parametrize("path", ALL_CONFIGS, ids=lambda p: p.name)
def test_every_repo_config_loads_and_expands(path: Path):
    cfg = load_config(path)
    cells = expand_grid(cfg)
    assert len(cells) >= 1
    for v in cfg.variants:
        assert len(expand_variant(cfg, v)) >= 1


def test_base_matches_assumptions_file():
    cfg = load_config(CONFIG_DIR / "base.yaml").model
    a = yaml.safe_load((ROOT / "assumptions.yml").read_text())
    assert cfg.shock.size_bp == a["shocks"]["rate_bp"]
    assert cfg.shock.housing_drop == a["shocks"]["housing_drop"]
    assert cfg.shock.funding_drop == a["shocks"]["funding_drop"]
    assert cfg.time.steps == a["time"]["steps"]
    assert cfg.firesale.price_impact_form == a["firesale"]["price_impact_form"]
    assert cfg.failure.solvency_threshold == a["failure"]["solvency_threshold"]
    # engine parameters sourced and mapped in ADR-0038 (G64, G65, G67); values pinned in
    # tests/test_parameter_mapping.py
    assert cfg.firesale.impact == a["firesale"]["impact"] == 1.0
    assert cfg.firesale.depth == a["firesale"]["depth"]
    assert cfg.deposit_run.capital_threshold == a["liquidity"]["run_capital_threshold"] == 0.08
    assert cfg.deposit_run.outflow_share == a["liquidity"]["run_outflow_share_per_step"]
    assert cfg.failure.deadweight_cost_rate == a["failure"]["deadweight_cost_rate"] == 0.10
    # credit-layer segment parameters (ADR-0032 pt 6, ADR-0038 D; G76, G77)
    for seg in ("mortgage", "corporate"):
        got = dataclasses.asdict(getattr(cfg.credit, seg))
        assert got == a["credit"]["segments"][seg]
        assert all(v is not None for v in got.values())
    assert cfg.credit.loss_steps == a["credit"]["loss_steps"]
    assert cfg.credit.macro_sd == a["credit"]["macro_sd"]
    # AI-signal channel and public distress signal (ADR-0035, ADR-0036; G83, G84, G85)
    ai = a["ai_signal"]
    assert cfg.public_signal.observable == ai["observable"] == "price"
    for key in ("reaction_threshold", "noise_scale", "lending_cut", "securities_sale"):
        assert getattr(cfg.ai_signal, key) == ai[key], key
    assert ai["reaction_threshold"] is None  # no source (G83, ADR-0039 pt 9)
    assert cfg.deposit_run.on_public_signal is a["liquidity"]["run_on_public_signal"] is False
    assert cfg.deposit_run.signal_threshold == a["liquidity"]["run_signal_threshold"] is None
    # housing channel (ADR-0040; values ADR-0039, pinned in tests/test_parameter_mapping.py)
    got = dataclasses.asdict(cfg.housing)
    assert {k: list(v) if isinstance(v, tuple) else v for k, v in got.items()} == a["housing"]
    assert set(got) == {"credit_elasticity", "origination_rate", "ltv", "ltv_weights", "sale_cost"}
    assert all(v is not None for v in got.values())
    # PD-bias channel (spec 2.2, ADR-0052 pt 16, ADR-0053): sourced constants and nulls pinned to the file
    pb, ap = cfg.pd_bias, a["pd_bias"]
    assert cfg.channels.pd_bias is True
    assert dataclasses.asdict(pb.irb) == ap["irb"]
    assert (pb.irb.scaling_factor, pb.irb.pd_floor, pb.irb.corporate_maturity) == (1.0, 0.0005, 2.5)
    assert pb.output_floor == ap["output_floor"] == "bank"  # ADR-0057 pt 3, ADR-0060 pt 6
    assert pb.output_floor_default == ap["output_floor_default"] == 0.725
    assert ap["output_floor_rows"] == [0.725]
    assert pb.mortgage_floor == ap["mortgage_floor"] == 0.60
    assert ap["mortgage_floor_rows"] == [0.65, 0.70, 0.725]
    assert pb.requirement_view == ap["requirement_view"] == "total_requirement"
    assert pb.requirement_numerator == ap["requirement_numerator"] == "regulatory_capital"  # ADR-0084
    assert pb.corporate_floor == ap["corporate_floor"] == "none"  # ADR-0085
    assert "sa_risk_weight" not in ap
    assert pb.systematic_shift == ap["systematic_shift"] == 0.0
    assert ap["systematic_shift_rows"] == [0.135, 0.498]
    assert pb.partial_ratio == ap["partial_ratio"] == 0.36
    assert dataclasses.asdict(pb.limits) == ap["limits"] == {"ccf": None, "pd_cut": None}
    assert (pb.anchor, pb.trigger_view, pb.capital_response, pb.level_link, pb.irb_source) == (
        "reported_data", "reported", "none", "independent", "data")
    assert dataclasses.asdict(pb.uses) == {"capital": True, "provisions": False, "limits": False}


@pytest.mark.parametrize(("override", "match"), [
    ({"pd_bias": {"capital_response": "constant_ratio"}}, "reference_data"),
    ({"pd_bias": {"capital_response": "partial_ratio"}}, "reference_data"),
    ({"pd_bias": {"partial_ratio": 0.0}}, "partial_ratio"),
    ({"pd_bias": {"systematic_shift": 1.0}}, "systematic_shift"),
    ({"pd_bias": {"output_floor": 1.2}}, "output_floor"),
    ({"pd_bias": {"mortgage_floor": -0.1}}, "mortgage_floor"),
    ({"pd_bias": {"output_floor": "applied"}}, "output_floor"),
    ({"pd_bias": {"output_floor_default": 1.5}}, "output_floor_default"),
    ({"pd_bias": {"requirement_view": "buffer"}}, "requirement_view"),
    ({"pd_bias": {"irb": {"confidence": 1.0}}}, "confidence"),
    ({"pd_bias": {"irb": {"pd_floor": 1.0}}}, "pd_floor"),
    ({"pd_bias": {"irb": {"scaling_factor": 0.0}}}, "scaling_factor"),
    ({"pd_bias": {"anchor": "data"}}, "anchor"),
    ({"pd_bias": {"limits": {"ccf": 1.5}}}, "ccf"),
])
def test_pd_bias_domains(child, override, match):
    """ADR-0052 pt 16 domain checks; capital responses only with the reference_data anchoring."""
    with pytest.raises(ConfigError, match=match):
        load_config(child(override))


def test_pd_bias_keys_required(tmp_path, base_dict):
    """A missing nullable key is an error, never a silent null (ADR-0030 pattern)."""
    import copy

    d = copy.deepcopy(base_dict)
    del d["pd_bias"]["output_floor"]
    with pytest.raises(ConfigError, match="output_floor"):
        load_config(_write(tmp_path, "base.yaml", d))


@pytest.mark.parametrize(("override", "match"), [
    ({"firesale": {"impact": -0.1}}, "impact"),
    ({"firesale": {"depth": 0.0}}, "depth"),
    ({"deposit_run": {"outflow_share": 1.5}}, "outflow_share"),
    ({"deposit_run": {"capital_threshold": "low"}}, "capital_threshold"),
    ({"failure": {"deadweight_cost_rate": 1.2}}, "deadweight_cost_rate"),
    ({"time": {"convergence_tol": -1e-9}}, "convergence_tol"),
    ({"ai_signal": {"reaction_threshold": 0.0}}, "reaction_threshold"),
    ({"ai_signal": {"noise_scale": -0.1}}, "noise_scale"),
    ({"ai_signal": {"lending_cut": 1.1}}, "lending_cut"),
    ({"ai_signal": {"securities_sale": -0.1}}, "securities_sale"),
    ({"public_signal": {"observable": "spreads"}}, "observable"),
    ({"deposit_run": {"signal_threshold": 0.0}}, "signal_threshold"),
    ({"deposit_run": {"on_public_signal": "yes"}}, "on_public_signal"),
])
def test_engine_parameter_domains(child, override, match):
    """ADR-0030 domain constraints (spec section 12)."""
    with pytest.raises(ConfigError, match=match):
        load_config(child(override))


_SEG = {"approval_share": 0.6, "macro_loading": 0.3, "default_threshold": 1.5, "lgd": 0.45,
        "macro_per_bp": 0.005, "macro_per_housing_drop": 5.0}  # test values


@pytest.mark.parametrize(("override", "match"), [
    ({"credit": {"theta": 1.0}}, "theta"),
    ({"credit": {"theta": -0.1}}, "theta"),
    ({"credit": {"beta_spread": -0.1}}, "beta_spread"),
    ({"credit": {"macro_sd": -1.0}}, "macro_sd"),
    ({"credit": {"loss_steps": 0}}, "loss_steps"),
    ({"credit": {"loss_steps": 13}}, "loss_steps"),
    ({"credit": {"mortgage": {"approval_share": 1.0}}}, "approval_share"),
    ({"credit": {"mortgage": {"macro_loading": 1.0}}}, "macro_loading"),
    ({"credit": {"corporate": {"lgd": 0.0}}}, "lgd"),
    ({"credit": {"corporate": {"macro_per_bp": -0.001}}}, "macro_per_bp"),
    ({"credit": {"mortgage": {"macro_per_housing_drop": -1.0}}}, "macro_per_housing_drop"),
    ({"credit": {"beta_spread": 0.2, "mortgage": {"macro_loading": 0.1}}}, "beta_spread"),
    ({"credit": {"beta_spread": 0.3, "corporate": {"macro_loading": 0.75}}}, "beta_spread"),
])
def test_credit_parameter_domains(child, override, match):
    """ADR-0032 pt 6 domain constraints (spec section 12)."""
    with pytest.raises(ConfigError, match=match):
        load_config(child(override))


def test_credit_segment_keys_are_required_and_nullable(tmp_path, base_dict):
    cfg = load_config(_write(tmp_path, "c.yaml", {**base_dict, "credit": {
        **base_dict["credit"], "mortgage": dict(_SEG), "corporate": {**_SEG, "lgd": None}}})).model
    assert cfg.credit.mortgage.lgd == 0.45 and cfg.credit.corporate.lgd is None
    bad = {**base_dict, "credit": {**base_dict["credit"], "mortgage": {k: v for k, v in _SEG.items()
                                                                       if k != "lgd"}}}
    with pytest.raises(ConfigError, match="missing required key"):
        load_config(_write(tmp_path, "d.yaml", bad))


@pytest.mark.parametrize(("section", "key"), [
    ("ai_signal", "reaction_threshold"), ("ai_signal", "noise_scale"), ("ai_signal", "lending_cut"),
    ("ai_signal", "securities_sale"), ("deposit_run", "signal_threshold"),
    ("deposit_run", "on_public_signal"), ("public_signal", "observable")])
def test_signal_keys_are_required(tmp_path, base_dict, section, key):
    """ADR-0035 pt 10 / ADR-0036: written, never omitted (null allowed for the numeric keys)."""
    bad = {**base_dict, section: {k: v for k, v in base_dict[section].items() if k != key}}
    with pytest.raises(ConfigError, match=f"missing required key.*{key}"):
        load_config(_write(tmp_path, "s.yaml", bad))


def test_signal_keys_resolve_as_bare_grid_names():
    assert resolve_key("lending_cut") == ("ai_signal", "lending_cut")
    assert resolve_key("observable") == ("public_signal", "observable")
    assert resolve_key("signal_threshold") == ("deposit_run", "signal_threshold")


def test_credit_segment_keys_need_dotted_grid_paths():
    assert resolve_key("theta") == ("credit", "theta")
    assert resolve_key("credit.mortgage.lgd") == ("credit", "mortgage", "lgd")
    with pytest.raises(ConfigError, match="ambiguous"):
        resolve_key("lgd")


def test_engine_parameters_accept_numbers_and_null(child):
    cfg = load_config(child({"firesale": {"impact": 0.5, "depth": 1000}, "deposit_run":
                             {"capital_threshold": 0.02, "outflow_share": 0.1},
                             "failure": {"deadweight_cost_rate": 0.05}})).model
    assert (cfg.firesale.impact, cfg.firesale.depth) == (0.5, 1000.0)
    assert cfg.deposit_run.outflow_share == 0.1 and cfg.failure.deadweight_cost_rate == 0.05


# --- extends and merging -----------------------------------------------------------------------


def test_pilot_extends_base_with_deep_merge():
    cfg = load_config(CONFIG_DIR / "pilot_grid.yaml")
    m = cfg.model
    assert m.network.draws == 20
    assert m.network.method == "ensemble"  # inherited sibling key kept (deep merge)
    assert m.seeds == 20
    assert m.shock.size_bp == 200  # inherited
    assert m.n_banks == 10  # the 2025 table (ADR-0045 pt 1, G73)
    assert m.channels.ai_signal is False and m.channels.housing is True  # sibling switches kept
    assert [p.name for p in cfg.chain] == ["base.yaml", "pilot_grid.yaml"]


def test_lists_are_replaced_not_merged(child):
    cfg = load_config(child({"outputs": ["L_sys"]}))
    assert cfg.model.outputs == ("L_sys",)


def test_multi_level_extends(tmp_path, child):
    child({"seeds": 5}, name="mid.yaml")
    leaf = _write(tmp_path, "leaf.yaml", {"extends": "mid.yaml", "network": {"draws": 2}})
    cfg = load_config(leaf)
    assert cfg.model.seeds == 5
    assert cfg.model.network.draws == 2
    assert cfg.model.network.method == "ensemble"
    assert [p.name for p in cfg.chain] == ["base.yaml", "mid.yaml", "leaf.yaml"]


def test_extends_cycle_rejected(tmp_path):
    _write(tmp_path, "a.yaml", {"extends": "b.yaml"})
    _write(tmp_path, "b.yaml", {"extends": "a.yaml"})
    with pytest.raises(ConfigError, match="cycle"):
        load_raw(tmp_path / "a.yaml")


def test_missing_parent_rejected(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_raw(_write(tmp_path, "a.yaml", {"extends": "nope.yaml"}))


def test_duplicate_yaml_key_rejected(tmp_path):
    with pytest.raises(ConfigError, match="duplicate"):
        load_raw(_write(tmp_path, "a.yaml", "seeds: 1\nseeds: 2\n"))


def test_non_mapping_file_rejected(tmp_path):
    with pytest.raises(ConfigError, match="mapping"):
        load_raw(_write(tmp_path, "a.yaml", "- 1\n- 2\n"))


# --- schema strictness -------------------------------------------------------------------------


def test_unknown_top_level_key_rejected(child):
    with pytest.raises(ConfigError, match="unknown key.*n_bank"):
        load_config(child({"n_bank": 3}))


def test_unknown_nested_key_rejected(child):
    with pytest.raises(ConfigError, match=r"credit.*unknown key.*rho"):
        load_config(child({"credit": {"rho": 0.5}}))


def test_missing_required_key_rejected(tmp_path, base_dict):
    del base_dict["seeds"]
    with pytest.raises(ConfigError, match="missing required key.*seeds"):
        load_config(_write(tmp_path, "base.yaml", base_dict))


def test_missing_nested_required_key_rejected(tmp_path, base_dict):
    del base_dict["channels"]["run"]
    with pytest.raises(ConfigError, match=r"channels.*missing required key.*run"):
        load_config(_write(tmp_path, "base.yaml", base_dict))


@pytest.mark.parametrize(
    "overrides, match",
    [
        ({"n_banks": True}, "n_banks.*int"),  # bool is not an int
        ({"n_banks": 2.5}, "n_banks.*int"),
        ({"n_banks": 0}, "n_banks"),
        ({"credit": {"rho_A": "0.5"}}, "rho_A.*number"),
        ({"credit": {"rho_A": 1.5}}, "rho_A"),
        ({"credit": {"rho_A": -0.1}}, "rho_A"),
        ({"adoption": {"alpha": 1.01}}, "alpha"),
        ({"adoption": {"assignment": "by_mood"}}, "assignment"),
        ({"shock": {"type": "meteor"}}, "shock.type"),
        ({"shock": {"housing_drop": 1.0}}, "housing_drop"),
        ({"network": {"draws": 0}}, "draws"),
        ({"network": {"marginals": "invented"}}, "marginals"),
        ({"network": {"intragroup": "invented"}}, "intragroup"),
        ({"network": {"marginals": "proportional"}}, "intragroup kept"),
        ({"network": {"marginals": "proportional", "intragroup": "kept"}}, None),
        ({"network": {"method": "acvp"}}, None),
        ({"outputs": ["L_sys", "L_sys"]}, "outputs.*duplicate"),
        ({"outputs": []}, "outputs.*empty"),
        ({"outputs": ["profit"]}, "outputs"),
        ({"channels": {"run": "yes"}}, "run.*bool"),
        ({"policy": "maybe"}, "policy"),
        ({"failure": {"solvency_threshold": -0.1}}, "solvency_threshold"),
        ({"failure": {"solvency_threshold": "regulatory_minimum"}}, None),
        ({"contagion": "debtrank"}, None),
    ],
)
def test_domain_and_type_checks(child, overrides, match):
    path = child(overrides)
    if match is None:
        load_config(path)
    else:
        with pytest.raises(ConfigError, match=match):
            load_config(path)


# --- accuracy_gain (spec section 2, ADR-0007) -------------------------------------------------


def test_accuracy_gain_defines_sigma_A():
    c = load_config(CONFIG_DIR / "base.yaml").model.credit
    assert c.gain == pytest.approx(0.3)
    assert c.sigma_A_resolved == pytest.approx(0.8 - 0.3)


def test_sigma_A_form_gives_same_gain(tmp_path, base_dict):
    del base_dict["credit"]["accuracy_gain"]
    base_dict["credit"].update({"sigma_H": 0.8, "sigma_A": 0.5})
    c = load_config(_write(tmp_path, "base.yaml", base_dict)).model.credit
    assert c.gain == pytest.approx(0.3)
    assert c.sigma_A_resolved == pytest.approx(0.5)


def test_all_three_sigma_keys_rejected(child):
    with pytest.raises(ConfigError, match="exactly one of"):
        load_config(child({"credit": {"sigma_A": 0.5}}))  # base already has accuracy_gain


def test_neither_sigma_A_nor_gain_rejected(tmp_path, base_dict):
    del base_dict["credit"]["accuracy_gain"]
    with pytest.raises(ConfigError, match="exactly one of"):
        load_config(_write(tmp_path, "base.yaml", base_dict))


@pytest.mark.parametrize("gain", [-0.1, 0.8, 0.9])
def test_gain_out_of_range_rejected(child, gain):
    with pytest.raises(ConfigError, match="accuracy_gain"):
        load_config(child({"credit": {"accuracy_gain": gain}}))


def test_sigma_A_above_sigma_H_rejected(tmp_path, base_dict):
    del base_dict["credit"]["accuracy_gain"]
    base_dict["credit"].update({"sigma_H": 0.5, "sigma_A": 0.6})
    with pytest.raises(ConfigError, match="sigma_A"):
        load_config(_write(tmp_path, "base.yaml", base_dict))


# --- grid key resolution and expansion -------------------------------------------------------


def test_bare_keys_resolve_to_unique_nested_fields():
    assert resolve_key("rho_A") == ("credit", "rho_A")
    assert resolve_key("alpha") == ("adoption", "alpha")
    assert resolve_key("accuracy_gain") == ("credit", "accuracy_gain")
    assert resolve_key("seeds") == ("seeds",)
    assert resolve_key("shock.type") == ("shock", "type")


@pytest.mark.parametrize("key", ["rho", "shock.kind", "credit", "firesale", "credit.rho_A.x", ""])
def test_bad_grid_keys_rejected(key):
    with pytest.raises(ConfigError):
        resolve_key(key)


def test_ambiguous_bare_key_rejected():
    @dataclass(frozen=True)
    class A:
        x: int

    @dataclass(frozen=True)
    class B:
        x: int

    @dataclass(frozen=True)
    class Root:
        a: A
        b: B

    with pytest.raises(ConfigError, match="ambiguous"):
        resolve_key("x", Root)
    assert resolve_key("a.x", Root) == ("a", "x")


def test_pilot_grid_expansion():
    cfg = load_config(CONFIG_DIR / "pilot_grid.yaml")
    cells = expand_grid(cfg)
    assert len(cells) == 2 * 4 * 2 * 3 * 5 * 3  # gain shock theta spread rho alpha (ADR-0045)
    assert [c.index for c in cells] == list(range(len(cells)))
    first, last = cells[0], cells[-1]
    assert first.params == {"accuracy_gain": 0.1, "shock.type": "rate", "theta": 0.0, "beta_spread": 0.0,
                            "rho_A": 0.0, "alpha": 0.0}
    assert first.config.credit.rho_A == 0.0
    assert first.config.adoption.alpha == 0.0
    assert first.config.credit.gain == pytest.approx(0.1)
    assert first.config.shock.type == "rate"
    # last key varies fastest
    assert cells[1].params["alpha"] == 0.5 and cells[1].params["rho_A"] == 0.0
    assert last.config.credit.rho_A == 1.0
    assert last.config.adoption.alpha == 1.0
    assert last.config.shock.type == "combined"
    assert last.config.credit.theta == 0.2 and last.config.credit.beta_spread == 0.2
    # grid overrides the base scalar, untouched fields stay
    assert all(c.config.network.draws == 20 for c in cells)
    assert len({c.cell_id for c in cells}) == len(cells)


def test_rq2_grid_size():
    cfg = load_config(CONFIG_DIR / "rq2_confirmatory.yaml")
    cells = expand_grid(cfg)
    assert len(cells) == 11 * 11 * 5 * 4 * 2  # theta {0, 0.2} added (ADR-0048 pt 4, G110)
    assert cfg.grid["theta"] == (0.0, 0.2) and "beta_spread" not in cfg.grid  # beta_spread not crossed


def test_rq2_primary_variants_and_no_experiment_section_before_the_freeze():
    """ADR-0048 pts 1-4 / ADR-0050 pt 9: primary cells 1,000 seeds at theta 0.2 with the base technology and
    every alpha of the grid; beta_spread {0, 0.2} as a sensitivity; the experiment section waits for the
    freeze."""
    from financeos.config.experiment import expand_variant

    cfg = load_config(CONFIG_DIR / "rq2_confirmatory.yaml")
    assert cfg.settings is None and "experiment" not in cfg.raw
    names = [v.name for v in cfg.variants]
    assert "primary_base_tier" in names and "sensitivity_beta_spread_base_tier" in names
    for v in cfg.variants:
        cells = expand_variant(cfg, v)
        assert v.config.seeds == 1000
        assert {c.config.credit.theta for c in cells} == {0.2}
        assert {(c.config.credit.gain, c.config.credit.rho_A) for c in cells} == {(0.3, 0.8)}
        assert tuple(v.sweep["alpha"]) == cfg.grid["alpha"]
        spreads = {c.config.credit.beta_spread for c in cells}
        assert spreads == ({0.0, 0.2} if v.name.startswith("sensitivity_beta_spread") else {0.1})
        shocks = {c.config.shock.type for c in cells}
        assert shocks <= {"rate", "housing", "combined"}


def test_expansion_is_deterministic():
    a = expand_grid(load_config(CONFIG_DIR / "pilot_grid.yaml"))
    b = expand_grid(load_config(CONFIG_DIR / "pilot_grid.yaml"))
    assert [c.cell_id for c in a] == [c.cell_id for c in b]
    assert [c.config for c in a] == [c.config for c in b]


def test_no_grid_gives_single_base_cell():
    cfg = load_config(CONFIG_DIR / "base.yaml")
    cells = expand_grid(cfg)
    assert len(cells) == 1
    assert cells[0].params == {}
    assert cells[0].config == cfg.model


@pytest.mark.parametrize(
    "grid, match",
    [
        ({"rho_A": []}, "empty"),
        ({"rho_A": 0.5}, "list"),
        ({"rho_A": [[0.1]]}, "scalar"),
        ({"rho_A": [0.5, 1.5]}, "rho_A"),  # invalid value inside a cell
        ({"rho": [0.5]}, "rho"),  # typo
        ({"rho_A": [0.1, 0.1]}, "duplicate"),
        ({"rho_A": [0.1], "credit.rho_A": [0.2]}, "same parameter"),
        ({"sigma_A": [0.5]}, "exactly one of"),  # base gives accuracy_gain
    ],
)
def test_bad_grids_rejected(child, grid, match):
    with pytest.raises(ConfigError, match=match):
        load_config(child({"grid": grid}))


# --- experiment sections ------------------------------------------------------------------------


def test_robustness_variants():
    cfg = load_config(CONFIG_DIR / "robustness.yaml")
    names = [v.name for v in cfg.variants]
    assert len(names) == len(set(names))
    by_name = {v.name: v for v in cfg.variants}
    assert by_name["debtrank_contagion"].config.contagion == "debtrank"
    assert by_name["debtrank_contagion"].config.network.method == "ensemble"
    assert by_name["horizon_T24"].config.time.steps == 24
    # ADR-0018 / ADR-0020 network rows: one dimension changed at a time
    assert by_name["debtrank_contagion"].config.network.marginals == "creditor_exact"
    assert by_name["network_acvp_only"].config.network.method == "acvp"
    assert by_name["network_marginals_debtor_exact"].config.network.marginals == "debtor_exact"
    assert by_name["network_marginals_debtor_exact"].config.network.method == "ensemble"
    assert by_name["network_marginals_proportional"].config.network.marginals == "proportional"
    # ADR-0022 point 4 rows; main = parent_removed
    assert by_name["debtrank_contagion"].config.network.intragroup == "parent_removed"
    assert by_name["network_intragroup_kept"].config.network.intragroup == "kept"
    assert "network_intragroup_group_removed" not in by_name  # row (b) dropped (ADR-0022 amendment, G61)
    assert by_name["network_intragroup_kept"].config.network.marginals == "creditor_exact"
    assert by_name["zero_equity_failure_threshold"].config.failure.solvency_threshold == 0.0  # ADR-0051 pt 1
    sweep = expand_variant(cfg, by_name["shock_size_sweep"])
    assert len(sweep) == 9
    assert {c.config.shock.size_bp for c in sweep} == {100, 200, 300}
    assert {c.config.shock.housing_drop for c in sweep} == {0.10, 0.15, 0.25}
    assert len(expand_variant(cfg, by_name["horizon_T24"])) == 1


@pytest.mark.parametrize(
    "variants, match",
    [
        ([{"contagion": "debtrank"}], "name"),
        ([{"name": "x", "contagon": "debtrank"}], "contagon"),
        ([{"name": "x", "time": {"steps": 0}}], "steps"),
        ([{"name": "x"}, {"name": "x"}], "duplicate"),
        ([{"name": "x", "sweep": {"rho_A": [2.0]}}], "rho_A"),
    ],
)
def test_bad_variants_rejected(child, variants, match):
    with pytest.raises(ConfigError, match=match):
        load_config(child({"variants": variants}))


def test_policies_typed_by_name():
    cfg = load_config(CONFIG_DIR / "policies.yaml")
    assert [p.name for p in cfg.policies] == [
        "adoption_cap",
        "fallback_model",
        "reference_portfolio",
        "concentration_addon",
        "human_override",
    ]
    assert cfg.policies[0].max_provider_share == 0.4  # type: ignore[union-attr]
    assert cfg.report_costs == ("accuracy_loss", "credit_supply_change")


@pytest.mark.parametrize(
    "policies, match",
    [
        ([{"name": "ban_ai"}], "ban_ai"),
        ([{"name": "adoption_cap"}], "max_provider_share"),
        ([{"name": "adoption_cap", "max_provider_share": 1.4}], "max_provider_share"),
        ([{"name": "human_override", "share": 0.2, "extra": 1}], "extra"),
        ([{"name": "reference_portfolio", "detection_lag_steps": 1.5}], "int"),
    ],
)
def test_bad_policies_rejected(child, policies, match):
    with pytest.raises(ConfigError, match=match):
        load_config(child({"policies": policies}))


def test_model_policy_can_be_a_policy_mapping(child):
    cfg = load_config(child({"policy": {"name": "human_override", "share": 0.3}}))
    assert cfg.model.policy != "none"
    assert cfg.model.policy.name == "human_override"  # type: ignore[union-attr]


def test_ablation_section():
    cfg = load_config(CONFIG_DIR / "ablations.yaml")
    assert cfg.channels_to_ablate == ("ai_correlation", "housing", "firesale", "clearing", "run")
    assert cfg.cells == ()


def test_ablation_cells_validated(child):
    ok = load_config(child({"cells": [{"rho_A": 0.5, "alpha": 1.0}]}))
    assert ok.cells[0].config.credit.rho_A == 0.5
    with pytest.raises(ConfigError, match="rho_A"):
        load_config(child({"cells": [{"rho_A": 3.0}]}))
    with pytest.raises(ConfigError, match="ai_corr"):
        load_config(child({"channels_to_ablate": ["ai_corr"]}))


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_numbers_rejected(bad: float) -> None:
    from financeos.config.schema import build

    with pytest.raises(ConfigError, match="finite"):
        build(float, bad, "credit.sigma_H")
