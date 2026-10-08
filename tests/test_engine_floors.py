"""Floors in both views (ADR-0057), the requirement view (ADR-0058) and their implementation (ADR-0060).

Golden: tests/data/golden_pr27.json was written by the engine at 2d3b9ac before any change of this
implementation (tests/golden_pr27.py). Every parameter value on random states is a TEST VALUE; the 2025 cases
use base.yaml and the committed bank table. No output here is a result.
"""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from engine_helpers import lending, random_state
from hypothesis import given, settings
from hypothesis import strategies as st

from financeos.credit.decisions import CreditShock
from financeos.credit.pdbias import IRBCoverage, floored_rwa
from financeos.engine.run import PD_BASE, run

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from golden_pr27 import GOLDEN as GOLDEN27  # noqa: E402
from test_engine_pdbias import FLOORS, KW, NO_FLOORS, _compare, _eq, _run, _snap, coverage, pd_config, row  # noqa: E402

invariant = pytest.mark.invariant


# --- golden: losses unchanged, economic measure = the 2d3b9ac PD outputs ---------------------------------


@pytest.fixture(scope="module")
def golden27():
    from golden_pr27 import PD_ROWS, base_cases, coverage_test, table_2025, with_rows

    data = json.loads(GOLDEN27.read_text())
    cov25 = IRBCoverage.from_table(table_2025())
    cases = {name: (cfg, s, seed, cov25 if kind == "table" else coverage_test(s, full=True))
             for name, cfg, s, seed, kind in base_cases()}
    assert set(cases) == set(data["cases"])
    return data, cases, PD_ROWS, with_rows


def _econ(pd: dict) -> dict:
    shared = ("PG", "dE", "n_irb", "n_irb_A", "n_irb_H")
    return {k: pd[f"{k}_econ"] for k in PD_BASE} | {k: pd[k] for k in shared}


def _close(got: dict, want: dict, where: str) -> None:
    for k, w in want.items():
        g = got[k]
        # abs 1e-9 CHF mn: RG-type outcomes are differences of RWA sums (~1e5), so the platform's libm and
        # summation order (golden written on Linux, also run on macOS arm) move them by ~1e-11
        assert g == pytest.approx(w, rel=1e-12, abs=1e-9), f"{where}.{k}"


@invariant
def test_golden27_rows_with_floors_null(golden27):
    """Every case x PD row with both floors null: the loss outcomes, the views' economic RWA and every
    economic PD outcome equal the 2d3b9ac outputs (1e-12). On random states (no book anchors) the regulatory
    measure equals the economic one, so the plain names equal the stored outputs too (ADR-0060 pts 3, 5,
    8)."""
    data, cases, rows, with_rows = golden27
    for name, case in data["cases"].items():
        cfg, s, seed, cov = cases[name]
        for r, want in case.items():
            c = with_rows(cfg, rows[r])
            if "error" in want:
                with pytest.raises(ValueError):
                    run(c, s, s.network.T.copy(), CreditShock.from_config(c), seed, irb=cov)
                continue
            got = run(c, s, s.network.T.copy(), CreditShock.from_config(c), seed, irb=cov)
            where = f"{name}.{r}"
            _close(got.outcomes(), want["outcomes"], where)
            v = got.pd_bias.views
            _compare(v.rwa_rep_econ.tolist(), want["rwa_rep"], where + ".rwa_rep_econ")
            _compare(v.rwa_true_econ.tolist(), want["rwa_true"], where + ".rwa_true_econ")
            assert v.gap_bound_econ.tolist() == want["gap_bound"], where
            assert got.failed_solvency.tolist() == want["failed_solvency"], where
            _close(_econ(got.pd_outcomes()), want["pd"], where + ".econ")
            if not np.any(cov.has_book):
                _close({k: got.pd_outcomes()[k] for k in want["pd"]}, want["pd"], where + ".reg")
                assert got.pd_bias.breach_true.tolist() == want["breach_true"], where
                assert got.pd_bias.breach_rep.tolist() == want["breach_rep"], where
            if "full" in want:
                _compare(_snap(got), want["full"], where + ".full")


