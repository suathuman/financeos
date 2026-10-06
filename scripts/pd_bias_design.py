"""Design calculations of the PD-bias channel (spec 2.2, ADR-0052 pt 15). No engine run, no P2 quantity.

    uv run python scripts/pd_bias_design.py

Prints, from the closed forms of spec 2.2.2 and the base.yaml segment parameters:
  C3  size and sign of the PD error from the coefficient draw b alone, and of the in-house cross-bank mean;
  C1  theta roots of the Rajan, Seru & Vig reading (evidence interval Theta_RSV);
  C2  Behn, Haselmann & Vig: systematic-shift row values and the IRB capital-gap check.
The rules are fixed in ADR-0052 pt 15 (committed before this script). IRB constants other than the 99.9%
confidence and the asset correlations are [VERIFY] (G120); readings of the two papers are [VERIFY] (G121).
tests/test_pd_bias_design.py checks the closed forms against independent quadrature.
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import optimize, special

from financeos.config import load_config
from financeos.credit.decisions import SegmentParams, bvn_cdf, rank_cutoff

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "experiments/configs/base.yaml"
_Z = (1.0, -1.0)
_SQ2 = math.sqrt(2.0)

# --- targets (docs/AUDIT_2026-10-06.md, CHECKED quotes; readings [VERIFY] G121) ---------------------------
RSV_UNDERPREDICTION = 0.55  # Rajan, Seru & Vig (2010 WP) p. 25: "underprediction of about 55%"
RSV_DEFAULT_RATE = 0.139  # same place: "on actual defaults of 13.9%"
RSV_QUANTILES = (0.8413447460685429, 0.99, 0.999)  # one sd, 99%, 99.9% (ADR-0052 pt 15)
BEHN_GAP_PP = (0.005, 0.011)  # Behn, Haselmann & Vig (JF 2022): PDs below realised defaults by 0.5-1.1 pp
BEHN_BASE = (0.02, 0.03)  # on base rates of 2-3%
BEHN_CAPITAL_GAP = 0.76  # capital "76% of the current amount" higher with actual default rates

# --- IRB function (BCBS 2005). CHECKED: 0.999, R = 0.15, corporate R(PD). Others [VERIFY] (G120) ----------
IRB_CONFIDENCE = 0.999
R_MORTGAGE = 0.15
MATURITY_CORPORATE = 2.5  # [VERIFY] effective maturity
THETA_PRIMARY = 0.2  # ADR-0017 pt 4 primary value


def segments() -> tuple[dict[str, SegmentParams], float, float, float]:
    """Segment parameters, sigma_H, sigma_A and beta_spread of base.yaml."""
    c = load_config(BASE).model.credit
    segs = {n: SegmentParams.from_config(getattr(c, n), n) for n in ("mortgage", "corporate")}
    sigma_a = c.sigma_A if c.sigma_A is not None else c.sigma_H - float(c.accuracy_gain or 0.0)
    return segs, c.sigma_H, sigma_a, c.beta_spread


def _law(sigma: float, theta: float) -> tuple[float, float, float]:
    w = sigma * math.sqrt(1.0 - theta)
    return w, sigma * math.sqrt(theta), math.sqrt(1.0 + w * w)


def _shift(s: float, b: float, y: float, z: float, v: float) -> float:
    """Delta_z = s (y - b z / v^2): shift of the believed default threshold (spec 2.2.1)."""
    return s * (y - b * z / (v * v))


def pd_ttc(b: float, y: float, sigma: float, theta: float, seg: SegmentParams, *, reported: bool) -> float:
    """TTC PD of the approved pool (spec 2.2.2): true (reported=False) or the model's reported PD."""
    w, s, v = _law(sigma, theta)
    tau = float(rank_cutoff(s * b, w, seg.approval_share))
    total = 0.0
    for z in _Z:
        d = seg.default_threshold + (_shift(s, b, y, z, v) if reported else 0.0)
        total += float(bvn_cdf(-d / _SQ2, (tau - s * b * z) / v, -1.0 / (_SQ2 * v)))
    return 0.5 * total / seg.approval_share


def dr_pit(m: float, b: float, y: float, sigma: float, theta: float, beta_spread: float, seg: SegmentParams,
           *, reported: bool) -> float:
    """Point-in-time default share of the approved pool at factor m (spec 2.2.2): true or reported."""
    w, s, v = _law(sigma, theta)
    tau = float(rank_cutoff(s * b, w, seg.approval_share))
    total = 0.0
    for z in _Z:
        beta = seg.macro_loading + beta_spread * z
        q = math.sqrt(2.0 - beta)
        d = seg.default_threshold + (_shift(s, b, y, z, v) if reported else 0.0)
        total += float(bvn_cdf((math.sqrt(beta) * m - d) / q, (tau - s * b * z) / v, -1.0 / (q * v)))
    return 0.5 * total / seg.approval_share


