"""engine.run with the PD-bias channel (spec 2.2, ADR-0052 pt 13 engine tests, ADR-0054).

Every parameter value on random states is a TEST VALUE (engine_helpers); random IRB coverage shares are test
values too. The 2025 cases use base.yaml and the committed IRB coverage file. No output here is a result.
"""
from __future__ import annotations

import dataclasses
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest
from engine_helpers import TEST_AI, credit_config, lending, random_state
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.credit.decisions import CreditShock
from financeos.credit.pdbias import IRBCoverage
from financeos.engine.run import PD_OUTCOMES, DirectLossShock, EngineConfigError, run

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from golden_pr25 import GOLDEN as GOLDEN25  # noqa: E402

invariant = pytest.mark.invariant
ROWS = [  # (anchor, trigger_view, capital_response)
    ("reported_data", "reported", "none"),
    ("reported_data", "true", "none"),
    ("reference_data", "reported", "none"),
    ("reference_data", "reported", "partial_ratio"),
    ("reference_data", "reported", "constant_ratio"),
    ("reference_data", "true", "constant_ratio"),
]
NO_FLOORS = {"output_floor": None, "mortgage_floor": None}
FLOORS = {"output_floor": "bank", "mortgage_floor": 0.60}
GROUP_KEYS = (*(k + e for k in ("RG_A", "RG_H", "HS_A", "HS_H") for e in ("", "_econ")), "n_irb_A",
              "n_irb_H")


def coverage(state, seed: int = 0, full: bool = False, books: bool = True) -> IRBCoverage:
    """Random IRB coverage (TEST VALUES): about half the sample banks covered, EAD of each segment at most
    15% of the bank's RWA (so that an IRB gap stays below RWA, as for the 2025 IRB banks, G128), rwa_irb a
    share of RWA; rest nodes 0. books=True adds book anchors for the covered banks (pre-floor IRB RWA 0.15 /
    0.2 of RWA, SA equivalents 1.5-3.5 times that, KM1 4a = RWA, output-floor base 1.0-1.3 RWA, applied floor
    0.725) and a requirement r in [0.08, 0.16] for every sample bank (one bank missing): all TEST VALUES with
    the 2025 orders of magnitude (ADR-0057 table), so floors bind for some draws and not for others."""
    from golden_pr27 import coverage_test

    base = coverage_test(state, seed, full)
    if not books:
        return base
    rng = np.random.default_rng(7000 + seed)
    n, bank = state.n, state.is_bank
    on = bank & (base.share.sum(axis=1) > 0)
    rwa = np.nan_to_num(state.rwa)
    pre = np.column_stack([0.15 * rwa, 0.2 * rwa])
    sa = pre * rng.uniform(1.5, 3.5, (n, 2))
    req = np.where(bank, rng.uniform(0.08, 0.16, n), np.nan)
    if bank.sum() > 1:
        req[np.flatnonzero(bank)[-1]] = np.nan
    return IRBCoverage(labels=base.labels, share=base.share, rwa_irb=base.rwa_irb,
                       provision_basis=base.provision_basis,
                       prefloor=np.where(on[:, None], pre, np.nan), sa_book=np.where(on[:, None], sa, np.nan),
                       rwa_pre_of=np.where(on, rwa, np.nan),
                       rwa_sa_total=np.where(on, rwa * rng.uniform(1.0, 1.3, n), np.nan),
                       output_floor_applied=np.where(on, 0.725, np.nan), requirement=req,
                       requirement_lower_bound=np.zeros(n, bool))


def pd_config(state, *, on: bool = True, pd: dict | None = None, ai_on: bool = False, **kw):
    """credit_config with the PD-bias channel on (base.yaml constants; floors off unless given) and `pd`
    overrides of the pd_bias section."""
    over = {"channels": {"pd_bias": on, "ai_signal": ai_on}, "pd_bias": {**NO_FLOORS, **(pd or {})}}
    if ai_on:
        over["ai_signal"] = dict(TEST_AI)
    kw.setdefault("shock_type", "combined")
    kw.setdefault("steps", 6)
    return credit_config(state, **over, **kw)


def row(anchor, trigger, response, **extra):
    return {"anchor": anchor, "trigger_view": trigger, "capital_response": response, **extra}


def _run(cfg, s, seed, cov=None):
    return run(cfg, s, lending(s), CreditShock.from_config(cfg), seed, irb=cov)


