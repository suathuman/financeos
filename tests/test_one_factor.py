import numpy as np
import pytest
from financeos.theory.one_factor import ToyConfig, simulate, private_loss, mean_pairwise_corr

CFG = ToyConfig(n_banks=10, n_borrowers=800, n_draws=60)


def test_reproducible_with_seed():
    a = simulate(CFG, 0.5, seed=7)["system_loss"]
    b = simulate(CFG, 0.5, seed=7)["system_loss"]
    assert np.array_equal(a, b)


def test_P1_shared_model_is_privately_better_when_more_accurate():
    la, lh = private_loss(CFG, 0.5, seed=1)
    assert la < lh


def test_adopters_losses_more_correlated_than_inhouse():
    out = simulate(CFG, 0.5, seed=2)
    a = np.where(out["adopters"])[0]
    h = np.where(~out["adopters"])[0]
    assert mean_pairwise_corr(out["loss"], a) > mean_pairwise_corr(out["loss"], h)


def test_no_shock_no_worse_than_stress():
    calm = simulate(CFG.with_(stress_shock=0.0), 0.5, seed=3)["system_loss"].mean()
    stress = simulate(CFG, 0.5, seed=3)["system_loss"].mean()
    assert calm <= stress


@pytest.mark.invariant
def test_alpha_zero_makes_rho_irrelevant():
    a = simulate(CFG.with_(rho_shared=0.0), 0.0, seed=4)["system_loss"]
    b = simulate(CFG.with_(rho_shared=1.0), 0.0, seed=4)["system_loss"]
    assert np.array_equal(a, b)


@pytest.mark.invariant
def test_equal_sigma_and_zero_rho_make_alpha_irrelevant():
    cfg = CFG.with_(sigma_shared=0.8, sigma_inhouse=0.8, rho_shared=0.0)
    a = simulate(cfg, 0.0, seed=5)["system_loss"]
    b = simulate(cfg, 1.0, seed=5)["system_loss"]
    assert np.array_equal(a, b)


@pytest.mark.invariant
def test_rho_zero_alone_does_not_make_alpha_irrelevant():
    """Documents why the old invariant was wrong (ADR-0007)."""
    cfg = CFG.with_(rho_shared=0.0)
    a = simulate(cfg, 0.0, seed=6)["loss"].mean()
    b = simulate(cfg, 1.0, seed=6)["loss"].mean()
    assert b < a
