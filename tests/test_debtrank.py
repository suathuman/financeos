import numpy as np
from financeos.engine.debtrank import debtrank


def test_no_initial_distress_no_debtrank():
    A = np.array([[0, 5], [5, 0]], float)
    out = debtrank(A, np.array([10.0, 10.0]), np.zeros(2))
    assert out["debtrank"] == 0.0


def test_distress_propagates_and_is_bounded():
    A = np.array([[0, 8], [8, 0]], float)
    out = debtrank(A, np.array([10.0, 10.0]), np.array([1.0, 0.0]))
    assert 0 < out["h"][1] <= 1
    assert out["debtrank"] > 0