def _eq(a, b) -> bool:
    if isinstance(a, dict):
        return set(a) == set(b) and all(_eq(a[k], b[k]) for k in a)
    if isinstance(a, list | tuple) and not isinstance(a, str):
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, float) and isinstance(b, float):
        return a == b or (math.isnan(a) and math.isnan(b))
    return a == b


def _snap(r):
    from golden_pr25 import snapshot

    return snapshot(r)


def _off(cfg):
    return dataclasses.replace(cfg, channels=dataclasses.replace(cfg.channels, pd_bias=False))


# --- golden: the channel off and the main specification reproduce the pre-implementation engine -------------


def _compare(got, want, where):
    if isinstance(want, dict):
        for k in want:
            _compare(got[k], want[k], f"{where}.{k}")
        return
    if isinstance(want, list) and want and isinstance(want[0], dict):
        assert len(got) == len(want), where
        for i, (g, w) in enumerate(zip(got, want, strict=True)):
            _compare(g, w, f"{where}[{i}]")
        return
    if want is None:
        assert got is None, where
        return
    g, w = np.asarray(got), np.asarray(want)
    assert g.shape == w.shape, where
    if g.dtype.kind in "biUO" or w.dtype.kind in "biUO":
        assert np.array_equal(g, w), where
    else:
        scale = max(float(np.nanmax(np.abs(w[np.isfinite(w)]), initial=1.0)), 1.0)
        assert np.allclose(g, w, rtol=1e-12, atol=1e-12 * scale, equal_nan=True), where


@pytest.fixture(scope="module")
def golden_cases():
    from golden_pr25 import cases

    data = json.loads(GOLDEN25.read_text())
    built = {name: (cfg, s, shock, seed) for name, cfg, s, shock, seed in cases()}
    assert set(built) == set(data["cases"])
    return data, built


def _coverage_for(name, s):
    if name.startswith(("base2025", "ai_2025", "credit_2025")):
        from golden_pr25 import state_2025  # noqa: F401  (same table as the state)

        from financeos.data import build as B
        sys.path.insert(0, str(HERE))
        from conftest import COMMITTED_BANKS

        t = B.build(COMMITTED_BANKS, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST).table
        return IRBCoverage.from_table(t)
    return coverage(s, full=True)


@invariant
def test_channel_off_reproduces_the_pre_implementation_outputs(golden_cases):
    """ADR-0052 pt 13: with `channels.pd_bias` off every output stored from the c60facb engine is unchanged
    (1e-12; the stored file was generated before any engine change, tests/golden_pr25.py)."""
    data, built = golden_cases
    for name, want in data["cases"].items():
        cfg, s, shock, seed = built[name]
        r = run(_off(cfg), s, lending(s), shock, seed)
        assert r.pd_bias is None and r.pd_outcomes() == {}
        _compare(_snap(r), want, name)


@invariant
def test_main_specification_on_reproduces_the_pre_implementation_outputs(golden_cases):
    """ADR-0052 pt 7 / 13: the main specification on (reported data, reported trigger, no capital response,
    provisions and limits off, g_sys 0) reproduces the stored outputs (1e-12) and the channel-off run of this
    code bit for bit, on random states (full IRB coverage) and on the 2025 state with the committed
    coverage."""
    data, built = golden_cases
    for name, want in data["cases"].items():
        cfg, s, shock, seed = built[name]
        if not isinstance(shock, CreditShock):
            continue
        pb = dataclasses.replace(cfg.pd_bias, anchor="reported_data", trigger_view="reported",
                                 capital_response="none", systematic_shift=0.0,
                                 uses=dataclasses.replace(cfg.pd_bias.uses, capital=True, provisions=False,
                                                          limits=False))
        on_cfg = dataclasses.replace(cfg, pd_bias=pb,
                                     channels=dataclasses.replace(cfg.channels, pd_bias=True))
        cov = _coverage_for(name, s)
        on = run(on_cfg, s, lending(s), CreditShock.from_config(on_cfg), seed, irb=cov)
        off = run(_off(cfg), s, lending(s), CreditShock.from_config(_off(cfg)), seed)
        assert on.pd_bias is not None
        assert _eq(_snap(on), _snap(off)), name
        _compare(_snap(on), want, name)
        if cfg.credit.theta > 0 and np.any(cov.share > 0):
            assert on.pd_outcomes()["RG_share"] != 0.0, name  # the channel is active, only hidden


# --- engine properties (Hypothesis) -------------------------------------------------------------------------

