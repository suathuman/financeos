"""Credit decision layer: bank lending decisions and AI adoption as the engine's shock input.

Spec 01 sections 2 and 2.1; ADR-0017 (model-level error theta), ADR-0032 (loan books, loss law, scenario
factor, timing, config keys), ADR-0033 (adoption, providers, rest nodes, draw order), ADR-0034 (lending stop,
protocol), ADR-0040 pt 6 (mortgage LGD for the housing channel).

Units: amounts in CHF mn; loss rates are fractions of a loan book (LGD x defaulted share of approved loans);
the macro factor M and the model draws b are in standard-deviation units.

Error law (spec 2):
    e_ij = sigma_i (sqrt(theta) b_i z_j + sqrt(1 - theta) (sqrt(rho_i) C_j + sqrt(1 - rho_i) U_ij)),
    b_i = sqrt(rho_i) Bbar_g + sqrt(1 - rho_i) Btilde_i;
A = (sigma_A, rho_A), H = (sigma_H, 0), same theta.
Borrowers: x_j ~ N(0, 1), z_j = +/-1, beta_j = beta_s + delta z_j, default iff x + sqrt(beta_j) M +
sqrt(1 - beta_j) eta > d_s. Each bank approves the share a_s with the lowest estimates (rank rule).

Large-pool limit (ADR-0017 pt 5): given (M, b) a bank's loss rate is deterministic. Default index and
approval index are bivariate normal given (M, b, z), so the loss rate is a sum of two bivariate normal
probabilities (`loss_rate`, closed form via Owen's T). `theory.two_bank_theta.loss_curve` evaluates the same
law by quadrature over x and is the test oracle.

`CreditShock` implements `engine.run.ShockInput`: one realization per run (drawn at t = 1 from the run's
generator, fixed draw order, ADR-0033 pt 4), scenario loss = loss rate x t = 0 book, booked in equal parts at
steps 1..loss_steps. Nothing here is calibrated: every segment parameter comes from the config, and null
values are refused (G76, G77).
"""
from __future__ import annotations

import dataclasses
import json
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import special

from financeos.config.schema import ModelConfig, SegmentConfig
from financeos.credit.housing import HOUSING_TYPES
from financeos.engine.aisignal import TechnologyProfile
from financeos.engine.run import DirectLossShock
from financeos.engine.state import SystemState
from financeos.provenance import digest

SEGMENTS = ("mortgage", "corporate")  # order of the segment axis everywhere (ADR-0032 pt 1)
BOOK_FIELD = {"mortgage": "mortgages", "corporate": "corporate_loans"}  # SystemState loan books
TECH_SHARED, TECH_IN_HOUSE, TECH_REST = "A", "H", "R"  # R = rest-of-system node (in-house, mean over b)
RATE_TYPES = ("rate", "combined")  # shock types whose factor includes size_bp (ADR-0032 pt 4)
NO_CREDIT_TYPES = ("liquidity",)  # no credit loss (ADR-0029 pt 2)

_Z_TYPES = (1.0, -1.0)  # z_j = +1 / -1, probability 1/2 each (ADR-0019 pt 2)
_BISECT_STEPS = 100  # rank cut-off bisection halvings (bracket width 2 x tilt; 2^-100 below float spacing)
_GH_B, _GH_W = np.polynomial.hermite_e.hermegauss(80)  # b ~ N(0, 1) for the rest-node mean (ADR-0033 pt 3)
_GH_W = _GH_W / _GH_W.sum()

_GAP = {"approval_share": "G76", "macro_loading": "G76", "default_threshold": "G76", "lgd": "G76",
        "macro_per_bp": "G77", "macro_per_housing_drop": "G77"}


class CreditConfigError(ValueError):
    """The config cannot drive the credit layer (a segment parameter is null: no sourced value). The message
    names the key and the gap (ADR-0032 pt 6)."""


# --- the loss law -------------------------------------------------------------------------------------------


def _ndtr(x: Any) -> np.ndarray:
    return np.asarray(special.ndtr(x), dtype=float)