def corporate_r(pd: float) -> float:
    """Basel II corporate asset correlation (BCBS 2005; same as scripts/calibrate_parameters.py)."""
    w = (1.0 - math.exp(-50.0 * pd)) / (1.0 - math.exp(-50.0))
    return 0.12 * w + 0.24 * (1.0 - w)


def irb_k(pd: float, segment: str, lgd: float = 1.0) -> float:
    """Capital per unit EAD (spec 2.2.3) without the 12.5 x scaling factor (they cancel in ratios).
    Maturity adjustment coefficients and the 2.5-year maturity are [VERIFY] (G120)."""
    r = R_MORTGAGE if segment == "mortgage" else corporate_r(pd)
    g = float(special.ndtri(IRB_CONFIDENCE))
    cond = float(special.ndtr((special.ndtri(pd) + math.sqrt(r) * g) / math.sqrt(1.0 - r)))
    ma = 1.0
    if segment == "corporate":
        bm = (0.11852 - 0.05478 * math.log(pd)) ** 2
        ma = (1.0 + (MATURITY_CORPORATE - 2.5) * bm) / (1.0 - 1.5 * bm)
    return lgd * (cond - pd) * ma


def _gh(n: int) -> tuple[np.ndarray, np.ndarray]:
    x, w = np.polynomial.hermite_e.hermegauss(n)
    return x, w / w.sum()


# --- C3 -----------------------------------------------------------------------------------------------------

def b_only_error(seg: SegmentParams, sigma: float, theta: float, b: float) -> float:
    """PD^rep(b, y = 0) / PD^true(b) - 1: the PD error from the coefficient draw alone."""
    return pd_ttc(b, 0.0, sigma, theta, seg, reported=True) / pd_ttc(b, 0.0, sigma, theta, seg,
                                                                      reported=False) - 1.0


def inhouse_mean_error(seg: SegmentParams, sigma: float, theta: float, *, with_level: bool,
                       n: int = 40) -> float:
    """E_{b,y}[PD^rep] / E_b[PD^true] - 1 over independent draws (many in-house banks)."""
    x, w = _gh(n)
    ys = x if with_level else np.zeros(1)
    wy = w if with_level else np.ones(1)
    rep = sum(wb * wy_ * pd_ttc(float(b), float(y), sigma, theta, seg, reported=True)
              for b, wb in zip(x, w, strict=True) for y, wy_ in zip(ys, wy, strict=True))
    true = sum(wb * pd_ttc(float(b), 0.0, sigma, theta, seg, reported=False)
               for b, wb in zip(x, w, strict=True))
    return float(rep / true - 1.0)


# --- C1 -----------------------------------------------------------------------------------------------------

def rsv_factor(theta: float, sigma: float, beta_spread: float, seg: SegmentParams) -> float:
    """M_RSV: factor at which the true PIT default share of the pool (b = 0) equals the RSV default rate."""
    return float(optimize.brentq(
        lambda m: dr_pit(m, 0.0, 0.0, sigma, theta, beta_spread, seg, reported=False) - RSV_DEFAULT_RATE,
        -5.0, 20.0, xtol=1e-12))


def rsv_ratio(theta: float, q: float, sigma: float, beta_spread: float, seg: SegmentParams) -> float:
    """DR^rep / DR^true at M_RSV, b = 0, y = Phi^-1(q) (ADR-0052 pt 15 C1)."""
    m = rsv_factor(theta, sigma, beta_spread, seg)
    y = float(special.ndtri(q))
    return dr_pit(m, 0.0, y, sigma, theta, beta_spread, seg, reported=True) / RSV_DEFAULT_RATE


RSV_TARGETS = {"R-a (55% of actual)": 1.0 - RSV_UNDERPREDICTION,
               "R-b (55% of predicted)": 1.0 / (1.0 + RSV_UNDERPREDICTION)}
THETA_MAX = 0.999


def rsv_theta(target: float, q: float, sigma: float, beta_spread: float, seg: SegmentParams) -> float | None:
    """Smallest theta in (0, THETA_MAX) with rsv_ratio = target (200-point scan, then Brent); None if none."""
    grid = np.linspace(1e-6, THETA_MAX, 200)
    f = [rsv_ratio(float(t), q, sigma, beta_spread, seg) - target for t in grid]
    for k in range(len(grid) - 1):
        if f[k] == 0.0:
            return float(grid[k])
        if f[k] * f[k + 1] < 0.0:
            return float(optimize.brentq(lambda t: rsv_ratio(t, q, sigma, beta_spread, seg) - target,
                                         float(grid[k]), float(grid[k + 1]), xtol=1e-10))
    return None


# --- C2 -----------------------------------------------------------------------------------------------------

