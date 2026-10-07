"""Experiment CLI (ADR-0045, ADR-0047): config section, seed registry, execution, outputs, size check.

Small random states with TEST VALUES (tests/engine_helpers.py); nothing here is a result."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from engine_helpers import ai_config, random_state
from financeos.config import ConfigError, load_config
from financeos.config.experiment import expand_grid
from financeos.experiments import pilot as P
from financeos.experiments import runner as X
from financeos.experiments import size as S
from financeos.experiments.registry import (
    SeedBlock,
    SeedRegistryError,
    check_seeds,
    load_registry,
    pilot_seeds,
)
from financeos.metrics.inference import p2_decision

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "experiments" / "configs"
EXPERIMENT = {
    "run_id": "test_run",
    "role": "pilot",
    "label": "main",
    "seed_start": 1000000,
    "network_seed": 7,
    "bootstrap": {"resamples": 49, "seed": 3},
    "mc_applicants": {"m": 500, "seed": 5},
    "unsourced": [],
}


def _plain(x):
    return json.loads(json.dumps(x))


def _config(tmp_path: Path, state, *, grid: dict, experiment: dict | None = None, seeds: int = 4, **kw):
    model = ai_config(state, network={"method": "ensemble", "draws": 2}, theta=0.2, **kw)
    d = _plain(dataclasses.asdict(model))
    d["seeds"] = seeds
    d["grid"] = grid
    d["experiment"] = {**EXPERIMENT, **(experiment or {})}
    p = tmp_path / "cfg.yaml"
    p.write_text(yaml.safe_dump(d, sort_keys=False))
    return load_config(p)


@pytest.fixture(scope="module")
def small():
    return random_state(11, 5, density=1.0)


# --- config and registry -----------------------------------------------------------------------------------


def test_pilot_configs_load_with_experiment_section():
    main = load_config(CONFIGS / "pilot_grid.yaml")
    ai = load_config(CONFIGS / "pilot_ai_unsourced.yaml")
    assert main.model.n_banks == 10 and not main.model.channels.ai_signal and main.model.channels.housing
    assert main.model.network.draws == 20 and main.model.seeds == 20
    assert len(expand_grid(main)) == 2 * 4 * 2 * 3 * 5 * 3
    assert set(main.grid["theta"]) == {0.0, 0.2} and set(main.grid["beta_spread"]) == {0.0, 0.1, 0.2}
    assert main.settings is not None and main.settings.role == "pilot" and main.settings.unsourced == ()
    assert ai.settings is not None and ai.settings.unsourced == ("ai_signal.reaction_threshold",)
    assert ai.model.channels.ai_signal and len(expand_grid(ai)) == 2 * 4 * 2 * 1 * 3 * 3 * 3
    # the unsourced variant shares the pilot seeds and band (paired cells)
    assert ai.settings.seed_start == main.settings.seed_start
    assert ai.settings.network_seed == main.settings.network_seed
    # every pilot value of rho_A and gain is a confirmatory grid value (a pilot cell can become primary)
    rq2 = load_config(CONFIGS / "rq2_confirmatory.yaml")
    for k in ("rho_A", "accuracy_gain", "alpha"):
        assert set(main.grid[k]) <= set(rq2.grid[k])


def test_pilot_values_come_from_base():
    """No new number: every non-grid model value of the pilot equals base.yaml except n_banks, seeds and
    the AI switch (ADR-0045 pt 1)."""
    base = load_config(CONFIGS / "base.yaml").model
    pilot = load_config(CONFIGS / "pilot_grid.yaml").model
    diff = {f.name for f in dataclasses.fields(base) if getattr(base, f.name) != getattr(pilot, f.name)}
    assert diff == {"n_banks", "channels", "seeds"}  # network: base already has 20 draws
    assert dataclasses.replace(pilot.channels, ai_signal=True) == base.channels


def test_experiment_section_is_strict(tmp_path, small):
    with pytest.raises(ConfigError, match="missing required"):
        _config(tmp_path, small, grid={"alpha": [0.0, 1.0]}, experiment={"bootstrap": {"resamples": 9}})
    with pytest.raises(ConfigError, match="unknown parameter"):
        _config(tmp_path, small, grid={"alpha": [0.0, 1.0]}, experiment={"unsourced": ["nope"]})
    with pytest.raises(ConfigError, match="role"):
        _config(tmp_path, small, grid={"alpha": [0.0, 1.0]}, experiment={"role": "final"})
    with pytest.raises(ConfigError, match="run_id"):
        _config(tmp_path, small, grid={"alpha": [0.0, 1.0]}, experiment={"run_id": "../x"})


def test_seed_registry_rules():
    blocks = (SeedBlock("p", "pilot", 100, 10), SeedBlock("s", "size_check", 500, 5))
    check_seeds("pilot", range(100, 110), blocks)
    with pytest.raises(SeedRegistryError, match="not inside"):
        check_seeds("pilot", range(100, 111), blocks)
    with pytest.raises(SeedRegistryError, match="not inside"):
        check_seeds("exploratory", range(100, 105), blocks)
    check_seeds("confirmatory", range(0, 100), blocks)
    with pytest.raises(SeedRegistryError, match="overlap"):
        check_seeds("confirmatory", [3, 504], blocks)
    assert pilot_seeds(blocks) == (*range(100, 110), *range(500, 505))


def test_repo_registry_covers_the_pilot_and_is_disjoint_from_seed_zero():
    blocks = load_registry()
    for name in ("pilot_grid.yaml", "pilot_ai_unsourced.yaml"):
        cfg = load_config(CONFIGS / name)
        assert cfg.settings is not None
        check_seeds(cfg.settings.role, cfg.settings.seeds(cfg.model.seeds), blocks)
    # a confirmatory seed list 0..199 (rq2 has 200 seeds) touches no registered seed
    check_seeds("confirmatory", range(200), blocks)


def test_bootstrap_seed_outside_every_run_seed_block():
    """G129 (ADR-0061 pt 5): pd_pilot_v2's run seeds are registered and its bootstrap seed lies in no block;
    pd_pilot_v1's bootstrap seed (= its first run seed) would be refused now (archived run unchanged)."""
    from financeos.experiments.registry import check_bootstrap_seed

    blocks = load_registry()
    v2 = load_config(CONFIGS / "pd_pilot_v2.yaml")
    assert v2.settings is not None
    check_seeds(v2.settings.role, v2.settings.seeds(100), blocks)
    check_bootstrap_seed(v2.settings.bootstrap.seed, blocks)
    v1 = load_config(CONFIGS / "pd_pilot_v1.yaml")
    assert v1.settings is not None
    with pytest.raises(SeedRegistryError, match="G129"):
        check_bootstrap_seed(v1.settings.bootstrap.seed, blocks)