def bvn_cdf(h: Any, k: Any, r: Any) -> np.ndarray:
    """P(Z1 <= h, Z2 <= k) for standard bivariate normal (Z1, Z2) with correlation r, |r| < 1 (elementwise).

    Owen (1956): Phi2(h, k; r) = Phi(h)/2 + Phi(k)/2 - T(h, a_h) - T(k, a_k) - c with
    a_h = (k - r h) / (h sqrt(1 - r^2)), a_k = (h - r k) / (k sqrt(1 - r^2)), c = 0 if h, k have the same
    sign, else 1/2. At k = 0 (or h = 0) the limit is Phi(h)/2 - T(h, -r / sqrt(1 - r^2)), which also covers
    h = k = 0. T = Owen's T (`scipy.special.owens_t`).
    """
    h, k, r = np.broadcast_arrays(np.asarray(h, dtype=float), np.asarray(k, dtype=float),
                                  np.asarray(r, dtype=float))
    if np.any(np.abs(r) >= 1.0):
        raise ValueError("bvn_cdf needs |r| < 1")
    sq = np.sqrt(1.0 - r * r)
    hz, kz = h == 0.0, k == 0.0
    gen = ~(hz | kz)
    hs, ks = np.where(gen, h, 1.0), np.where(gen, k, 1.0)
    a_h = (ks - r * hs) / (hs * sq)
    a_k = (hs - r * ks) / (ks * sq)
    c = np.where((hs > 0) == (ks > 0), 0.0, 0.5)
    general = 0.5 * _ndtr(hs) + 0.5 * _ndtr(ks) - special.owens_t(hs, a_h) - special.owens_t(ks, a_k) - c
    edge_k = 0.5 * _ndtr(h) - special.owens_t(h, -r / sq)  # k = 0 (h any)
    edge_h = 0.5 * _ndtr(k) - special.owens_t(k, -r / sq)  # h = 0, k != 0
    out = np.where(gen, general, np.where(kz, edge_k, edge_h))
    return np.asarray(np.clip(out, 0.0, np.minimum(_ndtr(h), _ndtr(k))))


def rank_cutoff(tilt: Any, noise_sd: Any, a: float) -> np.ndarray:
    """Large-pool rank-rule cut-off tau (units of x) for tilt t = sigma sqrt(theta) |b| (elementwise).

    Solves (1/2) [Phi((tau - t) / v) + Phi((tau + t) / v)] = a, v = sqrt(1 + noise_sd^2): the share of
    borrowers with estimate x + t z + noise below tau. t = 0 gives v Phi^-1(a) exactly. Bisection on the
    bracket [v z_a - t, v z_a + t] (the mixture CDF lies between its components).
    """
    t, w = np.broadcast_arrays(np.abs(np.asarray(tilt, dtype=float)), np.asarray(noise_sd, dtype=float))
    v = np.sqrt(1.0 + w * w)
    za = float(special.ndtri(a))
    lo, hi = v * za - t, v * za + t
    for _ in range(_BISECT_STEPS):
        mid = 0.5 * (lo + hi)
        below = 0.5 * (_ndtr((mid - t) / v) + _ndtr((mid + t) / v)) < a
        lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
    return np.asarray(np.where(t > 0.0, 0.5 * (lo + hi), v * za))


@dataclass(frozen=True)
class SegmentParams:
    """Parameters of one loan segment (spec 2.1; config `credit.<segment>`). No defaults, no nulls.

    approval_share a in (0, 1); macro_loading beta in [0, 1); default_threshold d; lgd in (0, 1];
    macro_per_bp: factor M per basis point of the rate shock (>= 0); macro_per_housing_drop: M per unit
    fractional house-price fall (>= 0).
    """

    approval_share: float
    macro_loading: float
    default_threshold: float
    lgd: float
    macro_per_bp: float
    macro_per_housing_drop: float

    def __post_init__(self) -> None:
        for f in dataclasses.fields(self):
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
                raise CreditConfigError(f"{f.name} must be a finite number, got {v!r}")
        if not 0.0 < self.approval_share < 1.0:
            raise CreditConfigError("approval_share must be in (0, 1)")
        if not 0.0 <= self.macro_loading < 1.0:
            raise CreditConfigError("macro_loading must be in [0, 1)")
        if not 0.0 < self.lgd <= 1.0:
            raise CreditConfigError("lgd must be in (0, 1]")
        if self.macro_per_bp < 0 or self.macro_per_housing_drop < 0:
            raise CreditConfigError("factor loadings must be >= 0")

    @classmethod
    def from_config(cls, seg: SegmentConfig, name: str) -> SegmentParams:
        """Refuse null keys with the gap that explains them (ADR-0032 pt 6)."""
        values = {f.name: getattr(seg, f.name) for f in dataclasses.fields(cls)}
        missing = [k for k, v in values.items() if v is None]
        if missing:
            gaps = sorted({_GAP[k] for k in missing})
            raise CreditConfigError(
                f"credit.{name}: {missing} are null: no sourced value ({', '.join(gaps)}); the credit layer "
                "needs explicit values (a sweep or test config marked as such)")
        return cls(**values)

    def factor_mean(self, shock_type: str, size_bp: float, housing_drop: float) -> float:
        """Scenario factor mu_s (ADR-0032 pt 4): linear in the shock magnitudes the type uses."""
        mu = 0.0
        if shock_type in RATE_TYPES:
            mu += self.macro_per_bp * size_bp
        if shock_type in HOUSING_TYPES:
            mu += self.macro_per_housing_drop * housing_drop
        return mu


