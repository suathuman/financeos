"""Concentration capital add-on (spec 2.2 "Policy levers", 2.3; ADR-0098).

Every parameter value on random states is a TEST VALUE (engine_helpers, test_engine_pdbias); no output here is
a result.
"""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import numpy as np
import pytest
from engine_helpers import random_state
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.engine.run import EngineConfigError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_engine_pdbias import KW, _all_outputs, _eq, _run, coverage, pd_config, row  # noqa: E402

invariant = pytest.mark.invariant
STATE = dict(seed=st.integers(0, 10_000), n=st.integers(3, 8), run_seed=st.integers(0, 1000))
RESPONSES = ("none", "partial_ratio", "constant_ratio")


def addon(c: float) -> dict:
    return {"name": "concentration_addon", "cet1_addon_per_hhi": c}


def _cfg(s, response: str, c: float | None, **kw):
    anchor = "reported_data" if response == "none" else "reference_data"
    pol = addon(c) if c is not None else "none"
    return pd_config(s, pd=row(anchor, "reported", response), policy=pol, **{**KW, **kw})


def _pc(s, r) -> float:
    """PC of the run's assignment (spec 8.2) with one provider: the adopters pooled into one source, each
    in-house bank its own; checked against `metrics.indices.provider_concentration`."""
    from financeos.metrics.indices import provider_concentration

    adopt = np.asarray(r.pd_bias.views.adopter, bool)
    provider = np.where(adopt, 0, -1)
    return provider_concentration(s.total_assets, s.is_bank, provider, 1).value


@invariant
@settings(max_examples=15, deadline=None)
@given(**STATE, response=st.sampled_from(RESPONSES))
def test_zero_addon_equals_no_policy_bit_for_bit(seed, n, run_seed, response):
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed, full=True)
    a = _run(_cfg(s, response, 0.0), s, run_seed, cov)
    b = _run(_cfg(s, response, None), s, run_seed, cov)
    assert _eq(_all_outputs(a), _all_outputs(b))


COVERAGE_KEYS = ("Req_uncovered", "Req_uncovered_econ")


def _uncovered(r, s, econ: bool = False) -> float:
    """Closed form of ADR-0098 pt 3 from the run's own views: sum over IRB sample banks of
    max(0, f_E RWA^true - (f_E + addon) RWA^rep)."""
    v = r.pd_bias.views
    rep = np.asarray(v.rwa_rep_econ if econ else v.rwa_rep, dtype=float)
    tru = np.asarray(v.rwa_true_econ if econ else v.rwa_true, dtype=float)
    irb = np.asarray(s.is_bank) & (np.asarray(v.coverage).sum(axis=1) > 0)
    f = r.pd_bias.f_e
    a = np.asarray(v.addon, dtype=float)
    return float(np.maximum(0.0, f * tru[irb] - (f + a[irb]) * rep[irb]).sum())


@invariant
@settings(max_examples=15, deadline=None)
@given(**STATE, c=st.floats(0.001, 0.2))
def test_main_view_addon_moves_only_the_coverage_diagnostic(seed, n, run_seed, c):
    """capital_response none: no balance sheet changes, so every output except the uncovered requirement
    equals the no-add-on run; the uncovered requirement is the closed form of pt 3 (ADR-0098 pt 4, pt 3)."""
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed, full=True)
    a = _run(_cfg(s, "none", c), s, run_seed, cov)
    b = _run(_cfg(s, "none", None), s, run_seed, cov)
    oa, ob = _all_outputs(a), _all_outputs(b)
    for key in COVERAGE_KEYS:
        for o in (oa, ob):
            o.get("pd", {}).pop(key, None)
    assert _eq(oa, ob)
    pa, pb = a.pd_outcomes(), b.pd_outcomes()
    assert _eq({k: v for k, v in pa.items() if k not in COVERAGE_KEYS},
               {k: v for k, v in pb.items() if k not in COVERAGE_KEYS})
    assert np.array_equal(a.pd_bias.views.equity_change, b.pd_bias.views.equity_change)
    assert pa["Req_uncovered"] == pytest.approx(_uncovered(a, s), rel=1e-12, abs=1e-9)
    assert pa["Req_uncovered_econ"] == pytest.approx(_uncovered(a, s, econ=True), rel=1e-12, abs=1e-9)
    for key in COVERAGE_KEYS:
        assert pa[key] <= pb[key]


