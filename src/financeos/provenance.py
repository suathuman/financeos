"""Provenance helpers for manifests (CLAUDE.md section 4 point 5): git hash and array digests.

`git_hash` is computed once per process (cached): the short commit hash of the repository that contains this
package, with `-dirty` if `src`, `scripts` or `data/external` have uncommitted changes, or "unknown" outside a
git checkout. Digests are sha256 over dtype, shape and bytes, so equal arrays give equal digests.
"""
from __future__ import annotations

import functools
import hashlib
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]


@functools.cache
def git_hash() -> str:
    """Short commit hash (+ "-dirty"), or "unknown" if git or the checkout is not available."""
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