@invariant
def test_golden27_main_spec_with_base_floors_moves_no_loss(golden27):
    """The main specification with base.yaml's floors (mortgage 0.60, output floor `bank`) and requirement
    view: every loss output equals the 2d3b9ac main row (the state is untouched); the economic PD outcomes
    equal the stored ones; only the regulatory and requirement diagnostics differ (ADR-0060)."""
    data, cases, rows, with_rows = golden27
    for name, case in data["cases"].items():
        if not name.startswith("pd2025"):
            continue
        cfg, s, seed, cov = cases[name]
        c = with_rows(cfg, rows["main"])
        pb = dataclasses.replace(c.pd_bias, mortgage_floor=0.60, output_floor="bank",
                                 requirement_view="total_requirement")
        c = dataclasses.replace(c, pd_bias=pb)
        got = run(c, s, s.network.T.copy(), CreditShock.from_config(c), seed, irb=cov)
        want = case["main"]
        _compare(_snap(got), want["full"], name)
        _close(_econ(got.pd_outcomes()), want["pd"], name)
        v = got.pd_bias.views
        assert np.array_equal(v.rwa_rep[s.is_bank], s.rwa[s.is_bank])


# --- floored_rwa: no-op, nesting, ADR-0057 pt 5 inequality (ADR-0060 pt 9) ----------------------------------

FIN = st.floats(min_value=-5e4, max_value=5e4, allow_nan=False, allow_infinity=False)
POS = st.floats(min_value=1.0, max_value=5e4, allow_nan=False, allow_infinity=False)


def _one(rwa, pm, pc, sm, sc, x0, a, f_of, fm, dm, dc):
    """One bank with book anchors; returns floored_rwa's value."""
    out, _ = floored_rwa(np.array([rwa]), np.array([[dm, dc]]), has_book=np.array([True]),
                         prefloor=np.array([[pm, pc]]), sa_book=np.array([[sm, sc]]),
                         rwa_pre_of=np.array([x0]),
                         rwa_sa_total=np.array([a]), f_of=np.array([f_of]), mortgage_floor=fm,
                         lo_total=np.array([-np.inf]))
    return float(out[0])


@invariant
@settings(max_examples=200, deadline=None)
@given(pc=POS, ac=st.floats(0.0, 2e4), dc=FIN)
def test_corporate_floor_row_absorbs_the_first_a_c(pc, ac, dc):
    """ADR-0085: with the corporate book floored at P_c + a_c (the disclosed adjustment), a corporate change D
    reaches the RWA only as max(P_c + D, 0, P_c + a_c) - (P_c + a_c) when a_c > 0; a_c = 0, NaN or None is the
    main form (the floor's level is then unknown and at most P_c)."""

    def one(adj):
        out, _ = floored_rwa(np.array([1e5]), np.array([[0.0, dc]]), has_book=np.array([True]),
                             prefloor=np.array([[1e3, pc]]), sa_book=np.array([[2e3, pc]]),
                             rwa_pre_of=np.array([1e5]), rwa_sa_total=np.array([1e5]),
                             f_of=np.array([np.nan]), mortgage_floor=None, lo_total=np.array([-np.inf]),
                             corporate_floor_adj=adj)
        return float(out[0])

    base = one(None)
    assert base == pytest.approx(1e5 + max(pc + dc, 0.0) - pc, rel=1e-12, abs=1e-9)
    assert one(np.array([0.0])) == base
    want = 1e5 + max(pc + dc, 0.0, pc + ac) - (pc + ac) if ac > 0 else base
    assert one(np.array([ac])) == pytest.approx(want, rel=1e-12, abs=1e-9)
    assert one(np.array([np.nan])) == base  # not identified (ADR-0085 pt 2): no corporate floor


@invariant
@settings(max_examples=300, deadline=None)
@given(pm=POS, pc=POS, ratio_m=st.floats(1.0, 4.0), ratio_c=st.floats(1.0, 2.0), dm=FIN, dc=FIN,
       fm=st.sampled_from([None, 0.60, 0.65, 0.70, 0.725]), f_of=st.sampled_from([np.nan, 0.725, 0.80]),
       a_ratio=st.floats(1.0, 1.4), other=st.floats(0.0, 5e4))
