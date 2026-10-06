"""Design calculations of the PD-bias channel (spec 2.2, ADR-0052 pt 15 as amended by ADR-0053). No engine
run, no P2 quantity.

    uv run python scripts/pd_bias_design.py

Prints, from the closed forms of spec 2.2.2 (implemented once, in `financeos.credit.pdbias`) and the base.yaml
segment parameters:
  C3  size and sign of the PD error from the coefficient draw b alone, and of the in-house cross-bank mean;
  C1  theta roots of the Rajan, Seru & Vig reading R-a (55% of actual defaults; the 24-month default rate
      13.9% converted to one year, ADR-0053 pt 4): Theta_RSV;
  C2  Behn, Haselmann & Vig Table II pairs: systematic-shift row values and the pool-level IRB capital check.
The rules are fixed in ADR-0052 pt 15 and ADR-0053 pt 4 (committed before this script was changed). IRB
constants are the CHECKED values of ADR-0053 pt 1 (Swiss Basel III final: scaling 1.0, PD floor 0.0005,
M 2.5); the Behn
check also reports the Basel II constants (1.06 cancels in a ratio; PD floor 0.0003).
tests/test_pd_bias_design.py checks the roots against their equations; tests/test_credit_pdbias.py checks the
closed forms against independent quadrature.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import optimize, special

from financeos.config import load_config
from financeos.credit import pdbias as P
from financeos.credit.decisions import SegmentParams

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "experiments/configs/base.yaml"

# --- targets (docs/PARAMETER_SOURCES.md section 8, CHECKED; readings ADR-0053 pt 4) -----------------------
# Rajan, Seru & Vig (2010 WP) p. 25, Table VI Panel B: "an underprediction of about 55% on actual defaults"
RSV_UNDERPREDICTION = 0.55
RSV_DEFAULT_RATE_24M = 0.139  # same place: actual defaults 13.9% within 24 months of origination
RSV_DEFAULT_RATE = 1.0 - (1.0 - RSV_DEFAULT_RATE_24M) ** 0.5  # one-year rate 0.0721 (ADR-0053 pt 4)
RSV_QUANTILES = (0.8413447460685429, 0.99, 0.999)  # one sd, 99%, 99.9% (ADR-0052 pt 15)
# Behn, Haselmann & Vig (JF 2022) Table II Panel B, IRB loans: (year, IRB PD, actual default rate)
BEHN_TABLE_II = ((2008, 0.0153, 0.0305), (2009, 0.0193, 0.0289), (2010, 0.0199, 0.0230),
                 (2011, 0.0174, 0.0251), (2012, 0.0160, 0.0213))
BEHN_CAPITAL_GAP = 0.76  # Table V, four PD buckets (G121: bucket values not read yet)

THETA_PRIMARY = 0.2  # ADR-0017 pt 4 primary value


def irb_params(basel: str = "III") -> P.IRBParams:
    """CHECKED IRB constants (ADR-0053 pt 1): Swiss Basel III final from base.yaml, or the Basel II values
    (1.06, PD floor 0.0003) kept for the Behn replication row."""
    k = load_config(BASE).model.pd_bias.irb
    assert k.scaling_factor is not None and k.corporate_maturity is not None and k.pd_floor is not None
    if basel == "III":
        return P.IRBParams(confidence=k.confidence, mortgage_correlation=k.mortgage_correlation,
                           scaling_factor=k.scaling_factor, corporate_maturity=k.corporate_maturity,
                           pd_floor=k.pd_floor)
    return P.IRBParams(confidence=k.confidence, mortgage_correlation=k.mortgage_correlation,
                       scaling_factor=1.06, corporate_maturity=k.corporate_maturity, pd_floor=0.0003)


def segments() -> tuple[dict[str, SegmentParams], float, float, float]:
    """Segment parameters, sigma_H, sigma_A and beta_spread of base.yaml."""
    c = load_config(BASE).model.credit
    segs = {n: SegmentParams.from_config(getattr(c, n), n) for n in ("mortgage", "corporate")}
    sigma_a = c.sigma_A if c.sigma_A is not None else c.sigma_H - float(c.accuracy_gain or 0.0)
    return segs, c.sigma_H, sigma_a, c.beta_spread


def pd_ttc(b: float, y: float, sigma: float, theta: float, seg: SegmentParams, *, reported: bool) -> float:
    """TTC PD of the approved pool (spec 2.2.2): `credit.pdbias.pool_pd`."""
    return float(P.pool_pd(b, y, sigma, theta=theta, segment=seg, reported=reported))


def dr_pit(m: float, b: float, y: float, sigma: float, theta: float, beta_spread: float, seg: SegmentParams,
           *, reported: bool) -> float:
    """Point-in-time default share of the approved pool at factor m: `credit.pdbias.pit_default_rate`."""
    return float(P.pit_default_rate(m, b, y, sigma, theta=theta, beta_spread=beta_spread, segment=seg,
                                    reported=reported))


def corporate_r(pd: float) -> float:
    return float(P.corporate_r(pd))


def irb_k(pd: float, segment: str, lgd: float = 1.0, basel: str = "III") -> float:
    """Capital per unit EAD (spec 2.2.3) before 12.5 x scaling factor (they cancel in ratios)."""
    return float(P.irb_capital(pd, segment, lgd, irb_params(basel)))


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


RSV_TARGETS = {"R-a (55% of actual)": 1.0 - RSV_UNDERPREDICTION}  # R-b dropped (ADR-0053 pt 4)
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
    """(year, IRB PD, actual default rate) of Behn et al. Table II Panel B (ADR-0053 pt 4)."""
    return [(str(y), pd, dr) for y, pd, dr in BEHN_TABLE_II]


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
    print(f"# PD-bias design calculations (ADR-0052 pt 15, ADR-0053)\n\ngit {git_hash()}, "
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

    print("\n## C1 Rajan, Seru & Vig: theta roots (mortgage, b = 0, factor M_RSV with true one-year default "
          f"share {RSV_DEFAULT_RATE:.4f} = 1 - (1 - 0.139)^(1/2), target ratio "
          f"{1 - RSV_UNDERPREDICTION:.2f})\n")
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
        print(f"Theta_RSV (sigma_H, reading R-a, all quantiles): [{min(roots_h):.4f}, {max(roots_h):.4f}]; "
              "each root a mild upper bound (the 55% is gross of the macro surprise, ADR-0053 pt 4).")
    r999 = rsv_theta(RSV_TARGETS["R-a (55% of actual)"], 0.999, sigma_h, spread, seg)
    print(f"Root at q = 0.999 (the severity convention of ADR-0038 pt 14), sigma_H: {_fmt(r999)}.")
    print("\n## C2 Behn, Haselmann & Vig Table II (IRB loans): systematic-shift rows and pool-level IRB "
          "capital check (corporate)\n")
    print("| year | IRB PD | actual DR | g_sys = (DR - PD) / DR | K(DR) / K(PD) - 1, Basel III CH | "
          "K(DR) / K(PD) - 1, Basel II |")
    print("| --- | --- | --- | --- | --- | --- |")
    gs = []
    for label, pd, dr in behn_pairs():
        g = (dr - pd) / dr
        gs.append(g)
        k3 = irb_k(dr, "corporate") / irb_k(pd, "corporate") - 1.0
        k2 = irb_k(dr, "corporate", basel="II") / irb_k(pd, "corporate", basel="II") - 1.0
        print(f"| {label} | {pd:.4f} | {dr:.4f} | {g:.4f} | {k3:.4f} | {k2:.4f} |")
    print(f"\nRow values g_sys: {min(gs):.4f} and {max(gs):.4f}. Behn's capital gap (Table V, four PD "
          f"buckets, not reproduced here: bucket values not read, G121): {BEHN_CAPITAL_GAP:.2f}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