@invariant
@settings(max_examples=15, deadline=None)
@given(**STATE, response=st.sampled_from(["partial_ratio", "constant_ratio"]), c=st.floats(0.001, 0.1))
def test_capital_response_raises_k_times_the_buffer(seed, n, run_seed, response, c):
    """Equity change = the no-add-on response + k x addon_i x RWA^rep_i, addon_i = c x PC for adopters and 0
    in-house; assets unchanged; with every amplification channel and default costs off L_sys = sum of direct
    losses (spec 7)."""
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed, full=True)
    off = {"firesale_on": False, "run_on": False, "default_costs": False, "clearing": False,
           "shock_type": "rate"}
    cfg = _cfg(s, response, c, **off)
    assert cfg.credit.providers == 1
    b = _run(_cfg(s, response, None, **off), s, run_seed, cov)
    k = 1.0 if response == "constant_ratio" else cfg.pd_bias.partial_ratio
    vb = b.pd_bias.views
    adopt_b = np.asarray(vb.adopter, bool) & np.asarray(s.is_bank)  # same assignment (credit layer unchanged)
    need = np.where(adopt_b, k * c * _pc(s, b) * np.nan_to_num(np.asarray(vb.rwa_rep)), 0.0)
    room = np.asarray(s.other_liabilities) - np.asarray(vb.equity_change)
    if np.any(adopt_b & (need > 0) & (need > room)):
        with pytest.raises(EngineConfigError, match="ADR-0098 pt 4"):
            _run(cfg, s, run_seed, cov)  # refused only when the bound can bind; then nothing to compare
        return
    a = _run(cfg, s, run_seed, cov)
    v, bank = a.pd_bias.views, s.is_bank
    adopt = np.asarray(v.adopter, bool) & bank
    want_addon = np.where(adopt, c * _pc(s, a), 0.0)
    assert np.allclose(np.where(bank, v.addon, 0.0), want_addon, rtol=1e-12, atol=0.0)
    extra = np.where(bank, k * want_addon * np.nan_to_num(v.rwa_rep), 0.0)
    assert np.allclose(v.equity_change, b.pd_bias.views.equity_change + extra, rtol=1e-12, atol=1e-9)
    assert np.array_equal(a.initial_total_assets, s.total_assets)
    assert a.l_sys == pytest.approx(a.direct_credit_loss, rel=1e-9, abs=1e-9)


@invariant
@settings(max_examples=10, deadline=None)
@given(**STATE, rho1=st.floats(0.0, 0.9), rho2=st.floats(0.0, 0.9))
def test_alpha_zero_no_addon_and_rho_irrelevant(seed, n, run_seed, rho1, rho2):
    """alpha = 0: nobody adopts, so every bank's add-on is 0 and rho_A stays irrelevant (ADR-0007)."""
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed, full=True)
    a = _run(_cfg(s, "constant_ratio", 0.05, alpha=0.0, rho_A=rho1), s, run_seed, cov)
    b = _run(_cfg(s, "constant_ratio", 0.05, alpha=0.0, rho_A=rho2), s, run_seed, cov)
    assert not np.any(np.asarray(a.pd_bias.views.addon)[s.is_bank])
    assert _eq(_all_outputs(a), _all_outputs(b))


@invariant
@settings(max_examples=10, deadline=None)
@given(**STATE, response=st.sampled_from(RESPONSES), c=st.floats(0.001, 0.2))
def test_alpha_zero_with_addon_equals_no_policy(seed, n, run_seed, response, c):
    """alpha = 0: no adopter, no add-on, no refusal: the run is the no-policy run bit for bit."""
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed, full=True)
    a = _run(_cfg(s, response, c, alpha=0.0), s, run_seed, cov)
    b = _run(_cfg(s, response, None, alpha=0.0), s, run_seed, cov)
    assert _eq(_all_outputs(a), _all_outputs(b))