def test_inequality_of_adr_0057_pt5(pm, pc, ratio_m, ratio_c, dm, dc, fm, f_of, a_ratio, other):
    """Per floored book: B(D) <= max(B(0) + D, B(0)) (regulatory true <= max(economic, reported)). At the
    bank total: the same when the book changes share a sign; always RWA_reg <= rwa + max(0, max(D_m, 0) +
    max(D_c, -P_c));
    and the reported view (D = 0) is rwa bit for bit."""
    sm, sc = pm * ratio_m, pc * ratio_c
    x0 = pm + pc + other
    a = x0 * a_ratio
    rwa = max(x0, (f_of * a) if np.isfinite(f_of) else -np.inf)
    floor_m = 0.0 if fm is None else fm * sm

    def book(d):
        return max(max(pm + d, 0.0), floor_m)

    assert book(dm) <= max(book(0.0) + dm, book(0.0)) + 1e-9 * max(1.0, abs(dm), pm)
    reg = _one(rwa, pm, pc, sm, sc, x0, a, f_of, fm, dm, dc)
    tol = 1e-9 * max(1.0, abs(dm), abs(dc), rwa)
    econ = rwa + dm + dc
    if (dm >= 0 and dc >= 0) or (dm <= 0 and dc <= 0):
        assert reg <= max(econ, rwa) + tol
    assert reg <= rwa + max(0.0, max(dm, 0.0) + max(dc, -pc)) + tol  # corporate book IRB RWA >= 0
    assert _one(rwa, pm, pc, sm, sc, x0, a, f_of, fm, 0.0, 0.0) == rwa


def test_opposite_signs_can_exceed_both_measures():
    """ADR-0060 pt 9: with a binding mortgage floor, D_m < 0 < D_c, the floor removes the mortgage decrease
    and the regulatory true RWA exceeds both the economic and the reported value (TEST VALUES)."""
    pm, sm, pc, sc = 100.0, 400.0, 200.0, 300.0  # floor 0.6 x 400 = 240 > 100: binds
    x0 = 1000.0
    reg = _one(x0, pm, pc, sm, sc, x0, x0, np.nan, 0.60, -50.0, 30.0)
    assert reg == pytest.approx(x0 + 30.0)
    assert reg > max(x0 + (-50.0 + 30.0), x0)


@invariant
@settings(max_examples=200, deadline=None)
@given(pm=POS, pc=POS, dm=st.floats(-0.9, 5.0), dc=st.floats(-0.9, 5.0))
def test_floors_that_do_not_bind_are_a_no_op(pm, pc, dm, dc):
    """A floor below every book value it could meet changes nothing, bit for bit (both floors)."""
    x0 = 3.0 * (pm + pc)
    a = 1.2 * x0
    d_m, d_c = dm * pm, dc * pc
    off = _one(x0, pm, pc, 2 * pm, 2 * pc, x0, a, np.nan, None, d_m, d_c)
    on = _one(x0, pm, pc, 2 * pm, 2 * pc, x0, a, 1e-9, 1e-9, d_m, d_c)
    assert on == off


def test_pass_through_threshold_on_the_2025_data():
    """ADR-0057 pt 6 on the committed anchors: below f_m S_m / P_m the mortgage change reaches no
    requirement (the output floor off to isolate the sectoral floor); just above it, it does."""
    from golden_pr27 import table_2025

    cov = IRBCoverage.from_table(table_2025())
    hb = np.flatnonzero(cov.has_book)
    assert hb.size == 3
    for i in hb:
        pm, sm = cov.prefloor[i, 0], cov.sa_book[i, 0]
        factor = 0.60 * sm / pm
        args = dict(has_book=np.array([True]), prefloor=cov.prefloor[i:i + 1], sa_book=cov.sa_book[i:i + 1],
                    rwa_pre_of=cov.rwa_pre_of[i:i + 1], rwa_sa_total=cov.rwa_sa_total[i:i + 1],
                    f_of=np.array([np.nan]), mortgage_floor=0.60, lo_total=np.array([-np.inf]))
        rwa = np.array([1000.0])
        below, _ = floored_rwa(rwa, np.array([[(factor - 1.0) * pm * 0.999, 0.0]]), **args)
        above, _ = floored_rwa(rwa, np.array([[(factor - 1.0) * pm * 1.01, 0.0]]), **args)
        assert below[0] == rwa[0] and above[0] > rwa[0]