def loss_rate(factor: float, b: Any, sigma: Any, *, theta: float, beta_spread: float,
              segment: SegmentParams) -> np.ndarray:
    """Large-pool loss rate LR(M, b; sigma) of a segment book (spec 2.1; theory note eq. (4)), elementwise in
    (b, sigma): LGD x share of approved borrowers that default, given the factor M = `factor` and the model
    draw b. Fraction of the book, in [0, LGD]."""
    seg = segment
    b, sigma = np.broadcast_arrays(np.asarray(b, dtype=float), np.asarray(sigma, dtype=float))
    w = sigma * math.sqrt(1.0 - theta)  # borrower-level noise sd
    s = sigma * math.sqrt(theta)  # model-level loading
    v = np.sqrt(1.0 + w * w)
    tau = rank_cutoff(s * b, w, seg.approval_share)
    total = np.zeros(b.shape)
    for z in _Z_TYPES:
        beta = seg.macro_loading + beta_spread * z
        q = math.sqrt(2.0 - beta)  # sd of the default index x + sqrt(1 - beta) eta
        h = (math.sqrt(beta) * factor - seg.default_threshold) / q  # P(default) side, as an upper bound
        k = (tau - s * b * z) / v  # approval side
        total = total + bvn_cdf(h, k, -1.0 / (q * v))
    return np.asarray(seg.lgd * 0.5 * total / seg.approval_share)


def expected_loss_rate(factor: float, sigma: float, *, theta: float, beta_spread: float,
                       segment: SegmentParams) -> float:
    """E_b[LR(M, b; sigma)], b ~ N(0, 1): the loss rate of an aggregate of many in-house banks with
    independent model draws (rest-of-system nodes, ADR-0033 pt 3). 80-node Gauss-Hermite."""
    lr = loss_rate(factor, _GH_B, np.full(_GH_B.shape, sigma), theta=theta, beta_spread=beta_spread,
                   segment=segment)
    return float(_GH_W @ lr)


def adopter_count(alpha: float, n_banks: int) -> int:
    """k = floor(alpha n + 1/2): adopters among n sample banks, half up (ADR-0033 pt 1)."""
    return int(math.floor(alpha * n_banks + 0.5))


def cap_adopters(candidates: np.ndarray, assets: np.ndarray, total: float, *, providers: int,
                 cap: float) -> np.ndarray:
    """Adoption cap (spec 2.3, ADR-0097 pt 2): the longest prefix of the candidates (in adoption order) in
    which no provider's share of `total` (sample-bank t = 0 total assets, CHF mn) exceeds `cap`; the j-th
    adopter goes to provider j mod `providers`. The first adopter that would breach the cap and every later
    candidate stay in-house, so a lower cap gives a subset of adopters (nested levels)."""
    load = np.zeros(providers)
    kept: list[int] = []
    for i in candidates:
        g = len(kept) % providers
        if (load[g] + assets[i]) / total > cap * (1.0 + 1e-12):
            break
        load[g] += assets[i]
        kept.append(int(i))
    return np.array(kept, dtype=int)


def _policy_terms(policy: Any) -> tuple[float | None, float]:
    """(cap or None, book-split share s) of a policy (spec 2.3); refuse what the layer does not implement."""
    if policy is None or policy == "none":
        return None, 0.0
    name = policy.name
    if name == "adoption_cap":
        return float(policy.max_provider_share), 0.0
    if name == "fallback_model":
        if policy.disagreement_threshold != 0:
            raise CreditConfigError("fallback_model: only disagreement_threshold 0 (cross-check always "
                                    "applied) is modelled; a two-model approval rule has no closed form "
                                    "here (G161)")
        return None, float(policy.crosscheck_share)
    if name == "human_override":
        return None, float(policy.share)  # the book split with s = h (ADR-0097 pt 4, G162)
    if name == "reference_portfolio":
        raise CreditConfigError("reference_portfolio cannot act under the static book (no lending after "
                                "t = 0); not implemented (G163, ADR-0097 pt 6)")
    if name == "concentration_addon":
        raise CreditConfigError("concentration_addon is not implemented yet: it acts in the PD-bias "
                                "channel and follows ADR-0097 with its own ADR (pt 5)")
    raise CreditConfigError(f"unknown policy {name!r}")