def behn_pairs() -> list[tuple[str, float, float]]:
    """(reading, reported PD, realised default rate) at the extremes of the quoted ranges [VERIFY G121]."""
    out = []
    for gap in BEHN_GAP_PP:
        for base in BEHN_BASE:
            out.append(("B-a (base = realised)", base - gap, base))
            out.append(("B-b (base = reported)", base, base + gap))
    return out


def git_hash() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _fmt(x: float | None, nd: int = 4) -> str:
    return "none < 0.999" if x is None else f"{x:.{nd}f}"


def main() -> int:
    segs, sigma_h, sigma_a, spread = segments()
    print(f"# PD-bias design calculations (ADR-0052 pt 15)\n\ngit {git_hash()}, "
          f"config {BASE.relative_to(ROOT)}, "
          f"sigma_H {sigma_h}, sigma_A {sigma_a}, beta_spread {spread}, deterministic (no seed)\n")

    print(f"## C3 PD error from the coefficient draw b alone (theta {THETA_PRIMARY}, sigma_H)\n")
    print("| segment | PD^true(b=0) | b = -2 | b = -1 | b = 0 | b = 1 | b = 2 | in-house mean, b only | "
          "in-house mean, b and y |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for name, seg in segs.items():
        errs = [b_only_error(seg, sigma_h, THETA_PRIMARY, b) for b in (-2.0, -1.0, 0.0, 1.0, 2.0)]
        m_b = inhouse_mean_error(seg, sigma_h, THETA_PRIMARY, with_level=False)
        m_by = inhouse_mean_error(seg, sigma_h, THETA_PRIMARY, with_level=True)
        pd0 = pd_ttc(0.0, 0.0, sigma_h, THETA_PRIMARY, seg, reported=False)
        cells = " | ".join(f"{e:+.2e}" for e in errs)
        print(f"| {name} | {pd0:.6f} | {cells} | {m_b:+.2e} | {m_by:+.4f} |")
    print("\nEntries: PD^rep / PD^true - 1 (y = 0); in-house means: E[PD^rep] / E[PD^true] - 1 over "
          "independent draws.\n")

    print(f"## Level draw alone at theta {THETA_PRIMARY} (b = 0): PD^rep(y_q) / PD^true - 1\n")
    print("| segment | sigma | y = -Phi^-1(0.99) | y = -1 | y = 1 | y = Phi^-1(0.99) |")
    print("| --- | --- | --- | --- | --- | --- |")
    y99 = float(special.ndtri(0.99))
    for name, seg in segs.items():
        for sig in (sigma_h, sigma_a):
            t = pd_ttc(0.0, 0.0, sig, THETA_PRIMARY, seg, reported=False)
            vals = [pd_ttc(0.0, y, sig, THETA_PRIMARY, seg, reported=True) / t - 1.0
                    for y in (-y99, -1.0, 1.0, y99)]
            print(f"| {name} | {sig} | " + " | ".join(f"{v:+.4f}" for v in vals) + " |")

    print("\n## C1 Rajan, Seru & Vig: theta roots (mortgage, b = 0, factor M_RSV with true default share "
          "13.9%)\n")
    print("| reading | sigma | q = 0.8413 | q = 0.99 | q = 0.999 |")
    print("| --- | --- | --- | --- | --- |")
    seg = segs["mortgage"]
    roots_h: list[float] = []
    for label, target in RSV_TARGETS.items():
        for sig in (sigma_h, sigma_a):
            row = [rsv_theta(target, q, sig, spread, seg) for q in RSV_QUANTILES]
            if sig == sigma_h:
                roots_h += [r for r in row if r is not None]
            print(f"| {label} | {sig} | " + " | ".join(_fmt(r) for r in row) + " |")
    m0 = rsv_factor(THETA_PRIMARY, sigma_h, spread, seg)
    print(f"\nM_RSV at theta {THETA_PRIMARY}, sigma_H: {m0:.4f} (base combined scenario factor: 3.0902, "
          "ADR-0038 pt 14).")
    if roots_h:
        print(f"Theta_RSV (sigma_H, all readings and quantiles): [{min(roots_h):.4f}, {max(roots_h):.4f}]; "
              "each root an upper bound for its reading (ADR-0052 pt 15).")
    print("\n## C2 Behn, Haselmann & Vig: systematic-shift rows and IRB capital-gap check (corporate)\n")
    print("| reading | reported PD | realised DR | g_sys = (DR - PD) / DR | "
          "K(DR) / K(PD) - 1 [VERIFY G120] |")
    print("| --- | --- | --- | --- | --- |")
    gs = []
    for label, pd, dr in behn_pairs():
        g = (dr - pd) / dr
        gs.append(g)
        kgap = irb_k(dr, "corporate") / irb_k(pd, "corporate") - 1.0
        print(f"| {label} | {pd:.4f} | {dr:.4f} | {g:.4f} | {kgap:.4f} |")
    print(f"\nRow values g_sys: {min(gs):.4f} and {max(gs):.4f}. Behn's capital gap: {BEHN_CAPITAL_GAP:.2f}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
