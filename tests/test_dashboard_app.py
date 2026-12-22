"""Headless checks of the dashboard (ADR-0091): every page renders and every control value runs."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any

import pytest

DASH = Path(__file__).resolve().parents[1] / "apps" / "dashboard"
PAGES = ("overview", "data_layer", "theory", "live", "results", "reproducibility")


def _page(name: str) -> Any:
    from streamlit.testing.v1 import AppTest

    script = f"import sys\nsys.path.insert(0, {str(DASH)!r})\nimport ui\nui.setup()\nui.{name}()\n"
    return AppTest.from_string(script, default_timeout=300)


def _run(at: Any) -> Any:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # third-party deprecation noise is not a page failure
        return at.run()


def _ok(at: Any) -> None:
    assert not at.exception, [e.value for e in at.exception]


def test_app_with_navigation_renders() -> None:
    from streamlit.testing.v1 import AppTest

    at = _run(AppTest.from_file(str(DASH / "app.py"), default_timeout=300))
    _ok(at)
    assert at.title[0].value.startswith("When do banks")


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page: str) -> None:
    at = _run(_page(page))
    _ok(at)
    assert at.title[0].value


def test_live_controls_extremes() -> None:
    at = _run(_page("live"))
    for shock in ("rate", "housing"):
        _run(at.selectbox[0].set_value(shock))
        _ok(at)
    # sliders: 0 severity, 1 alpha, 2 rho_A, 3 theta, 4 seeds
    for i, value in ((0, 0.5), (0, 2.0), (1, 0.0), (1, 1.0), (2, 0.0), (3, 0.5), (4, 10)):
        _run(at.slider[i].set_value(value))
        _ok(at)


def test_live_suppressed_state_is_labelled() -> None:
    at = _run(_page("live"))
    _run(at.slider[0].set_value(1.05))
    _ok(at)
    values = [m.value for m in at.metric]
    assert "suppressed" in values and not any("nan" in str(v) for v in values)


def test_results_controls() -> None:
    at = _run(_page("results"))
    for sb, values in ((0, (0.037, 0.2)), (1, (1, 2, 3)), (2, ("combined", "housing", "liquidity", "rate"))):
        for v in values:
            _run(at.selectbox[sb].set_value(v))
            _ok(at)


def test_theory_controls() -> None:
    at = _run(_page("theory"))
    for i, v in ((0, 0.5), (1, 32000), (2, 5.0)):
        _run(at.select_slider[i].set_value(v))
        _ok(at)


def test_results_equilibrium_and_shapley_controls() -> None:
    """Every scenario and outcome of the two new tabs renders (main rows have no failures: F_n is a note)."""
    from financeos.showcase import sources as S

    at = _run(_page("results"))
    _ok(at)
    n = len(at.selectbox) - 2  # the last two belong to the Policies tab
    eq, sh, out = at.selectbox[n - 3], at.selectbox[n - 2], at.selectbox[n - 1]
    for row in S.equilibrium_band()["row"].unique():
        _run(eq.set_value(row))
        _ok(at)
    for row in S.shapley_band()["row"].unique():
        for o in ("L_sys", "F_n"):
            _run(at.selectbox[n - 2].set_value(row))
            _run(at.selectbox[n - 1].set_value(o))
            _ok(at)
            text = " ".join(str(e.value) for e in (*at.markdown, *at.caption))
            assert "One channel at a time, systemic loss." in text
            assert ("whatever the outcome chosen above" in text) == (o == "F_n")
    assert sh.label == "Scenario" and out.label == "Outcome"


def test_results_policy_controls() -> None:
    """Every scenario and outcome of the Policies tab renders, with the reading from the run tables."""
    from financeos.showcase import sources as S

    at = _run(_page("results"))
    _ok(at)
    row, out = at.selectbox(key="policy_row"), at.selectbox(key="policy_outcome")
    for r in S.policy_band()["row"].unique():
        for o in ("L_sys", "F_n"):
            _run(row.set_value(r))
            _run(out.set_value(o))
            _ok(at)
    assert any("policy levels raise mean systemic loss" in m.value for m in at.markdown)
