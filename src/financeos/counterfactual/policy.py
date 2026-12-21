"""Policy contrasts (spec 2.3, ADR-0097 pt 7): each policy level against `policy: none` on the same seeds and
network (common random numbers; the policy layer touches no draw).

Per level and outcome: mean paired change (policy minus none) with a 95% percentile bootstrap over seeds;
the change in ES_0.95 of L_sys (spec 7 Tail) with the same resamples; the realised adoption (count and
asset share of sample banks). Units: CHF mn (L_sys, direct credit loss), banks (F_n), decimal share of
new-lending capacity (dCredit, spec 7). Aggregates only (G52).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import numpy as np

from financeos.config.schema import ModelConfig
from financeos.counterfactual.adoption import CI_LEVEL
from financeos.credit.decisions import CreditShock
from financeos.engine.run import run
from financeos.engine.state import SystemState
from financeos.metrics.outcomes import expected_shortfall

OUTCOMES = ("L_sys", "F_n", "direct_credit_loss", "dCredit")
RESAMPLES = 9999
TAIL_KEY = "ES95_L_sys"
BOOTSTRAP_SEED = 20_261_223  # outside every registered run-seed block (checked by the CLI, G129)
TAIL_Q = 0.95  # ES_0.95 (spec 7 Tail, 8.1): the mean of the worst 5% of seeds, steadier than VaR_0.99


def outcomes(config: ModelConfig, state: SystemState, network: Any, seeds: Iterable[int]) -> dict[str, Any]:
    """Per-seed outcomes of one config on one network, and the realised adoption of the first seed (the
    assignment does not depend on the seed for `by_size` and `profile`)."""
    rows: dict[str, list[float]] = {o: [] for o in OUTCOMES}
    adopt = None
    bank = np.asarray(state.is_bank, dtype=bool)
    total = float(np.asarray(state.total_assets)[bank].sum())
    for s in seeds:
        shock = CreditShock.from_config(config)
        r = run(config, state, np.array(network, copy=True), shock, int(s))
        out = r.outcomes()
        for o in OUTCOMES:
            rows[o].append(float(out[o]))
        if adopt is None:
            z = shock.realization
            assert z is not None
            idx = [state.labels.index(a) for a in z.adopters]
            held = float(np.asarray(state.total_assets)[idx].sum())
            adopt = {"count": len(idx), "count_share": z.adoption_share,
                     "asset_share": held / total if total else 0.0}
    return {"values": {o: np.array(v) for o, v in rows.items()}, "adoption": adopt}


def _boot_index(n: int, resamples: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, n, size=(resamples, n))


def _ci(stats: np.ndarray) -> tuple[float, float]:
    lo, hi = np.quantile(stats, [(1 - CI_LEVEL) / 2, (1 + CI_LEVEL) / 2])
    return float(lo), float(hi)


def contrast(base: Mapping[str, np.ndarray], pol: Mapping[str, np.ndarray], *, resamples: int = RESAMPLES,
             seed: int = BOOTSTRAP_SEED) -> dict[str, Any]:
    """Paired changes policy minus none. Every outcome uses the same bootstrap resamples of the seeds."""
    n = len(base["L_sys"])
    if any(len(v) != n for v in (*base.values(), *pol.values())):
        raise ValueError("paired contrasts need the same seeds for every outcome")
    idx = _boot_index(n, resamples, seed)
    out: dict[str, Any] = {}
    for o in OUTCOMES:
        d = np.asarray(pol[o]) - np.asarray(base[o])
        out[o] = {"mean": float(d.mean()), "ci": _ci(d[idx].mean(axis=1)), "base_mean": float(base[o].mean())}
    b, p = np.asarray(base["L_sys"]), np.asarray(pol["L_sys"])
    tail = expected_shortfall(p[idx], TAIL_Q) - expected_shortfall(b[idx], TAIL_Q)
    out[TAIL_KEY] = {"mean": float(expected_shortfall(p, TAIL_Q) - expected_shortfall(b, TAIL_Q)),
                     "ci": _ci(tail), "base_mean": float(expected_shortfall(b, TAIL_Q))}
    return out


def summarize(base: ModelConfig, levels: Mapping[str, ModelConfig], state: SystemState, network: Any,
              seeds: Iterable[int], *, resamples: int = RESAMPLES) -> dict[str, Any]:
    """`base` must have `policy: none`; `levels` maps a label to the same model with one policy."""
    if base.policy != "none":
        raise ValueError("the reference config must have policy: none")
    seeds = list(seeds)
    ref = outcomes(base, state, network, seeds)
    res: dict[str, Any] = {"none": {"adoption": ref["adoption"]}}
    for label, cfg in levels.items():
        got = outcomes(cfg, state, network, seeds)
        res[label] = {"adoption": got["adoption"],
                      **contrast(ref["values"], got["values"], resamples=resamples)}
    return res
