"""Install the built wheel in a fresh venv and check it against the source checkout (ADR-0094).

Usage: python scripts/wheel_smoke.py [--python 3.11] [--wheel dist/financeos-*.whl]

Steps:
1. Build the wheel with `uv build`, unless `--wheel` names one.
2. Create a fresh venv and install the wheel with base dependencies only.
3. In a temporary directory outside the repository, with no PYTHONPATH, run a fixed API probe.
4. Run the same probe here, in the checkout.

The probe's outputs must be identical, apart from provenance fields that name the run mode. When the fresh
environment resolves other numpy/scipy/pandas versions than the checkout (e.g. on Python 3.11), floating-point
results may differ in the last bits. Then the check is relative 1e-10 on numbers and exact on everything else,
and the script reports the version difference. `--locked` pins the versions to uv.lock, so outputs must be
identical (CI). In the installed probe, `financeos.api` must import no plotting or app packages, and the demo
CLI must refuse with a clear message.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PROBE = r"""
import json, sys
from financeos import api, provenance
out = {
    "scenario": api.run_scenario(shock="combined", rho=0.8, alpha=0.7, network="maximum_entropy", n_seeds=3,
                                 per_seed=True),
    "band": api.run_scenario(n_seeds=2, severity=1.4),
    "equilibrium": api.equilibrium(accuracy_gain=0.05, rho_A=1.0, convexity=3.0, n_borrowers=500),
    "heavy_modules": sorted(m for m in ("plotly", "streamlit", "matplotlib") if m in sys.modules),
    "in_checkout": provenance.IN_CHECKOUT,
    "versions": {m: __import__(m).__version__ for m in ("numpy", "scipy", "pandas")},
}
out["provenance"] = [out[k].pop("provenance") for k in ("scenario", "band")]
print(json.dumps(out, sort_keys=True, default=repr))
"""


def max_rel(x: object, y: object) -> float:
    """Largest relative difference between matching floats (0 when the structures hold none)."""
    if isinstance(x, dict) and isinstance(y, dict):
        return max((max_rel(x[k], y[k]) for k in x.keys() & y.keys()), default=0.0)
    if isinstance(x, list) and isinstance(y, list):
        return max((max_rel(u, v) for u, v in zip(x, y, strict=False)), default=0.0)
    if isinstance(x, float) and isinstance(y, float) and x != y:
        return abs(x - y) / max(abs(x), abs(y))
    return 0.0


def same(x: object, y: object, rtol: float) -> bool:
    if isinstance(x, dict) and isinstance(y, dict):
        return x.keys() == y.keys() and all(same(x[k], y[k], rtol) for k in x)
    if isinstance(x, list) and isinstance(y, list):
        return len(x) == len(y) and all(same(u, v, rtol) for u, v in zip(x, y, strict=True))
    if isinstance(x, float) and isinstance(y, float) and rtol > 0:
        return x == y or abs(x - y) <= rtol * max(abs(x), abs(y))
    return x == y


def run(cmd: list[str], **kw: object) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout  # type: ignore[call-overload]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default="3.12")
    ap.add_argument("--wheel", default=None)
    ap.add_argument(
        "--locked", action="store_true", help="pin dependencies to uv.lock (then outputs must be identical)"
    )
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="financeos-wheel-") as tmp:
        t = Path(tmp)
        if a.wheel:
            wheel = Path(a.wheel).resolve()
        else:
            run(["uv", "build", "--wheel", "--out-dir", str(t / "dist")], cwd=ROOT)
            wheel = next((t / "dist").glob("financeos-*.whl"))
        venv = t / "venv"
        run(["uv", "venv", "--python", a.python, str(venv)])
        py = venv / "bin" / "python"
        pins: list[str] = []
        if a.locked:
            req = t / "locked.txt"
            req.write_text(
                run(
                    [
                        "uv",
                        "export",
                        "--frozen",
                        "--no-hashes",
                        "--no-dev",
                        "--no-emit-project",
                        "--format",
                        "requirements-txt",
                    ],
                    cwd=ROOT,
                )
            )
            pins = ["-c", str(req)]
        run(["uv", "pip", "install", "--python", str(py), *pins, str(wheel)])
        work = t / "work"
        work.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
        installed = json.loads(run([str(py), "-I", "-c", PROBE], cwd=work, env=env))
        demo = subprocess.run(
            [str(py), "-I", "-m", "financeos.showcase"], cwd=work, env=env, capture_output=True, text=True
        )
    here = json.loads(run([sys.executable, "-c", PROBE], cwd=ROOT))
    problems = []
    if installed["in_checkout"] or not here["in_checkout"]:
        problems.append(f"run modes: installed={installed['in_checkout']}, checkout={here['in_checkout']}")
    if installed["heavy_modules"]:
        problems.append(f"financeos.api imported {installed['heavy_modules']}")
    for p_inst, p_here in zip(installed["provenance"], here["provenance"], strict=True):
        if (p_inst["mode"], p_inst["code_tree"], p_here["mode"]) != ("installed", None, "checkout"):
            problems.append(f"provenance modes: {p_inst} / {p_here}")
        if p_inst["package_version"] != p_here["package_version"]:
            problems.append("package_version differs between installed and checkout")
        for key in ("base_config", "base_config_sha256", "seed_registry"):
            if p_inst[key] != p_here[key]:
                problems.append(f"provenance {key}: {p_inst[key]} vs {p_here[key]}")
    exact = installed["versions"] == here["versions"]
    if a.locked and not exact:
        problems.append(f"--locked but versions differ: {installed['versions']} vs {here['versions']}")
    rtol = 0.0 if exact else 1e-10
    for k in ("scenario", "band", "equilibrium"):
        if not same(installed[k], here[k], rtol):
            problems.append(f"{k}: installed output differs from the checkout (rtol {rtol})")
    if demo.returncode == 0 or "needs a source checkout" not in demo.stderr:
        problems.append("python -m financeos.showcase did not refuse clearly outside a checkout")
    for p in problems:
        print("FAIL", p)
    if not problems:
        worst = max(max_rel(installed[k], here[k]) for k in ("scenario", "band", "equilibrium"))
        how = (
            "identical"
            if exact
            else f"equal to rtol 1e-10, largest relative difference {worst:.1e} "
            f"({installed['versions']} vs {here['versions']})"
        )
        print(f"wheel OK on Python {a.python}: {wheel.name}; outputs {how} to the checkout")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
