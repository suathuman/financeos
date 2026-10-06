"""`metrics.inference` (spec 01 section 9; ADR-0008 implemented by ADR-0043, test statistic amended by
ADR-0048 pt 1 / ADR-0049): the pre-registered P2 rule.

Checks: welfare, halves, selection ties, the single split on a hand-computed sample (alpha* from half A
only, gap and bootstrap on half B only), the bootstrap p-value (hand-replicated resampling, exact 1 for
identical alphas and for alpha* = 1, small for a strong effect, sane size under a null), the cross-fit as
a reported secondary statistic, Holm on hand-computed p-values, the 80% draw share, every refusal, the
constants against `docs/preregistration.md`, and a full engine case (ADR-0007 neutral cell -> gap exactly
0, not supported). All losses are TEST VALUES.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest
from engine_helpers import credit_config, random_state

from financeos.engine.run import band_for_config
from financeos.metrics import inference as inf
from financeos.metrics.inference import (
    cross_fit,
    halves,
    holm,
    p2_decision,
    p2_test,
    select_alpha,
    single_split,
    welfare,
)
from financeos.metrics.outcomes import CellRuns, run_cell, value_at_risk

ROOT = Path(__file__).resolve().parents[1]
NETS = ("maxent", "acvp", "greedy", "draw_000", "draw_001", "draw_002", "draw_003", "draw_004")
SEEDS = tuple(range(100, 108))


def _cell(losses: np.ndarray, seeds=SEEDS, nets=NETS, digest="d") -> CellRuns:
    return CellRuns(seeds=seeds, networks=nets, values={"L_sys": losses}, system_assets=1e6,
                    network_digests={k: digest + k for k in nets}, state_digest="s")


# --- building blocks --------------------------------------------------------------------------------------


def test_welfare_mean_and_tail_weight():
    x = np.arange(1.0, 101.0)
    assert welfare(x, 0.0) == 50.5
    assert welfare(x, 1.0) == 50.5 + value_at_risk(x, 0.99) == 50.5 + 99.0


def test_halves_are_contiguous_and_need_an_even_count():
    a, b = halves(6)
    assert a.tolist() == [0, 1, 2] and b.tolist() == [3, 4, 5]
    for n in (3, 5, 2):
        with pytest.raises(ValueError):
            halves(n)


def test_selection_takes_the_largest_minimiser_on_ties():
    assert select_alpha([0.0, 0.5, 1.0], [3.0, 2.0, 2.0]) == 1.0
    assert select_alpha([0.0, 0.5, 1.0], [3.0, 2.0, 2.0 + 1e-13]) == 1.0  # relative tie 1e-12
    assert select_alpha([0.0, 0.5, 1.0], [3.0, 2.0, 2.1]) == 0.5


def test_cross_fit_hand_computed_removes_in_sample_bias():
    l1 = np.array([10.0, 12.0, 11.0, 13.0])
    l05 = np.array([8.0, 9.0, 12.0, 14.0])
    cf = cross_fit({0.5: l05, 1.0: l1})
    # half A (10, 12 | 8, 9): alpha* = 0.5; half B (11, 13 | 12, 14): alpha* = 1
    assert cf.alpha_star_a == 0.5 and cf.alpha_star_b == 1.0
    assert cf.gap_b == pytest.approx(12.0 - 13.0) and cf.gap_a == 0.0 and cf.gap == pytest.approx(-0.5)
    assert l1.mean() - l05.mean() == pytest.approx(0.75)  # the in-sample gap would have been +0.75


def test_cross_fit_is_unbiased_under_a_null_where_in_sample_selection_is_not():
    rng = np.random.default_rng(0)
    cf, naive = [], []
    for _ in range(400):
        # no effect (test values)
        losses = {a: rng.normal(10.0, 1.0, 20) for a in (0.0, 0.25, 0.5, 0.75, 1.0)}
        cf.append(cross_fit(losses).gap)
        naive.append(losses[1.0].mean() - min(v.mean() for v in losses.values()))
    se = np.std(cf, ddof=1) / np.sqrt(len(cf))
    assert abs(np.mean(cf)) < 3 * se
    assert np.mean(naive) > 0.2  # selection bias of the in-sample rule (ADR-0008 context)


def test_single_split_hand_computed_uses_half_a_for_the_choice_and_half_b_for_the_gap():
    l1 = np.array([10.0, 12.0, 11.0, 13.0])
    l05 = np.array([8.0, 9.0, 12.0, 14.0])
    sp = single_split({0.5: l05, 1.0: l1})
    # half A (10, 12 | 8, 9): alpha* = 0.5; gap on half B (11, 13 | 12, 14) = 12 - 13
    assert sp.alpha_star == 0.5 and sp.gap == pytest.approx(-1.0)
    # changing half B never changes the choice; changing half A never changes the gap given the choice
    l05_b = l05.copy()
    l05_b[2:] = [0.0, 0.0]
    assert single_split({0.5: l05_b, 1.0: l1}).alpha_star == 0.5
    l1_a = l1.copy()
    l1_a[:2] += 100.0
    assert single_split({0.5: l05, 1.0: l1_a}) == sp


def test_single_split_is_unbiased_under_a_null():
    rng = np.random.default_rng(10)
    gaps = []
    for _ in range(400):
        # no effect (test values)
        losses = {a: rng.normal(10.0, 1.0, 20) for a in (0.0, 0.25, 0.5, 0.75, 1.0)}
        gaps.append(single_split(losses).gap)
    se = np.std(gaps, ddof=1) / np.sqrt(len(gaps))
    assert abs(np.mean(gaps)) < 3 * se


def test_bootstrap_resamples_half_b_only_with_the_choice_fixed():
    """Replicate the p-value by hand: B x (n / 2) indices drawn from half B, T* = W(1) - W(alpha*) on them."""
    rng = np.random.default_rng(11)
    l1 = 10 + rng.normal(size=12)
    l0 = 9.8 + rng.normal(size=12)
    t = p2_test({0.0: l0, 1.0: l1}, kappa=0.0, resamples=499, rng=np.random.default_rng(7))
    assert t.split == single_split({0.0: l0, 1.0: l1})
    sel = {0.0: l0, 1.0: l1}[t.split.alpha_star]
    idx = np.arange(6, 12)[np.random.default_rng(7).integers(0, 6, size=(499, 6))]
    t_star = l1[idx].mean(axis=1) - sel[idx].mean(axis=1)
    want = (1 + np.sum(t_star - t.split.gap >= t.split.gap)) / 500
    assert t.p_value == want and t.resamples == 499
    # half A enters only through the choice: shifting alpha = 1 on half A (choice unchanged) changes nothing
    l1_a = l1.copy()
    l1_a[:6] += 50.0
    t2 = p2_test({0.0: l0, 1.0: l1_a}, kappa=0.0, resamples=499, rng=np.random.default_rng(7))
    assert t2.split == t.split and t2.p_value == t.p_value


def test_cross_fit_is_reported_next_to_the_test_never_as_its_statistic():
    rng = np.random.default_rng(12)
    losses = {0.0: rng.normal(10, 1, 8), 0.5: rng.normal(10, 1, 8), 1.0: rng.normal(10, 1, 8)}
    t = p2_test(losses, kappa=0.0, resamples=99, rng=np.random.default_rng(0))
    assert t.cross_fit == cross_fit(losses)  # secondary statistic (ADR-0048 pt 1)
    assert t.split == single_split(losses)


def test_identical_alphas_give_gap_zero_and_p_one():
    x = np.random.default_rng(1).normal(size=8)
    t = p2_test({0.0: x, 0.5: x.copy(), 1.0: x.copy()}, kappa=0.0, resamples=99, rng=np.random.default_rng(0))
    assert t.split.gap == 0.0 and t.split.alpha_star == 1.0 and t.p_value == 1.0
    assert t.cross_fit.gap == 0.0


def test_alpha_star_one_on_half_a_gives_p_one_whatever_half_b_shows():
    x = np.random.default_rng(4).exponential(1.0, 40)
    a_one = {0.5: np.r_[x[:20] + 9.0, x[20:] - 9.0], 1.0: x}
    t = p2_test(a_one, kappa=0.0, resamples=99, rng=np.random.default_rng(0))
    assert t.split.alpha_star == 1.0 and t.split.gap == 0.0 and t.p_value == 1.0


def test_strong_effect_gives_the_smallest_p():
    rng = np.random.default_rng(2)
    t = p2_test({0.5: 50 + rng.normal(size=20), 1.0: 100 + rng.normal(size=20)}, kappa=0.0, resamples=199,
                rng=np.random.default_rng(0))
    assert t.split.alpha_star == 0.5 and t.split.gap > 40 and t.p_value == 1 / 200


def test_test_size_under_a_null_is_not_liberal():
    """Small i.i.d. check; the engine-null size check is `g99_size_v2` (ADR-0049)."""
    rng = np.random.default_rng(3)
    rej = 0
    for i in range(300):
        losses = {a: rng.normal(10.0, 1.0, 20) for a in (0.0, 0.5, 1.0)}
        rej += p2_test(losses, kappa=0.0, resamples=199, rng=np.random.default_rng(i)).p_value <= 0.05
    assert rej / 300 <= 0.08


def _g99_v1_single_split_proposal(losses, resamples, rng):
    """`size.p2_test_single_split` as run in `g99_size_v1` (git b36d73f), copied for the equivalence check."""
    alphas = tuple(sorted(losses))
    arr = np.array([np.asarray(losses[a], dtype=float) for a in alphas])
    ia, ib = halves(arr.shape[1])
    one = alphas.index(1.0)
    w = arr[:, ia].mean(axis=-1)
    sel = alphas.index(select_alpha(alphas, w))
    if sel == one:
        return 1.0
    d = arr[one, ib] - arr[sel, ib]
    t = float(d.mean())
    t_star = d[rng.integers(0, ib.size, size=(resamples, ib.size))].mean(axis=-1)
    return (1.0 + float(np.sum(t_star - t >= t))) / (resamples + 1.0)


def test_rule_equals_the_g99_v1_single_split_proposal():
    """ADR-0048 pt 1 adopts the proposal sized in `g99_size_v1`: same choice, same resampling, same p (up to
    floating ties of mean differences vs differences of means)."""
    rng = np.random.default_rng(13)
    for i in range(60):
        losses = {a: rng.exponential(1.0, 20) + (0.3 if a == 1.0 else 0.0) for a in (0.0, 0.5, 1.0)}
        new = p2_test(losses, kappa=0.0, resamples=199, rng=np.random.default_rng(i)).p_value
        old = _g99_v1_single_split_proposal(losses, 199, np.random.default_rng(i))
        assert abs(new - old) <= 1 / 200


def test_secondary_kappa_uses_the_tail_and_unregistered_kappa_is_refused():
    rng = np.random.default_rng(4)
    losses = {0.5: rng.normal(10, 1, 8), 1.0: rng.normal(10, 1, 8)}
    t = p2_test(losses, kappa=1.0, resamples=9, rng=rng)
    assert t.split == single_split(losses, 1.0) and t.cross_fit == cross_fit(losses, 1.0)
    with pytest.raises(ValueError, match="not pre-registered"):
        cross_fit(losses, 0.3)
    with pytest.raises(ValueError, match="not pre-registered"):
        single_split(losses, 0.3)


def test_losses_are_validated():
    x = np.ones(8)
    with pytest.raises(ValueError, match="alpha = 1"):
        cross_fit({0.0: x, 0.5: x})
    with pytest.raises(ValueError, match="alpha = 1"):
        cross_fit({1.0: x})
    with pytest.raises(ValueError, match="even"):
        cross_fit({0.0: np.ones(7), 1.0: np.ones(7)})
    with pytest.raises(ValueError, match="even"):
        single_split({0.0: np.ones(7), 1.0: np.ones(7)})
    with pytest.raises(ValueError, match="positive integer"):
        p2_test({0.0: x, 1.0: x}, kappa=0.0, resamples=0, rng=np.random.default_rng(0))


@pytest.mark.parametrize(("p", "expected"), [
    ({"a": 0.01, "b": 0.04, "c": 0.03}, {"a": True, "b": False, "c": False}),  # 0.03 > 0.05 / 2
    ({"a": 0.01, "b": 0.02, "c": 0.04}, {"a": True, "b": True, "c": True}),
    ({"a": 0.02, "b": 0.01}, {"a": True, "b": True}),
    ({"a": 0.03, "b": 0.03}, {"a": False, "b": False}),  # 0.03 > 0.05 / 2: stops at once
    ({"a": 0.05}, {"a": True}),
])
def test_holm_hand_computed(p, expected):
    assert holm(p) == expected


# --- the decision ------------------------------------------------------------------------------------------


def _effect_cells(effect_nets):
    """L_sys(1) - L_sys(0.5) = +50 on the networks in effect_nets, 0 (identical) elsewhere. Test values."""
    rng = np.random.default_rng(5)
    base = 100 + rng.normal(size=(len(SEEDS), len(NETS)))
    l05 = base.copy()
    for j, k in enumerate(NETS):
        if k in effect_nets:
            l05[:, j] = base[:, j] - 50.0
    return {0.5: _cell(l05), 1.0: _cell(base)}


@pytest.mark.parametrize(("n_effect", "supported"), [(4, True), (3, False), (5, True)])
def test_support_needs_80_percent_of_the_draws(n_effect, supported):
    eff = set(NETS[3:3 + n_effect]) | {"maxent", "acvp", "greedy"}  # benchmarks never lift the share
    d = p2_decision({"cell": _effect_cells(eff)}, pilot_seeds=[0, 1], seed=0, resamples=199)
    assert d.draws == NETS[3:] and d.benchmarks == NETS[:3]
    assert d.share["cell"] == pytest.approx(n_effect / 5) and d.supported is supported
    assert all(d.rejected[k]["cell"] for k in ("maxent", "acvp", "greedy"))  # reported, not counted
    assert not d.conforms_to_preregistration and d.primary


def test_benchmarks_alone_do_not_support():
    d = p2_decision({"cell": _effect_cells({"maxent", "acvp", "greedy"})}, pilot_seeds=[], seed=0,
                    resamples=99)
    assert d.share["cell"] == 0.0 and not d.supported


def test_holm_runs_across_cells_within_each_network():
    strong = _effect_cells(set(NETS))
    rng = np.random.default_rng(6)
    noise = {a: _cell(100 + rng.normal(size=(len(SEEDS), len(NETS)))) for a in (0.5, 1.0)}
    d = p2_decision({"strong": strong, "null": noise}, pilot_seeds=[], seed=1, resamples=199)
    for k in NETS:
        ps = {c: d.tests[c][k].p_value for c in ("strong", "null")}
        assert d.rejected[k] == holm(ps)
    assert d.share["strong"] == 1.0 and d.supported


def test_decision_refusals():
    cells = _effect_cells(set(NETS))
    with pytest.raises(ValueError, match="primary cells"):
        p2_decision({f"c{i}": cells for i in range(5)}, pilot_seeds=[], seed=0, resamples=9)
    with pytest.raises(ValueError, match="pilot seeds"):
        p2_decision({"c": cells}, pilot_seeds=[SEEDS[2]], seed=0, resamples=9)
    with pytest.raises(ValueError, match="not pre-registered"):
        p2_decision({"c": cells}, pilot_seeds=[], seed=0, kappa=2.0, resamples=9)
    with pytest.raises(ValueError, match="alpha = 1"):
        p2_decision({"c": {0.5: cells[0.5]}}, pilot_seeds=[], seed=0, resamples=9)
    unpaired = {0.5: cells[0.5], 1.0: _cell(cells[1.0].values["L_sys"], digest="other")}
    with pytest.raises(ValueError, match="not paired"):
        p2_decision({"c": unpaired}, pilot_seeds=[], seed=0, resamples=9)
    no_draws = {a: CellRuns(seeds=SEEDS, networks=("maxent",), values={"L_sys": c.values["L_sys"][:, :1]},
                            system_assets=1e6, network_digests={"maxent": "x"}, state_digest="s")
                for a, c in cells.items()}
    with pytest.raises(ValueError, match="ensemble draws"):
        p2_decision({"c": no_draws}, pilot_seeds=[], seed=0, resamples=9)


def test_preregistered_resamples_conform():
    d = p2_decision({"cell": _effect_cells(set(NETS))}, pilot_seeds=[], seed=0)
    assert d.resamples == 9999 and d.conforms_to_preregistration and d.supported
    sec = p2_decision({"cell": _effect_cells(set(NETS))}, pilot_seeds=[], seed=0, kappa=0.5)
    assert not sec.primary and not sec.conforms_to_preregistration


def test_constants_match_the_preregistration_and_adr():
    pre = (ROOT / "docs/preregistration.md").read_text()
    adr = (ROOT / "docs/decisions/ADR-0008-p2-inference-rule.md").read_text()
    assert inf.FWER == 0.05 and "FWER 0.05" in pre and "family-wise alpha = 0.05" in adr
    assert inf.SUPPORT_SHARE == 0.8 and ">= 80%" in pre and ">= 80%" in adr
    assert inf.MAX_PRIMARY_CELLS == 4 and "<= 4" in pre and "at most 4" in adr
    assert inf.P2_RESAMPLES == 9999 and "B = 9999" in pre
    assert inf.TIE_RTOL == 1e-12 and "ties 1e-12" in pre
    assert inf.PRIMARY_KAPPA == 0.0 and "kappa = 0" in pre
    assert inf.SECONDARY_KAPPAS == (0.5, 1.0) and "kappa in {0.5, 1}" in pre
    assert inf.W_TAIL_LEVEL == 0.99 and "VaR_0.99" in pre
    assert inf.DRAW_PREFIX == "draw_" and "`draw_*`" in pre
    assert "contiguous halves" in pre and "(1 + #{T* - T >= T}) / (B + 1)" in pre
    # ADR-0048 pt 1: single split; the cross-fitted statistic is secondary, never the decision
    assert "single split" in pre and "seed indices of half B only" in pre
    assert "T = W(1) - W(alpha*_A) on half B" in pre
    assert re.search(r"cross-fitted[^.]*secondary[^.]*never the\s+decision", pre)
    assert re.search(r"Holm across the primary cells within each\s+network", pre)
    assert "financeos.metrics.inference.p2_decision" in pre


def test_engine_neutral_cell_has_gap_exactly_zero_and_is_not_supported():
    """sigma_A = sigma_H, rho_A = 0 (ADR-0007): every alpha gives the same L_sys run by run -> gap 0, p =
    1."""
    s = random_state(12, 5, density=1.0)
    kw = dict(rho_A=0.0, accuracy_gain=0.0, theta=0.2, network={"method": "ensemble", "draws": 2})
    cfgs = {a: credit_config(s, alpha=a, **kw) for a in (0.0, 0.5, 1.0)}
    nets = band_for_config(cfgs[1.0], s, seed=0)
    seeds = (20, 21, 22, 23)
    cells = {a: run_cell(c, s, nets, seeds) for a, c in cfgs.items()}
    d = p2_decision({"neutral": cells}, pilot_seeds=[0, 1, 2], seed=3, resamples=99)
    for k in nets:
        t = d.tests["neutral"][k]
        assert t.split.gap == 0.0 and t.p_value == 1.0 and t.split.alpha_star == 1.0
        assert t.cross_fit.gap == 0.0
    assert not d.supported and d.share["neutral"] == 0.0
    with pytest.raises(ValueError, match="key alpha"):
        p2_decision({"neutral": {0.5: cells[0.0], 1.0: cells[1.0]}}, pilot_seeds=[], seed=3, resamples=9)
    other = run_cell(credit_config(s, alpha=0.5, rho_A=0.5, accuracy_gain=0.0, theta=0.2,
                                   network={"method": "ensemble", "draws": 2}), s, nets, seeds)
    with pytest.raises(ValueError, match="more than alpha"):
        p2_decision({"neutral": {0.5: other, 1.0: cells[1.0]}}, pilot_seeds=[], seed=3, resamples=9)