# --- execution ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def executed(small, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("exp")
    cfg = _config(tmp, small, grid={"rho_A": [0.0, 0.9], "alpha": [0.0, 0.5, 1.0]})
    one = X.execute(cfg, small, data_hashes={"bank_table": "t"}, workers=1)
    two = X.execute(cfg, small, data_hashes={"bank_table": "t"}, workers=2)
    return cfg, one, two


def test_worker_count_does_not_change_results(executed):
    cfg, one, two = executed
    assert [c.index for c in one.cells] == list(range(6)) == [c.index for c in two.cells]
    for a, b in zip(one.cells, two.cells, strict=True):
        assert a.runs.values.keys() == b.runs.values.keys()
        for k in a.runs.values:
            assert np.array_equal(a.runs.values[k], b.runs.values[k]), k
        assert a.rows == b.rows or pd.DataFrame(a.rows).equals(pd.DataFrame(b.rows))
        assert a.runs.network_digests == b.runs.network_digests


def test_cells_share_one_band_and_seeds(executed):
    cfg, one, _ = executed
    first = one.cells[0].runs
    assert first.seeds == cfg.settings.seeds(4) == (1000000, 1000001, 1000002, 1000003)
    assert first.networks[:3] == ("maxent", "acvp", "greedy") and len(first.networks) == 5
    for c in one.cells:
        assert c.runs.seeds == first.seeds and c.runs.network_digests == first.network_digests
        assert c.runs.state_digest == first.state_digest
    # recorded indices: ABRI for every window 1..T (G102), MC per segment, PC
    keys = set(first.values)
    assert {f"ABRI_w{w}" for w in range(1, cfg.model.time.steps + 1)} <= keys
    assert {"PC", "MC_mortgage", "MC_corporate"} <= keys