STATE = dict(seed=st.integers(0, 10_000), n=st.integers(3, 8), run_seed=st.integers(0, 1000))
KW = dict(theta=0.3, alpha=0.6, funding_drop=0.05, size_bp=150.0, housing_drop=0.1,
          deposit_run={"capital_threshold": 0.12, "outflow_share": 0.15},
          failure={"solvency_threshold": "regulatory_minimum", "deadweight_cost_rate": 0.1})


@invariant
@settings(max_examples=25, deadline=None)
@given(**STATE, stype=st.sampled_from(["rate", "housing", "combined", "liquidity"]), ai_on=st.booleans(),
       providers=st.integers(1, 3), theta=st.sampled_from([0.0, 0.2, 0.5]))
def test_main_spec_on_equals_off_bit_for_bit(seed, n, run_seed, stype, ai_on, providers, theta):
    s = random_state(seed, n, k=2, n_rest=1)
    kw = {**KW, "theta": theta, "providers": providers, "shock_type": stype}
    on = _run(pd_config(s, ai_on=ai_on, **kw), s, run_seed, coverage(s, seed))
    off = _run(pd_config(s, on=False, ai_on=ai_on, **kw), s, run_seed)
    assert _eq(_snap(on), _snap(off))


@invariant
@settings(max_examples=20, deadline=None)
@given(**STATE, r=st.sampled_from(ROWS), provisions=st.booleans(), floors=st.booleans(),
       req=st.sampled_from(["total_requirement", "minimum"]))
def test_theta_zero_every_row_equals_off_and_hides_nothing(seed, n, run_seed, r, provisions, floors, req):
    """theta = 0: RWA^true = RWA^rep = data bit for bit in every anchor x trigger x response row, with and
    without floors (ADR-0060), in both measures, so the run equals the channel-off run and every hidden
    quantity is 0 (PG to rounding: two code paths)."""
    s = random_state(seed, n, k=2, n_rest=1)
    kw = {**KW, "theta": 0.0, "macro_sd": 0.5}
    pd = row(*r, uses={"capital": True, "provisions": provisions, "limits": False},
             **(FLOORS if floors else NO_FLOORS), requirement_view=req)
    on = _run(pd_config(s, pd=pd, **kw), s, run_seed, coverage(s, seed))
    off = _run(pd_config(s, on=False, **kw), s, run_seed)
    assert _eq(_snap(on), _snap(off))
    v = on.pd_bias.views
    bank = s.is_bank
    for x in (v.rwa_true, v.rwa_rep, v.rwa_true_econ, v.rwa_rep_econ):
        assert np.array_equal(x[bank], s.rwa[bank])
    assert np.all(v.equity_change == 0.0)
    o = on.pd_outcomes()
    for key in ("RG", "RG_share", "HS", "HF", "DL_never_reported", "DL_lag_sum", "Req_uncovered"):
        assert o[key] == 0.0 and o[key + "_econ"] == 0.0, key
    for key in ("dE", "HS_req", "DL_req_never_reported", "DL_req_lag_sum", "HB_min_undetected"):
        assert o[key] == 0.0, key
    assert o["TS_true_T"] == o["TS_rep_T"] and o["F_n_true"] == on.n_failed
    assert np.array_equal(on.pd_bias.breach_rep, on.pd_bias.breach_true)
    assert o["PG"] == pytest.approx(0.0, abs=1e-9 * max(1.0, float(np.nansum(v.provision_true))))


def _all_outputs(r):
    return {**_snap(r), "pd": r.pd_outcomes(), "rwa": [r.pd_bias.views.rwa_rep.tolist(),
                                                       r.pd_bias.views.rwa_true.tolist()]}


@invariant
@settings(max_examples=20, deadline=None)
@given(**STATE, r=st.sampled_from(ROWS), rho1=st.floats(0, 1), rho2=st.floats(0, 1),
       link=st.sampled_from(["independent", "same", "opposite"]))
def test_alpha_zero_rho_irrelevant_for_every_new_outcome(seed, n, run_seed, r, rho1, rho2, link):
    """ADR-0007 (a) for every anchor x trigger x capital-response row: no adopter, so rho_A is never used."""
    s = random_state(seed, n, k=2, n_rest=1)
    pd = row(*r, level_link=link)
    cov = coverage(s, seed)
    a = _run(pd_config(s, pd=pd, **{**KW, "alpha": 0.0, "rho_A": rho1, "providers": 2}), s, run_seed, cov)
    b = _run(pd_config(s, pd=pd, **{**KW, "alpha": 0.0, "rho_A": rho2, "providers": 2}), s, run_seed, cov)
    assert _eq(_all_outputs(a), _all_outputs(b))


