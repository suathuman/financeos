"""Exact Shapley attribution of systemic loss over five channels (spec 8.3, ADR-0096).

Players: ai_correlation (rho_A at the config value vs 0, accuracy and draws unchanged), clearing, firesale,
housing, run (each channel's own off, spec 5). Every other switch and parameter is the config's in all 2^5
coalitions. Values are per seed on one network with common random numbers; the Shapley value is computed per
seed and averaged (linearity), so the per-seed values give a paired bootstrap. CHF mn; F_n in banks.
Aggregates only (G52, Hard Rule 6).
"""

from __future__ import annotations

import dataclasses
import itertools
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from financeos.config.schema import ModelConfig
from financeos.counterfactual.adoption import _percentile_ci
from financeos.credit.decisions import CreditShock
from financeos.engine.run import run
from financeos.engine.state import SystemState

PLAYERS = ("ai_correlation", "clearing", "firesale", "housing", "run")  # spec 8.3
CHANNEL_PLAYERS = ("clearing", "firesale", "housing", "run")
OUTCOMES = ("L_sys", "F_n")  # attributed (means; linear in the per-seed values)
COMPONENTS = ("L_sys", "direct_credit_loss", "mtm_loss", "L_deadweight", "F_n")  # coalition table
RESAMPLES = 9_999  # ADR-0096 pt 5
BOOTSTRAP_SEED = 20_261_222
EFFICIENCY_RTOL = 1e-9  # ADR-0096 pt 4
EPSILON_ASSETS = 1e-9  # spec 8: shares need |total| > 1e-9 x t = 0 total assets of all nodes

Coalition = frozenset[str]


def coalitions(players: Sequence[str] = PLAYERS) -> list[Coalition]:
    """All 2^n subsets in a fixed order: by size, then lexicographically in player order."""
    return [frozenset(c) for k in range(len(players) + 1) for c in itertools.combinations(players, k)]


def weight(k: int, n: int) -> float:
    """Shapley weight of a coalition of size k not containing the player: k! (n - k - 1)! / n!."""
    return math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)


def shapley_values(values: Mapping[Coalition, np.ndarray], players: Sequence[str]) -> dict[str, np.ndarray]:
    """Exact Shapley value per seed of the game `values` (coalition -> per-seed values); checks efficiency
    per seed: |sum_p phi_p - (v(N) - v(empty))| <= EFFICIENCY_RTOL x max(1, |v(N)|), else ValueError."""
    n = len(players)
    missing = [sorted(c) for c in coalitions(players) if c not in values]
    if missing:
        raise ValueError(f"game lacks coalition(s) {missing[:3]}")
    if not all(np.all(np.isfinite(np.asarray(values[c], dtype=float))) for c in coalitions(players)):
        raise ValueError("game has non-finite values")
    phi = {}
    for p in players:
        acc = np.zeros_like(np.asarray(values[frozenset()], dtype=float))
        for s in coalitions(players):
            if p not in s:
                acc = acc + weight(len(s), n) * (
                    np.asarray(values[s | {p}], dtype=float) - np.asarray(values[s], dtype=float)
                )
        phi[p] = acc
    full = np.asarray(values[frozenset(players)], dtype=float)
    total = full - np.asarray(values[frozenset()], dtype=float)
    err = np.abs(sum(phi.values()) - total)
    if not np.all(err <= EFFICIENCY_RTOL * _scale(values, players)):
        raise ValueError(f"Shapley efficiency check failed: max error {float(np.max(err)):.3g}")
    return phi


def _scale(values: Mapping[Coalition, np.ndarray], players: Sequence[str]) -> np.ndarray:
    """Per-seed scale of the efficiency tolerance: max(1, largest |v_s(S)| over coalitions)."""
    return np.maximum(
        1.0, np.max([np.abs(np.asarray(values[c], dtype=float)) for c in coalitions(players)], axis=0)
    )


