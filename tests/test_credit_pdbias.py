"""credit.pdbias (spec 2.2, ADR-0052 pt 13 unit tests, ADR-0053 pt 1 golden IRB values, ADR-0054). Segment
parameters are the base.yaml values (ADR-0038) or the engine TEST values; IRB constants are the Basel II Annex
5 conventions only where the golden values need them (stated per test). No output here is a result.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy import integrate, special

from financeos.config import load_config
from financeos.credit import pdbias as P
from financeos.credit.decisions import SegmentParams, loss_rate, rank_cutoff

ROOT = Path(__file__).resolve().parents[1]
BASE = load_config(ROOT / "experiments/configs/base.yaml").model
SEGS = {n: SegmentParams.from_config(getattr(BASE.credit, n), n) for n in ("mortgage", "corporate")}
SIGMA_H = BASE.credit.sigma_H
SPREAD = BASE.credit.beta_spread
DRAWS = [(-2.1, 0.7), (0.0, 0.0), (0.4, -1.3), (1.7, 2.2)]
# Basel II Annex 5 conventions for the golden table (ADR-0053 pt 1): no 1.06, M 2.5, LGD 45%, floor 0.03%
ANNEX5 = P.IRBParams(confidence=0.999, mortgage_correlation=0.15, scaling_factor=1.0, corporate_maturity=2.5,
                     pd_floor=0.0003)
# Swiss Basel III final constants of base.yaml (ADR-0053 pt 1)
SWISS = P.IRBParams(confidence=0.999, mortgage_correlation=0.15, scaling_factor=1.0, corporate_maturity=2.5,
                    pd_floor=0.0005)


def pd_(b, y, sigma, theta, seg, reported):
    return float(P.pool_pd(b, y, sigma, theta=theta, segment=seg, reported=reported))


# --- closed forms vs independent computations ---------------------------------------------------------------


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_true_pd_is_the_factor_average_of_the_loss_law(name):
    """PD^true = E_M[LR(M, b)] / LGD, M ~ N(0, 1) (Gauss-Hermite oracle over the 2.1 loss law)."""
    seg = SEGS[name]
    m, w = np.polynomial.hermite_e.hermegauss(200)
    w = w / w.sum()
    for b in (-1.5, 0.0, 2.0):
        lr = np.array([float(loss_rate(float(x), b, SIGMA_H, theta=0.2, beta_spread=SPREAD, segment=seg))
                       for x in m])
        oracle = float(w @ lr) / seg.lgd
        assert pd_(b, 0.0, SIGMA_H, 0.2, seg, False) == pytest.approx(oracle, rel=1e-10)


def _reported_by_quadrature(b, y, sigma, theta, seg):
    """Average over approved scores of the model's borrower PD under the believed law b = y = 0 (direct
    quadrature over xhat; independent path)."""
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
def test_reported_pd_equals_the_pool_average_of_the_model_pd(name):
    seg = SEGS[name]
    for sig in (SIGMA_H, 0.5):
        for b, y in DRAWS:
            want = _reported_by_quadrature(b, y, sig, 0.3, seg)
            assert pd_(b, y, sig, 0.3, seg, True) == pytest.approx(want, rel=1e-9)


@settings(max_examples=60, deadline=None)
@given(b=st.floats(-4, 4), y=st.floats(-4, 4), sigma=st.floats(0.05, 1.5),
       name=st.sampled_from(["mortgage", "corporate"]))
def test_theta_zero_reported_equals_true_bit_for_bit(b, y, sigma, name):
    seg = SEGS[name]
    assert pd_(b, y, sigma, 0.0, seg, True) == pd_(b, y, sigma, 0.0, seg, False)


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_calibrated_model_reports_the_true_pd(name):
    seg = SEGS[name]
    for sig in (SIGMA_H, 0.5):
        assert pd_(0.0, 0.0, sig, 0.2, seg, True) == pytest.approx(pd_(0.0, 0.0, sig, 0.2, seg, False),
                                                                   rel=1e-14)


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_reported_pd_strictly_decreasing_in_y_true_pd_ignores_y_and_is_even_in_b(name):
    seg = SEGS[name]
    ys = np.linspace(-3.0, 3.0, 25)
    rep = P.pool_pd(0.8, ys, SIGMA_H, theta=0.2, segment=seg, reported=True)
    assert np.all(np.diff(rep) < 0)
    tru = P.pool_pd(0.8, ys, SIGMA_H, theta=0.2, segment=seg, reported=False)
    assert np.all(tru == tru[0])
    assert pd_(1.3, 0.0, SIGMA_H, 0.2, seg, False) == pytest.approx(pd_(-1.3, 0.0, SIGMA_H, 0.2, seg, False),
                                                                    rel=1e-12)


@pytest.mark.parametrize("name", ["mortgage", "corporate"])
def test_pit_true_rate_is_the_loss_law_and_reported_path_agrees_at_theta_zero(name):
    """DR^true(M) is 2.1 loss_rate / LGD (one code path); the reported path at Delta = 0 agrees to
    rounding."""
    seg = SEGS[name]
    for b, y in DRAWS:
        lr = float(loss_rate(3.09, b, SIGMA_H, theta=0.2, beta_spread=SPREAD, segment=seg))
        t = float(P.pit_default_rate(3.09, b, y, SIGMA_H, theta=0.2, beta_spread=SPREAD, segment=seg,
                                     reported=False))
        assert t == lr / seg.lgd
        r0 = float(P.pit_default_rate(3.09, b, y, SIGMA_H, theta=0.0, beta_spread=SPREAD, segment=seg,
                                      reported=True))
        t0 = float(P.pit_default_rate(3.09, b, y, SIGMA_H, theta=0.0, beta_spread=SPREAD, segment=seg,
                                      reported=False))
        assert r0 == pytest.approx(t0, rel=1e-13)


def test_pool_pd_matches_the_design_script_closed_form():
    """scripts/pd_bias_design.py uses this module (one implementation): spot values agree exactly."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("pdd", ROOT / "scripts" / "pd_bias_design.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    seg = SEGS["mortgage"]
    assert mod.pd_ttc(0.4, -1.3, SIGMA_H, 0.2, seg, reported=True) == pd_(0.4, -1.3, SIGMA_H, 0.2, seg, True)


