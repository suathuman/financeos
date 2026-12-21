"""Provenance helpers for manifests (CLAUDE.md section 4 point 5): git hash and array digests.

`git_hash` is computed once per process (cached): the short commit hash of the repository that contains this
package, with `-dirty` if `src`, `scripts` or `data/external` have uncommitted changes, or "unknown" outside a
git checkout. Digests are sha256 over dtype, shape and bytes, so equal arrays give equal digests.

Two run modes (ADR-0094). In a source checkout `REPO_ROOT` is the repository. In an installed wheel it is the
bundled input snapshot `financeos/_bundle`, which holds the same files at the same repository-relative paths
(configs, seed registry, bank and SNB data). Then git is never called, because the working directory or an
enclosing repository says nothing about this package; provenance reports the package version instead.
"""
from __future__ import annotations

import functools
import hashlib
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

_PACKAGE = Path(__file__).resolve().parent
_SOURCE_ROOT = _PACKAGE.parents[1]


def _is_checkout(root: Path) -> bool:
    return (
        (root / "pyproject.toml").is_file()
        and (root / "src" / "financeos" / "provenance.py").is_file()
        and (root / "experiments" / "seed_registry.yaml").is_file()
    )


IN_CHECKOUT = _is_checkout(_SOURCE_ROOT)
BUNDLE = _PACKAGE / "_bundle"
REPO_ROOT = _SOURCE_ROOT if IN_CHECKOUT else BUNDLE


@functools.cache
def package_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("financeos")
    except PackageNotFoundError:
        return "unknown"


def require_checkout(what: str) -> None:
    """Raise a clear error for features that read the repository (results, docs, tests), not the bundle."""
    if not IN_CHECKOUT:
        raise RuntimeError(
            f"{what} needs a source checkout of FinanceOS (it reads results/ and docs/). The installed "
            "package provides financeos.api and the engine; clone the repository for the demo and the "
            "experiment CLI."
        )


@functools.cache
def git_hash() -> str:
    """Short commit hash (+ "-dirty"), or "unknown" if git or the checkout is not available; in an installed
    package "installed-<version>" (no git call: an enclosing repository would report the wrong commit)."""
    if not IN_CHECKOUT:
        return f"installed-{package_version()}"
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "scripts", "data/external"],
                               cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head + ("-dirty" if dirty else "") if head else "unknown"


def update_digest(h: Any, x: Any) -> None:
    """Feed one value (array, scalar, string or tuple of those) into a hashlib object."""
    if isinstance(x, str):
        h.update(b"s" + x.encode())
    elif isinstance(x, tuple):
        h.update(b"t%d" % len(x))
        for item in x:
            update_digest(h, item)
    else:
        a = np.ascontiguousarray(np.asarray(x))
        h.update(f"a{a.dtype.str}{a.shape}".encode())
        h.update(a.tobytes())


def digest(*values: Any) -> str:
    """sha256 hex digest of the given values in order."""
    h = hashlib.sha256()
    for v in values:
        update_digest(h, v)
    return h.hexdigest()
