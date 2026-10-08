"""R2 Arm A inputs (ADR-0090): shapes, membership count, control coverage; no outcome statistic."""

from __future__ import annotations

import numpy as np

from financeos.empirics import arm_a as A


def test_inputs_load_with_the_specified_shape_and_membership():
    d = A.load()
    assert d.y.shape == d.x.shape == (30, len(A.YEARS))
    assert int(d.member.sum()) == 13 and int(d.unnamed_vendor.sum()) == 1
    assert not np.any(d.member & d.unnamed_vendor)
    obs = np.isfinite(d.y)
    assert np.all(np.isfinite(d.x[obs]))  # every outcome cell has its control
    assert not np.any(d.overview & obs)  # 5-year-overview cells excluded in the main data


def test_partial_out_removes_a_common_slope():
    rng = np.random.default_rng(3)
    x = rng.normal(size=(10, 9))
    y = 2.0 * x + rng.normal(size=(10, 1)) + rng.normal(size=(1, 9))
    r = A.partial_out(y, x)
    assert np.allclose(r, 0.0, atol=1e-8)