# --- engine properties with floors (Hypothesis): ADR-0007 neutralities, no-op ----------------------------

STATE = dict(seed=st.integers(0, 10_000), n=st.integers(3, 8), run_seed=st.integers(0, 1000))
ROWS_F = [("reported_data", "reported", "none"), ("reported_data", "true", "none"),
          ("reference_data", "reported", "constant_ratio"), ("reference_data", "true", "partial_ratio")]


def _out(r):
    v = r.pd_bias.views
    return {**_snap(r), "pd": r.pd_outcomes(),
            "rwa": [x.tolist() for x in (v.rwa_rep, v.rwa_true, v.rwa_rep_econ, v.rwa_true_econ)]}


@invariant
@settings(max_examples=20, deadline=None)
@given(**STATE, r=st.sampled_from(ROWS_F), rho1=st.floats(0, 1), rho2=st.floats(0, 1),
       req=st.sampled_from(["total_requirement", "minimum"]))
def test_alpha_zero_rho_irrelevant_with_floors(seed, n, run_seed, r, rho1, rho2, req):
    s = random_state(seed, n, k=2, n_rest=1)
    pd = row(*r, **FLOORS, requirement_view=req)
    cov = coverage(s, seed)
    a = _run(pd_config(s, pd=pd, **{**KW, "alpha": 0.0, "rho_A": rho1, "providers": 2}), s, run_seed, cov)
    b = _run(pd_config(s, pd=pd, **{**KW, "alpha": 0.0, "rho_A": rho2, "providers": 2}), s, run_seed, cov)
    assert _eq(_out(a), _out(b))


@invariant
@settings(max_examples=20, deadline=None)
@given(**STATE, r=st.sampled_from(ROWS_F), a1=st.floats(0, 1), a2=st.floats(0, 1), p=st.integers(1, 3))
def test_identical_technologies_alpha_irrelevant_with_floors(seed, n, run_seed, r, a1, a2, p):
    from test_engine_pdbias import GROUP_KEYS

    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed)
    kw = {**KW, "accuracy_gain": 0.0, "rho_A": 0.0}
    x = _run(pd_config(s, pd=row(*r, **FLOORS), **{**kw, "alpha": a1, "providers": p}), s, run_seed, cov)
    y = _run(pd_config(s, pd=row(*r, **FLOORS), **{**kw, "alpha": a2, "providers": p}), s, run_seed, cov)
    ox, oy = _out(x), _out(y)
    for k in GROUP_KEYS:
        ox["pd"].pop(k)
        oy["pd"].pop(k)
    assert _eq(ox, oy)


@invariant
@settings(max_examples=15, deadline=None)
@given(**STATE, r=st.sampled_from(ROWS_F), theta=st.sampled_from([0.2, 0.6]))
def test_non_binding_floors_are_a_no_op_in_the_engine(seed, n, run_seed, r, theta):
    """Floors of 1e-9 (below every book value) give the floors-null run bit for bit, both views."""
    s = random_state(seed, n, k=2, n_rest=1)
    cov = coverage(s, seed)
    kw = {**KW, "theta": theta}
    a = _run(pd_config(s, pd=row(*r, **NO_FLOORS), **kw), s, run_seed, cov)
    b = _run(pd_config(s, pd=row(*r, output_floor=1e-9, mortgage_floor=1e-9), **kw), s, run_seed, cov)
    va, vb = a.pd_bias.views, b.pd_bias.views
    if np.any(va.gap_bound):  # a book at its non-negativity bound meets the tiny floor (binding case)
        return
    assert _eq(_out(a), _out(b)) and np.array_equal(vb.rwa_true, va.rwa_true, equal_nan=True)


# --- requirement view (ADR-0058) --------------------------------------------------------------------------


