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
