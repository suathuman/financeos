"""Two-bank model with a model-level scoring error theta, large-pool limit (spec sections 2, 10).

Error law (spec section 2, ADR-0017):

    e_ij = sigma_i * ( sqrt(theta) b_i z_j + sqrt(1 - theta) ( sqrt(rho_i) C_j + sqrt(1 - rho_i) U_ij ) )
    b_i  = sqrt(rho_i) * Bbar + sqrt(1 - rho_i) * Btilde_i

Technology A: (sigma_A, rho_A); H: (sigma_H, rho_H = 0), same theta, so corr(b_1, b_2) = rho_A if both
banks adopt and 0 otherwise. Borrower j has cyclical sensitivity beta_j = beta + delta * z_j with
z_j = +1 or -1 (probability 1/2, independent of everything else; ADR-0019 pt 2) and defaults iff
x_j + sqrt(beta_j) M + sqrt(1 - beta_j) eta_j > d. Rank rule with approval share a, as in `two_bank`.

Large-pool limit (m -> infinity, ADR-0019 pt 3): given (M, b_i) bank i's loss rate is deterministic,

    L_i = lgd * E[D * A_i | M, b_i] / a,   A_i = 1[xhat_i < tau_i(|b_i|)],

so the only cross-bank dependence left is corr(b_1, b_2). Failure F_i = 1[L_i > k]. Numerics (ADR-0019
pt 4): fixed M -> failure set in b as a union of intervals, exact (bivariate-)normal rectangle
probabilities; random M -> L is strictly increasing in M, F_i = 1[M > M_i*(b_i)], M*(b) solved exactly on
the b-grid. Loss second moments use the Mehler (Hermite) expansion of L in b.

theta = 0 with beta_spread = 0 nests the m -> infinity limit of `two_bank` (tests/test_two_bank_theta.py).
Units: loss rates are fractions of a bank's loan book; W as in `two_bank`. Nothing is calibrated; outputs
are mechanism illustrations, never results about real banks.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from typing import Any

import numpy as np
from scipy import interpolate

from financeos.theory.two_bank import (
    _GH_W,
    _GH_Z,
    _WX,
    _X,
    Profile,
    ProfileResult,
    Tech,
    TwoBankAnalysis,
    TwoBankConfig,
    _composite_gauss_legendre,
    _norm_cdf,
    _norm_ppf,
    analyse_profiles,
    bvn_cdf,
)

PROFILES: tuple[Profile, ...] = (("H", "H"), ("A", "H"), ("H", "A"), ("A", "A"))

# b ~ N(0, 1): composite Gauss-Legendre on [-7.5, 7.5] (mass outside 6e-14), normalised density weights.
B_MAX = 7.5
_B, _WB_RAW = _composite_gauss_legendre(-B_MAX, B_MAX, panels=48, order=8)
_WB = _WB_RAW * np.exp(-0.5 * _B ** 2)
_WB = _WB / _WB.sum()

# Gauss-Hermite (probabilists') nodes for the Hermite coefficients of L(b) (Mehler expansion).
N_HERMITE = 40
_HB, _HW = np.polynomial.hermite_e.hermegauss(80)
_HW = _HW / _HW.sum()

_Z_TYPES = (1.0, -1.0)          # z_j = +1 (high cyclical sensitivity), -1 (low); probability 1/2 each
_BIG = 40.0                     # stands in for +/- infinity in bvn_cdf (Phi(40) == 1 in float64)
_M_RANGE = 12.0                 # random M: M* is clipped to mu_M +/- 12 s_M (tail mass < 2e-33)


# --- configuration -----------------------------------------------------------------------------

@dataclass(frozen=True)
class ThetaConfig:
    """Parameters of the large-pool two-bank model with model-level error. No defaults (ADR-0011).

    Same meaning and units as `two_bank.TwoBankConfig` (there is no n_borrowers: m -> infinity), plus
    theta: share of scoring-error variance that is model-level, in [0, 1) (latent, ADR-0017);
    beta_spread: delta in beta_j = macro_loading +/- delta, with 0 <= macro_loading - delta and
    macro_loading + delta < 1 [ASSUMPTION, ADR-0019 pt 2].
    """

    sigma_A: float
    sigma_H: float
    rho_A: float
    theta: float
    beta_spread: float
    approval_share: float
    macro_loading: float
    default_threshold: float
    stress_shock: float
    macro_sd: float
    lgd: float
    capital_ratio: float
    failure_cost: float
    convexity: float
    private_failure_cost: float

    def __post_init__(self) -> None:
        for f in fields(self):
            if not math.isfinite(getattr(self, f.name)):
                raise ValueError(f"{f.name} must be finite")
        checks = [
            (self.sigma_A > 0.0, "sigma_A must be > 0"),
            (self.sigma_H > 0.0, "sigma_H must be > 0"),
            (self.sigma_A <= self.sigma_H, "accuracy_gain = sigma_H - sigma_A must be >= 0 (ADR-0007)"),
            (0.0 <= self.rho_A <= 1.0, "rho_A must be in [0, 1]"),
            (0.0 <= self.theta < 1.0, "theta must be in [0, 1)"),
            (self.beta_spread >= 0.0, "beta_spread must be >= 0"),
            (0.0 < self.approval_share < 1.0, "approval_share must be in (0, 1)"),
            (0.0 <= self.macro_loading - self.beta_spread, "macro_loading - beta_spread must be >= 0"),
            (self.macro_loading + self.beta_spread < 1.0, "macro_loading + beta_spread must be < 1"),
            (self.macro_loading + self.beta_spread > 0.0, "some borrowers must load on M"),
            (self.macro_sd >= 0.0, "macro_sd must be >= 0"),
            (0.0 < self.lgd <= 1.0, "lgd must be in (0, 1]"),
            (self.capital_ratio >= 0.0, "capital_ratio must be >= 0"),
            (self.failure_cost >= 0.0, "failure_cost must be >= 0"),
            (self.convexity > 0.0, "convexity must be > 0"),
            (self.private_failure_cost >= 0.0, "private_failure_cost must be >= 0"),
        ]
        for ok, msg in checks:
            if not ok:
                raise ValueError(msg)

    @property
    def accuracy_gain(self) -> float:
        """g = sigma_H - sigma_A (ADR-0007)."""
        return self.sigma_H - self.sigma_A

    def with_(self, **kw: Any) -> ThetaConfig:
        return replace(self, **kw)

    @classmethod
    def from_two_bank(cls, tb: TwoBankConfig, *, theta: float, beta_spread: float) -> ThetaConfig:
        """Map a TwoBankConfig (n_borrowers is dropped: large-pool limit) and add theta, beta_spread."""
        kw = {f.name: getattr(tb, f.name) for f in fields(tb) if f.name != "n_borrowers"}
        return cls(theta=theta, beta_spread=beta_spread, **kw)

    def physics(self) -> Physics:
        """Fields that fix loss and failure laws (all but sigma, rho_A, phi, gamma, lambda)."""
        return Physics(
            theta=self.theta, beta_spread=self.beta_spread, approval_share=self.approval_share,
            macro_loading=self.macro_loading, default_threshold=self.default_threshold,
            stress_shock=self.stress_shock, macro_sd=self.macro_sd, lgd=self.lgd,
            capital_ratio=self.capital_ratio,
        )

    def sigma(self, tech: Tech) -> float:
        if tech == "A":
            return self.sigma_A
        if tech == "H":
            return self.sigma_H
        raise ValueError(f"technology must be 'A' or 'H', got {tech!r}")


@dataclass(frozen=True)
class Physics:
    """Hashable subset of ThetaConfig that fixes the borrower population, the shock and the failure rule."""

    theta: float
    beta_spread: float
    approval_share: float
    macro_loading: float
    default_threshold: float
    stress_shock: float
    macro_sd: float
    lgd: float
    capital_ratio: float


# --- building blocks ---------------------------------------------------------------------------

def rank_cutoff(tilt: np.ndarray, noise_sd: float, a: float) -> np.ndarray:
    """Large-pool rank-rule cut-off tau for each tilt t = sigma sqrt(theta) |b| (units of x).

    Solves (1/2) [Phi((tau - t) / v) + Phi((tau + t) / v)] = a with v = sqrt(1 + noise_sd^2), the share of
    borrowers with xhat = x + t z + noise below tau (x ~ N(0, 1), z = +/-1). t = 0 gives the closed form
    v Phi^-1(a) of `two_bank` exactly. Bisection on the bracket [v z_a - t, v z_a + t] (the mixture CDF
    lies between its two components), 64 halvings, then the residual is checked.
    """
    tilt = np.abs(np.asarray(tilt, dtype=float))
    v = math.sqrt(1.0 + noise_sd * noise_sd)
    za = _norm_ppf(a)
    tau = np.full(tilt.shape, v * za)
    mov = tilt > 0.0
    if mov.any():
        s = tilt[mov]
        lo, hi = v * za - s, v * za + s
        for _ in range(64):
            mid = 0.5 * (lo + hi)
            below = 0.5 * (_norm_cdf((mid - s) / v) + _norm_cdf((mid + s) / v)) < a
            lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
        t = 0.5 * (lo + hi)
        res = 0.5 * (_norm_cdf((t - s) / v) + _norm_cdf((t + s) / v)) - a
        if float(np.max(np.abs(res))) > 1e-12:
            raise RuntimeError("rank_cutoff did not converge")
        tau[mov] = t
    return np.asarray(tau)


def _kernels_at(sigma: float, theta: float, a: float, b: np.ndarray) -> np.ndarray:
    """Weighted approval kernels on the x-grid, shape (2 z-types, len(b), nX): _WX * P(A | x, z, b)."""
    w = sigma * math.sqrt(1.0 - theta)                     # borrower-level noise sd
    s = sigma * math.sqrt(theta)                           # model-level loading
    tau = rank_cutoff(s * b, w, a)
    out = np.empty((2, len(b), len(_X)))
    for iz, z in enumerate(_Z_TYPES):
        shift = tau - s * b * z
        out[iz] = _WX[None, :] * _norm_cdf((shift[:, None] - _X[None, :]) / w)
    return out


@lru_cache(maxsize=2)
def _grid_kernels(sigma: float, theta: float, a: float) -> np.ndarray:
    k = _kernels_at(sigma, theta, a, _B)
    k.flags.writeable = False
    return k


@lru_cache(maxsize=4)
def _hermite_kernels(sigma: float, theta: float, a: float) -> np.ndarray:
    k = _kernels_at(sigma, theta, a, _HB)
    k.flags.writeable = False
    return k


def _default_probs(ph: Physics, shocks: np.ndarray) -> np.ndarray:
    """P(D = 1 | x, z, M), shape (2 z-types, len(shocks), nX)."""
    out = np.empty((2, len(shocks), len(_X)))
    for iz, z in enumerate(_Z_TYPES):
        beta = ph.macro_loading + ph.beta_spread * z
        c = ph.default_threshold - math.sqrt(beta) * shocks
        out[iz] = _norm_cdf((_X[None, :] - c[:, None]) / math.sqrt(1.0 - beta))
    return out


def _loss_table(ph: Physics, pd: np.ndarray, kern: np.ndarray) -> np.ndarray:
    """L(M, b) on (shock nodes, b nodes): lgd * E[D A | M, b] / a."""
    eda = 0.5 * (pd[0] @ kern[0].T + pd[1] @ kern[1].T)
    return np.asarray(ph.lgd * eda / ph.approval_share)


def _loss_pairs(ph: Physics, shocks: np.ndarray, kern: np.ndarray) -> np.ndarray:
    """L(M_j, b_j) for paired shocks and kernel rows (kern shape (2, n, nX))."""
    pd = _default_probs(ph, shocks)
    eda = 0.5 * (np.einsum("jx,jx->j", pd[0], kern[0]) + np.einsum("jx,jx->j", pd[1], kern[1]))
    return np.asarray(ph.lgd * eda / ph.approval_share)


def _macro_nodes(ph: Physics) -> tuple[np.ndarray, np.ndarray]:
    if ph.macro_sd == 0.0:
        return np.array([ph.stress_shock]), np.array([1.0])
    return ph.stress_shock + ph.macro_sd * _GH_Z, _GH_W


def loss_curve(cfg: ThetaConfig, tech: Tech, b: np.ndarray, shock: float) -> np.ndarray:
    """L(M = shock, b) for a technology at arbitrary coefficient errors b (exact, for tests and figures)."""
    ph = cfg.physics()
    b = np.atleast_1d(np.asarray(b, dtype=float))
    kern = _kernels_at(cfg.sigma(tech), ph.theta, ph.approval_share, b)
    return _loss_pairs(ph, np.full(len(b), float(shock)), kern)


# --- one technology ----------------------------------------------------------------------------

@dataclass(frozen=True)
class TechOutcome:
    """Large-pool law of one bank's loss for one technology (sigma) under given physics.

    mean_loss: E[L]; p_fail: P(L > k); hermite: (n shock nodes, N_HERMITE + 1) normalised Hermite
    coefficients of b -> L(M, b) (Mehler expansion); shock_weights: matching weights;
    intervals: failure set in b (fixed M); mstar: failure threshold M*(b) on the b-grid (random M).
    """

    sigma: float
    mean_loss: float
    p_fail: float
    hermite: np.ndarray
    shock_weights: np.ndarray
    intervals: tuple[tuple[float, float], ...] | None
    mstar: np.ndarray | None


def _bisect_b(ph: Physics, sigma: float, shock: float, lo: np.ndarray, hi: np.ndarray,
              lo_above: np.ndarray) -> np.ndarray:
    """Roots of L(shock, b) = k in [lo, hi] (one sign change each); lo_above: L(lo) > k."""
    k = ph.capital_ratio
    lo, hi = lo.copy(), hi.copy()
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        kern = _kernels_at(sigma, ph.theta, ph.approval_share, mid)
        above = _loss_pairs(ph, np.full(len(mid), shock), kern) > k
        same = above == lo_above
        lo = np.where(same, mid, lo)
        hi = np.where(same, hi, mid)
    return 0.5 * (lo + hi)


def _failure_intervals(ph: Physics, sigma: float, loss_b: np.ndarray) -> tuple[tuple[float, float], ...]:
    """{b : L(b) > k} as disjoint intervals (fixed M); +/-inf at the ends of the b-range."""
    above = loss_b > ph.capital_ratio
    flips = np.nonzero(above[1:] != above[:-1])[0]
    roots: np.ndarray | list[float] = []
    if len(flips):
        roots = _bisect_b(ph, sigma, ph.stress_shock, _B[flips], _B[flips + 1], above[flips])
    edges = [-math.inf] + [float(r) for r in roots] + [math.inf]
    states = [bool(above[0])] + [not bool(above[i]) for i in flips]
    return tuple((edges[i], edges[i + 1]) for i, s in enumerate(states) if s)


def _solve_mstar(ph: Physics, sigma: float, kern: np.ndarray) -> np.ndarray:
    """M*(b) with L(M*, b) = k on the b-grid (L strictly increasing in M), clipped to mu +/- 12 s."""
    k = ph.capital_ratio
    m_lo = ph.stress_shock - _M_RANGE * ph.macro_sd
    m_hi = ph.stress_shock + _M_RANGE * ph.macro_sd
    grid = np.linspace(m_lo, m_hi, 241)
    table = _loss_table(ph, _default_probs(ph, grid), kern)            # (241, nb)
    out = np.empty(len(_B))
    never = table[-1] <= k
    always = table[0] > k
    out[never], out[always] = m_hi, m_lo
    todo = np.nonzero(~never & ~always)[0]
    if len(todo):
        idx = np.argmax(table[:, todo] > k, axis=0)                     # first grid M with L > k
        lo, hi = grid[idx - 1], grid[idx]
        f_lo = table[idx - 1, todo] - k
        f_hi = table[idx, todo] - k
        sub = kern[:, todo, :]
        side = np.zeros(len(todo))                                      # previous update: +1 hi, -1 lo
        for _ in range(200):                                            # Illinois (regula falsi)
            x = (lo * f_hi - hi * f_lo) / (f_hi - f_lo)
            fx = _loss_pairs(ph, x, sub) - k
            if float(np.max(np.abs(fx))) < 1e-14:
                break
            right = fx > 0                                              # root lies left of x
            hi, f_hi = np.where(right, x, hi), np.where(right, fx, f_hi)
            lo, f_lo = np.where(right, lo, x), np.where(right, f_lo, fx)
            f_lo = np.where(right & (side == 1), 0.5 * f_lo, f_lo)
            f_hi = np.where(~right & (side == -1), 0.5 * f_hi, f_hi)
            side = np.where(right, 1, -1)
        else:
            raise RuntimeError("M* root search did not converge")
        out[todo] = x
    return out


def _hermite_coefficients(loss_hb: np.ndarray) -> np.ndarray:
    """c_n(M) = E[L(M, b) h_n(b)], h_n = He_n / sqrt(n!), n = 0..N_HERMITE, from Gauss-Hermite nodes."""
    h_prev, h = np.zeros_like(_HB), np.ones_like(_HB)
    coefs = np.empty((loss_hb.shape[0], N_HERMITE + 1))
    for n in range(N_HERMITE + 1):
        coefs[:, n] = loss_hb @ (_HW * h)
        h_prev, h = h, (_HB * h - math.sqrt(n) * h_prev) / math.sqrt(n + 1)
    return coefs


@lru_cache(maxsize=2048)
def tech_outcome(ph: Physics, sigma: float) -> TechOutcome:
    """Loss and failure law of one bank using error scale sigma (large-pool limit)."""
    kern = _grid_kernels(sigma, ph.theta, ph.approval_share)
    shocks, wm = _macro_nodes(ph)
    loss = _loss_table(ph, _default_probs(ph, shocks), kern)          # (nM, nb)
    mean = float(wm @ (loss @ _WB))
    hk = _hermite_kernels(sigma, ph.theta, ph.approval_share)
    hermite = _hermite_coefficients(_loss_table(ph, _default_probs(ph, shocks), hk))
    if ph.macro_sd == 0.0:
        iv = _failure_intervals(ph, sigma, loss[0])
        p = sum(float(_norm_cdf(hi) - _norm_cdf(lo)) for lo, hi in iv)
        return TechOutcome(sigma, mean, p, hermite, wm, iv, None)
    mstar = _solve_mstar(ph, sigma, kern)
    mstar.flags.writeable = False
    p = float(_WB @ _norm_cdf((ph.stress_shock - mstar) / ph.macro_sd))
    return TechOutcome(sigma, mean, p, hermite, wm, None, mstar)


# --- two banks ---------------------------------------------------------------------------------

def _rect(i1: tuple[float, float], i2: tuple[float, float], r: float) -> float:
    """P(b_1 in i1, b_2 in i2) for standard bivariate normal with correlation r."""
    l1, h1 = (max(min(v, _BIG), -_BIG) for v in i1)
    l2, h2 = (max(min(v, _BIG), -_BIG) for v in i2)
    f = bvn_cdf(np.array([h1, l1, h1, l1]), np.array([h2, h2, l2, l2]), r)
    return max(float(f[0] - f[1] - f[2] + f[3]), 0.0)


def joint_failure(ph: Physics, t1: TechOutcome, t2: TechOutcome, r: float) -> float:
    """P(F_1 F_2) when corr(b_1, b_2) = r."""
    if t1.intervals is not None and t2.intervals is not None:
        return sum(_rect(i1, i2, r) for i1 in t1.intervals for i2 in t2.intervals)
    assert t1.mstar is not None and t2.mstar is not None
    if r == 1.0 and t1.sigma == t2.sigma:
        return t1.p_fail
    b2 = r * _B[:, None] + math.sqrt(max(1.0 - r * r, 0.0)) * _B[None, :]
    if r == 0.0:
        m2 = np.broadcast_to(t2.mstar[None, :], b2.shape)
    else:
        spline = interpolate.CubicSpline(_B, t2.mstar)
        m2 = np.clip(spline(np.clip(b2, -B_MAX, B_MAX)), t2.mstar.min(), t2.mstar.max())
    worst = np.maximum(t1.mstar[:, None], m2)
    return float(_WB @ _norm_cdf((ph.stress_shock - worst) / ph.macro_sd) @ _WB)


def _cross_moment(t1: TechOutcome, t2: TechOutcome, r: float) -> float:
    """E[L_1 L_2] with corr(b_1, b_2) = r: Mehler expansion sum_n r^n c_n d_n, averaged over M."""
    powers = r ** np.arange(N_HERMITE + 1)
    return float(t1.shock_weights @ ((t1.hermite * t2.hermite) @ powers))


@dataclass(frozen=True)
class ProfileMoments:
    """Outcome moments of one adoption profile (independent of phi, gamma, lambda)."""

    techs: Profile
    mean_loss: tuple[float, float]
    loss_sd: tuple[float, float]
    loss_corr: float
    p_fail: tuple[float, float]
    p_both: float


def b_correlation(cfg: ThetaConfig, techs: Profile) -> float:
    """corr(b_1, b_2): rho_A if both banks use the shared model, else 0 (spec section 2, ADR-0017)."""
    return cfg.rho_A if techs == ("A", "A") else 0.0


def profile_moments(cfg: ThetaConfig, techs: Profile) -> ProfileMoments:
    """Means, sds, correlation, marginal and joint failure probabilities for a technology profile."""
    ph = cfg.physics()
    t1, t2 = tech_outcome(ph, cfg.sigma(techs[0])), tech_outcome(ph, cfg.sigma(techs[1]))
    r = b_correlation(cfg, techs)
    m1, m2 = t1.hermite[:, 0] @ t1.shock_weights, t2.hermite[:, 0] @ t2.shock_weights
    v1 = max(_cross_moment(t1, t1, 1.0) - m1 * m1, 0.0)
    v2 = max(_cross_moment(t2, t2, 1.0) - m2 * m2, 0.0)
    sd1, sd2 = math.sqrt(v1), math.sqrt(v2)
    if t1.sigma == t2.sigma and r == 1.0:
        corr = 1.0 if sd1 > 0.0 else math.nan
    elif sd1 * sd2 > 1e-14:
        corr = float(np.clip((_cross_moment(t1, t2, r) - m1 * m2) / (sd1 * sd2), -1.0, 1.0))
    else:
        corr = math.nan                                   # degenerate (deterministic) losses
    return ProfileMoments(
        techs=techs, mean_loss=(t1.mean_loss, t2.mean_loss), loss_sd=(sd1, sd2), loss_corr=corr,
        p_fail=(t1.p_fail, t2.p_fail), p_both=joint_failure(ph, t1, t2, r),
    )


def profile_result(mom: ProfileMoments, failure_cost: float, convexity: float) -> ProfileResult:
    """W terms as in `two_bank` (spec 10): credit + phi 2^-gamma (P1 + P2) + phi (1 - 2^(1-gamma)) P12."""
    phi, gamma = failure_cost, convexity
    return ProfileResult(
        techs=mom.techs, mean_loss=mom.mean_loss, loss_sd=mom.loss_sd, loss_corr=mom.loss_corr,
        p_fail=mom.p_fail, p_both=mom.p_both, credit_term=0.5 * (mom.mean_loss[0] + mom.mean_loss[1]),
        marginal_term=phi * 2.0 ** (-gamma) * (mom.p_fail[0] + mom.p_fail[1]),
        joint_term=phi * (1.0 - 2.0 ** (1.0 - gamma)) * mom.p_both,
    )


def evaluate_profile(cfg: ThetaConfig, techs: Profile) -> ProfileResult:
    return profile_result(profile_moments(cfg, techs), cfg.failure_cost, cfg.convexity)


def analyse(cfg: ThetaConfig) -> TwoBankAnalysis:
    """Private equilibria, social optimum, EXT and volatility benchmark (same rules as two_bank, ADR-0013)."""
    return analyse_profiles(cfg, {p: evaluate_profile(cfg, p) for p in PROFILES})


# --- Monte Carlo with explicit borrowers (independent code path, ADR-0019 pt 8) ------------------

def simulate_mc(cfg: ThetaConfig, n_borrowers: int, n_draws: int, seed: int,
                chunk: int = 50) -> dict[Profile, dict[str, np.ndarray]]:
    """Finite-pool Monte Carlo of the three profiles HH, AH, AA with common random numbers.

    Draws M, Bbar, Btilde_1, Btilde_2 and, per borrower, x, z, eta, C, U_1, U_2; each bank approves its
    int(a m) lowest estimates. Returns per profile: loss (draws x 2), failed (draws x 2) and
    system_loss(phi, gamma) = mean loss + phi (failed share)^gamma per draw.
    """
    rng = np.random.default_rng(seed)
    m = n_borrowers
    n_app = int(cfg.approval_share * m)
    techs: tuple[Profile, ...] = (("H", "H"), ("A", "H"), ("A", "A"))
    loss = {p: np.empty((n_draws, 2)) for p in techs}
    done = 0
    while done < n_draws:
        c = min(chunk, n_draws - done)
        mm = cfg.stress_shock + cfg.macro_sd * rng.standard_normal(c)
        bbar, bt1, bt2 = rng.standard_normal(c), rng.standard_normal(c), rng.standard_normal(c)
        x = rng.standard_normal((c, m))
        z = np.where(rng.random((c, m)) < 0.5, 1.0, -1.0)
        eta = rng.standard_normal((c, m))
        cc = rng.standard_normal((c, m))
        u = (rng.standard_normal((c, m)), rng.standard_normal((c, m)))
        beta = cfg.macro_loading + cfg.beta_spread * z
        default = (x + np.sqrt(beta) * mm[:, None] + np.sqrt(1.0 - beta) * eta) > cfg.default_threshold
        shared = (bbar, (bt1, bt2), z, cc, u, x, default)
        cache = {(bank, t): _mc_bank_loss(cfg, bank, t, n_app, shared) for bank in (0, 1) for t in ("A", "H")}
        for p in techs:
            t1, t2 = p
            loss[p][done:done + c, 0] = cache[(0, t1)]
            loss[p][done:done + c, 1] = cache[(1, t2)]
        done += c
    out: dict[Profile, dict[str, np.ndarray]] = {}
    for p in techs:
        failed = loss[p] > cfg.capital_ratio
        share = failed.mean(axis=1)
        out[p] = {
            "loss": loss[p], "failed": failed,
            "system_loss": loss[p].mean(axis=1) + cfg.failure_cost * share ** cfg.convexity,
        }
    return out


def _mc_bank_loss(cfg: ThetaConfig, bank: int, tech: Tech, n_app: int, shared: tuple[Any, ...]) -> np.ndarray:
    """Loss rates (per draw) of one bank using `tech`, from the shared draws of `simulate_mc`."""
    bbar, btil, z, cc, u, x, default = shared
    r_i = cfg.rho_A if tech == "A" else 0.0
    b = math.sqrt(r_i) * bbar + math.sqrt(1.0 - r_i) * btil[bank]
    borrower = math.sqrt(r_i) * cc + math.sqrt(1.0 - r_i) * u[bank]
    e = cfg.sigma(tech) * (math.sqrt(cfg.theta) * b[:, None] * z + math.sqrt(1.0 - cfg.theta) * borrower)
    approved = np.argpartition(x + e, n_app - 1, axis=1)[:, :n_app]
    return np.asarray(cfg.lgd * np.take_along_axis(default, approved, axis=1).mean(axis=1))
