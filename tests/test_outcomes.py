"""`metrics.outcomes` (spec 01 sections 7, 8, 8.1; ADR-0041): cell aggregation over seeds x networks.

Checks: tail measures and SE on hand-computed samples; SE scales as 1/sqrt(n); band extremes with the
networks at the ends, never a mean; paired contrasts (DeltaL) with the pairing check; SAR and its epsilon;
TTF; and on full engine runs: identical cells and the ADR-0007 neutral pairs give DeltaL exactly 0, a
non-neutral pair does not, units scale, no node label in any output (G52). Every parameter value in configs
is a TEST VALUE (engine_helpers), not a sourced number.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pytest
from engine_helpers import ai_config, random_state, scaled

from financeos.engine.run import band_for_config
from financeos.metrics.indices import ApplicantSet, index_metrics
from financeos.metrics.outcomes import (
    ANY_FAILURE,
    MEAN,
    SAR_EPS_RTOL,
    BandEstimate,
    CellRuns,
    Estimate,
    check_paired,
    contrast,
    delta_l,
    es,
    estimate,
    expected_shortfall,
    mc_standard_error,
    run_cell,
    sar,
    summarize_cell,
    tail,
    ttf_summary,
    value_at_risk,
    var,
)

invariant = pytest.mark.invariant
B = 400  # bootstrap resamples in tests (test value)


def _cell(values: dict, seeds=None, networks=("n0",), assets=1000.0, digests=None, state="s") -> CellRuns:
    first = np.asarray(next(iter(values.values())))
    seeds = tuple(range(first.shape[0])) if seeds is None else seeds
    vals = {k: np.asarray(v, dtype=float).reshape(len(seeds), len(networks)) for k, v in values.items()}
    return CellRuns(seeds=seeds, networks=networks, values=vals, system_assets=assets,
                    network_digests=digests or {k: f"d-{k}" for k in networks}, state_digest=state)


# --- tail measures and SE: hand-computed --------------------------------------------------------------------


def test_var_and_es_on_a_hand_computed_sample():
    x = np.array([5.0, 1.0, 4.0, 2.0, 3.0])
    assert value_at_risk(x, 0.95) == 5.0  # k = ceil(4.75) = 5
    assert value_at_risk(x, 0.6) == 3.0  # k = ceil(3) = 3
    assert value_at_risk(x, 0.5) == 3.0  # k = ceil(2.5) = 3
    assert value_at_risk(x, 0.0) == 1.0
    assert expected_shortfall(x, 0.6) == pytest.approx(4.5, abs=1e-15)  # mean of the worst 2
    assert expected_shortfall(x, 0.5) == pytest.approx(4.2, abs=1e-15)  # (0.1 x 3 + 0.2 x 4 + 0.2 x 5) / 0.5
    assert expected_shortfall(x, 0.0) == pytest.approx(3.0, abs=1e-15)  # ES_0 = mean


def test_tail_levels_are_exact_at_200_and_20_seeds():
    x = np.arange(1.0, 201.0)[::-1]
    assert value_at_risk(x, 0.95) == 190.0 and value_at_risk(x, 0.99) == 198.0  # 0.95 x 200 = 190 exactly
    assert expected_shortfall(x, 0.95) == pytest.approx(195.5, abs=1e-12)
    assert expected_shortfall(x, 0.99) == pytest.approx(199.5, abs=1e-12)
    y = np.arange(1.0, 21.0)
    assert value_at_risk(y, 0.99) == 20.0  # n (1 - q) < 1: the sample maximum (G100)
    assert value_at_risk(y, 0.95) == 19.0


@pytest.mark.parametrize("seed", range(5))
def test_es_is_at_least_var_and_var_monotone_in_the_level(seed):
    x = np.random.default_rng(seed).lognormal(size=37)
    for q in (0.5, 0.9, 0.95, 0.99):
        assert expected_shortfall(x, q) >= value_at_risk(x, q) - 1e-12
    assert value_at_risk(x, 0.9) <= value_at_risk(x, 0.95) <= value_at_risk(x, 0.99)


def test_statistics_validate_their_level():
    with pytest.raises(ValueError):
        var(1.0)
    with pytest.raises(ValueError):
        es(-0.1)
    assert var(0.99).name == "VaR_0.99" and es(0.95).name == "ES_0.95" and MEAN.name == "mean"


def test_mean_se_is_sd_over_sqrt_n():
    x = [1.0, 2.0, 3.0, 4.0]
    assert mc_standard_error(x) == pytest.approx(math.sqrt(5.0 / 3.0) / 2.0, rel=1e-15)
    band = estimate(_cell({"L_sys": x}), "L_sys", MEAN, resamples=B, seed=0)
    e = band.per_network["n0"]
    assert e.value == 2.5 and e.se == pytest.approx(math.sqrt(5.0 / 3.0) / 2.0, rel=1e-15) and e.n == 4
    assert e.ci_low <= e.value <= e.ci_high


@pytest.mark.parametrize("m", [2, 4, 9])
def test_se_scales_as_one_over_sqrt_n_exactly(m):
    """Replicating a sample m times: se(x) / se(x^m) = sqrt((m n - 1) / (n - 1)) -> sqrt(m)."""
    x = np.random.default_rng(1).normal(size=25)
    ratio = mc_standard_error(x) / mc_standard_error(np.tile(x, m))
    assert ratio == pytest.approx(math.sqrt((m * 25 - 1) / 24), rel=1e-12)


def test_se_scales_as_one_over_sqrt_n_in_distribution():
    rng = np.random.default_rng(2)
    se_n = np.mean([mc_standard_error(rng.normal(size=100)) for _ in range(200)])
    se_4n = np.mean([mc_standard_error(rng.normal(size=400)) for _ in range(200)])
    assert se_n / se_4n == pytest.approx(2.0, rel=0.03)


def test_bootstrap_is_reproducible_and_seeded_per_network():
    vals = np.random.default_rng(3).normal(size=(30, 2))
    c = _cell({"L_sys": vals}, networks=("a", "b"))
    e1 = estimate(c, "L_sys", var(0.9), resamples=B, seed=7)
    e2 = estimate(c, "L_sys", var(0.9), resamples=B, seed=7)
    e3 = estimate(c, "L_sys", var(0.9), resamples=B, seed=8)
    assert e1 == e2 and e1 != e3
    assert e1.per_network["a"].se > 0 and e1.per_network["a"].n == 30


def test_one_seed_gives_no_se():
    e = estimate(_cell({"L_sys": [3.0]}), "L_sys", MEAN, resamples=B, seed=0).per_network["n0"]
    assert e.value == 3.0 and math.isnan(e.se) and math.isnan(e.ci_low)


def test_nan_is_refused_and_inf_needs_the_ttf_summary():
    with pytest.raises(ValueError, match="NaN"):
        _cell({"L_sys": [1.0, float("nan")]})
    c = _cell({"L_sys": [1.0, float("inf")]})
    with pytest.raises(ValueError, match="non-finite"):
        estimate(c, "L_sys", MEAN, resamples=B, seed=0)


# --- band: extremes with the networks at the ends ---------------------------------------------------------


def test_band_reports_extremes_with_network_names_and_no_mean():
    seeds = 6
    base = np.random.default_rng(4).normal(size=(seeds, 1))
    vals = np.hstack([base + 10.0, base + 3.0, base + 20.0, base + 3.0])  # tie at 3 between b and d
    c = _cell({"L_sys": vals}, networks=("a", "b", "c", "d"))
    band = estimate(c, "L_sys", MEAN, resamples=B, seed=0)
    assert band.argmin == "b" and band.argmax == "c"  # first in band order on ties
    assert band.minimum == pytest.approx(np.mean(base) + 3.0)
    assert band.maximum == pytest.approx(np.mean(base) + 20.0)
    assert band.ci_low_network in ("b", "d") and band.ci_high_network == "c"
    assert band.ci_low == min(e.ci_low for e in band.per_network.values())
    assert band.ci_high == max(e.ci_high for e in band.per_network.values())
    assert not any(k in BandEstimate.__dataclass_fields__ for k in ("mean", "median", "average"))


def test_band_leaves_undefined_networks_out_and_lists_them():
    e = {"a": Estimate(1.0, 0.1, 0.8, 1.2, 5), "b": Estimate(float("nan"), float("nan"), float("nan"),
                                                               float("nan"), 5, note="undefined"),
         "c": Estimate(2.0, 0.1, 1.8, 2.2, 5)}
    band = BandEstimate.from_estimates(e)
    assert band.undefined == ("b",) and band.argmin == "a" and band.argmax == "c"
    all_nan = BandEstimate.from_estimates({"b": e["b"]})
    assert math.isnan(all_nan.minimum) and all_nan.argmin == ""


# --- paired contrasts, SAR, TTF ----------------------------------------------------------------------------


def test_delta_l_is_the_paired_mean_difference():
    x = np.array([10.0, 12.0, 9.0, 15.0])
    y = np.array([8.0, 11.0, 9.5, 11.0])
    d = delta_l(_cell({"L_sys": x}), _cell({"L_sys": y}), resamples=B, seed=0).per_network["n0"]
    assert d.value == pytest.approx(np.mean(x - y), abs=1e-14)
    assert d.se == pytest.approx(np.std(x - y, ddof=1) / 2.0, rel=1e-14)  # paired, not the unpaired SE


def test_contrast_of_a_tail_statistic():
    x = np.arange(1.0, 101.0)
    y = x / 2.0
    d = contrast(_cell({"L_sys": x}), _cell({"L_sys": y}), "L_sys", var(0.99), resamples=B, seed=0)
    assert d.per_network["n0"].value == pytest.approx(99.0 - 49.5)


def test_pairing_is_checked():
    a = _cell({"L_sys": [1.0, 2.0, 3.0]})
    check_paired(a, _cell({"L_sys": [3.0, 2.0, 1.0]}))
    for other in (_cell({"L_sys": [1.0, 2.0, 3.0]}, seeds=(2, 1, 0)),
                  _cell({"L_sys": [1.0, 2.0, 3.0]}, digests={"n0": "other"}),
                  _cell({"L_sys": [1.0, 2.0, 3.0]}, state="other state"),
                  _cell({"L_sys": [1.0, 2.0, 3.0]}, networks=("n1",))):
        with pytest.raises(ValueError, match="not paired"):
            delta_l(a, other, resamples=B, seed=0)


def test_sar_is_a_ratio_of_means_and_undefined_at_a_zero_reference():
    x, y = np.array([5.0, 7.0, 6.0, 6.0]), np.array([4.0, 4.5, 3.5, 4.0])
    s = sar(_cell({"L_sys": x}), _cell({"L_sys": y}), resamples=B, seed=0).per_network["n0"]
    assert s.value == pytest.approx((6.0 - 4.0) / 4.0, abs=1e-15)
    assert s.ci_low <= s.value <= s.ci_high and s.note == ""
    eps = SAR_EPS_RTOL * 1000.0
    zero = sar(_cell({"L_sys": x}), _cell({"L_sys": [0.0, eps, 0.0, 0.0]}), resamples=B, seed=0)
    assert zero.undefined == ("n0",) and "undefined" in zero.per_network["n0"].note
    assert math.isnan(zero.per_network["n0"].value) and math.isnan(zero.minimum)


def test_ttf_summary_never_averages_inf():
    inf = float("inf")
    c = _cell({"TTF": [inf, 2.0, 3.0, inf], ANY_FAILURE: [0.0, 1.0, 1.0, 0.0]})
    s = ttf_summary(c, resamples=B, seed=0)
    assert s.failure_share.per_network["n0"].value == 0.5
    t = s.ttf_given_failure.per_network["n0"]
    assert t.value == 2.5 and t.n == 2 and t.dropped > 0  # resamples without a failure are dropped
    none = ttf_summary(_cell({"TTF": [inf] * 3, ANY_FAILURE: [0.0] * 3}), resamples=B, seed=0)
    assert none.ttf_given_failure.undefined == ("n0",)


# --- full engine runs -------------------------------------------------------------------------------------


def _setup(n=5, seed=11, draws=2, **kw):
    s = random_state(seed, n, density=1.0)  # complete network: maxent converges (G75)
    cfg = ai_config(s, network={"method": "ensemble", "draws": draws}, **kw)
    return s, cfg, band_for_config(cfg, s, seed=0)


SEEDS = (3, 4, 5, 6)


def _extra(s):
    return index_metrics(applicants=ApplicantSet.draw(2000, s.n, 3, seed=99), abri_window=2)


def _without(c: CellRuns, key: str) -> CellRuns:
    return CellRuns(seeds=c.seeds, networks=c.networks,
                    values={k: v for k, v in c.values.items() if k != key}, system_assets=c.system_assets,
                    network_digests=c.network_digests, state_digest=c.state_digest)


def _all_zero(a, b):
    for outcome in a.values:
        for st in (MEAN, var(0.95)):
            if outcome == "TTF" and not np.all(np.isfinite(a.values[outcome])):
                assert np.array_equal(a.values[outcome], b.values[outcome])
                continue
            d = contrast(a, b, outcome, st, resamples=50, seed=0)
            for e in d.per_network.values():
                assert e.value == 0.0 and e.ci_low == 0.0 and e.ci_high == 0.0, (outcome, st.name)
                assert st.kind != "mean" or e.se == 0.0


@invariant
def test_same_profile_gives_delta_l_exactly_zero():
    s, cfg, nets = _setup()
    a = run_cell(cfg, s, nets, SEEDS, extra=_extra(s))
    b = run_cell(cfg, s, nets, SEEDS, extra=_extra(s))
    _all_zero(a, b)
    assert all(np.array_equal(a.values[k], b.values[k]) for k in a.values)


@invariant
@pytest.mark.parametrize("theta", [0.0, 0.2])
def test_alpha_zero_makes_rho_irrelevant_for_every_outcome_and_index(theta):
    s, cfg1, nets = _setup(alpha=0.0, rho_A=0.2, theta=theta, providers=2)
    _, cfg2, _ = _setup(alpha=0.0, rho_A=0.9, theta=theta, providers=2)
    _all_zero(run_cell(cfg1, s, nets, SEEDS, extra=_extra(s)),
              run_cell(cfg2, s, nets, SEEDS, extra=_extra(s)))


@invariant
def test_equal_technologies_make_alpha_irrelevant_but_not_pc():
    s, cfg1, nets = _setup(alpha=0.2, rho_A=0.0, accuracy_gain=0.0, providers=2)
    _, cfg2, _ = _setup(alpha=1.0, rho_A=0.0, accuracy_gain=0.0, providers=2)
    a = run_cell(cfg1, s, nets, SEEDS, extra=_extra(s))
    b = run_cell(cfg2, s, nets, SEEDS, extra=_extra(s))
    assert not np.array_equal(a.values["PC"], b.values["PC"])  # structural: moves with alpha (ADR-0042 pt 2)
    _all_zero(_without(a, "PC"), _without(b, "PC"))


def test_neutrality_tests_are_not_trivial():
    s, cfg1, nets = _setup(alpha=1.0, rho_A=0.1, theta=0.2, providers=1)
    _, cfg2, _ = _setup(alpha=1.0, rho_A=0.95, theta=0.2, providers=1)
    d = delta_l(run_cell(cfg2, s, nets, SEEDS), run_cell(cfg1, s, nets, SEEDS), resamples=50, seed=0)
    assert any(e.value != 0.0 for e in d.per_network.values())


def test_band_report_names_the_extreme_networks():
    s, cfg, nets = _setup(rho_A=0.9, alpha=1.0)
    c = run_cell(cfg, s, nets, SEEDS)
    assert c.networks == tuple(nets) and c.networks[:3] == ("maxent", "acvp", "greedy")
    summ = summarize_cell(c, resamples=50, seed=0)
    for name, band in {**summ.means, **summ.tails}.items():
        vals = {k: e.value for k, e in band.per_network.items()}
        assert band.minimum == min(vals.values()) and band.maximum == max(vals.values())
        assert vals[band.argmin] == band.minimum and vals[band.argmax] == band.maximum, name
        assert band.argmin in nets and band.argmax in nets
    assert set(summ.tails) == {"VaR_0.95", "ES_0.95", "VaR_0.99", "ES_0.99"}
    assert set(summ.means) == {"L_sys", "F_n", "F_a", "dCredit", "LiqShort"}


def test_cell_manifest_and_no_node_label_in_outputs():
    s, cfg, nets = _setup()
    s = s.replace(labels=tuple(f"zzlabel{i}" for i in range(s.n)))
    c = run_cell(cfg, s, nets, SEEDS, extra=_extra(s), data_hashes={"bank_table": "abc"})
    m = c.manifest
    assert m["seeds"] == list(SEEDS) and set(m["networks"]) == set(nets)
    assert m["data"] == {"bank_table": "abc"}
    assert m["state_sha256"] == c.state_digest and isinstance(m["git"], str)
    text = json.dumps(summarize_cell(c, resamples=20, seed=0).as_dict()) + json.dumps(sorted(c.values))
    assert "zzlabel" not in text  # G52 / Hard Rule 6: no per-bank output


@invariant
@pytest.mark.parametrize("c", [1e-3, 1e4])
def test_units_scale(c):
    """CHF x c (fire sales off: their depth is an absolute amount): losses, DeltaL, VaR, ES and their SE x c;
    SAR, shares, PC and MC unchanged."""
    s, cfg_lo, nets = _setup(alpha=1.0, rho_A=0.2, firesale_on=False)
    _, cfg_hi, _ = _setup(alpha=1.0, rho_A=0.9, firesale_on=False)
    big = scaled(s, c)
    nets_big = {k: c * X for k, X in nets.items()}
    ex = _extra(s)
    lo, hi = run_cell(cfg_lo, s, nets, SEEDS, extra=ex), run_cell(cfg_hi, s, nets, SEEDS, extra=ex)
    lo_b = run_cell(cfg_lo, big, nets_big, SEEDS, extra=ex)
    hi_b = run_cell(cfg_hi, big, nets_big, SEEDS, extra=ex)
    d, db = (delta_l(h, low, resamples=50, seed=0) for h, low in ((hi, lo), (hi_b, lo_b)))
    r, rb = (sar(h, low, resamples=50, seed=0) for h, low in ((hi, lo), (hi_b, lo_b)))
    for k in nets:
        assert db.per_network[k].value == pytest.approx(c * d.per_network[k].value, rel=1e-8, abs=1e-12 * c)
        assert db.per_network[k].se == pytest.approx(c * d.per_network[k].se, rel=1e-6, abs=1e-12 * c)
        assert rb.per_network[k].value == pytest.approx(r.per_network[k].value, rel=1e-8, abs=1e-12)
    for name, band in tail(hi, resamples=50, seed=0).items():
        big_band = tail(hi_b, resamples=50, seed=0)[name]
        assert big_band.maximum == pytest.approx(c * band.maximum, rel=1e-8)
        assert big_band.argmax == band.argmax or big_band.maximum == pytest.approx(c * band.maximum, rel=1e-8)
    for key in ("F_n", ANY_FAILURE, "MC_mortgage", "MC_corporate"):
        assert np.array_equal(hi.values[key], hi_b.values[key]), key
    for key in ("F_a", "PC"):  # ratios of scaled sums: equal up to rounding
        assert np.allclose(hi.values[key], hi_b.values[key], rtol=1e-12, atol=0), key


def test_run_cell_validates_inputs():
    s, cfg, nets = _setup()
    with pytest.raises(ValueError):
        run_cell(cfg, s, {}, SEEDS)
    with pytest.raises(ValueError):
        run_cell(cfg, s, nets, (1, 1))
    with pytest.raises(ValueError, match="shadows"):
        run_cell(cfg, s, nets, SEEDS, extra={"L_sys": lambda r, sh: 0.0})


# --- PD-bias outcome columns (spec 2.2.10, ADR-0052 pt 13, ADR-0054) ---------------------------------------


def _pd_cfg(s, pd_row=None, **kw):
    pd = {"output_floor": None, "mortgage_floor": None, **(pd_row or {})}
    return ai_config(s, network={"method": "ensemble", "draws": 2}, pd_on=True, pd_bias=pd, **kw)


def _pd_cov(s):
    """TEST VALUES: every sample bank on IRB with EAD = 10% of RWA per segment (G128 bound)."""
    from financeos.credit.pdbias import IRBCoverage

    books = np.column_stack([s.mortgages, s.corporate_loans])
    share = np.where(s.is_bank[:, None], np.minimum(1.0, 0.1 * np.nan_to_num(s.rwa)[:, None] / books), 0.0)
    return IRBCoverage(labels=s.labels, share=share, rwa_irb=np.where(s.is_bank, 0.5 * s.rwa, np.nan),
                       provision_basis=tuple("incurred" if b else None for b in s.is_bank))


@invariant
@pytest.mark.parametrize("pd_row", [{}, {"anchor": "reference_data", "capital_response": "constant_ratio"},
                                    {"trigger_view": "true"}])
def test_pd_columns_and_adr0007_pairs_give_zero_contrasts(pd_row):
    """The cell carries every PD outcome; alpha = 0 with two rho_A, and sigma_A = sigma_H, rho_A = 0 with two
    alphas, give paired contrasts of exactly 0 for every column (ADR-0007 for the new outcomes)."""
    from financeos.engine.run import PD_OUTCOMES

    s = random_state(11, 5, density=1.0)
    nets = band_for_config(_pd_cfg(s), s, seed=0)
    cov = _pd_cov(s)
    kw = dict(theta=0.4, pd_row=pd_row)
    a = run_cell(_pd_cfg(s, alpha=0.0, rho_A=0.2, **kw), s, nets, SEEDS, irb=cov)
    b = run_cell(_pd_cfg(s, alpha=0.0, rho_A=0.9, **kw), s, nets, SEEDS, irb=cov)
    assert set(PD_OUTCOMES) <= set(a.values)
    _all_zero(a, b)
    c = run_cell(_pd_cfg(s, alpha=0.2, rho_A=0.0, accuracy_gain=0.0, **kw), s, nets, SEEDS, irb=cov)
    d = run_cell(_pd_cfg(s, alpha=0.8, rho_A=0.0, accuracy_gain=0.0, **kw), s, nets, SEEDS, irb=cov)
    groups = ("RG_A", "RG_H", "HS_A", "HS_H", "n_irb_A", "n_irb_H")  # group splits move with alpha by design
    _all_zero(*(CellRuns(seeds=x.seeds, networks=x.networks,
                         values={k: v for k, v in x.values.items() if k not in groups},
                         system_assets=x.system_assets, network_digests=x.network_digests,
                         state_digest=x.state_digest) for x in (c, d)))


def test_group_aggregates_below_three_banks_are_suppressed():
    from financeos.metrics.outcomes import MIN_GROUP_BANKS, suppressed_outcomes

    assert MIN_GROUP_BANKS == 3
    base = {"n_irb": [[3.0], [3.0]], "n_irb_A": [[1.0], [0.0]], "n_irb_H": [[2.0], [3.0]],
            "F_n_true": [[0.0], [3.0]], "RG": [[1.0], [2.0]]}
    out = suppressed_outcomes(_cell(base, seeds=(1, 2)))
    assert {"RG_A", "HS_A", "RG_H", "HS_H"} <= set(out) and "RG" not in out and "F_a_true" not in out
    base["F_n_true"] = [[1.0], [0.0]]
    base["n_irb"] = [[2.0], [2.0]]
    out = suppressed_outcomes(_cell(base, seeds=(1, 2)))
    assert {"F_a_true", "RG", "HS", "HF", "DL_lag_sum"} <= set(out)