# --- parameters and realization -----------------------------------------------------------------------------


@dataclass(frozen=True)
class CreditParams:
    """Everything the credit layer reads from one config (spec 2.1). sigma_A = sigma_H - accuracy_gain."""

    sigma_A: float
    sigma_H: float
    rho_A: float
    theta: float
    beta_spread: float
    macro_sd: float
    loss_steps: int
    providers: int
    mortgage: SegmentParams
    corporate: SegmentParams
    alpha: float
    assignment: str
    shock_type: str
    profile: tuple[bool, ...] | None
    size_bp: float
    housing_drop: float
    policy: Any = None  # the config's policy spec (spec 2.3); None = no policy, the unchanged path

    def __post_init__(self) -> None:
        for name in SEGMENTS:
            beta = self.segment(name).macro_loading
            if not (beta - self.beta_spread >= 0.0 and beta + self.beta_spread < 1.0):
                raise CreditConfigError(f"{name}.macro_loading +/- beta_spread must stay in [0, 1)")

    def segment(self, name: str) -> SegmentParams:
        return {"mortgage": self.mortgage, "corporate": self.corporate}[name]

    @classmethod
    def from_config(cls, config: ModelConfig) -> CreditParams:
        cr = config.credit
        return cls(sigma_A=cr.sigma_A_resolved, sigma_H=cr.sigma_H, rho_A=cr.rho_A, theta=cr.theta,
                   beta_spread=cr.beta_spread, macro_sd=cr.macro_sd, loss_steps=cr.loss_steps,
                   providers=cr.providers, mortgage=SegmentParams.from_config(cr.mortgage, "mortgage"),
                   corporate=SegmentParams.from_config(cr.corporate, "corporate"),
                   alpha=config.adoption.alpha, assignment=config.adoption.assignment,
                   shock_type=config.shock.type, profile=config.adoption.profile,
                   size_bp=config.shock.size_bp, housing_drop=config.shock.housing_drop,
                   policy=None if config.policy == "none" else config.policy)


def _ro(x: Any, dtype: Any = float) -> np.ndarray:
    a = np.array(x, dtype=dtype, copy=True)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class CreditRealization:
    """One run's draws and losses (spec 2.1). Segment axis = SEGMENTS (mortgage, corporate).

    technology[i]: "A" (shared model), "H" (in-house) or "R" (rest node: in-house, mean over b); provider[i]:
    provider index of an adopter, -1 otherwise; adopters: labels in adoption order; adoption_share: adopters /
    sample banks; epsilon: macro noise; factor[s]: M_s; model_draw[i, s]: b (NaN for rest nodes);
    loss_rate[i, s]: LR; loss[i, s]: LR x t = 0 book (CHF mn; zero for a `liquidity` shock);
    schedule: the losses per step (equal parts at steps 1..loss_steps).
    """

    labels: tuple[str, ...]
    technology: tuple[str, ...]
    provider: np.ndarray
    adopters: tuple[str, ...]
    adoption_share: float
    epsilon: float
    factor: tuple[float, float]
    model_draw: np.ndarray
    loss_rate: np.ndarray
    loss: np.ndarray
    schedule: DirectLossShock