def coalition_config(
    config: ModelConfig, coalition: Coalition, players: Sequence[str] = PLAYERS
) -> ModelConfig:
    """The config with the players in `coalition` on and the others off (ADR-0096 pt 1); a player switched on
    must be on in `config` (its 'on' is the config's own value)."""
    unknown = (set(coalition) | set(players)) - set(PLAYERS)
    if unknown:
        raise ValueError(f"unknown players {sorted(unknown)}")
    if not set(coalition) <= set(players):
        raise ValueError("coalition holds a player outside `players`")
    switched = [
        p for p in CHANNEL_PLAYERS if p in players
    ]  # channels that are not players keep the config value
    for p in switched:
        if p in coalition and not getattr(config.channels, p):
            raise ValueError(f"player {p} is on in the coalition but off in the config")
    channels = dataclasses.replace(config.channels, **{p: p in coalition for p in switched})
    credit = config.credit
    if "ai_correlation" in players and "ai_correlation" not in coalition:
        credit = _without_correlation(credit)
    return dataclasses.replace(config, channels=channels, credit=credit)


def _without_correlation(credit: Any) -> Any:
    """rho_A = 0 with sigma_A unchanged (the config may give sigma_A through accuracy_gain, ADR-0007)."""
    return dataclasses.replace(credit, rho_A=0.0)


def channel_game(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    seeds: Iterable[int],
    players: Sequence[str] = PLAYERS,
    only: Iterable[Coalition] | None = None,
) -> dict[Coalition, dict[str, np.ndarray]]:
    """Per-seed COMPONENTS of every coalition (or of the coalitions in `only`) on one network (common random
    numbers: a coalition's values do not depend on which other coalitions are run)."""
    seeds = tuple(seeds)
    if not seeds:
        raise ValueError("no seeds")
    game = {}
    for s in coalitions(players) if only is None else list(dict.fromkeys(only)):
        cfg = coalition_config(config, s, players)
        shock = CreditShock.from_config(cfg)
        outs = [run(cfg, state, np.array(network, copy=True), shock, x).outcomes() for x in seeds]
        game[s] = {k: np.array([o[k] for o in outs], dtype=float) for k in COMPONENTS}
    return game


@dataclass(frozen=True)
class ShapleyResult:
    phi: dict[str, dict[str, np.ndarray]]  # outcome -> player -> per-seed Shapley values
    total: dict[str, np.ndarray]  # outcome -> per-seed v(N) - v(empty)
    game: dict[Coalition, dict[str, np.ndarray]]
    efficiency_max_error: float  # largest |sum phi - total| / max(1, |v(N)|) over seeds and outcomes


def channel_shapley(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    seeds: Iterable[int],
    players: Sequence[str] = PLAYERS,
) -> ShapleyResult:
    """Exact Shapley values of OUTCOMES over `players` (spec 8.3)."""
    game = channel_game(config, state, network, seeds, players)
    phi, total, worst = {}, {}, 0.0
    full = frozenset(players)
    for o in OUTCOMES:
        phi[o] = shapley_values({c: v[o] for c, v in game.items()}, players)
        total[o] = game[full][o] - game[frozenset()][o]
        err = np.abs(sum(phi[o].values()) - total[o]) / _scale({c: v[o] for c, v in game.items()}, players)
        worst = max(worst, float(np.max(err)))
    return ShapleyResult(phi=phi, total=total, game=game, efficiency_max_error=worst)


def label(c: Coalition) -> str:
    """Coalition label in player order, e.g. 'firesale+run'; 'none' for the empty coalition."""
    return "+".join(p for p in PLAYERS if p in c) or "none"


