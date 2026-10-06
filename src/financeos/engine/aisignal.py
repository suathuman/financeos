"""AI-signal channel, public stress index and lending capacity (spec 01 sections 5.4, 5.5.1, 7).

ADR-0035 (AI-signal channel), ADR-0036 (public distress signal, G71), ADR-0037 (dCredit, G81).

Units: the public stress index S and the readings are dimensionless shares in [0, 1] (readings may exceed 1);
sale fractions are shares of a node's holdings in units; lending capacity is a share of the no-shock capacity;
loan books in CHF mn.

- `public_index(state, h0, p0, a0, observable)`: S_t from the end-of-step state (`price`: drawdown of the
  t = 0 securities portfolio; `failures`: asset share of failed sample banks).
- `misreading(seed, profile, noise_scale)`: kappa sigma_i e_i, e_i = sqrt(rho_i) Cbar_g + sqrt(1 - rho_i)
  U_i, one draw per run from its own generator (SeedSequence(seed, spawn_key=(1,))), order U then Cbar.
- `reactions(signal, misread, threshold, readers)`: r_i = 1[S exp(kappa sigma_i e_i) > tau_AI], in logs.
- `target_fraction(state, h0_units, share, reacting)`: sale fraction that brings a reacting node to at most
  (1 - s_sell) of its t = 0 units.
- `lending_capacity(weights, lending, reacting, cut)`, `d_credit(...)`: ADR-0037.

No parameter has a source (G83, G84, G85): every value comes from the config, null values are refused by
`engine.run`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np

SIGNAL_STREAM = 1  # spawn key of the misreading stream (ADR-0035 pt 8); the shock input uses the root stream
OBSERVABLES = ("price", "failures")
TARGET_RTOL = 1e-12  # target fractions below this are rounding of a target already reached (ADR-0035 pt 6b)


def _ro(x: Any, dtype: Any = float) -> np.ndarray:
    a = np.array(x, dtype=dtype, copy=True)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class TechnologyProfile:
    """Each node's technology as the AI-signal channel needs it (spec 2; ADR-0035 pt 4).

    sigma[i]: error scale (A: sigma_A, H and rest nodes: sigma_H); rho[i]: error correlation (A: rho_A, else
    0); provider[i]: provider index of an adopter, -1 otherwise; providers: number of providers G (>= 1).
    """

    sigma: np.ndarray
    rho: np.ndarray
    provider: np.ndarray
    providers: int

    def __post_init__(self) -> None:
        sigma, rho = _ro(self.sigma), _ro(self.rho)
        provider = _ro(self.provider, int)
        if not (sigma.ndim == 1 and sigma.shape == rho.shape == provider.shape):
            raise ValueError("sigma, rho and provider need one value per node")
        if not (np.all(np.isfinite(sigma)) and np.all(sigma > 0)):
            raise ValueError("sigma must be finite and > 0")
        if not (np.all(rho >= 0) and np.all(rho <= 1)):
            raise ValueError("rho must be in [0, 1]")
        if self.providers < 1 or np.any(provider >= self.providers) or np.any(provider < -1):
            raise ValueError("provider must be -1 or in 0..providers-1")
        if np.any((provider < 0) & (rho > 0)):
            raise ValueError("a node with rho > 0 shares a model and needs a provider")
        object.__setattr__(self, "sigma", sigma)
        object.__setattr__(self, "rho", rho)
        object.__setattr__(self, "provider", provider)

    @property
    def n(self) -> int:
        return int(self.sigma.shape[0])


@runtime_checkable
class TechnologySource(Protocol):
    """A shock input that knows each node's technology after its realization (`CreditShock`, ADR-0035 pt 10).
    Called by `engine.run` at step 1, after the step's credit losses were drawn."""

    def technology_profile(self) -> TechnologyProfile: ...


@dataclass(frozen=True)
class SignalParams:
    """AI-signal parameters (config `ai_signal`, ADR-0035): tau_AI > 0, kappa >= 0, k_cut and s_sell in
    [0, 1]. No defaults, no nulls (G83, G84)."""

    reaction_threshold: float
    noise_scale: float
    lending_cut: float
    securities_sale: float

    def __post_init__(self) -> None:
        for name in ("reaction_threshold", "noise_scale", "lending_cut", "securities_sale"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int | float) or not np.isfinite(v):
                raise ValueError(f"{name} must be a finite number, got {v!r}")
        if self.reaction_threshold <= 0:
            raise ValueError("reaction_threshold must be > 0")
        if self.noise_scale < 0:
            raise ValueError("noise_scale must be >= 0")
        if not (0.0 <= self.lending_cut <= 1.0 and 0.0 <= self.securities_sale <= 1.0):
            raise ValueError("lending_cut and securities_sale must be in [0, 1]")


# --- public stress index (ADR-0035 pt 1, ADR-0036 pt 1) -----------------------------------------------------