def test_uncovered_requirement_falls_with_the_addon():
    """Non-increasing in c and strictly lower at the largest c (the add-on reaches the coverage at all)."""
    s = random_state(3, 7, k=2, n_rest=1)
    cov = coverage(s, 3, full=True)
    vals = [_run(_cfg(s, "none", c, theta=0.6, alpha=1.0), s, 11, cov).pd_outcomes()["Req_uncovered"]
            for c in (0.0, 0.01, 0.05, 0.2)]
    assert vals[0] > 0, "test state must have an uncovered requirement to cover"
    assert all(x >= y for x, y in zip(vals, vals[1:], strict=False)) and vals[-1] < vals[0]


def test_two_providers_every_adopter_carries_the_same_addon():
    s = random_state(5, 8, k=2, n_rest=1)
    cov = coverage(s, 5, full=True)
    c = 0.05
    r = _run(_cfg(s, "none", c, providers=2, alpha=1.0), s, 3, cov)
    v, bank = r.pd_bias.views, np.asarray(s.is_bank)
    adopt = np.asarray(v.adopter, bool) & bank
    a = np.asarray(v.addon)[adopt]
    assert adopt.any() and np.all(a == a[0]) and 0.0 < a[0] <= c
    assert not np.any(np.asarray(v.addon)[bank & ~adopt])


def test_equity_raise_beyond_other_liabilities_is_refused():
    s = random_state(1, 6, k=2, n_rest=1)
    cov = coverage(s, 1, full=True)
    with pytest.raises(EngineConfigError, match="ADR-0098 pt 4"):
        _run(_cfg(s, "constant_ratio", 1e6, alpha=1.0), s, 0, cov)


def test_refusals_and_credit_layer_unchanged():
    s = random_state(1, 6, k=2, n_rest=1)
    cov = coverage(s, 1, full=True)
    cfg = _cfg(s, "none", 0.05)
    with pytest.raises(EngineConfigError, match="ADR-0098"):
        _run(dataclasses.replace(cfg, channels=dataclasses.replace(cfg.channels, pd_bias=False)), s, 0, cov)
    no_cap = pd_config(s, pd={**row("reported_data", "reported", "none"),
                              "uses": {"capital": False, "provisions": False, "limits": False}},
                       policy=addon(0.05), **KW)
    with pytest.raises(EngineConfigError, match="ADR-0098"):
        _run(no_cap, s, 0, cov)
    # the credit layer ignores the add-on: same assignment, same draws, same credit losses
    a, b = _run(cfg, s, 4, cov), _run(_cfg(s, "none", None), s, 4, cov)
    assert np.array_equal(a.pd_bias.views.adopter, b.pd_bias.views.adopter)
    assert np.array_equal(a.pd_bias.views.level, b.pd_bias.views.level, equal_nan=True)
    assert a.direct_credit_loss == b.direct_credit_loss


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 12), providers=st.integers(1, 4))
def test_local_pc_equals_the_index_module(seed, n, providers):
    from financeos.credit.pdbias import provider_hhi
    from financeos.metrics.indices import provider_concentration

    rng = np.random.default_rng(seed)
    assets = rng.uniform(1.0, 100.0, n + 1)
    bank = np.r_[np.ones(n, bool), False]  # one rest node, never weighted
    provider = np.r_[rng.integers(-1, providers, n), -1]
    want = provider_concentration(assets, bank, provider, providers).value
    assert provider_hhi(assets, bank, provider, providers) == pytest.approx(want, rel=1e-12)


def test_pc_along_the_by_size_path_on_the_2025_sample():
    """The PC values quoted in ADR-0098 pt 1 (k largest banks adopt one provider, the rest in-house)."""
    from financeos.credit.pdbias import provider_hhi
    from financeos.showcase.sources import bank_overview

    assets = bank_overview()["total_assets"].to_numpy(dtype=float)
    order = np.argsort(-assets, kind="stable")
    bank = np.ones(assets.size, bool)
    got = {}
    for k in (1, 4, 8, assets.size):
        provider = np.full(assets.size, -1)
        provider[order[:k]] = 0
        got[k] = round(provider_hhi(assets, bank, provider, 1), 3)
    assert assets.size == 30
    assert got == {1: 0.126, 4: 0.378, 8: 0.549, 30: 1.0}