def test_mc_is_network_independent_and_matches_direct_computation(executed, small):
    from financeos.credit.decisions import CreditShock
    from financeos.engine.run import band_for_config, run
    from financeos.metrics.indices import ApplicantSet, mc_from_realization

    cfg, one, _ = executed
    c = one.cells[-1]
    mc = c.runs.values["MC_mortgage"]
    assert np.all(mc == mc[:, :1])  # same value on every network of a seed
    st = cfg.settings
    nets = band_for_config(c.runs and expand_grid(cfg)[c.index].config, small, st.network_seed)
    conf = expand_grid(cfg)[c.index].config
    sh = CreditShock.from_config(conf)
    r = run(conf, small, nets["maxent"], sh, c.runs.seeds[1])
    app = ApplicantSet.draw(st.mc_applicants.m, small.n, conf.credit.providers, seed=st.mc_applicants.seed)
    want = mc_from_realization(sh.realization, sh.params, app, r.is_bank)["mortgage"].value
    assert mc[1, 0] == want


def test_one_band_is_required(tmp_path, small):
    cfg = _config(tmp_path, small, grid={"network.draws": [1, 2]})
    with pytest.raises(X.ExperimentError, match="network section"):
        X.execute(cfg, small, data_hashes={}, workers=1)


def test_tables_contrasts_and_no_node_labels(executed, small):
    cfg, one, _ = executed
    st = cfg.settings
    labelled = small.replace(labels=tuple(f"zzlabel{i}" for i in range(small.n)))
    out = X.execute(cfg, labelled, data_hashes={}, workers=1, cells=expand_grid(cfg)[:2])
    text = "".join(
        df.to_csv() for df in (X.cells_table(out, st), X.summary_table(out, st), X.per_network_table(out, st))
    )
    assert "zzlabel" not in text  # G52 / Hard Rule 6
    summ = X.summary_table(one, st)
    assert {"min", "argmin", "max", "argmax", "ci_low_network", "ci_high_network"} <= set(summ.columns)
    assert set(summ["argmax"].dropna()) <= set(one.networks) | {""}
    con = X.contrasts_table(one, st)
    # rho_A = 0.9 cells vs rho_A = 0 at the same alpha; alpha = 0 -> rho_A irrelevant -> exactly 0 (ADR-0007)
    assert len(con) == 3 * 2
    alpha0 = con[(con["reference_index"] == 0) & (con["outcome"] == "L_sys")]
    assert (alpha0["min"] == 0).all() and (alpha0["max"] == 0).all()


def test_pilot_p2_table_and_candidate_rule(executed):
    cfg, one, _ = executed
    rows, groups = P.p2_pilot(one, seed=1, resamples=99)
    assert len(groups) == 2 and len(rows) == 2 * 5
    assert (rows["status"] == P.PILOT_LABEL).all()
    assert set(groups["n_draws"]) == {2}
    # the confirmatory rule refuses the pilot seeds
    by_alpha = {float(c.params["alpha"]): c.runs for c in one.cells if c.params["rho_A"] == 0.9}
    with pytest.raises(ValueError, match="pilot seeds"):
        p2_decision({"c": by_alpha}, pilot_seeds=one.seeds, seed=0, resamples=9)


def test_candidate_rule_ties_go_against_p2():
    g = pd.DataFrame(
        [
            {
                "shock.type": "rate",
                "accuracy_gain": 0.3,
                "rho_A": 1.0,
                "theta": 0.2,
                "beta_spread": 0.1,
                "median_gap_draws": 5.0,
            },
            {
                "shock.type": "rate",
                "accuracy_gain": 0.1,
                "rho_A": 0.5,
                "theta": 0.2,
                "beta_spread": 0.1,
                "median_gap_draws": 5.0,
            },
            {
                "shock.type": "rate",
                "accuracy_gain": 0.1,
                "rho_A": 1.0,
                "theta": 0.2,
                "beta_spread": 0.2,
                "median_gap_draws": 9.0,
            },  # other spread: not ranked
            {
                "shock.type": "rate",
                "accuracy_gain": 0.3,
                "rho_A": 0.8,
                "theta": 0.2,
                "beta_spread": 0.1,
                "median_gap_draws": -1.0,
            },
            {
                "shock.type": "rate",
                "accuracy_gain": 0.1,
                "rho_A": 1.0,
                "theta": 0.0,
                "beta_spread": 0.1,
                "median_gap_draws": 9.0,
            },  # theta 0: not ranked
        ]
    )
    c = P.candidates(g)
    b = c["B (pilot-ranked)"]
    assert len(b) == 1 and b.iloc[0]["rho_A"] == 0.5
    a = c["A (outcome-blind)"]
    assert len(a) == 1 and a.iloc[0]["rho_A"] == 0.8