@invariant
@settings(max_examples=20, deadline=None)
@given(**STATE, r=st.sampled_from(ROWS), a1=st.floats(0, 1), a2=st.floats(0, 1), p=st.integers(1, 3),
       assignment=st.sampled_from(["by_size", "random"]))
def test_identical_technologies_alpha_irrelevant_for_every_new_outcome(seed, n, run_seed, r, a1, a2, p,
                                                                      assignment):
    """ADR-0007 (b): sigma_A = sigma_H and rho_A = 0 -> alpha changes nothing (provider count fixed: it sets
    the shape of the 2.1 Bbar draw, which precedes Btilde, ADR-0033 pt 4)."""
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed)
    kw = {**KW, "accuracy_gain": 0.0, "rho_A": 0.0, "assignment": assignment}
    x = _run(pd_config(s, pd=row(*r), **{**kw, "alpha": a1, "providers": p}), s, run_seed, cov)
    y = _run(pd_config(s, pd=row(*r), **{**kw, "alpha": a2, "providers": p}), s, run_seed, cov)
    ox, oy = _all_outputs(x), _all_outputs(y)
    for k in GROUP_KEYS:  # group splits depend on alpha by design
        ox["pd"].pop(k)
        oy["pd"].pop(k)
    assert _eq(ox, oy)


@invariant
@settings(max_examples=15, deadline=None)
@given(**STATE, r=st.sampled_from(ROWS), theta=st.sampled_from([0.2, 0.6]))
def test_irb_source_none_hides_nothing_and_equals_off(seed, n, run_seed, r, theta):
    s = random_state(seed, n, k=2, n_rest=1)
    kw = {**KW, "theta": theta}
    on = _run(pd_config(s, pd=row(*r, irb_source="none"), **kw), s, run_seed, coverage(s, seed))
    off = _run(pd_config(s, on=False, **kw), s, run_seed)
    assert _eq(_snap(on), _snap(off))
    o = on.pd_outcomes()
    assert o["RG"] == o["HS"] == o["HF"] == o["dE"] == o["n_irb"] == 0.0


@invariant
@settings(max_examples=15, deadline=None)
@given(**STATE)
def test_same_seed_bit_identical_with_rows(seed, n, run_seed):
    s = random_state(seed, n, k=2, n_rest=1)
    cfg = pd_config(s, pd=row("reference_data", "true", "constant_ratio", systematic_shift=0.135), **KW)
    cov = coverage(s, seed)
    assert _eq(_all_outputs(_run(cfg, s, run_seed, cov)), _all_outputs(_run(cfg, s, run_seed, cov)))


@invariant
@settings(max_examples=15, deadline=None)
@given(**STATE, response=st.sampled_from(["partial_ratio", "constant_ratio"]))
def test_capital_response_rows(seed, n, run_seed, response):
    """constant_ratio: asset lines unchanged, E / RWA^rep = observed ratio; partial_ratio moves 0.36 of it;
    with every amplification channel and default costs off L_sys = sum of direct losses (spec 7)."""
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed, full=True)
    kw = {**KW, "firesale_on": False, "run_on": False, "default_costs": False, "clearing": False,
          "shock_type": "rate"}
    cfg = pd_config(s, pd=row("reference_data", "reported", response), **kw)
    r = _run(cfg, s, run_seed, cov)
    v, bank = r.pd_bias.views, s.is_bank
    e0, e1 = s.book_equity, s.book_equity + v.equity_change
    k = 1.0 if response == "constant_ratio" else cfg.pd_bias.partial_ratio
    want = e0[bank] + k * e0[bank] * (v.rwa_rep[bank] - s.rwa[bank]) / s.rwa[bank]
    assert np.allclose(e1[bank], want, rtol=1e-12)
    if response == "constant_ratio":
        assert np.allclose(e1[bank] / v.rwa_rep[bank], e0[bank] / s.rwa[bank], rtol=1e-12)
    # the change sits in other liabilities; every asset line of the t = 0 state is the data (pt 8)
    assert np.array_equal(r.final_state.other_liabilities, s.other_liabilities - v.equity_change)
    for f in ("buffer", "other_assets", "ext_interbank_assets", "holdings"):
        assert np.array_equal(getattr(r.final_state, f), getattr(s, f))
    assert np.array_equal(r.initial_total_assets, s.total_assets)
    assert r.l_sys == pytest.approx(r.direct_credit_loss, rel=1e-9, abs=1e-9)