class CreditShock:
    """The credit layer as `engine.run.ShockInput` (ADR-0029 pt 2, ADR-0034).

    Built from one config (`from_config`). `credit_losses(t, state, rng)` draws the realization at t = 1 from
    the run's generator and books it in equal parts at steps 1..loss_steps; later steps must come from the
    same run (same generator object). Holds only the latest run's realization and lending record: not
    thread-safe, one instance per worker. `realize(state, rng)` gives the same realization outside a run.
    """

    def __init__(self, params: CreditParams, sections: tuple[Any, Any, Any]) -> None:
        self._params = params
        self._sections = sections  # (credit, adoption, shock) config sections, for check_run
        self._rng: np.random.Generator | None = None
        self._realization: CreditRealization | None = None
        self._lending: list[np.ndarray] = []

    @classmethod
    def from_config(cls, config: ModelConfig) -> CreditShock:
        """Read the credit, adoption and shock sections; raise CreditConfigError for null segment values."""
        return cls(CreditParams.from_config(config), (config.credit, config.adoption, config.shock))

    @property
    def params(self) -> CreditParams:
        return self._params

    @property
    def last_step(self) -> int:
        return self._params.loss_steps

    @property
    def mortgage_lgd(self) -> float:
        """The constant mortgage LGD of the scheduled losses (`credit.mortgage.lgd`); with the housing channel
        on, `engine.run` rescales the mortgage losses to the LGD of the current index (ADR-0040 pt 6)."""
        return self._params.mortgage.lgd

    @property
    def realization(self) -> CreditRealization | None:
        """Realization of the latest run (None before the first call)."""
        return self._realization

    @property
    def lending(self) -> tuple[np.ndarray, ...]:
        """Per step of the latest run: sample banks that may originate loans (not failed at the start of the
        step; lending stop, ADR-0034 pt 1). Rest nodes are False (no decision)."""
        return tuple(self._lending)

    def technology_profile(self) -> TechnologyProfile:
        """Each node's (sigma, rho, provider) in the latest realization, for the AI-signal channel
        (`engine.aisignal.TechnologySource`, ADR-0035 pt 10): A = (sigma_A, rho_A, its provider), H and rest
        nodes = (sigma_H, 0, -1). Raises before the first realization."""
        z = self._realization
        if z is None:
            raise ValueError("no realization yet: technology_profile needs credit_losses(t = 1) first")
        p = self._params
        shared = np.array([tech == TECH_SHARED for tech in z.technology])
        return TechnologyProfile(sigma=np.where(shared, p.sigma_A, p.sigma_H),
                                 rho=np.where(shared, p.rho_A, 0.0), provider=z.provider,
                                 providers=p.providers)

    def check_run(self, config: ModelConfig, state: SystemState) -> None:
        """Refuse a run whose config differs from the one this shock was built from (ADR-0034 pt 3), or whose
        policy the layer does not implement (spec 2.3)."""
        if (None if config.policy == "none" else config.policy) != self._params.policy:
            raise CreditConfigError("the credit shock was built from another config: section 'policy' "
                                    "differs")
        _policy_terms(self._params.policy)
        for name, mine, theirs in zip(("credit", "adoption", "shock"), self._sections,
                                      (config.credit, config.adoption, config.shock), strict=True):
            if mine != theirs:
                raise CreditConfigError(f"the credit shock was built from another config: section {name!r} "
                                        "differs (the manifest would misreport the run)")
        if int(state.is_bank.sum()) < 1:
            raise CreditConfigError("the credit layer needs at least one sample bank")

    def fingerprint(self) -> str:
        d = dataclasses.asdict(self._params)
        if d["policy"] is None:
            del d["policy"]  # no policy: the payload (and fingerprint) of the engine before ADR-0097
        payload = json.dumps(d, sort_keys=True)
        return digest("CreditShock", payload)

    def realize(self, state: SystemState, rng: np.random.Generator) -> CreditRealization:
        """Draw one realization (ADR-0033 pt 4 order: epsilon, Bbar, Btilde, permutation) and the losses on
        the state's loan books."""
        p = self._params
        n, n_seg = state.n, len(SEGMENTS)
        is_bank = np.asarray(state.is_bank, dtype=bool)
        bank_idx = np.flatnonzero(is_bank)
        eps = float(rng.standard_normal())
        bbar = rng.standard_normal((p.providers, n_seg))
        btilde = rng.standard_normal((n, n_seg))
        perm = rng.permutation(len(bank_idx))

        k = adopter_count(p.alpha, len(bank_idx))
        by_size = bank_idx[np.argsort(-state.total_assets[bank_idx], kind="stable")]
        if p.assignment == "by_size":
            order = by_size
        elif p.assignment == "random":
            order = bank_idx[perm]
        elif p.assignment == "profile":
            # ADR-0095 pt 1: the named adopters, in by-size order for the provider split; the permutation
            # above
            # is drawn anyway, so the draw order is unchanged
            if p.profile is None or len(p.profile) != len(bank_idx):
                raise CreditConfigError(
                    f"adoption.profile has {0 if p.profile is None else len(p.profile)} "
                    f"entries, the state has {len(bank_idx)} sample banks"
                )
            named = set(bank_idx[np.asarray(p.profile, dtype=bool)].tolist())
            order = np.array(
                [i for i in by_size if i in named] + [i for i in by_size if i not in named], dtype=int
            )
        else:
            raise CreditConfigError(f"unknown assignment {p.assignment!r}")
        adopters = order[:k]
        cap, split = _policy_terms(p.policy)
        if cap is not None:  # spec 2.3: the cap filters the row's adopters, no draw is touched
            sample_total = float(state.total_assets[bank_idx].sum())
            adopters = cap_adopters(adopters, np.asarray(state.total_assets, dtype=float), sample_total,
                                    providers=p.providers, cap=cap)
            k = len(adopters)
        adopt = np.zeros(n, dtype=bool)
        adopt[adopters] = True
        provider = np.full(n, -1, dtype=int)
        provider[adopters] = np.arange(k) % p.providers
        tech = tuple(TECH_SHARED if adopt[i] else TECH_IN_HOUSE if is_bank[i] else TECH_REST
                     for i in range(n))

        sigma = np.where(adopt, p.sigma_A, p.sigma_H)
        sr, sq = math.sqrt(p.rho_A), math.sqrt(1.0 - p.rho_A)
        draw = np.full((n, n_seg), np.nan)
        rate = np.zeros((n, n_seg))
        factors = []
        for j, name in enumerate(SEGMENTS):
            seg = p.segment(name)
            m = seg.factor_mean(p.shock_type, p.size_bp, p.housing_drop) + p.macro_sd * eps
            factors.append(m)
            b = np.where(adopt, sr * bbar[np.maximum(provider, 0), j] + sq * btilde[:, j], btilde[:, j])
            draw[is_bank, j] = b[is_bank]
            if bank_idx.size:
                rate[is_bank, j] = loss_rate(m, b[is_bank], sigma[is_bank], theta=p.theta,
                                             beta_spread=p.beta_spread, segment=seg)
                if split > 0.0:  # spec 2.3 book split: a share s of an adopter's book on its in-house model
                    own = loss_rate(m, btilde[is_bank, j], np.full(bank_idx.size, p.sigma_H), theta=p.theta,
                                    beta_spread=p.beta_spread, segment=seg)
                    mix = np.where(adopt[is_bank], (1.0 - split) * rate[is_bank, j] + split * own,
                                   rate[is_bank, j])
                    if split == 1.0:  # every adopter scores its whole book in-house: alpha = 0 bit for bit
                        mix = np.where(adopt[is_bank], own, rate[is_bank, j])
                    rate[is_bank, j] = mix
            if (~is_bank).any():
                rate[~is_bank, j] = expected_loss_rate(m, p.sigma_H, theta=p.theta, beta_spread=p.beta_spread,
                                                       segment=seg)
        # A book may be negative within the state tolerance (rest-node residuals, e.g. -2e-10 CHF mn on the
        # 2025 table): it is an empty book and takes no loss. No reported value is changed.
        books = np.column_stack([np.maximum(np.asarray(getattr(state, BOOK_FIELD[s]), dtype=float), 0.0)
                                 for s in SEGMENTS])
        loss = rate * books
        if p.shock_type in NO_CREDIT_TYPES:
            loss = np.zeros_like(loss)
        part = loss / p.loss_steps
        schedule = DirectLossShock(np.tile(part[:, 0], (p.loss_steps, 1)),
                                   np.tile(part[:, 1], (p.loss_steps, 1)))
        return CreditRealization(
            labels=state.labels, technology=tech, provider=_ro(provider, int),
            adopters=tuple(state.labels[i] for i in adopters),
            adoption_share=k / len(bank_idx) if len(bank_idx) else 0.0, epsilon=eps,
            factor=(factors[0], factors[1]), model_draw=_ro(draw), loss_rate=_ro(rate),
            loss=_ro(loss), schedule=schedule)

    def credit_losses(self, t: int, state: SystemState,
                      rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        """(mortgage, corporate) direct losses of step t per node, CHF mn (ShockInput, ADR-0029 pt 2)."""
        if t < 1:
            raise ValueError("steps start at 1")
        if t == 1:
            self._realization = self.realize(state, rng)
            self._rng = rng
            self._lending = []
        elif self._realization is None or self._rng is None:
            raise ValueError("credit_losses must be called with t = 1 first (one realization per run)")
        elif rng is not self._rng:
            raise ValueError("credit_losses for t > 1 must use the same generator as t = 1 (same run)")
        if len(self._lending) == t - 1:
            self._lending.append(_ro(np.asarray(state.is_bank, bool) & ~np.asarray(state.failed, bool), bool))
        return self._realization.schedule.credit_losses(t, state, rng)