def summarize(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    seeds: Iterable[int],
    *,
    resamples: int = RESAMPLES,
) -> dict[str, Any]:
    """phi with 95% percentile-bootstrap CIs and shares, the totals, the coalition table; aggregates only."""
    res = channel_shapley(config, state, network, seeds)
    eps = EPSILON_ASSETS * float(np.sum(np.asarray(state.total_assets, dtype=float)))
    players: dict[str, dict[str, Any]] = {p: {} for p in PLAYERS}
    total: dict[str, Any] = {}
    for o in OUTCOMES:
        tot = float(res.total[o].mean())
        total[o] = {
            "mean": tot,
            "ci": _percentile_ci(res.total[o], resamples, BOOTSTRAP_SEED),
            "share": 1.0 if abs(tot) > eps else None,
        }
        for k, p in enumerate(PLAYERS):
            x = res.phi[o][p]
            players[p][o] = {
                "phi": float(x.mean()),
                "ci": _percentile_ci(x, resamples, BOOTSTRAP_SEED + 1 + k),
                "share": float(x.mean()) / tot if abs(tot) > eps else None,
                "null_identity": bool(np.all(x == 0.0)),
            }
    table = [
        {"coalition": label(c), **{k: float(v[k].mean()) for k in COMPONENTS}} for c, v in res.game.items()
    ]
    return {
        "players": players,
        "total": total,
        "coalitions": table,
        "efficiency_max_error": res.efficiency_max_error,
    }


# --- ablations (spec 8.3 "Ablations", ADR-0099) ------------------------------------------------------------

ABLATIONS = ("loo", "add")  # leave-one-out at the full coalition, add-one at the empty coalition
ABLATION_SEED_OFFSET = 100  # bootstrap seeds BOOTSTRAP_SEED + 100 + 10 k + j: apart from phi's (+1 + k)


def ablation_coalitions(players: Sequence[str] = PLAYERS) -> list[Coalition]:
    """The 2 + 2n coalitions the ablations need: empty, full, each singleton and each complement."""
    full = frozenset(players)
    out = [frozenset(), full, *(frozenset({p}) for p in players), *(full - {p} for p in players)]
    return list(dict.fromkeys(out))


def ablations(
    game: Mapping[Coalition, Mapping[str, np.ndarray]], players: Sequence[str] = PLAYERS
) -> dict[str, dict[str, dict[str, np.ndarray]]]:
    """outcome -> 'loo' / 'add' -> player -> per-seed difference: LOO_k = v(P) - v(P minus k),
    ADD_k = v({k}) - v(empty)."""
    need = ablation_coalitions(players)
    missing = [label(c) for c in need if c not in game]
    if missing:
        raise ValueError(f"coalitions missing from the game: {missing}")
    full, empty = frozenset(players), frozenset[str]()
    out: dict[str, dict[str, dict[str, np.ndarray]]] = {}
    for o in OUTCOMES:
        out[o] = {
            "loo": {p: np.asarray(game[full][o]) - np.asarray(game[full - {p}][o]) for p in players},
            "add": {p: np.asarray(game[frozenset({p})][o]) - np.asarray(game[empty][o]) for p in players},
        }
        for kind in ABLATIONS:
            for p, x in out[o][kind].items():
                if not np.all(np.isfinite(x)):
                    raise ValueError(f"non-finite ablation {kind} {p} {o}")
    return out


def summarize_ablations(
    config: ModelConfig,
    state: SystemState,
    network: Any,
    seeds: Iterable[int],
    *,
    resamples: int = RESAMPLES,
) -> dict[str, Any]:
    """LOO and ADD per player and outcome with 95% percentile-bootstrap CIs over seeds and the null-identity
    flag (0 on every seed); the 12-coalition table of component means. Aggregates only."""
    game = channel_game(config, state, network, seeds, only=ablation_coalitions(PLAYERS))
    ab = ablations(game, PLAYERS)
    res: dict[str, dict[str, dict[str, Any]]] = {p: {kind: {} for kind in ABLATIONS} for p in PLAYERS}
    for o in OUTCOMES:
        for k, p in enumerate(PLAYERS):
            for j, kind in enumerate(ABLATIONS):
                x = ab[o][kind][p]
                seed = BOOTSTRAP_SEED + ABLATION_SEED_OFFSET + 10 * k + j
                res[p][kind][o] = {
                    "mean": float(x.mean()),
                    "ci": _percentile_ci(x, resamples, seed),
                    "null_identity": bool(np.all(x == 0.0)),
                }
    table = [{"coalition": label(c), **{k: float(v[k].mean()) for k in COMPONENTS}} for c, v in game.items()]
    return {"ablations": res, "coalitions": table}
