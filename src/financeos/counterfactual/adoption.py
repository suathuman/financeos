"""Engine counterfactuals of spec 3 / 3.1 (ADR-0095): private costs, best-response equilibria, planner, EXT.

Amounts are CHF mn. Every profile is evaluated on the same seeds, network and state, so the comparisons are
paired (common random numbers, ADR-0033 pt 4). Equilibrium profiles stay in memory: `summarize` returns
aggregates only (no profile, label, per-bank cost or failure probability; G52, Hard Rule 6).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from financeos.config.schema import AdoptionConfig, ModelConfig
from financeos.credit.decisions import CreditShock
from financeos.engine.run import run
from financeos.engine.state import SystemState
from financeos.metrics.inference import TIE_RTOL, halves, select_alpha

ALPHA_GRID = tuple(round(0.1 * i, 1) for i in range(11))  # ADR-0095 pt 5
CI_LEVEL = 0.95
RESAMPLES = 9_999  # ADR-0095 pt 4
BOOTSTRAP_SEED = 20_261_221  # fixed generator seed of the percentile bootstraps
STARTS = ("all_adopt", "none_adopt")  # ADR-0095 pt 3

Profile = tuple[bool, ...]


def profile_config(config: ModelConfig, profile: Sequence[bool]) -> ModelConfig:
    """The config with explicit adopters (spec 3.1): alpha = k / n, assignment `profile`."""
    prof = tuple(bool(x) for x in profile)
    alpha = sum(prof) / len(prof)
    return dataclasses.replace(
        config, adoption=AdoptionConfig(alpha=alpha, assignment="profile", profile=prof)
    )


@dataclass(frozen=True)
class ProfileEval:
    """One profile on the given seeds: cost[i, s] = private cost of sample bank i (table order) on seed s,
    l_sys[s] = systemic loss (CHF mn)."""

    cost: np.ndarray
    l_sys: np.ndarray


def _sample_banks(state: SystemState) -> np.ndarray:
    return np.flatnonzero(np.asarray(state.is_bank, dtype=bool))


def evaluate(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    profile: Sequence[bool],
    seeds: Iterable[int],
    *,
    ell: float,
) -> ProfileEval:
    """Private costs C_is = CL_is + ell x E0_i x F_is and L_sys per seed for one profile (spec 3.1)."""
    if ell < 0:
        raise ValueError("ell must be >= 0")
    banks = _sample_banks(state)
    if len(profile) != len(banks):
        raise ValueError(f"profile has {len(profile)} entries, the state has {len(banks)} sample banks")
    cfg = profile_config(config, profile)
    shock = CreditShock.from_config(cfg)
    equity = np.asarray(state.book_equity, dtype=float)[banks]
    cost, l_sys = [], []
    for seed in seeds:
        r = run(cfg, state, np.array(network, copy=True), shock, seed)
        cl = np.asarray(r.final_state.cum_credit_loss, dtype=float)[banks]
        cost.append(cl + ell * equity * np.asarray(r.failed, dtype=bool)[banks])
        l_sys.append(r.l_sys)
    if not cost:
        raise ValueError("no seeds")
    return ProfileEval(cost=np.column_stack(cost), l_sys=np.asarray(l_sys, dtype=float))


@dataclass
class _Evaluator:
    config: ModelConfig
    state: SystemState
    network: Any
    seeds: tuple[int, ...]
    ell: float
    cache: dict[Profile, ProfileEval] = field(default_factory=dict)

    def __call__(self, profile: Profile) -> ProfileEval:
        if profile not in self.cache:
            self.cache[profile] = evaluate(
                self.config, self.state, self.network, profile, self.seeds, ell=self.ell
            )
        return self.cache[profile]


@dataclass(frozen=True)
class Equilibrium:
    """Outcome of one best-response start. `profile` is held in memory only (never written)."""

    start: str
    profile: Profile
    converged: bool
    sweeps: int
    alpha_priv: float
    deviation_gain: np.ndarray  # (n_banks, seeds): C_is(deviate) - C_is(eq), paired by seed
    l_sys: np.ndarray


def _flip(profile: Profile, i: int) -> Profile:
    return profile[:i] + (not profile[i],) + profile[i + 1 :]


def best_response_equilibria(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    seeds: Iterable[int],
    *,
    ell: float,
    starts: Sequence[str] = STARTS,
) -> tuple[Equilibrium, ...]:
    """Gauss-Seidel best responses from each start (ADR-0095 pt 3). A bank switches only if the other
    technology lowers its mean cost by more than TIE_RTOL x max(1, |J_i|)."""
    ev = _Evaluator(config, state, network, tuple(seeds), ell)
    n = len(_sample_banks(state))
    out = []
    for start in starts:
        if start not in STARTS:
            raise ValueError(f"unknown start {start!r}; allowed {STARTS}")
        prof: Profile = (start == "all_adopt",) * n
        converged, sweeps = False, 0
        while sweeps < n and not converged:
            sweeps += 1
            switched = False
            for i in range(n):
                here = ev(prof).cost[i].mean()
                there = ev(_flip(prof, i)).cost[i].mean()
                if there < here - TIE_RTOL * max(1.0, abs(here)):
                    prof = _flip(prof, i)
                    switched = True
            converged = not switched
        here_eval = ev(prof)
        gain = np.vstack([ev(_flip(prof, i)).cost[i] - here_eval.cost[i] for i in range(n)])
        out.append(
            Equilibrium(
                start=start,
                profile=prof,
                converged=converged,
                sweeps=sweeps,
                alpha_priv=sum(prof) / n,
                deviation_gain=gain,
                l_sys=here_eval.l_sys,
            )
        )
    return tuple(out)


@dataclass(frozen=True)
class Planner:
    """L_sys per seed for each alpha of the grid under `by_size` (ADR-0095 pt 5); alpha_star from half A."""

    alphas: tuple[float, ...]
    losses: dict[float, np.ndarray]
    alpha_star: float


def social_optimum(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    seeds: Iterable[int],
    alphas: Sequence[float] = ALPHA_GRID,
) -> Planner:
    seeds = tuple(seeds)
    grid = tuple(sorted(float(a) for a in alphas))
    losses = {}
    for a in grid:
        c = dataclasses.replace(config, adoption=AdoptionConfig(alpha=a, assignment="by_size"))
        shock = CreditShock.from_config(c)
        losses[a] = np.array([run(c, state, np.array(network, copy=True), shock, s).l_sys for s in seeds])
    ia, _ = halves(len(seeds))
    star = select_alpha(grid, [losses[a][ia].mean() for a in grid])
    return Planner(alphas=grid, losses=losses, alpha_star=star)


@dataclass(frozen=True)
class Externality:
    """EXT = W_B(equilibrium) - W_B(alpha*) on seed half B, CI = percentile bootstrap of the paired per-seed
    differences on B; in_sample = W(eq) - min_alpha W(alpha) on all seeds (secondary)."""

    alpha_star: float
    ext: float
    ci: tuple[float, float]
    in_sample: float


def _percentile_ci(x: np.ndarray, resamples: int, seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(resamples, len(x)))
    means = x[idx].mean(axis=1)
    lo, hi = np.quantile(means, [(1 - CI_LEVEL) / 2, (1 + CI_LEVEL) / 2])
    return float(lo), float(hi)


def externality(
    eq_losses: np.ndarray, planner: Planner, *, resamples: int = RESAMPLES, seed: int = BOOTSTRAP_SEED
) -> Externality:
    eq_losses = np.asarray(eq_losses, dtype=float)
    _, ib = halves(len(eq_losses))
    diff = eq_losses[ib] - planner.losses[planner.alpha_star][ib]
    in_sample = float(eq_losses.mean() - min(planner.losses[a].mean() for a in planner.alphas))
    return Externality(
        alpha_star=planner.alpha_star,
        ext=float(diff.mean()),
        ci=_percentile_ci(diff, resamples, seed),
        in_sample=in_sample,
    )


def fragile_deviations(eq: Equilibrium, *, resamples: int = RESAMPLES, seed: int = BOOTSTRAP_SEED) -> int:
    """Banks whose deviation gain has a 95% CI lower bound <= 0 (ADR-0095 pt 4)."""
    return sum(_percentile_ci(g, resamples, seed + i)[0] <= 0.0 for i, g in enumerate(eq.deviation_gain))


def summarize(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    seeds: Iterable[int],
    *,
    ell: float,
    resamples: int = RESAMPLES,
) -> dict[str, Any]:
    """Equilibria, planner and EXT on one network; aggregates only (ADR-0095 pt 7)."""
    seeds = tuple(seeds)
    plan = social_optimum(config, state, network, seeds)
    total_equity = float(np.sum(np.asarray(state.book_equity, dtype=float)))
    ia, ib = halves(len(seeds))
    eqs = []
    for eq in best_response_equilibria(config, state, network, seeds, ell=ell):
        ext = externality(eq.l_sys, plan, resamples=resamples)
        eqs.append(
            {
                "start": eq.start,
                "converged": eq.converged,
                "sweeps": eq.sweeps,
                "alpha_priv": eq.alpha_priv,
                "adopters": int(sum(eq.profile)),
                "fragile_deviations": fragile_deviations(eq, resamples=resamples),
                "W": float(eq.l_sys.mean()),
                # equilibrium margin: seed mean of C_i(deviate) - C_i(eq), min / median over banks
                "dev_gain_min": float(eq.deviation_gain.mean(axis=1).min()),
                "dev_gain_median": float(np.median(eq.deviation_gain.mean(axis=1))),
                # the equilibrium's L_sys equals the planner's at alpha* on every seed: EXT is 0 by identity
                "ext_identity": bool(np.array_equal(eq.l_sys, plan.losses[plan.alpha_star])),
                "ext": ext.ext,
                "ext_ci": ext.ci,
                "ext_in_sample": ext.in_sample,
                "ext_pct_equity": 100.0 * ext.ext / total_equity,
            }
        )
    return {
        "equilibria": eqs,
        "planner": {
            "alpha_star": plan.alpha_star,
            "alphas": plan.alphas,
            "W_half_a": tuple(float(plan.losses[a][ia].mean()) for a in plan.alphas),
            "W_half_b": tuple(float(plan.losses[a][ib].mean()) for a in plan.alphas),
        },
    }
