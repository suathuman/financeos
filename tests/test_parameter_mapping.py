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


def test_threshold_reproduces_the_reported_pd(calib):
    for pd, beta in ((calib.PD_MORTGAGE, 2 * calib.R_MORTGAGE), (calib.PD_CORPORATE, 0.3855673583)):
        d = calib.threshold(pd, beta, calib.APPROVAL_SHARE)
        assert calib.ttc_pd_of_approved(d, beta, calib.APPROVAL_SHARE) == pytest.approx(pd, rel=1e-8)
        # screening: the approved pool is safer than the population (Phi(-d / sqrt 2))
        assert pd < 0.5 * math.erfc(d / 2.0)