def _cfg_2025(**pd):
    from golden_pr25 import base_config_2025, state_2025

    s = state_2025()
    cfg = base_config_2025(s, shock={"type": "combined"}, channels={"ai_signal": False},
                           credit={"theta": 0.2, "providers": 2}, pd_bias=pd)
    return s, cfg


def test_requirement_view_on_the_2025_state():
    """9 banks with r_i (postfinance missing), r_i > f_E so TS_req >= TS; the view and the floors change no
    loss; requirement_view `minimum` gives TS_req = TS exactly."""
    from golden_pr27 import table_2025

    cov = IRBCoverage.from_table(table_2025())
    s, cfg = _cfg_2025()
    base = run(cfg, s, lending(s), CreditShock.from_config(cfg), 3, irb=cov)
    o = base.pd_outcomes()
    assert (o["n_req"], o["n_req_missing"]) == (9.0, 1.0)
    assert o["TS_req_rep_0"] >= o["TS_rep_0"] and o["TS_req_true_T"] >= o["TS_true_T"]
    s2, cfg2 = _cfg_2025(requirement_view="minimum", mortgage_floor=None, output_floor=None)
    alt = run(cfg2, s2, lending(s2), CreditShock.from_config(cfg2), 3, irb=cov)
    assert _eq(_snap(alt), _snap(base))
    oa = alt.pd_outcomes()
    for v, t in (("rep", "0"), ("true", "0"), ("rep", "T"), ("true", "T")):
        assert oa[f"TS_req_{v}_{t}"] == oa[f"TS_{v}_{t}"]
    assert oa["n_req"] == 10.0 and oa["n_req_missing"] == 0.0


def test_requirement_numerator_regulatory_capital():
    """ADR-0084: the requirement view's numerator is net worth plus each bank's disclosed regulatory capital
    minus its book equity; at t = 0 every bank's capital / RWA is its disclosed ratio, losses move it one
    for one, and `book_equity` reproduces the pd_pilot_v2 definition; no loss changes."""
    from golden_pr27 import table_2025

    t = table_2025()
    cov = IRBCoverage.from_table(t)
    bank = np.asarray(t.node_type == "bank")
    off = cov.capital_offset
    assert np.all(np.isfinite(off[bank])) and np.all(np.isnan(off[~bank]))
    k0 = t.equity.to_numpy() + off
    rwa = t.rwa.to_numpy()
    assert np.allclose((k0 / rwa)[bank], t.regulatory_capital.to_numpy()[bank] / rwa[bank])
    s, cfg = _cfg_2025()
    assert cfg.pd_bias.requirement_numerator == "regulatory_capital"
    reg = run(cfg, s, lending(s), CreditShock.from_config(cfg), 3, irb=cov)
    s2, cfg2 = _cfg_2025(requirement_numerator="book_equity")
    book = run(cfg2, s2, lending(s2), CreditShock.from_config(cfg2), 3, irb=cov)
    assert _eq(_snap(reg), _snap(book))  # the numerator is diagnostic only
    v, nw0, nwT = reg.pd_bias.views, reg.pd_bias.net_worth_0, reg.net_worth
    r = np.where(bank & np.isfinite(v.requirement), v.requirement, 0.0)
    has = bank & np.isfinite(v.requirement)
    rep = np.where(bank, v.rwa_rep, 0.0)
    o, ob = reg.pd_outcomes(), book.pd_outcomes()
    want0 = float(np.where(has, np.maximum(0.0, r * rep - (nw0 + np.nan_to_num(off))), 0.0).sum())
    wantT = float(np.where(has, np.maximum(0.0, r * rep - (nwT + np.nan_to_num(off))), 0.0).sum())
    assert o["TS_req_rep_0"] == pytest.approx(want0, rel=1e-12, abs=1e-9)
    assert o["TS_req_rep_T"] == pytest.approx(wantT, rel=1e-12, abs=1e-9)
    bwant = float(np.where(has, np.maximum(0.0, r * rep - nw0), 0.0).sum())
    assert ob["TS_req_rep_0"] == pytest.approx(bwant, rel=1e-12, abs=1e-9)
    # G136: on book equity one standardised bank is below its r_i at the data; on regulatory capital none is
    assert ob["TS_req_rep_0"] > 0.0 and o["TS_req_rep_0"] == 0.0


