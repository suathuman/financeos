"""ADR-0038: the derived values in base.yaml / assumptions.yml equal what scripts/calibrate_parameters.py
computes from the sourced inputs (docs/PARAMETER_SOURCES.md), so the configs cannot drift from the mapping."""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import pytest

from financeos.config import load_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def calib():
    path = ROOT / "scripts" / "calibrate_parameters.py"
    spec = importlib.util.spec_from_file_location("calibrate_parameters", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_base_values_equal_the_mapping(calib):
    cfg = load_config(ROOT / "experiments/configs/base.yaml").model
    # the calibration is made at the base cell: its constants must be the base.yaml values
    assert (cfg.credit.sigma_H, cfg.credit.theta, cfg.credit.beta_spread) == (
        calib.SIGMA_H, calib.THETA, calib.BETA_SPREAD)
    assert (cfg.shock.size_bp, cfg.shock.housing_drop) == (calib.SIZE_BP, calib.HOUSING_DROP)
    got = calib.calibrate()
    m, c = cfg.credit.mortgage, cfg.credit.corporate
    pairs = {
        "mortgage.macro_loading": m.macro_loading, "corporate.macro_loading": c.macro_loading,
        "mortgage.default_threshold": m.default_threshold, "corporate.default_threshold": c.default_threshold,
        "macro_per_bp": m.macro_per_bp, "macro_per_housing_drop": m.macro_per_housing_drop,
        "deposit_run.outflow_share": cfg.deposit_run.outflow_share, "firesale.depth": cfg.firesale.depth,
        "shock.funding_drop": cfg.shock.funding_drop,
    }
    for key, value in pairs.items():
        assert value == pytest.approx(got[key], rel=1e-9), key
    assert (c.macro_per_bp, c.macro_per_housing_drop) == (m.macro_per_bp, m.macro_per_housing_drop)
    assert m.approval_share == c.approval_share == calib.APPROVAL_SHARE
    assert (m.lgd, c.lgd) == (0.21, 0.309)  # ZKB CR6 30.06.2025


def test_mapping_rules(calib):
    # beta = 2R (Var of the default index = 2, spec 2.1); Basel corporate R at PD 1% lies in [0.12, 0.24]
    assert 0.12 < calib.corporate_r(0.01) < 0.24
    assert calib.corporate_r(0.0) == pytest.approx(0.24) and calib.corporate_r(1.0) == pytest.approx(0.12)
    # combined scenario = IRB 99.9% factor quantile (BCBS 2005 section 5.1)
    got = calib.calibrate()
    total = calib.SIZE_BP * got["macro_per_bp"] + calib.HOUSING_DROP * got["macro_per_housing_drop"]
    assert total == pytest.approx(3.090232306, rel=1e-9)
    # fire-sale depth: selling all holdings halves the price (Cifuentes, Ferrucci & Shin 2005)
    assert math.exp(-got["system_holdings_chf_mn"] / got["firesale.depth"]) == pytest.approx(0.5)
    # weekly outflow compounds to the 30-day LiqO rate
    assert 1 - (1 - got["deposit_run.outflow_share"]) ** (30 / 7) == pytest.approx(calib.RUNOFF_30D)
    # funding shock: one weekly step of the CS October 2022 outflow compounds back to 92 / 370 (ADR-0044)
    weeks = calib.OCT_DAYS / 7
    assert 1 - (1 - got["shock.funding_drop"]) ** weeks == pytest.approx(92 / 370)


def test_threshold_reproduces_the_reported_pd(calib):
    for pd, beta in ((calib.PD_MORTGAGE, 2 * calib.R_MORTGAGE), (calib.PD_CORPORATE, 0.3855673583)):
        d = calib.threshold(pd, beta, calib.APPROVAL_SHARE)
        assert calib.ttc_pd_of_approved(d, beta, calib.APPROVAL_SHARE) == pytest.approx(pd, rel=1e-8)
        # screening: the approved pool is safer than the population (Phi(-d / sqrt 2))
        assert pd < 0.5 * math.erfc(d / 2.0)


def test_housing_and_signal_values_equal_the_mapping(calib):
    """ADR-0039: housing and AI-signal base values; tau_AI stays null (G83)."""
    from financeos.credit.housing import collateral_shortfall

    cfg = load_config(ROOT / "experiments/configs/base.yaml").model
    got = calib.housing_and_signal()
    h, ai = cfg.housing, cfg.ai_signal
    assert list(h.ltv) == [got[f"housing.ltv.{k}"] for k in range(6)]
    want = [got[f"housing.ltv_weights.{k}"] for k in range(6)]
    assert list(h.ltv_weights) == pytest.approx(want, rel=1e-11)
    assert h.origination_rate == pytest.approx(got["housing.origination_rate"], rel=1e-11)
    assert ai.noise_scale == pytest.approx(got["ai_signal.noise_scale"], rel=1e-11)
    assert (h.credit_elasticity, h.sale_cost) == (0.12, 0.28)
    assert (ai.lending_cut, ai.securities_sale, ai.reaction_threshold) == (0.082, 0.0, None)
    # ADR-0040 consistency: collateral shortfall at the t = 0 index below the observed mortgage LGD
    s1 = collateral_shortfall(1.0, h.ltv, h.ltv_weights, h.sale_cost)
    assert s1 == pytest.approx(0.0137, abs=5e-5) and s1 < cfg.credit.mortgage.lgd
    # misreading CV equals the RCAP dispersion at sigma_H (lognormal)
    assert math.sqrt(math.exp((ai.noise_scale * cfg.credit.sigma_H) ** 2) - 1) == pytest.approx(0.23)
    # o compounds to the SNB net growth of 2025
    assert h.origination_rate * 52 == pytest.approx(calib.MORTGAGES_2025 / calib.MORTGAGES_2024 - 1)


def test_stress_rows_equal_the_mapping(calib):
    """ADR-0050 pt 1: pilot_v2.yaml rows = ADR-0038 rows mapped by calibrate_parameters.stress_rows."""
    from scipy import special

    got = calib.stress_rows()
    # severity: the combined scenario's factor at Phi^-1(q), split equally; q 0.999 is the base loading
    for q in calib.SEVERITY_ROWS:
        total = calib.SIZE_BP * got[f"severity.q{q}.macro_per_bp"] + \
            calib.HOUSING_DROP * got[f"severity.q{q}.macro_per_housing_drop"]
        assert total == pytest.approx(float(special.ndtri(q)), rel=1e-12)
    assert got["severity.q0.9999.macro_per_bp"] * 400 == pytest.approx(3.7190164855, rel=1e-9)
    # illiquid depth: 4% price impact per GBP 1bn (= 1000 CHF mn) -> exp(-1000 / depth) = 0.96
    assert math.exp(-1000.0 / got["firesale.depth_illiquid"]) == pytest.approx(0.96, rel=1e-12)
    assert round(got["firesale.depth_illiquid"]) == 24497  # ADR-0038 pt 3 prints it rounded
    for r in calib.RUNOFF_ROWS_30D:
        assert 1 - (1 - got[f"deposit_run.outflow_share.r{r}"]) ** (30 / 7) == pytest.approx(r)
    cfg = load_config(ROOT / "experiments/configs/pilot_v2.yaml")
    rows = {d.name: d.levels for d in cfg.stress_rows}
    for lev, q in zip(rows["severity"], calib.SEVERITY_ROWS, strict=True):
        for seg in ("mortgage", "corporate"):
            assert lev.params[f"credit.{seg}.macro_per_bp"] == pytest.approx(
                got[f"severity.q{q}.macro_per_bp"], rel=1e-9)
            assert lev.params[f"credit.{seg}.macro_per_housing_drop"] == pytest.approx(
                got[f"severity.q{q}.macro_per_housing_drop"], rel=1e-9)
    for seg in ("mortgage", "corporate"):
        shares = [lev.params[f"credit.{seg}.approval_share"] for lev in rows["approval_share"]]
        assert shares == [0.97, 0.75, 0.5]
    depth = [lev.params["firesale.depth"] for lev in rows["firesale_depth"]]
    assert depth[0] == cfg.model.firesale.depth
    assert depth[1] == pytest.approx(got["firesale.depth_illiquid"], rel=1e-9)
    omega = [lev.params["deposit_run.outflow_share"] for lev in rows["runoff_30d"]]
    assert omega == pytest.approx([got[f"deposit_run.outflow_share.r{r}"] for r in calib.RUNOFF_ROWS_30D],
                                  rel=1e-9)
    trig = [lev.params["deposit_run.capital_threshold"] for lev in rows["run_trigger"]]
    assert trig == [0.08, 0.105, 0.128]