def public_index(state: Any, h0: Any, p0: Any, a0: Any, observable: str) -> float:
    """Public stress index S_t in [0, 1] from the end-of-step `state` (ADR-0035 pt 1).

    price: 1 - (H0 . P_t) / (H0 . P_0), H0[k] = t = 0 units of class k held by all nodes, P_0 = t = 0 prices
    (0 if nothing was held). failures: t = 0 total assets `a0` of failed sample banks / of all sample banks.
    """
    if observable == "price":
        h = np.asarray(h0, dtype=float)
        base = float(h @ np.asarray(p0, dtype=float))
        if base <= 0.0:
            return 0.0
        return float(min(1.0, max(0.0, 1.0 - float(h @ state.prices) / base)))
    if observable == "failures":
        a = np.asarray(a0, dtype=float)
        bank = np.asarray(state.is_bank, dtype=bool)
        total = float(a[bank].sum())
        return float(a[bank & np.asarray(state.failed, dtype=bool)].sum() / total) if total > 0 else 0.0
    raise ValueError(f"unknown observable {observable!r}; allowed {OBSERVABLES}")


# --- model reading (ADR-0035 pts 4, 5, 8) -------------------------------------------------------------------


def signal_generator(seed: int) -> np.random.Generator:
    """The misreading generator of a run: SeedSequence(seed, spawn_key=(1,)), independent of the shock input's
    generator default_rng(seed) (ADR-0035 pt 8)."""
    return np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(SIGNAL_STREAM,)))


def misreading(seed: int, profile: TechnologyProfile, noise_scale: float) -> np.ndarray:
    """Log misreading kappa sigma_i e_i per node, e_i = sqrt(rho_i) Cbar_{g(i)} + sqrt(1 - rho_i) U_i.

    Draw order (always in full): U (nodes), then Cbar (providers), so the provider count does not shift the
    idiosyncratic draws. rho_i = 0 gives e_i = U_i exactly, so alpha = 0 makes rho_A and the provider count
    irrelevant for the readings, and sigma_A = sigma_H, rho_A = 0 makes alpha irrelevant, bit for bit.
    """
    rng = signal_generator(seed)
    u = rng.standard_normal(profile.n)
    cbar = rng.standard_normal(profile.providers)
    e = np.sqrt(profile.rho) * cbar[np.maximum(profile.provider, 0)] + np.sqrt(1.0 - profile.rho) * u
    return _ro((noise_scale * profile.sigma) * e)


def reactions(signal: float, misread: Any, threshold: float, readers: Any) -> np.ndarray:
    """r_i = 1[S exp(m_i) > tau_AI] for readers (ADR-0035 pt 5), computed as S > 0 and m_i > log tau - log S.
    S = 0 -> nobody reacts. Monotone in S for given misreadings."""
    rd = np.asarray(readers, dtype=bool)
    if signal <= 0.0:
        return np.zeros(rd.shape, dtype=bool)
    m = np.asarray(misread, dtype=float)
    return rd & (m > np.log(threshold) - np.log(signal))


def target_fraction(holdings: Any, h0_units: Any, share: float, reacting: Any) -> np.ndarray:
    """Sale fraction phi_T that brings each reacting node to at most (1 - s_sell) of its t = 0 units
    (ADR-0035 pt 6b): max(0, 1 - (1 - s_sell) / c_i), c_i = current units / t = 0 units (vertical slices keep
    holdings proportional, so one fraction per node). 0 for non-reacting nodes and nodes without holdings, and
    0 below TARGET_RTOL: after a target sale the units equal (1 - s_sell) x t = 0 units only up to rounding,
    and selling that residue would make an exact fixed point unreachable (found by the scale test)."""
    units = np.asarray(holdings, dtype=float).sum(axis=1)
    h0 = np.asarray(h0_units, dtype=float)
    act = np.asarray(reacting, dtype=bool) & (h0 > 0) & (units > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        c = np.where(act, units / np.where(h0 > 0, h0, 1.0), 1.0)
        phi = np.where(act, 1.0 - (1.0 - share) / np.where(c > 0, c, 1.0), 0.0)
    return np.where(phi > TARGET_RTOL, np.minimum(phi, 1.0), 0.0)


# --- lending capacity and dCredit (ADR-0037) ----------------------------------------------------------------


def lending_capacity(weights: Any, lending: Any, reacting: Any, cut: float) -> float:
    """Capacity of one step as a share of the no-shock capacity: sum w_i l_i (1 - k_cut r_i) / sum w_i over
    sample banks (weights = t = 0 loan books, zero for rest nodes). 1.0 if the total weight is zero."""
    w = np.asarray(weights, dtype=float)
    total = float(w.sum())
    if total <= 0.0:
        return 1.0
    keep = np.where(np.asarray(reacting, dtype=bool), 1.0 - cut, 1.0)
    return float((w * np.asarray(lending, dtype=bool) * keep).sum() / total)


def d_credit(capacities: Any, horizon: int) -> float:
    """dCredit = mean capacity over steps 1..T - 1 (ADR-0037 pt 2); steps after an early stop repeat the last
    step's capacity (exact at the fixed point)."""
    cap = np.asarray(capacities, dtype=float)
    if cap.ndim != 1 or cap.size < 1 or horizon < cap.size:
        raise ValueError("need 1..horizon step capacities")
    # pad, then sum: the float operations of a run forced to the horizon (bit-identical at the fixed point)
    full = np.concatenate([cap, np.full(horizon - cap.size, cap[-1])])
    return float(full.sum() / horizon - 1.0)