# --- IRB risk weight ----------------------------------------------------------------------------------------


def test_corporate_correlation_matches_the_calibration_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location("calib", ROOT / "scripts" / "calibrate_parameters.py")
    assert spec is not None and spec.loader is not None
    calib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(calib)
    for pd in (0.001, 0.01, 0.03, 0.2):
        assert float(P.corporate_r(pd)) == pytest.approx(calib.corporate_r(pd), rel=1e-15)


ANNEX5_PDS = (0.0003, 0.001, 0.01, 0.02, 0.03)
# Basel II (June 2006) Annex 5, PDF p. 293, risk weights in % at LGD 45%, M 2.5, without the 1.06 scaling
# factor (ADR-0053 pt 1; read in the primary text by the local session, reproduced there to 0.01 pp)
ANNEX5_CORPORATE = (14.44, 29.65, 92.32, 114.86, 128.44)
ANNEX5_MORTGAGE = (4.15, 10.69, 56.40, 87.94, 111.99)


@pytest.mark.parametrize(("segment", "want"),
                         [("corporate", ANNEX5_CORPORATE), ("mortgage", ANNEX5_MORTGAGE)])
def test_irb_risk_weight_reproduces_basel_ii_annex_5(segment, want):
    got = 100.0 * P.risk_weight(np.array(ANNEX5_PDS), segment, 0.45, ANNEX5)
    assert np.allclose(got, want, rtol=0.0, atol=0.006), got  # table printed to 0.01 pp


@pytest.mark.parametrize("segment", ["mortgage", "corporate"])
def test_risk_weight_nondecreasing_in_pd_and_floored(segment):
    pds = np.linspace(SWISS.pd_floor, 0.2, 800)
    rw = P.risk_weight(pds, segment, 0.3, SWISS)
    assert np.all(np.diff(rw) >= 0)
    below = P.risk_weight(np.array([1e-7, 1e-5, SWISS.pd_floor]), segment, 0.3, SWISS)
    assert np.all(below == below[-1])  # PD floor 0.05% (Basel III final, ADR-0053 pt 1)
    scaled = P.risk_weight(pds, segment, 0.3, P.IRBParams(**{**SWISS.__dict__, "scaling_factor": 1.06}))
    assert np.allclose(scaled, 1.06 * rw, rtol=1e-15)


# --- draws --------------------------------------------------------------------------------------------------


def test_level_draws_have_their_own_stream_order_and_completeness():
    yt, yb = P.level_draws(17, 5, 3)
    rng = np.random.default_rng(np.random.SeedSequence(17, spawn_key=(2,)))
    assert np.array_equal(yt, rng.standard_normal((5, 2)))
    assert np.array_equal(yb, rng.standard_normal((3, 2)))
    other = np.random.default_rng(17).standard_normal((5, 2))
    assert not np.array_equal(yt, other)
    ai = np.random.default_rng(np.random.SeedSequence(17, spawn_key=(1,))).standard_normal((5, 2))
    assert not np.array_equal(yt, ai)
    yt2, _ = P.level_draws(17, 5, 1)  # Ytilde does not depend on the provider count (drawn first)
    assert np.array_equal(yt, yt2)