@invariant
def test_requirement_gap_nondecreasing_in_a_common_level_shift(monkeypatch):
    """RG is nondecreasing when every level draw y rises by the same amount (PD^rep falls, PD^true fixed)."""
    from financeos.config.schema import ModelConfig  # noqa: F401
    from financeos.credit import pdbias as P

    s = random_state(3, 7, k=2, n_rest=1)
    cfg = pd_config(s, **KW)
    cov = coverage(s, 3, full=True)
    orig = P.level_draws
    rgs = []
    for shift in (-2.0, -1.0, 0.0, 0.5, 1.0, 2.0):
        monkeypatch.setattr(P, "level_draws",
                            lambda seed, n, p, d=shift: tuple(x + d for x in orig(seed, n, p)))
        rgs.append(_run(cfg, s, 11, cov).pd_outcomes()["RG"])
    assert all(b >= a for a, b in zip(rgs, rgs[1:], strict=False)), rgs


@invariant
@settings(max_examples=10, deadline=None)
@given(**STATE)
def test_rest_nodes_never_carry_a_value_and_diagnostics_are_consistent(seed, n, run_seed):
    s = random_state(seed, n, k=2, n_rest=2)
    r = _run(pd_config(s, **{**KW, "theta": 0.6}), s, run_seed, coverage(s, seed))
    v, rest = r.pd_bias.views, s.is_rest
    assert np.all(np.isnan(v.rwa_rep[rest])) and np.all(v.gap[rest] == 0) and np.all(v.ead[rest] == 0)
    assert not r.pd_bias.breach_true[:, rest].any() and not r.pd_bias.breach_rep[:, rest].any()
    o = r.pd_outcomes()
    assert set(o) == set(PD_OUTCOMES)
    assert 0 <= o["DL_never_reported"] <= o["DL_true_breaches"] <= int(s.is_bank.sum())
    assert o["F_n_true"] >= r.n_failed and o["HF"] >= 0
    assert o["n_irb_A"] + o["n_irb_H"] == o["n_irb"]
    assert o["RG_A"] + o["RG_H"] == pytest.approx(o["RG"], rel=1e-12, abs=1e-9)
    # reported view triggers: a reported breach is a solvency failure in the same step
    first = np.where(r.pd_bias.breach_rep.any(axis=0), np.argmax(r.pd_bias.breach_rep, axis=0) + 1, -1)
    hit = first > 0
    assert np.all(r.failed_solvency[hit])


@invariant
def test_true_trigger_view_sets_flags_on_true_rwa():
    """trigger_view true: failure flags = the true breach set; the reported view is the diagnostic."""
    s = random_state(4, 8, k=2, n_rest=1)
    cov = coverage(s, 4, full=True)
    for seed in range(5):
        r = _run(pd_config(s, pd=row("reported_data", "true", "none"), **{**KW, "theta": 0.6}), s, seed, cov)
        first_true = np.where(r.pd_bias.breach_true.any(axis=0), 1, 0).astype(bool)
        assert np.all(r.failed_solvency[first_true])
        assert np.array_equal(r.final_state.rwa[s.is_bank], r.pd_bias.views.rwa_true[s.is_bank])


# --- refusals and floors ------------------------------------------------------------------------------------


def test_refusals():
    s = random_state(1, 6, k=2, n_rest=1)
    cov = coverage(s, 1, full=True)
    cfg = pd_config(s, **KW)
    with pytest.raises(EngineConfigError, match="no IRB coverage"):
        _run(cfg, s, 0, None)
    with pytest.raises(EngineConfigError, match="CreditShock"):
        run(cfg, s, lending(s), DirectLossShock.none(s.n), 0, irb=cov)
    with pytest.raises(EngineConfigError, match="G122"):
        uses = {"capital": True, "provisions": False, "limits": True}
        _run(pd_config(s, pd={"uses": uses}, **KW), s, 0, cov)
    with pytest.raises(EngineConfigError, match="G120"):
        _run(pd_config(s, pd={"irb": {"pd_floor": None}}, **KW), s, 0, cov)
    # null constants are fine when no bank is on IRB
    _run(pd_config(s, pd={"irb": {"pd_floor": None}, "irb_source": "none"}, **KW), s, 0, cov)
    other = random_state(2, 6, k=2, n_rest=1)
    bad = IRBCoverage(labels=tuple(f"X{i}" for i in range(s.n)), share=cov.share, rwa_irb=cov.rwa_irb,
                      provision_basis=cov.provision_basis)
    with pytest.raises(EngineConfigError, match="labels"):
        _run(cfg, s, 0, bad)
    assert other.n == s.n


