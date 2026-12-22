"""Packaging (ADR-0094): the wheel carries the inputs the API reads, and the two run modes behave."""

from __future__ import annotations

import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest

from financeos import provenance

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = {  # repository path -> must be in the wheel under financeos/_bundle/
    "experiments/configs/pd_pilot_v3.yaml",
    "experiments/configs/base.yaml",
    "experiments/configs/theory/two_bank.yaml",
    "experiments/seed_registry.yaml",
    "schemas/decision_passport.schema.json",
    "data/external/banks/snb_list_2025.yaml",
    "data/external/snb/2026-10-03/provenance.json",
    "data/external/snb/2026-10-03/verzbankenkonzern.en.xlsx",
}


def test_force_include_covers_whole_input_directories() -> None:
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    fi = cfg["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    for src, dst in fi.items():
        assert (ROOT / src).exists(), src
        assert dst == f"financeos/_bundle/{src}", (src, dst)  # same relative path in both run modes
    for path in BUNDLED:
        assert any(path == s or path.startswith(s + "/") for s in fi), path
    assert set(cfg["tool"]["hatch"]["build"]["targets"]["sdist"]["only-include"]) >= set(fi)


def test_every_bank_file_is_bundled() -> None:
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    fi = cfg["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert "data/external/banks" in fi  # a directory: a new bank file cannot drop out


def test_checkout_detection(tmp_path: Path) -> None:
    assert provenance.IN_CHECKOUT and provenance.REPO_ROOT == ROOT
    assert provenance._is_checkout(ROOT)
    assert not provenance._is_checkout(tmp_path)
    (tmp_path / "pyproject.toml").write_text("")
    assert not provenance._is_checkout(tmp_path)  # a pyproject alone is some other project


def test_installed_mode_never_calls_git(monkeypatch: pytest.MonkeyPatch) -> None:
    from financeos import api

    def no_git(*a: object, **k: object) -> None:
        raise AssertionError("git called in installed mode")

    monkeypatch.setattr(provenance, "IN_CHECKOUT", False)
    monkeypatch.setattr(api, "IN_CHECKOUT", False)
    monkeypatch.setattr(subprocess, "run", no_git)
    provenance.git_hash.cache_clear()
    try:
        assert provenance.git_hash() == f"installed-{provenance.package_version()}"
        assert api._code_tree() is None
        with pytest.raises(RuntimeError, match="needs a source checkout"):
            provenance.require_checkout("the demo")
    finally:
        provenance.git_hash.cache_clear()


def test_api_provenance_names_the_mode() -> None:
    from financeos import api

    p = api.run_scenario(n_seeds=1, network="maximum_entropy")["provenance"]
    assert p["mode"] == "checkout" and p["package_version"] == provenance.package_version()


@pytest.mark.slow
def test_built_wheel_contains_the_bundle(tmp_path: Path) -> None:
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path)], cwd=ROOT, check=True, capture_output=True
    )
    wheel = next(tmp_path.glob("financeos-*.whl"))
    names = set(zipfile.ZipFile(wheel).namelist())
    for path in BUNDLED | {"DATA_NOTICE.md", "LICENSE"}:
        assert f"financeos/_bundle/{path}" in names, path
    banks = {p.name for p in (ROOT / "data/external/banks/2025").iterdir()}
    assert banks == {
        n.rsplit("/", 1)[1] for n in names if n.startswith("financeos/_bundle/data/external/banks/2025/")
    }
    for n in names:  # bundled copies are byte-identical to the repository
        if n.startswith("financeos/_bundle/") and n.count("/") > 2:
            assert (
                zipfile.ZipFile(wheel).read(n) == (ROOT / n.removeprefix("financeos/_bundle/")).read_bytes()
            ), n
    assert not any(n.startswith(("private/", "results/")) or "/private/" in n for n in names)
