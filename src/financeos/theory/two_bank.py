"""Two-bank semi-analytic version of the shared-AI credit model (P1/P2; spec sections 2, 3, 10).

Same error structure as `theory.one_factor` (spec section 2):

    xhat_ij = x_j + e_ij,   e_ij = sigma_i * (sqrt(rho_i) * C_j + sqrt(1 - rho_i) * U_ij)

Technology A: (sigma_A, rho_A), common factor C_j shared by all adopters. Technology H: (sigma_H, 0).
Both banks screen the same pool of `n_borrowers` applicants and each approves the share
`approval_share` with the lowest estimates (rank rule, as in `one_factor.simulate`). Borrower j
defaults iff x_j + sqrt(beta) M + sqrt(1 - beta) eta_j > d.

Semi-analytic solution (derivation and assumptions: docs/outputs/theory_note.md; choices: ADR-0013):
1. Conditional on the macro shock M, every moment of the two banks' default counts is a
   one-dimensional integral over the true riskiness x (composite Gauss-Legendre, deterministic).
2. The rank rule is handled through the influence function of the sample quantile, which gives the
   exact first-order (CLT) covariance of the two banks' loss rates in a finite pool.
3. Loss rates are approximated as bivariate normal given M (with a continuity correction for the
   integer default count); failure probabilities are normal / bivariate-normal orthant probabilities.
4. If `macro_sd > 0`, M ~ N(stress_shock, macro_sd^2) is integrated by Gauss-Hermite quadrature.

Units: loss rates are fractions of a bank's loan book (LGD x default share of approved loans);
welfare W is in the same units: mean credit loss per bank + failure_cost * E[(failed share)^convexity].
Nothing here is calibrated; outputs are mechanism illustrations, never results about real banks.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, fields, replace
from functools import lru_cache
from typing import Any, Protocol

import numpy as np
from scipy import special

from financeos.theory.one_factor import ToyConfig

Tech = str                      # "A" (shared model) or "H" (in-house model)
Profile = tuple[Tech, Tech]
PROFILE_OF_ALPHA: dict[float, Profile] = {0.0: ("H", "H"), 0.5: ("A", "H"), 1.0: ("A", "A")}
WELFARE_TOL = 1e-9              # W differences below this count as ties (numerical integration error)

# --- quadrature --------------------------------------------------------------------------------

def _composite_gauss_legendre(lo: float, hi: float, panels: int, order: int) -> tuple[np.ndarray, np.ndarray]:
    g, w = np.polynomial.legendre.leggauss(order)
    edges = np.linspace(lo, hi, panels + 1)
    a, b = edges[:-1, None], edges[1:, None]
    nodes = (0.5 * (b - a) * g + 0.5 * (b + a)).ravel()
    weights = (0.5 * (b - a) * w).ravel()
    return nodes, weights


def _norm_cdf(z: Any) -> np.ndarray:
    return np.asarray(special.ndtr(z), dtype=float)


def _norm_ppf(p: float) -> float:
    return float(special.ndtri(p))


# x ~ N(0, 1): nodes on [-10, 10] (mass outside < 2e-23), weights include the normal density.
_X, _W = _composite_gauss_legendre(-10.0, 10.0, panels=800, order=8)
_WX = _W * np.exp(-0.5 * _X ** 2) / math.sqrt(2.0 * math.pi)

# theta-nodes for the bivariate normal integral, graded towards the upper end (u -> 1).
_U, _WU = _composite_gauss_legendre(0.0, 1.0, panels=24, order=12)
_GRADE = 3.0
_TH = 1.0 - (1.0 - _U) ** _GRADE                 # theta / theta_max
_WTH = _WU * _GRADE * (1.0 - _U) ** (_GRADE - 1.0)

# Gauss-Hermite (probabilists') nodes for the macro shock.
_GH_Z, _GH_W = np.polynomial.hermite_e.hermegauss(48)
_GH_W = _GH_W / _GH_W.sum()


def bvn_cdf(h: Any, k: Any, r: float) -> np.ndarray:
    """P(Z1 <= h, Z2 <= k) for standard bivariate normal (Z1, Z2) with correlation r.

    Plackett's identity with t = sin(theta):
        Phi2(h, k; r) = Phi(h) Phi(k) + (1 / 2 pi) int_0^{arcsin r}
                        exp(-(h^2 + k^2 - 2 h k sin theta) / (2 cos^2 theta)) d theta,
    integrated with graded composite Gauss-Legendre nodes (deterministic). r = 0, +1, -1 are exact.
    Accuracy ~1e-10 or better on the cases in tests/test_two_bank.py.
    """
    if not -1.0 <= r <= 1.0:
        raise ValueError(f"correlation must be in [-1, 1], got {r}")
    h_arr, k_arr = np.broadcast_arrays(np.asarray(h, dtype=float), np.asarray(k, dtype=float))
    ph, pk = _norm_cdf(h_arr), _norm_cdf(k_arr)
    if r == 0.0:
        return np.asarray(ph * pk)
    if r == 1.0:
        return _norm_cdf(np.minimum(h_arr, k_arr))
    if r == -1.0:
        return np.asarray(np.maximum(ph + pk - 1.0, 0.0))
    tmax = math.asin(r)
    theta = tmax * _TH
    sn, cs2 = np.sin(theta), np.cos(theta) ** 2
    hh, kk = h_arr[..., None], k_arr[..., None]
    expo = -(hh * hh + kk * kk - 2.0 * hh * kk * sn) / (2.0 * cs2)
    integral = np.exp(expo) @ _WTH * tmax / (2.0 * math.pi)
    return np.asarray(np.clip(ph * pk + integral, 0.0, np.minimum(ph, pk)))


# --- configuration -----------------------------------------------------------------------------

@dataclass(frozen=True)
class TwoBankConfig:
    """Parameters of the two-bank model. No defaults (ADR-0011 spirit); see `from_toy`.

    sigma_A, sigma_H: scoring-error scales (same units as x, which is N(0, 1)); 0 < sigma_A <= sigma_H.
    rho_A: error correlation among adopters, in [0, 1] (latent mechanism parameter, ADR-0003).
    approval_share: share of applicants each bank lends to, in (0, 1).
    macro_loading: beta in [0, 1); default_threshold: d; stress_shock: mean of M (adverse > 0);
    macro_sd: sd of M (0 = fixed scenario, as in one_factor).
    lgd: loss given default in (0, 1]; capital_ratio: bank fails if its loss rate exceeds it.
    n_borrowers: applicant pool size m (granularity); failure_cost: phi; convexity: gamma > 0.
    private_failure_cost: lambda, the bank's own cost per unit failure probability in J_i.
    """

    sigma_A: float
    sigma_H: float
    rho_A: float
    approval_share: float
    macro_loading: float
    default_threshold: float
    stress_shock: float
    macro_sd: float
    lgd: float
    capital_ratio: float
    n_borrowers: int
    failure_cost: float
    convexity: float
    private_failure_cost: float

    def __post_init__(self) -> None:
        checks = [
            (self.sigma_A > 0.0, "sigma_A must be > 0"),
            (self.sigma_H > 0.0, "sigma_H must be > 0"),
            (self.sigma_A <= self.sigma_H, "accuracy_gain = sigma_H - sigma_A must be >= 0 (ADR-0007)"),
            (0.0 <= self.rho_A <= 1.0, "rho_A must be in [0, 1]"),
            (0.0 < self.approval_share < 1.0, "approval_share must be in (0, 1)"),
            (0.0 <= self.macro_loading < 1.0, "macro_loading must be in [0, 1)"),
            (self.macro_sd >= 0.0, "macro_sd must be >= 0"),
            (0.0 < self.lgd <= 1.0, "lgd must be in (0, 1]"),
            (self.capital_ratio >= 0.0, "capital_ratio must be >= 0"),
            (int(self.n_borrowers * self.approval_share) >= 1 and self.n_borrowers >= 2,
             "n_borrowers too small: need at least one approved loan and two applicants"),
            (self.failure_cost >= 0.0, "failure_cost must be >= 0"),
            (self.convexity > 0.0, "convexity must be > 0"),
            (self.private_failure_cost >= 0.0, "private_failure_cost must be >= 0"),
        ]
        for ok, msg in checks:
            if not ok:
                raise ValueError(msg)
        for f in fields(self):
            v = getattr(self, f.name)
            if not math.isfinite(v):
                raise ValueError(f"{f.name} must be finite")

    @property
    def accuracy_gain(self) -> float:
        """g = sigma_H - sigma_A (ADR-0007)."""
        return self.sigma_H - self.sigma_A

    @property
    def n_approved(self) -> int:
        """Loans per bank, int(approval_share * n_borrowers) as in one_factor.simulate."""
        return int(self.approval_share * self.n_borrowers)

    def with_(self, **kw: Any) -> TwoBankConfig:
        return replace(self, **kw)

    @classmethod
    def from_toy(cls, toy: ToyConfig, *, macro_sd: float, private_failure_cost: float) -> TwoBankConfig:
        """Map a one_factor.ToyConfig (n_banks and n_draws are not used) to the two-bank model."""
        return cls(
            sigma_A=toy.sigma_shared, sigma_H=toy.sigma_inhouse, rho_A=toy.rho_shared,
            approval_share=toy.approval_share, macro_loading=toy.macro_loading,
            default_threshold=toy.default_threshold, stress_shock=toy.stress_shock, macro_sd=macro_sd,
            lgd=toy.lgd, capital_ratio=toy.capital_ratio, n_borrowers=toy.n_borrowers,
            failure_cost=toy.firesale_scale, convexity=toy.firesale_convexity,
            private_failure_cost=private_failure_cost,
        )


# --- moments -----------------------------------------------------------------------------------

def _sigma(cfg: TwoBankConfig, tech: Tech) -> float:
    if tech == "A":
        return cfg.sigma_A
    if tech == "H":
        return cfg.sigma_H
    raise ValueError(f"technology must be 'A' or 'H', got {tech!r}")


def _error_corr(cfg: TwoBankConfig, techs: Profile) -> float:
    """corr(e_1j, e_2j): rho_A if both banks use the shared model, else 0 (spec section 2)."""
    return cfg.rho_A if techs == ("A", "A") else 0.0


@lru_cache(maxsize=8192)
def _approval_kernels(
    s1: float, s2: float, r_e: float, a: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """On the x-grid: P(A_1 | x), P(A_2 | x), P(A_1 A_2 | x).

    A_i = 1[xhat_i < tau_i], tau_i = sqrt(1 + s_i^2) Phi^-1(a) (large-pool threshold of the rank rule).
    Given x, (e_1, e_2) is bivariate normal with correlation r_e.
    """
    z = _norm_ppf(a)
    h1 = (math.sqrt(1.0 + s1 * s1) * z - _X) / s1
    h2 = (math.sqrt(1.0 + s2 * s2) * z - _X) / s2
    a1, a2 = _norm_cdf(h1), _norm_cdf(h2)
    a12 = a1 * a2 if r_e == 0.0 else bvn_cdf(h1, h2, r_e)
    for arr in (a1, a2, a12):
        arr.flags.writeable = False
    return a1, a2, a12


def _macro_nodes(cfg: TwoBankConfig) -> tuple[np.ndarray, np.ndarray]:
    if cfg.macro_sd == 0.0:
        return np.array([cfg.stress_shock]), np.array([1.0])
    return cfg.stress_shock + cfg.macro_sd * _GH_Z, _GH_W


def _default_prob(cfg: TwoBankConfig, shocks: np.ndarray) -> np.ndarray:
    """P(D = 1 | x, M) on (shock, x-grid)."""
    c = cfg.default_threshold - math.sqrt(cfg.macro_loading) * shocks
    return _norm_cdf((_X[None, :] - c[:, None]) / math.sqrt(1.0 - cfg.macro_loading))


def _cutoff_default_prob(cfg: TwoBankConfig, s: float, shocks: np.ndarray) -> np.ndarray:
    """q = P(D = 1 | xhat = tau) (closed form; enters the quantile influence function)."""
    tau = math.sqrt(1.0 + s * s) * _norm_ppf(cfg.approval_share)
    mean = tau / (1.0 + s * s)
    var = s * s / (1.0 + s * s) + 1.0 - cfg.macro_loading
    c = cfg.default_threshold - math.sqrt(cfg.macro_loading) * shocks
    return _norm_cdf((mean - c) / math.sqrt(var))


def expected_default_and_approval(cfg: TwoBankConfig, sigma: float) -> float:
    """E[D * A] = P(default and approved) for a bank with error scale sigma, averaged over M.

    Mean loss rate = lgd * E[D A] / approval_share (large-pool limit). Strictly increasing in sigma
    (theory note Lemma 1).
    """
    a1, _, _ = _approval_kernels(sigma, sigma, 0.0, cfg.approval_share)
    shocks, wm = _macro_nodes(cfg)
    return float(wm @ (_default_prob(cfg, shocks) @ (_WX * a1)))


@dataclass(frozen=True)
class ProfileResult:
    """Outcomes of one adoption profile. Loss rates in fractions of the loan book."""

    techs: Profile
    mean_loss: tuple[float, float]
    loss_sd: tuple[float, float]
    loss_corr: float
    p_fail: tuple[float, float]
    p_both: float
    credit_term: float           # (E L_1 + E L_2) / 2
    marginal_term: float         # phi 2^-gamma (P_1 + P_2)
    joint_term: float            # phi (1 - 2^(1 - gamma)) P_12
    welfare: float = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "welfare", self.credit_term + self.marginal_term + self.joint_term)


def evaluate_profile(cfg: TwoBankConfig, techs: Profile) -> ProfileResult:
    """Loss distribution, failure probabilities and social loss W for a technology profile."""
    s1, s2 = _sigma(cfg, techs[0]), _sigma(cfg, techs[1])
    a = cfg.approval_share
    a1, a2, a12 = _approval_kernels(s1, s2, _error_corr(cfg, techs), a)
    shocks, wm = _macro_nodes(cfg)
    pd = _default_prob(cfg, shocks)                            # (nM, nX)
    eda1, eda2, eda12 = pd @ (_WX * a1), pd @ (_WX * a2), pd @ (_WX * a12)
    ea12 = float(_WX @ a12)
    q1, q2 = _cutoff_default_prob(cfg, s1, shocks), _cutoff_default_prob(cfg, s2, shocks)

    # Influence function of the rank-rule loss rate: IF_i = lgd/a * [(D - q_i) A_i - E(...)].
    m1, m2 = eda1 - q1 * a, eda2 - q2 * a
    v1 = eda1 * (1.0 - 2.0 * q1) + q1 * q1 * a - m1 * m1
    v2 = eda2 * (1.0 - 2.0 * q2) + q2 * q2 * a - m2 * m2
    c12 = eda12 * (1.0 - q1 - q2) + q1 * q2 * ea12 - m1 * m2
    scale = cfg.lgd ** 2 / (cfg.n_borrowers * a * a)
    var1, var2, cov = scale * v1, scale * v2, scale * c12
    mu1, mu2 = cfg.lgd * eda1 / a, cfg.lgd * eda2 / a
    sd1, sd2 = np.sqrt(var1), np.sqrt(var2)
    if s1 == s2 and cfg.rho_A == 1.0 and techs == ("A", "A"):
        r12 = np.ones_like(sd1)                                 # identical approvals -> identical losses
    else:
        r12 = np.clip(cov / (sd1 * sd2), -1.0, 1.0)

    # Continuity correction: failure iff integer default count > capital_ratio * n / lgd.
    n = cfg.n_approved
    k_cc = (math.floor(cfg.capital_ratio * n / cfg.lgd + 1e-9) + 0.5) * cfg.lgd / n
    z1, z2 = (mu1 - k_cc) / sd1, (mu2 - k_cc) / sd2
    p1, p2 = _norm_cdf(z1), _norm_cdf(z2)
    p12 = np.array([bvn_cdf(z1[i], z2[i], float(r12[i])) for i in range(len(wm))]).ravel()

    e1, e2 = float(wm @ mu1), float(wm @ mu2)
    tvar1 = float(wm @ (var1 + mu1 ** 2)) - e1 ** 2
    tvar2 = float(wm @ (var2 + mu2 ** 2)) - e2 ** 2
    tcov = float(wm @ (cov + mu1 * mu2)) - e1 * e2
    tsd1, tsd2 = math.sqrt(max(tvar1, 0.0)), math.sqrt(max(tvar2, 0.0))
    if s1 == s2 and cfg.rho_A == 1.0 and techs == ("A", "A"):
        corr = 1.0
    else:
        corr = float(np.clip(tcov / (tsd1 * tsd2), -1.0, 1.0))
    pf1, pf2, pb = float(wm @ p1), float(wm @ p2), float(wm @ p12)
    phi, gamma = cfg.failure_cost, cfg.convexity
    return ProfileResult(
        techs=techs, mean_loss=(e1, e2), loss_sd=(tsd1, tsd2), loss_corr=corr,
        p_fail=(pf1, pf2), p_both=pb, credit_term=0.5 * (e1 + e2),
        marginal_term=phi * 2.0 ** (-gamma) * (pf1 + pf2),
        joint_term=phi * (1.0 - 2.0 ** (1.0 - gamma)) * pb,
    )


# --- private and social choice -----------------------------------------------------------------

class GameParams(Protocol):
    """Fields `analyse_profiles` needs (TwoBankConfig and two_bank_theta.ThetaConfig both have them)."""

    @property
    def sigma_A(self) -> float: ...
    @property
    def sigma_H(self) -> float: ...
    @property
    def rho_A(self) -> float: ...
    @property
    def private_failure_cost(self) -> float: ...


def private_cost(cfg: GameParams, result: ProfileResult, bank: int) -> float:
    """J_i = E[L_i] + lambda * P(F_i) (spec section 3; adoption costs equal, ADR-0013)."""
    return result.mean_loss[bank] + cfg.private_failure_cost * result.p_fail[bank]


def aggregate_error_variance(cfg: GameParams, alpha: float) -> float:
    """Var(e_1j + e_2j): the N = 2 analogue of a volatility-only social loss (ADR-0009, [VERIFY])."""
    sa2, sh2 = cfg.sigma_A ** 2, cfg.sigma_H ** 2
    if alpha == 0.0:
        return 2.0 * sh2
    if alpha == 0.5:
        return sa2 + sh2
    if alpha == 1.0:
        return 2.0 * sa2 * (1.0 + cfg.rho_A)
    raise ValueError("alpha must be 0, 0.5 or 1 in the two-bank model")


def _argmin_alpha(values: dict[float, float], tol: float) -> float:
    """Largest alpha among the (tol-)minimisers: ties never count against adoption (conservative)."""
    best = min(values.values())
    return max(a for a, v in values.items() if v <= best + tol)


@dataclass(frozen=True)
class TwoBankAnalysis:
    """Private equilibrium, social optimum, externality and the volatility benchmark for one cell."""

    welfare: dict[float, float]                      # W(alpha), alpha in {0, 0.5, 1}
    equilibria: tuple[float, ...]                    # adoption shares of all pure Nash equilibria
    alpha_star: float                                # social optimum (largest minimiser)
    ext: float                                       # max over equilibria of W(alpha_priv) - W(alpha*)
    in_p2: bool                                      # alpha_priv = 1 is an equilibrium and W(1) > W(alpha*)
    decomposition: dict[float, dict[str, float]]     # W(1) - W(alt) split into three terms
    alpha_star_volatility: float                     # argmin of Var(e_1 + e_2)
    in_volatility_region: bool                       # 1 in equilibria and volatility optimum < 1
    sahoo_large_n: bool                              # rho_A sigma_A^2 > rho_H sigma_H^2 with rho_H = 0
    profiles: dict[Profile, ProfileResult]


def analyse(cfg: TwoBankConfig) -> TwoBankAnalysis:
    """Solve the 2x2 adoption game and the planner problem for one parameter cell."""
    profiles = {p: evaluate_profile(cfg, p) for p in (("H", "H"), ("A", "H"), ("H", "A"), ("A", "A"))}
    return analyse_profiles(cfg, profiles)


def analyse_profiles(cfg: GameParams, profiles: dict[Profile, ProfileResult]) -> TwoBankAnalysis:
    """Game and planner step for given profile outcomes (all four profiles must be present)."""

    def is_nash(p: Profile) -> bool:
        for bank in (0, 1):
            dev = list(p)
            dev[bank] = "H" if p[bank] == "A" else "A"
            if private_cost(cfg, profiles[(dev[0], dev[1])], bank) < private_cost(cfg, profiles[p], bank):
                return False
        return True

    eq = tuple(sorted({sum(t == "A" for t in p) / 2.0 for p in profiles if is_nash(p)}))
    welfare = {a: profiles[p].welfare for a, p in PROFILE_OF_ALPHA.items()}
    alpha_star = _argmin_alpha(welfare, WELFARE_TOL)
    ext = max((welfare[a] - welfare[alpha_star] for a in eq), default=0.0)
    ext = ext if ext > WELFARE_TOL else 0.0
    in_p2 = 1.0 in eq and welfare[1.0] > welfare[alpha_star] + WELFARE_TOL

    aa = profiles[("A", "A")]
    decomposition = {
        alt: {
            "credit": aa.credit_term - profiles[PROFILE_OF_ALPHA[alt]].credit_term,
            "marginal_failure": aa.marginal_term - profiles[PROFILE_OF_ALPHA[alt]].marginal_term,
            "joint_failure": aa.joint_term - profiles[PROFILE_OF_ALPHA[alt]].joint_term,
        }
        for alt in (0.0, 0.5)
    }
    vol = {a: aggregate_error_variance(cfg, a) for a in PROFILE_OF_ALPHA}
    alpha_vol = _argmin_alpha(vol, 1e-15)
    return TwoBankAnalysis(
        welfare=welfare, equilibria=eq, alpha_star=alpha_star, ext=ext, in_p2=in_p2,
        decomposition=decomposition, alpha_star_volatility=alpha_vol,
        in_volatility_region=1.0 in eq and alpha_vol < 1.0,
        sahoo_large_n=cfg.rho_A * cfg.sigma_A ** 2 > 0.0,
        profiles=profiles,
    )
