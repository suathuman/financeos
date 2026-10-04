"""`engine.liquidity` (spec 01 section 5.4, ADR-0027). Parameter values are test values, not calibrated."""
from __future__ import annotations

import numpy as np
import pytest
from engine_helpers import random_state

from financeos.engine.firesale import FireSaleParams
from financeos.engine.liquidity import (
    RunParams,
    funding_shock_outflow,
    lcr_proxy,
    meet_outflows,
    pay_from_buffer,
    run_outflow,
    total_outflow,
)

FS = FireSaleParams([1.0], [200.0], True)


def test_funding_shock_is_share_of_deposits():
    s = random_state(0, 5)
    assert np.allclose(funding_shock_outflow(s, 0.2), 0.2 * s.deposits)
    for bad in (-0.1, 1.1):
        with pytest.raises(ValueError):
            funding_shock_outflow(s, bad)


def test_run_trigger_banks_only_and_signal():
    s = random_state(1, 5, n_rest=2)
    nw = np.array([-1.0, 0.01, 1e9, -5.0, -5.0])  # last two are rest nodes
    params = RunParams(capital_threshold=0.05, outflow_share=0.1, enabled=True)
    out = run_outflow(s, nw, params)
    ratio = nw[:3] / s.rwa[:3]
    expect = np.where(ratio < 0.05, 0.1 * s.deposits[:3], 0.0)
    assert np.allclose(out[:3], expect) and np.all(out[3:] == 0)  # rest nodes never run (ADR-0027 pt 3)
    sig = np.array([False, False, True, False, True])
    out2 = run_outflow(s, nw, params, signal=sig)
    assert out2[2] == pytest.approx(0.1 * s.deposits[2]) and out2[4] == 0
    assert np.all(run_outflow(s, nw, RunParams(0.05, 0.1, enabled=False)) == 0)
    with pytest.raises(ValueError):
        RunParams(0.05, 1.5, True)


def test_total_outflow_capped_at_deposits():
    s = random_state(2, 4)
    out = total_outflow(s, 0.8 * s.deposits, 0.5 * s.deposits)
    assert np.allclose(out, s.deposits)
    with pytest.raises(ValueError):
        total_outflow(s, -np.ones(4))


def test_pay_from_buffer_at_par():
    s = random_state(3, 6)
    need = np.minimum(s.deposits, 1.5 * s.buffer)
    s2, paid, rest = pay_from_buffer(s, need)
    assert np.allclose(paid, np.minimum(need, s.buffer)) and np.allclose(paid + rest, need)
    assert np.allclose(s2.book_equity, s.book_equity, rtol=0, atol=1e-12 * s.total_assets.max())
    assert np.allclose(s2.deposits, s.deposits - paid)
    with pytest.raises(ValueError):
        pay_from_buffer(s, s.deposits * 2 + 1)


def test_waterfall_buffer_then_fire_sale_then_unmet():
    s = random_state(4, 4)
    buf = s.buffer.copy()
    out = np.minimum(s.deposits, np.array([0.5, 1.0, 1.0, 1.0]) * buf + np.array([0.0, 5.0, 1e9, 0.0]))
    step = meet_outflows(s, out, FS)
    # node 0: buffer suffices, no sale; node 1: small need met by sales; node 2: sells everything, unmet > 0
    assert step.firesale.fraction[0] == 0 and step.unmet[0] == 0
    assert step.paid_buffer[1] == pytest.approx(buf[1]) and step.unmet[1] == pytest.approx(0.0, abs=1e-9)
    assert step.firesale.fraction[2] == 1.0 and step.unmet[2] > 0
    assert np.allclose(step.paid_buffer + step.paid_proceeds + step.unmet, out)
    assert step.liquidity_shortfall == pytest.approx(step.unmet.sum())
    # paying deposits at par loses nothing: equity falls only by the mark-to-market loss
    assert np.allclose(s.book_equity - step.state.book_equity, step.firesale.mtm_loss,
                       rtol=0, atol=1e-9 * s.total_assets.max())
    # unpaid deposits stay owed
    assert np.allclose(step.state.deposits, s.deposits - step.paid_buffer - step.paid_proceeds)


def test_lcr_proxy_nan_for_rest_nodes():
    s = random_state(5, 4, n_rest=1)
    lp = lcr_proxy(s)
    assert np.allclose(lp[:3], s.buffer[:3] / s.lcr_outflow[:3]) and np.isnan(lp[3])
