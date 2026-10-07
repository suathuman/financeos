"""Cross-check of `engine.clearing` (with EXT) against independent implementations (docs/11 C1, ADR-0024).

References (`financeos.engine.crosscheck`): NEVA (Barucca et al. 2020; open-source Python, pinned commit,
extra `crosscheck`) in two mappings of EXT, and the greatest clearing vector as max sum(p) over post-fixed
points (scipy HiGHS LP, MILP when some external assets are negative).

Tolerance: max_i |p_engine - p_ref| <= CROSSCHECK_RTOL x max(max pbar, 1), with CROSSCHECK_RTOL = 1e-9.
Why: NEVA stops when the summed relative equity change falls below 1e-14 and the LP runs at feasibility
tolerance 1e-10 on inputs scaled to max(pbar, |e|) <= 1, so both are far inside 1e-9; the engine itself
accepts its solution at a fixed-point residual of 1e-9 x max pbar (`eisenberg_noe(tol=1e-9)`), which is the
binding bound. Observed differences are about 1e-14 (docs/reports/clearing_crosscheck.md).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from financeos.data import build as B
from financeos.engine.clearing import eisenberg_noe, external_payments
from financeos.engine.crosscheck import (
    CROSSCHECK_RTOL,
    cases_2025,
    compare,
    handmade_cases,
    lp_clearing,
    neva_clearing,
    random_case,
)

ROOT = Path(__file__).resolve().parents[1]
SNB = ROOT / "data" / "external" / "snb" / "2026-10-03"
SNB_LIST = ROOT / "data" / "external" / "banks" / "snb_list_2025.yaml"


def _assert_agree(row: dict) -> None:
    for ref in ("neva", "neva_augmented", "lp"):
        assert row[ref] <= CROSSCHECK_RTOL, (row["name"], ref, row[ref])


@pytest.mark.invariant
@pytest.mark.parametrize("case", handmade_cases(), ids=lambda c: c.name)
def test_handmade_cases_match_hand_derivation(case):
    row = compare(case)
    _assert_agree(row)
    assert row["expected"] is not None and row["expected"] <= 1e-12


def test_handmade_pro_rata_ext_payment():
    case = next(c for c in handmade_cases() if c.name == "pro_rata_ext")
    p = eisenberg_noe(case.L, case.e, external_liabilities=case.ext)
    assert external_payments(p, case.L, case.ext)[0] == pytest.approx(2.0)  # EXT gets 4/10 of 5


@pytest.mark.invariant
@settings(max_examples=150, deadline=None)
@given(seed=st.integers(0, 2**32 - 1))
@example(seed=4096)  # HiGHS "Solve error" with presolve on (found 2026-10-06); the reference retries without
def test_random_networks_agree(seed):
    _assert_agree(compare(random_case(np.random.default_rng(seed), f"seed_{seed}")))


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 2**32 - 1), log_scale=st.floats(-2, 7))
def test_lp_and_neva_scale_invariant(seed, log_scale):
    """Multiplying all amounts by a constant multiplies every reference's payments by the same constant."""
    case = random_case(np.random.default_rng(seed), "s")
    c = 10.0 ** log_scale
    p_bar = case.L.sum(axis=1) + case.ext
    for solve in (lambda L, e, x: lp_clearing(L, e, x), lambda L, e, x: neva_clearing(L, e, x)[0]):
        a, b = solve(case.L, case.e, case.ext), solve(case.L * c, case.e * c, case.ext * c)
        assert np.max(np.abs(a * c - b)) <= CROSSCHECK_RTOL * max(float(p_bar.max()) * c, 1.0)


def test_neva_non_convergence_is_an_error():
    case = next(c for c in handmade_cases() if c.name == "defaulter_cycle_ext")
    with pytest.raises(RuntimeError, match="did not converge"):
        neva_clearing(case.L, case.e, case.ext, max_iter=2)


@pytest.fixture(scope="module")
def built(banks_dir: Path) -> B.BankBuild:
    return B.build(banks_dir, SNB, SNB_LIST)  # banks_dir: tests/conftest.py (ADR-0023)


@pytest.mark.invariant
@pytest.mark.parametrize("which", ["main_parent_removed", "row_a_intragroup_kept"])
def test_2025_networks_agree(built: B.BankBuild, which):
    m = (built.interbank["creditor_exact"] if which == "main_parent_removed"
         else built.interbank_variants["intragroup_kept"])
    rows = [compare(c) for c in cases_2025(built.table, m, which, seed=0, draws=2)]
    for row in rows:
        _assert_agree(row)
    # the scenarios exercise defaults (otherwise the comparison would be trivial)
    assert sum(r["defaults"] > 0 for r in rows) >= len(rows) // 2
    assert any(r["milp"] for r in rows)
    # no shock: only nodes with negative equity can default (e + full inflows - pbar = equity)
    neg_equity = int(((built.table.equity < 0) & (m.liabilities + m.ext_liabilities > 0)).sum())
    for r in rows:
        if r["name"].endswith("/no_shock"):
            assert r["defaults"] <= neg_equity
