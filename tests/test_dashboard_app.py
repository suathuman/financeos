"""Headless check of every dashboard page (ADR-0091): each renders without an exception."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "apps" / "dashboard" / "app.py"
PAGES = ("Overview", "Data layer", "Theory lab", "Live engine", "Results", "Reproducibility")


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page: str) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # third-party deprecation noise is not a page failure
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(APP), default_timeout=120)
        at.run()
        at.sidebar.radio(key="page").set_value(page).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title[0].value


def _app():  # type: ignore[no-untyped-def]
    from streamlit.testing.v1 import AppTest

    return AppTest.from_file(str(APP), default_timeout=300)


def test_live_controls_extremes() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        at = _app()
        at.run()
        at.sidebar.radio(key="page").set_value("Live engine").run()
        for shock in ("rate", "housing"):
            at.selectbox[0].set_value(shock).run()
            assert not at.exception, [e.value for e in at.exception]
        # sliders: 0 severity, 1 alpha, 2 rho_A, 3 theta, 4 seeds
        for i, value in ((0, 0.5), (0, 2.0), (1, 0.0), (1, 1.0), (2, 0.0), (3, 0.5), (4, 10)):
            at.slider[i].set_value(value).run()
            assert not at.exception, [e.value for e in at.exception]


def test_results_and_theory_controls() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        at = _app()
        at.run()
        at.sidebar.radio(key="page").set_value("Results").run()
        for sb, values in (
            (0, (0.037, 0.2)),
            (1, (1, 2, 3)),
            (2, ("combined", "housing", "liquidity", "rate")),
        ):
            for v in values:
                at.selectbox[sb].set_value(v).run()
                assert not at.exception, [e.value for e in at.exception]
        at.sidebar.radio(key="page").set_value("Theory lab").run()
        for i, v in ((0, 0.5), (1, 32000), (2, 5.0)):
            at.select_slider[i].set_value(v).run()
            assert not at.exception, [e.value for e in at.exception]