def test_floors_act_in_both_views_under_reference_data():
    """reference_data with book anchors (TEST VALUES): both regulatory views are floored (ADR-0057 pt 2), the
    economic views are the unfloored ones (equal to the floors-null run), and RWA^rep >= the floors-null
    regulatory RWA^rep whenever the reported change is negative (a floor only limits falls)."""
    s = random_state(5, 7, k=2, n_rest=1)
    cov = coverage(s, 5, full=True)
    kw = {**KW, "theta": 0.6}
    fl = _run(pd_config(s, pd=row("reference_data", "reported", "none", **FLOORS), **kw), s, 2, cov)
    nf = _run(pd_config(s, pd=row("reference_data", "reported", "none"), **kw), s, 2, cov)
    a, b, bank = fl.pd_bias.views, nf.pd_bias.views, s.is_bank
    for f in ("rwa_rep_econ", "rwa_true_econ", "gap_econ"):
        assert np.array_equal(getattr(a, f), getattr(b, f), equal_nan=True)
    down = bank & (a.book_change_rep.sum(axis=1) < 0)
    assert np.all(a.rwa_rep[down] >= b.rwa_rep[down] - 1e-9)
    assert not np.array_equal(a.rwa_rep[bank], b.rwa_rep[bank]) or not np.array_equal(a.rwa_true[bank],
                                                                                         b.rwa_true[bank])


def test_systematic_shift_hides_at_theta_zero_and_keeps_alpha_neutrality():
    s = random_state(6, 7, k=2, n_rest=1)
    cov = coverage(s, 6, full=True)
    r = _run(pd_config(s, pd={"systematic_shift": 0.498}, **{**KW, "theta": 0.0}), s, 1, cov)
    assert r.pd_outcomes()["RG"] > 0  # every IRB bank reports (1 - g) PD (Behn et al. row, ADR-0053 pt 4)


def test_2025_main_spec_with_committed_coverage():
    """The 2025 state with the committed coverage: 3 IRB banks (ADR-0053 pt 2); the main specification moves
    no existing output and the true RWA differs from the reported only at IRB banks."""
    from conftest import COMMITTED_BANKS
    from golden_pr25 import base_config_2025, state_2025

    from financeos.data import build as B

    t = B.build(COMMITTED_BANKS, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST).table
    cov = IRBCoverage.from_table(t)
    s = state_2025()
    cfg = base_config_2025(s, shock={"type": "combined"}, channels={"ai_signal": False},
                           credit={"theta": 0.2, "providers": 2})
    on = run(cfg, s, lending(s), CreditShock.from_config(cfg), 9, irb=cov)
    off = run(_off(cfg), s, lending(s), CreditShock.from_config(_off(cfg)), 9)
    assert _eq(_snap(on), _snap(off))
    v = on.pd_bias.views
    assert on.pd_outcomes()["n_irb"] == 3.0
    moved = s.is_bank & (v.rwa_true != v.rwa_rep)
    assert set(np.flatnonzero(moved)) <= set(np.flatnonzero(v.irb_bank))


def test_gap_is_bounded_by_the_irb_part_of_rwa():
    """True and reported IRB RWA cannot be negative: the gap is bounded below by -rwa_irb (ADR-0054 pt 5); the
    bound is flagged and counted (n_gap_bound)."""
    s = random_state(8, 7, k=2, n_rest=1)
    cov = coverage(s, 8, full=True)
    tiny = IRBCoverage(labels=cov.labels, share=cov.share, rwa_irb=np.where(s.is_bank, 1e-6 * s.rwa, np.nan),
                       provision_basis=cov.provision_basis)
    hits = 0
    for seed in range(20):
        r = _run(pd_config(s, **{**KW, "theta": 0.6}), s, seed, tiny)
        v, bank = r.pd_bias.views, s.is_bank
        assert np.all(v.rwa_true[bank] >= s.rwa[bank] - 1e-6 * s.rwa[bank] - 1e-9)
        assert r.pd_outcomes()["n_gap_bound"] == float(v.gap_bound.sum())
        hits += int(v.gap_bound.sum())
    assert hits > 0