def test_manifest_records_settings(executed, tmp_path):
    cfg, one, _ = executed
    f = tmp_path / "x.csv"
    X.cells_table(one, cfg.settings).to_csv(f)
    m = X.manifest(
        cfg,
        one,
        state_digest="s",
        data_hashes={"bank_table": "t"},
        files={"x.csv": f},
        command="cmd",
        started="now",
    )
    assert m["seeds"] == list(one.seeds) and m["network_seed"] == 7
    assert m["bootstrap"] == {"resamples": 49, "seed": 3} and m["mc_applicants"] == {"m": 500, "seed": 5}
    assert m["abri_windows"] == list(range(1, cfg.model.time.steps + 1))
    assert m["files"]["x.csv"]["sha256"] and m["machine"]["workers"] == 1 and m["data"] == {"bank_table": "t"}
    assert m["runtime"]["wall_seconds"] > 0 and len(m["networks"]) == 5
    json.dumps(m, default=str)


# --- size check (ADR-0047) ---------------------------------------------------------------------------------


def test_neutral_null_is_checked(small):
    cfg = ai_config(small, accuracy_gain=0.0, rho_A=0.0, theta=0.2, alpha=1.0)
    from financeos.engine.run import band_for_config

    x = band_for_config(cfg, small, 0)["maxent"]
    S.check_neutral(cfg, small, x, [1, 2], (0.0, 0.5, 1.0))
    bad = ai_config(small, accuracy_gain=0.3, rho_A=0.0, theta=0.2, alpha=1.0)
    with pytest.raises(S.SizeCheckError):
        S.check_neutral(bad, small, x, [1], (0.0, 1.0))


def test_size_machinery_on_a_synthetic_null_and_a_planted_gap():
    rng = np.random.default_rng(0)
    pool = {"c1": rng.exponential(1.0, (600, 4)), "c2": rng.exponential(1.0, (600, 4))}
    names = ("maxent", "draw_000", "draw_001", "draw_002")
    null = S.Setting("null", 40, (0.0, 0.5, 1.0), 60)
    a = S.run_setting(null, pool, names, seed=1, resamples=199, workers=1)
    b = S.run_setting(null, pool, names, seed=1, resamples=199, workers=2)
    pd.testing.assert_frame_equal(a, b)  # worker count irrelevant
    r = S.rates(a)
    assert set(r["cell"]) == {"c1", "c2", "c1+c2"}
    one = r[r["cell"] == "c1"].iloc[0]
    assert 0.0 <= one["rejection_rate_per_network"] <= 0.2  # 60 replications: loose bound, not a size claim
    strong = S.Setting("planted", 40, (0.0, 0.5, 1.0), 30, planted=2.0, networks=("maxent",))
    p = S.run_setting(strong, {"c1": pool["c1"]}, names, seed=2, resamples=199, workers=1)
    assert S.rates(p).iloc[0]["rejection_rate_per_network"] > 0.9


def test_archive_copies_outputs_and_refuses_raw_and_big_files(tmp_path, monkeypatch):
    from financeos.experiments import __main__ as cli

    run = tmp_path / "results" / "r1"
    (run / "figures").mkdir(parents=True)
    (run / "manifest.json").write_text("{}")
    (run / "figures" / "f.png").write_bytes(b"x")
    (run / "runs.npz").write_bytes(b"raw")
    monkeypatch.setattr(cli, "ARCHIVE_DIR", tmp_path / "docs")
    assert cli.main(["archive", str(run)]) == 0
    got = sorted(str(p.relative_to(tmp_path / "docs")) for p in (tmp_path / "docs").rglob("*") if p.is_file())
    assert got == ["r1/figures/f.png", "r1/manifest.json"]
    monkeypatch.setattr(cli, "ARCHIVE_MAX_BYTES", 0)
    assert cli.main(["archive", str(run)]) == 2


def _hand_cell(f_n):
    from financeos.metrics.outcomes import CellRuns

    n = len(f_n)
    f = np.asarray(f_n, float)[:, None]
    vals = {"L_sys": np.arange(n, dtype=float)[:, None] + 1.0, "F_n": f, "F_a": 0.04 * (f > 0),
            "dCredit": np.zeros((n, 1)), "LiqShort": np.zeros((n, 1)), "any_failure": (f > 0) * 1.0,
            "TTF": np.where(f > 0, 1.0, np.inf), "L_deadweight": 6.0 * (f > 0), "mtm_loss": np.ones((n, 1)),
            "direct_credit_loss": np.ones((n, 1)), "HPI": np.ones((n, 1))}
    return CellRuns(seeds=tuple(range(n)), networks=("draw_000",), values=vals, system_assets=1e3)


