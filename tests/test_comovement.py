"""Excess-comovement test of ADR-0088: residuals, statistic, permutation, size and power on synthetic panels."""

from __future__ import annotations

import numpy as np
import pytest

from financeos.empirics import comovement as C


def test_residuals_remove_bank_and_year_effects():
    rng = np.random.default_rng(0)
    y = rng.normal(size=(8, 11)) + rng.normal(size=(8, 1)) * 5 + rng.normal(size=(1, 11)) * 5
    r = C.residuals(y)
    assert np.allclose(r.mean(axis=0), 0, atol=1e-9) and np.allclose(r.mean(axis=1), 0, atol=1e-9)
    y[0, 3] = np.nan
    r = C.residuals(y)
    assert np.isnan(r[0, 3]) and np.allclose(np.nanmean(r, axis=1), 0, atol=1e-8)


def test_delta_on_a_known_matrix():
    corr = np.array([[np.nan, 0.6, 0.1, 0.0], [0.6, np.nan, 0.2, 0.1], [0.1, 0.2, np.nan, 0.3],
                     [0.0, 0.1, 0.3, np.nan]])
    m = np.array([True, True, False, False])
    assert C.delta(corr, m) == pytest.approx(0.6 - (0.1 + 0.0 + 0.2 + 0.1) / 4)


def test_pairs_need_the_minimum_overlap():
    r = np.array([[1.0, 2, 3, np.nan, np.nan, np.nan], [1.0, 2, 4, 5, 6, 7]])
    assert np.isnan(C.pair_correlations(r, min_overlap=5)[0, 1])


def test_permutation_keeps_category_counts_and_is_reproducible():
    y, m = C.synthetic_panel(6, 6, 11, 0.4, seed=1)
    cat = np.array([0] * 3 + [1] * 3 + [0] * 3 + [1] * 3)
    a = C.permutation_test(y, m, cat, draws=199, seed=7)
    b = C.permutation_test(y, m, cat, draws=199, seed=7)
    assert a.p_value == b.p_value and np.array_equal(a.null, b.null)
    assert a.n_within_pairs == 15 and a.n_cross_pairs == 36


@pytest.mark.slow
def test_size_and_power_on_synthetic_panels():
    """Under no extra group factor the test rejects at about its level; a strong factor is found."""
    size = C.power(13, 17, 11, 0.0, reps=60, draws=199, seed=11)
    strong = C.power(13, 17, 11, 0.5, reps=30, draws=199, seed=12)
    assert size <= 0.15
    assert strong >= 0.8
