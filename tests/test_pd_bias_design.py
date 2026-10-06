"""ADR-0052 / spec 2.2.2: the closed forms of the PD-bias design (scripts/pd_bias_design.py) against
independent computations, and the calibration roots against their equations. No engine code is involved."""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import numpy as np
import pytest
from scipy import integrate, special

from financeos.credit.decisions import loss_rate, rank_cutoff

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def pdb():
    return _load("pd_bias_design")


@pytest.fixture(scope="module")
def base(pdb):
    return pdb.segments()


DRAWS = [(-2.1, 0.7), (0.0, 0.0), (0.4, -1.3), (1.7, 2.2)]


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_theta_zero_reported_equals_true_bit_for_bit(pdb, base, name):
    segs, sigma_h, _, spread = base
    seg = segs[name]
    for b, y in DRAWS:
        assert pdb.pd_ttc(b, y, sigma_h, 0.0, seg, reported=True) == pdb.pd_ttc(b, y, sigma_h, 0.0, seg,
                                                                                reported=False)
        assert pdb.dr_pit(2.5, b, y, sigma_h, 0.0, spread, seg, reported=True) == pdb.dr_pit(
            2.5, b, y, sigma_h, 0.0, spread, seg, reported=False)


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_calibrated_model_reports_the_true_pd(pdb, base, name):
    segs, sigma_h, _, _ = base
    seg = segs[name]
    t = pdb.pd_ttc(0.0, 0.0, sigma_h, 0.2, seg, reported=False)
    assert pdb.pd_ttc(0.0, 0.0, sigma_h, 0.2, seg, reported=True) == pytest.approx(t, rel=1e-14)


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_ttc_pd_equals_the_factor_average_of_the_loss_law(pdb, base, name):
    segs, sigma_h, _, spread = base
    seg = segs[name]
    m, w = np.polynomial.hermite_e.hermegauss(160)
    w = w / w.sum()
    for b in (-1.5, 0.0, 2.0):
        oracle = float(w @ np.array([float(loss_rate(float(x), b, sigma_h, theta=0.2, beta_spread=spread,
                                                       segment=seg)) for x in m])) / seg.lgd
        assert pdb.pd_ttc(b, 0.0, sigma_h, 0.2, seg, reported=False) == pytest.approx(oracle, rel=1e-9)


def _reported_by_quadrature(b, y, sigma, theta, seg):
    """Average over approved scores of the model's borrower PD under the believed law b = y = 0."""
    w = sigma * math.sqrt(1.0 - theta)
    s = sigma * math.sqrt(theta)
    v = math.sqrt(1.0 + w * w)
    tau = float(rank_cutoff(s * b, w, seg.approval_share))
    r = math.sqrt(1.0 + w * w / (v * v))
    total = 0.0
    for z in (1.0, -1.0):
        mean = s * b * z

        def f(xh, mean=mean):
            model_pd = special.ndtr((xh / (v * v) - s * y - seg.default_threshold) / r)
            return model_pd * math.exp(-0.5 * ((xh - mean) / v) ** 2) / (v * math.sqrt(2.0 * math.pi))

        val, _ = integrate.quad(f, -40.0, tau, epsabs=1e-15, epsrel=1e-12, limit=200)
        total += val
    return 0.5 * total / seg.approval_share


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_reported_pd_equals_the_pool_average_of_the_model_pd(pdb, base, name):
    segs, sigma_h, sigma_a, _ = base
    seg = segs[name]
    for sig in (sigma_h, sigma_a):
        for b, y in DRAWS:
            closed = pdb.pd_ttc(b, y, sig, 0.3, seg, reported=True)
            assert closed == pytest.approx(_reported_by_quadrature(b, y, sig, 0.3, seg), rel=1e-8)


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_true_pit_share_is_the_loss_law(pdb, base, name):
    segs, sigma_h, _, spread = base
    seg = segs[name]
    for b, _ in DRAWS:
        lr = float(loss_rate(3.09, b, sigma_h, theta=0.2, beta_spread=spread, segment=seg))
        assert pdb.dr_pit(3.09, b, 0.0, sigma_h, 0.2, spread, seg, reported=False) == pytest.approx(
            lr / seg.lgd, rel=1e-13)


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_reported_pd_decreases_in_the_level_draw_and_true_pd_ignores_it(pdb, base, name):
    segs, sigma_h, _, _ = base
    seg = segs[name]
    ys = np.linspace(-3.0, 3.0, 13)
    rep = [pdb.pd_ttc(0.8, float(y), sigma_h, 0.2, seg, reported=True) for y in ys]
    assert all(a > b for a, b in zip(rep, rep[1:], strict=False))
    t = {pdb.pd_ttc(0.8, float(y), sigma_h, 0.2, seg, reported=False) for y in ys}
    assert len(t) == 1
    # TTC true PD is even in b (the default index does not depend on the cyclical type)
    assert pdb.pd_ttc(1.3, 0.0, sigma_h, 0.2, seg, reported=False) == pytest.approx(
        pdb.pd_ttc(-1.3, 0.0, sigma_h, 0.2, seg, reported=False), rel=1e-12)


def test_corporate_correlation_matches_the_calibration_script(pdb):
    calib = _load("calibrate_parameters")
    for pd in (0.001, 0.01, 0.03, 0.2):
        assert pdb.corporate_r(pd) == calib.corporate_r(pd)


@pytest.mark.parametrize("segment", ["mortgage", "corporate"])
def test_irb_capital_increases_in_pd_on_the_relevant_range(pdb, segment):
    pds = np.linspace(0.0005, 0.2, 400)  # Swiss Basel III PD floor 0.05% (ADR-0053 pt 1)
    k = [pdb.irb_k(float(p), segment) for p in pds]
    assert all(b > a for a, b in zip(k, k[1:], strict=False))


def test_rsv_roots_solve_their_equation(pdb, base):
    segs, sigma_h, _, spread = base
    seg = segs["mortgage"]
    for target in pdb.RSV_TARGETS.values():
        for q in pdb.RSV_QUANTILES:
            root = pdb.rsv_theta(target, q, sigma_h, spread, seg)
            if root is not None:
                assert pdb.rsv_ratio(root, q, sigma_h, spread, seg) == pytest.approx(target, abs=1e-8)
                assert 0.0 < root < pdb.THETA_MAX