@pytest.mark.parametrize("f_n, hidden", [([0, 1, 0, 0], True), ([0, 2, 2, 0], True), ([0, 0, 0, 0], False),
                                         ([3, 4, 3, 5], False)])
def test_g52_suppression_of_reidentifying_outcomes(f_n, hidden):
    rows, _ = X.summarize(_hand_cell(f_n), resamples=19, seed=0, steps=1)
    by = {(r["outcome"], r["statistic"]): r for r in rows}
    for o in X.SUPPRESSED:
        r = by[(o, "mean")]
        assert (np.isnan(r["min"]) and r["argmin"] == "" and "G52" in r["undefined"]) == hidden, o
    assert not np.isnan(by[("L_sys", "mean")]["min"]) and not np.isnan(by[("F_n", "mean")]["min"])


def test_size_verdict_applies_the_level_plus_two_se_bound():
    r = pd.DataFrame([
        {"setting": "a", "cell": "rate", "rejection_rate_per_network": 0.06, "mc_se_if_independent": 0.007},
        {"setting": "a", "cell": "combined", "rejection_rate_per_network": 0.066,
         "mc_se_if_independent": 0.007},
        {"setting": "a", "cell": "rate+combined", "rejection_rate_per_network": np.nan,
         "mc_se_if_independent": np.nan},
    ])
    v = S.size_verdict(r)
    assert v["cell"].tolist() == ["rate", "combined"]  # the Holm-family row has no per-network rate
    assert v["bound_level_plus_2se"].tolist() == pytest.approx([0.064, 0.064])
    assert v["within_bound"].tolist() == [True, False]


def test_size_machinery_uses_the_preregistered_test():
    """run_setting's p-values are `metrics.inference.p2_test` on the drawn seeds (no G99 proposal left)."""
    from financeos.metrics.inference import p2_test

    rng = np.random.default_rng(5)
    pool = {"c1": rng.exponential(1.0, (100, 1))}
    s = S.Setting("x", 8, (0.0, 1.0), 2)
    p = S.run_setting(s, pool, ("draw_000",), seed=9, resamples=49, workers=1)
    for rep in range(2):
        r = np.random.default_rng(np.random.SeedSequence(9, spawn_key=(rep,)))
        idx = r.choice(100, size=16, replace=False).reshape(2, 8)
        losses = {a: pool["c1"][idx[i], 0] for i, a in enumerate((0.0, 1.0))}
        b = np.random.default_rng(np.random.SeedSequence(9, spawn_key=(rep, 0, 0, 1)))
        want = p2_test(losses, kappa=0.0, resamples=49, rng=b).p_value
        assert p[p["rep"] == rep]["p_value"].item() == want


def test_size_settings_keep_the_v1_shapes_and_add_the_primary_seed_count():
    from financeos.experiments import __main__ as cli

    rq2 = tuple(float(a) for a in load_config(CONFIGS / "rq2_confirmatory.yaml").grid["alpha"])
    st = cli.size_settings(rq2, (0.0, 0.5, 1.0), 1000)
    assert [(x.n_seeds, len(x.alphas), x.replications) for x in st] == [(200, 11, 1000), (20, 3, 1000),
                                                                       (1000, 3, 1000)]
    assert cli.SIZE_BLOCK == "g99_size_v1" and cli.SIZE_RESAMPLES == 9999  # same pool, pre-registered B
    assert all(x.n_seeds * len(x.alphas) <= 4000 for x in st)  # disjoint seeds per alpha fit in the pool


def test_extrapolation_covers_the_grid_and_every_rq2_variant():
    from financeos.experiments import __main__ as cli
    from financeos.experiments import runtime as T

    targets = cli.rq2_targets()
    cfg = load_config(CONFIGS / "rq2_confirmatory.yaml")
    assert [t.variant for t in targets] == [None, *(v.name for v in cfg.variants)]
    base = next(t for t in targets if t.variant == "primary_base_tier")
    runs = T.target_runs(base)
    assert runs == {s: 11 * 1000 * 23 for s in ("rate", "housing", "combined")}
    assert sum(T.target_runs(targets[0]).values()) == 11 * 11 * 5 * 4 * 2 * 200 * 23
