"""`engine.state` (spec 01 section 4.1, ADR-0025): mapping of the 2025 bank table, immutability, checks."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from engine_helpers import random_state

from financeos.data import build as B
from financeos.engine.failure import check_failures, clear
from financeos.engine.liquidity import lcr_proxy
from financeos.engine.state import STATE_RTOL, SystemState, apply_credit_losses, build_state
from financeos.network.reconstruct import acvp_sparse, maximum_entropy, minimum_density


@pytest.fixture(scope="module")
def bank_build(banks_dir):
    return B.build(banks_dir, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST)


def _networks(m):
    return {"maxent": maximum_entropy(m.assets, m.liabilities),
            "acvp": acvp_sparse(m.assets, m.liabilities, seed=0),
            "greedy": minimum_density(m.assets, m.liabilities)}


@pytest.fixture(scope="module")
def states_2025(bank_build):
    t = bank_build.table
    out = {}
    m = bank_build.interbank["creditor_exact"]
    for name, X in _networks(m).items():
        out[f"creditor_exact/{name}"] = (build_state(t, m, X), m)
    for method in ("debtor_exact", "proportional"):
        mm = bank_build.interbank[method]
        out[f"{method}/maxent"] = (build_state(t, mm, maximum_entropy(mm.assets, mm.liabilities)), mm)
    mk = bank_build.interbank_variants["intragroup_kept"]
    out["intragroup_kept/greedy"] = (build_state(t, mk, minimum_density(mk.assets, mk.liabilities)), mk)
    return out


def _scale(t):
    return max(float(np.abs(t["total_assets"]).max()), 1.0)


@pytest.mark.calibration
def test_2025_state_reproduces_reported_lines(bank_build, states_2025):
    t = bank_build.table
    tol = STATE_RTOL * _scale(t)
    for name, (s, m) in states_2025.items():
        assert np.allclose(s.book_equity, t["equity"], rtol=0, atol=tol), name
        assert np.allclose(s.total_assets, t["total_assets"], rtol=0, atol=tol), name
        assert s.labels == tuple(t["label_public"])
        if not name.startswith("proportional"):
            # no reported line changes: interbank claims and liabilities split, not changed (ADR-0018/0022)
            reported_claims = s.network_claims + s.ext_interbank_assets
            if m.asset_reclass is not None:
                reported_claims = reported_claims - m.asset_reclass
            assert np.allclose(reported_claims, t["interbank_assets"], rtol=0, atol=tol), name
            assert np.allclose(s.p_bar, t["interbank_liabilities"], rtol=0, atol=tol), name
            assert np.allclose(s.other_liabilities, t["total_assets"] - t["equity"] - t["customer_deposits"]
                               - t["interbank_liabilities"], rtol=0, atol=tol), name
        assert np.allclose(s.deposits, t["customer_deposits"])
        if name.startswith(("creditor_exact", "intragroup_kept")):  # main spec, row (a): no negative residual
            assert s.residual_flags() == {"other_assets": (), "other_liabilities": ()}, name
        else:  # robustness rows may have one; it is kept and listed (ADR-0025 pt 4), see system_state_2025.md
            assert all(np.all(getattr(s, f)[[s.labels.index(x) for x in labs]] < 0)
                       for f, labs in s.residual_flags().items())


@pytest.mark.calibration
def test_2025_buffer_holdings_and_lcr(bank_build, states_2025):
    t = bank_build.table
    s, _ = states_2025["creditor_exact/maxent"]
    bank = s.is_bank
    assert np.array_equal(bank, (t["node_type"] == "bank").to_numpy())
    assert np.allclose(s.buffer[bank], t["hqla"][bank])
    assert np.allclose(s.buffer[~bank], t["liquid_assets"][~bank])
    # holdings + HQLA held in securities = securities (ADR-0025 pt 3)
    in_sec = np.clip(t["hqla"] - t["liquid_assets"], 0, t["securities"]).to_numpy()
    assert np.allclose(s.holdings[bank, 0] + in_sec[bank], t["securities"][bank])
    assert np.allclose(s.holdings[~bank, 0], t["securities"][~bank])
    assert np.all(s.holdings >= 0)
    assert np.allclose(lcr_proxy(s)[bank], t["lcr"][bank], rtol=1e-12)
    assert np.all(np.isnan(lcr_proxy(s)[~bank])) and np.all(np.isnan(s.rwa[~bank]))


@pytest.mark.invariant
def test_2025_no_shock_no_failure_no_shortfall(states_2025):
    for name, (s, _) in states_2025.items():
        c = clear(s)
        assert np.max(c.shortfall) <= 1e-9 * max(c.p_bar.max(), 1.0), name
        assert np.allclose(c.net_worth, s.book_equity, rtol=0, atol=1e-9 * _scale_state(s)), name
        chk = check_failures(s, c, np.zeros(s.n), np.zeros(s.n), 0.0)
        assert not chk.failed.any(), name
        # the only rest node with NW <= 0 at t = 0 is the one whose data already imply it (G50, ADR-0028 pt 4)
        assert np.array_equal(chk.ros_insolvent, s.is_rest & (s.book_equity <= 0)), name


def _scale_state(s):
    return max(float(np.abs(s.total_assets).max()), 1.0)


def test_state_is_immutable():
    s = random_state(0, 4)
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.buffer = np.zeros(4)  # type: ignore[misc]
    with pytest.raises(ValueError):
        s.buffer[0] = 1.0
    s2 = s.replace(buffer=s.buffer + 1)
    assert np.allclose(s2.buffer, s.buffer + 1) and not np.shares_memory(s2.buffer, s.buffer)


def test_inputs_are_copied():
    s = random_state(1, 3)
    arr = np.array(s.deposits)
    s2 = s.replace(deposits=arr)
    arr[0] = -5.0
    assert s2.deposits[0] == s.deposits[0]


@pytest.mark.parametrize("change", [
    dict(deposits=-np.ones(4)),
    dict(network=np.eye(4)),
    dict(prices=np.zeros(1)),
    dict(rwa=np.full(4, np.nan)),
    dict(failed_solvency=np.array([False, False, False, True])),  # rest node cannot fail
    dict(labels=("a", "a", "b", "c")),
    dict(node_type=("bank", "bank", "bank", "other")),
    dict(holdings=np.ones((4, 2))),
])
def test_state_validation(change):
    s = random_state(2, 4)
    with pytest.raises(ValueError):
        s.replace(**change)


def test_negative_residuals_are_kept_and_flagged():
    s = random_state(3, 4)
    oa = s.other_assets.copy()
    oa[0] = -5.0
    s2 = s.replace(other_assets=oa)
    assert s2.residual_flags()["other_assets"] == ("N0",)
    assert s2.other_assets[0] < 0  # not clipped


def test_credit_losses_lower_equity_one_for_one():
    s = random_state(4, 5)
    m, c = 0.1 * s.mortgages, 0.2 * s.corporate_loans
    s2 = apply_credit_losses(s, m, c)
    assert np.allclose(s.book_equity - s2.book_equity, m + c)
    assert np.allclose(s2.cum_credit_loss, m + c)
    with pytest.raises(ValueError):
        apply_credit_losses(s, s.mortgages * 1.1 + 1, 0.0)
    with pytest.raises(ValueError):
        apply_credit_losses(s, -1.0, 0.0)


def test_build_state_checks_inputs(bank_build):
    t = bank_build.table
    m = bank_build.interbank["creditor_exact"]
    X = maximum_entropy(m.assets, m.liabilities)
    with pytest.raises(ValueError, match="marginals"):
        build_state(t, m, X * 1.01)
    bad = t.copy()
    bad.loc[0, "hqla"] = np.nan
    with pytest.raises(ValueError, match="hqla"):
        build_state(bad, m, X)
    bad = t.copy()
    bad.loc[len(bad) - 1, "customer_deposits"] = np.nan
    with pytest.raises(ValueError, match="customer_deposits"):
        build_state(bad, m, X)
    bad = t.copy()
    bad["label_public"] = list(reversed(bad["label_public"]))
    with pytest.raises(ValueError, match="labels"):
        build_state(bad, m, X)


def test_build_state_is_deterministic(bank_build):
    t = bank_build.table
    m = bank_build.interbank["creditor_exact"]
    X = minimum_density(m.assets, m.liabilities)
    a, b = build_state(t, m, X), build_state(t, m, X)
    for f in dataclasses.fields(SystemState):
        x, y = getattr(a, f.name), getattr(b, f.name)
        assert (x == y) if isinstance(x, tuple) else np.array_equal(x, y, equal_nan=True)