@pytest.mark.parametrize("numerator", ["regulatory_capital", "book_equity"])
def test_theta_zero_hides_no_breach_under_stress(numerator):
    """ADR-0089: at theta = 0 the views coincide, so no true 8% breach can be missed by a reported r_i breach
    (r_i > 8%) when both are measured on the same numerator. pd_pilot_v3 (first run, 30 banks, q0.9999) found
    HB_min_undetected > 0 at theta 0: the 8% part was on book NW, the r_i part on regulatory capital."""
    from golden_pr25 import base_config_2025

    from financeos.data import build as B
    from financeos.engine.state import build_state
    from financeos.network.reconstruct import maximum_entropy

    bb = B.build(B.DEFAULT_BANKS_DIR, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST, sample="2025_v2")
    mg = bb.interbank["creditor_exact"]
    s = build_state(bb.table, mg, maximum_entropy(mg.assets, mg.liabilities))
    cov = IRBCoverage.from_table(bb.table)
    q = {"macro_per_bp": 0.009297541214, "macro_per_housing_drop": 12.39672162}
    cfg = base_config_2025(s, bank_sample="2025_v2", shock={"type": "combined"},
                           channels={"ai_signal": False},
                           credit={"theta": 0.0, "providers": 2, "mortgage": q, "corporate": q},
                           pd_bias={"requirement_numerator": numerator})
    breaches = 0.0
    for seed in range(10):
        o = run(cfg, s, lending(s), CreditShock.from_config(cfg), seed, irb=cov).pd_outcomes()
        assert o["HB_min_undetected"] == 0.0 and o["DL_req_never_reported"] == 0.0
        breaches += o["DL_true_breaches"]
    assert breaches > 0  # the stress produces true 8% breaches, so the check is not vacuous


def test_regulatory_true_equals_reported_while_the_mortgage_floor_binds():
    """At the 2025 anchors, with only mortgage coverage moving (corporate shares 0) and the true mortgage IRB
    RWA below f_m S_m, the regulatory gap is exactly 0 while the economic gap is not (ADR-0057 pt 6)."""
    from golden_pr27 import table_2025

    t = table_2025()
    t = t.assign(irb_share_corporate=np.where(t.irb_approach == "irb", 0.0, t.irb_share_corporate))
    cov = IRBCoverage.from_table(t)
    s, cfg = _cfg_2025(output_floor=None)
    hits = 0
    for seed in range(5):
        r = run(cfg, s, lending(s), CreditShock.from_config(cfg), seed, irb=cov)
        v, bank = r.pd_bias.views, s.is_bank
        true_m = cov.prefloor[:, 0] + v.book_change_true[:, 0]
        under = bank & cov.has_book & (true_m < 0.60 * cov.sa_book[:, 0])
        assert np.all(v.gap[under] == 0.0)
        hits += int(np.any(v.gap_econ[under] != 0.0))
    assert hits > 0


def test_irb_source_all_covers_every_sample_bank_in_both_segments():
    """`irb_source: all` (what-if row): coverage 1 in both segments for every sample bank, 0 for rest nodes;
    it ran with shape (n, 1) before the fix of 2026-10-07 (never exercised by a run). Banks without book
    anchors use the total bound and, if SA only, the output floor at output_floor_default (ADR-0060 pt 3)."""
    from golden_pr27 import table_2025

    cov = IRBCoverage.from_table(table_2025())
    s, cfg = _cfg_2025(irb_source="all")
    r = run(cfg, s, lending(s), CreditShock.from_config(cfg), 4, irb=cov)
    v, bank = r.pd_bias.views, s.is_bank
    assert v.coverage.shape == (s.n, 2)
    assert np.all(v.coverage[bank] == 1.0) and np.all(v.coverage[~bank] == 0.0)
    o = r.pd_outcomes()
    assert o["n_irb"] == float(bank.sum())
    sa = bank & ~cov.has_book & np.isfinite(cov.rwa_sa_total)
    assert np.all(v.rwa_true[sa] >= 0.725 * cov.rwa_sa_total[sa] - 1e-9)
