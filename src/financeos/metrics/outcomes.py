"""Cell aggregation of run outcomes (spec 01 sections 7, 8, 8.1; ADR-0041).

Units: as the outcome (CHF mn for losses and LiqShort, decimals for F_a, dCredit and shares, steps for TTF).

A cell is one validated config run for every seed of a seed list over every network of its reporting band
(`run_cell`). Its runs form a seeds x networks table per scalar outcome (`CellRuns`). Every statistic is
computed over seeds **per network**; the band reports the extremes over networks with the networks at the ends
(`BandEstimate`), never a mean over networks (ADR-0041 pt 2).

- `estimate(cell, outcome, statistic, ...)`: mean, VaR_q or ES_q with Monte Carlo SE and a
  percentile-bootstrap CI over seeds.
- `contrast(cell, reference, ...)`, `delta_l`, `sar`: paired differences between two cells (common random
  numbers, pairing checked by `check_paired`).
- `tail`, `ttf_summary`, `summarize_cell`: the spec 7 vector, the tail measures and TTF.

No output of this module carries a node label or a per-bank value (Hard Rule 6, G52). No parameter value is
set here: the number of bootstrap resamples and the bootstrap seed are required arguments (recorded by the
caller).
"""
from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

import numpy as np

from financeos.config.schema import ModelConfig
from financeos.credit.decisions import CreditShock
from financeos.engine.run import RunResult, ShockInput, run
from financeos.provenance import git_hash

CONFIDENCE = 0.95  # percentile-bootstrap CI level (docs/05 section 4)
TAIL_LEVELS = (0.95, 0.99)  # spec 7 Tail: p95, p99 (VaR); ES at the same levels (ADR-0041 pt 3)
SPEC_OUTCOMES = ("L_sys", "F_n", "F_a", "dCredit", "LiqShort")  # spec 7 vector (TTF: `ttf_summary`)
SAR_EPS_RTOL = 1e-9  # SAR epsilon = 1e-9 x sum of t = 0 total assets: a numerical zero (ADR-0041 pt 6)
ANY_FAILURE = "any_failure"  # 1[F_n > 0] per run (TTF summary, ADR-0041 pt 7)
# PD-bias outcomes (spec 2.2.10, engine.run.PD_OUTCOMES) are aggregates over the banks with IRB coverage, or
# over a technology group's IRB banks. G52 / Hard Rule 6: with 1 or 2 banks behind an aggregate it is that
# bank's value, so a reporting layer suppresses it in every cell where some run has 0 < count <
# MIN_GROUP_BANKS (ADR-0054 pt 7; `suppressed_outcomes`). The same holds for F_a_true with 1 or 2 true-view
# failures (the ADR-0045 pt 10 rule for F_a).
MIN_GROUP_BANKS = 3
_IRB_AGG = ("RG", "RG_share", "HS", "HF", "DL_true_breaches", "DL_never_reported", "DL_lag_sum", "Req_true",
            "Req_uncovered")
# both measures (ADR-0060 pt 5: economic with suffix _econ) and the requirement view's aggregates (ADR-0058)
PD_SUPPRESSION_RULES = (
    ("n_irb", (*_IRB_AGG, "PG", "dE", *(f"{k}_econ" for k in _IRB_AGG))),
    ("n_irb_A", ("RG_A", "HS_A", "RG_A_econ", "HS_A_econ")),
    ("n_irb_H", ("RG_H", "HS_H", "RG_H_econ", "HS_H_econ")),
    ("F_n_true", ("F_a_true",)),
    ("F_n_true_econ", ("F_a_true_econ",)),
    ("n_req", ("TS_req_rep_0", "TS_req_true_0", "TS_req_rep_T", "TS_req_true_T", "HS_req",
               "DL_req_true_breaches", "DL_req_never_reported", "DL_req_lag_sum", "HB_min_undetected")),
)

Array = np.ndarray
RunMetric = Callable[[RunResult, ShockInput], float]


# --- statistics --------------------------------------------------------------------------------------------


def _rational(q: float) -> Fraction:
    if not 0.0 <= q < 1.0:
        raise ValueError("a tail level must be in [0, 1)")
    return Fraction(str(q))  # exact decimal level: 0.95 x 200 = 190 exactly


def _var_index(n: int, q: float) -> int:
    """0-based index of VaR_q = L_(k), k = ceil(n q) (k >= 1) in the sorted sample."""
    return max(math.ceil(_rational(q) * n), 1) - 1


def _es_weights(n: int, q: float) -> Array:
    """Weights of the sorted sample in ES_q = (1 / (1 - q)) integral_q^1 VaR_u du (empirical quantile function
    = L_(i) on ((i - 1) / n, i / n])."""
    qr = _rational(q)
    w = [max(Fraction(0), min(Fraction(i, n), Fraction(1)) - max(Fraction(i - 1, n), qr)) / (1 - qr)
         for i in range(1, n + 1)]
    return np.array([float(x) for x in w])


def value_at_risk(x: Any, q: float) -> Array:
    """VaR_q = inf{l : F_n(l) >= q} along the last axis (lower empirical quantile, ADR-0041 pt 3)."""
    a = np.sort(np.asarray(x, dtype=float), axis=-1)
    return np.asarray(a[..., _var_index(a.shape[-1], q)])


def expected_shortfall(x: Any, q: float) -> Array:
    """ES_q along the last axis: (1 / (1 - q)) x integral of the empirical quantile function from q to 1."""
    a = np.sort(np.asarray(x, dtype=float), axis=-1)
    return np.asarray(a @ _es_weights(a.shape[-1], q))


@dataclass(frozen=True)
class Statistic:
    """A statistic over seeds, applied along the last axis. kind: mean, var (VaR_q) or es (ES_q)."""

    kind: str
    level: float | None = None

    def __post_init__(self) -> None:
        if self.kind == "mean":
            if self.level is not None:
                raise ValueError("the mean has no level")
        elif self.kind in ("var", "es"):
            if self.level is None:
                raise ValueError(f"{self.kind} needs a level")
            _rational(self.level)
        else:
            raise ValueError(f"unknown statistic {self.kind!r}")

    @property
    def name(self) -> str:
        return "mean" if self.kind == "mean" else f"{'VaR' if self.kind == 'var' else 'ES'}_{self.level}"

    def __call__(self, x: Any) -> Array:
        if self.kind == "mean":
            return np.asarray(np.mean(np.asarray(x, dtype=float), axis=-1))
        assert self.level is not None
        f = value_at_risk if self.kind == "var" else expected_shortfall
        return f(x, self.level)


MEAN = Statistic("mean")


def var(q: float) -> Statistic:
    return Statistic("var", q)


def es(q: float) -> Statistic:
    return Statistic("es", q)


def mc_standard_error(x: Any) -> float:
    """Monte Carlo SE of a mean over seeds: sample sd (ddof 1) / sqrt(n); NaN for n < 2."""
    a = np.asarray(x, dtype=float)
    if a.ndim != 1:
        raise ValueError("one value per seed")
    return float(np.std(a, ddof=1) / math.sqrt(a.size)) if a.size >= 2 else float("nan")


# --- estimates and the band --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Estimate:
    """A statistic over the seeds of one network. value NaN = undefined (see note). se: Monte Carlo SE
    (analytic for means, bootstrap sd otherwise); [ci_low, ci_high]: percentile-bootstrap CI; n: seeds used;
    dropped: bootstrap resamples where the statistic was undefined (excluded from SE/CI)."""

    value: float
    se: float
    ci_low: float
    ci_high: float
    n: int
    dropped: int = 0
    note: str = ""

    @property
    def defined(self) -> bool:
        return math.isfinite(self.value)


@dataclass(frozen=True)
class BandEstimate:
    """Per-network estimates and their band: extremes of the point estimates with the networks at the ends
    (first in band order on ties) and the extreme CI bounds with their networks. Never averaged over networks
    (ADR-0041 pt 2). Networks with an undefined estimate are listed in `undefined` and left out of the
    extremes."""

    per_network: Mapping[str, Estimate]
    minimum: float
    maximum: float
    argmin: str
    argmax: str
    ci_low: float
    ci_low_network: str
    ci_high: float
    ci_high_network: str
    undefined: tuple[str, ...] = ()

    @classmethod
    def from_estimates(cls, per_network: Mapping[str, Estimate]) -> BandEstimate:
        if not per_network:
            raise ValueError("the band needs at least one network")
        names = [k for k, e in per_network.items() if e.defined]
        undefined = tuple(k for k, e in per_network.items() if not e.defined)
        if not names:
            nan = float("nan")
            return cls(dict(per_network), nan, nan, "", "", nan, "", nan, "", undefined)
        vals = np.array([per_network[k].value for k in names])
        lo = np.array([per_network[k].ci_low for k in names])
        hi = np.array([per_network[k].ci_high for k in names])
        i_lo = int(np.nanargmin(lo)) if np.isfinite(lo).any() else -1
        i_hi = int(np.nanargmax(hi)) if np.isfinite(hi).any() else -1
        return cls(per_network=dict(per_network), minimum=float(vals.min()), maximum=float(vals.max()),
                   argmin=names[int(np.argmin(vals))], argmax=names[int(np.argmax(vals))],
                   ci_low=float(lo[i_lo]) if i_lo >= 0 else float("nan"),
                   ci_low_network=names[i_lo] if i_lo >= 0 else "",
                   ci_high=float(hi[i_hi]) if i_hi >= 0 else float("nan"),
                   ci_high_network=names[i_hi] if i_hi >= 0 else "", undefined=undefined)

    def as_dict(self) -> dict[str, Any]:
        d = dataclasses.asdict(self)
        d["per_network"] = {k: dataclasses.asdict(v) for k, v in self.per_network.items()}
        return d


def _generator(seed: int, k: int) -> np.random.Generator:
    """Bootstrap stream of network k (position in the band): SeedSequence(seed, spawn_key=(k,))."""
    return np.random.default_rng(np.random.SeedSequence(_seed(seed), spawn_key=(k,)))


def _seed(seed: Any) -> int:
    if isinstance(seed, bool) or not isinstance(seed, int | np.integer) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    return int(seed)


def _resamples(resamples: Any) -> int:
    if isinstance(resamples, bool) or not isinstance(resamples, int | np.integer) or resamples < 1:
        raise ValueError("resamples must be a positive integer")
    return int(resamples)


def _bootstrap(arrays: Sequence[Array], fn: Callable[..., Array], *, rng: np.random.Generator, resamples: int,
               level: float, analytic_se: float | None, note: str = "") -> Estimate:
    """Point estimate fn(*arrays) and the percentile bootstrap over the common seed index (paired)."""
    if not 0.0 < level < 1.0:
        raise ValueError("level must be in (0, 1)")
    n = arrays[0].shape[0]
    point = float(fn(*arrays))
    if n < 2:
        nan = float("nan")
        return Estimate(point, nan, nan, nan, n, 0, note)
    idx = rng.integers(0, n, size=(resamples, n))
    boots = np.asarray(fn(*(a[idx] for a in arrays)), dtype=float)
    ok = np.isfinite(boots)
    dropped = int((~ok).sum())
    b = boots[ok]
    if b.size >= 2:
        se = analytic_se if analytic_se is not None else float(np.std(b, ddof=1))
        lo, hi = (float(v) for v in np.quantile(b, [(1.0 - level) / 2.0, 1.0 - (1.0 - level) / 2.0]))
    else:
        se, lo, hi = (analytic_se if analytic_se is not None else float("nan")), float("nan"), float("nan")
    if not math.isfinite(point):
        se, lo, hi = float("nan"), float("nan"), float("nan")
    return Estimate(point, se, lo, hi, n, dropped, note)


# --- the cell ----------------------------------------------------------------------------------------------


def _ro(x: Any) -> Array:
    a = np.array(x, dtype=float, copy=True)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class CellRuns:
    """Runs of one cell: values[outcome] has shape (seeds, networks), row s = seeds[s], column k =
    networks[k].

    network_digests: sha256 of each network (pairing check); state_digest: sha256 of the t = 0 state (None for
    hand-made cells); system_assets: sum of t = 0 total assets of all nodes, CHF mn (SAR epsilon); manifest:
    provenance (git, config, seeds, networks, data hashes). No per-bank value (G52).
    """

    seeds: tuple[int, ...]
    networks: tuple[str, ...]
    values: Mapping[str, Array]
    system_assets: float
    network_digests: Mapping[str, str] = field(default_factory=dict)
    state_digest: str | None = None
    manifest: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        seeds = tuple(_seed(s) for s in self.seeds)
        if not seeds or len(set(seeds)) != len(seeds):
            raise ValueError("seeds must be a non-empty list of distinct non-negative integers")
        nets = tuple(str(k) for k in self.networks)
        if not nets or len(set(nets)) != len(nets):
            raise ValueError("networks must be a non-empty list of distinct names")
        vals = {}
        for name, v in self.values.items():
            a = _ro(v)
            if a.shape != (len(seeds), len(nets)):
                raise ValueError(f"{name}: values must have shape (seeds, networks) = "
                                 f"({len(seeds)}, {len(nets)})")
            if np.isnan(a).any():
                raise ValueError(f"{name}: NaN outcome (a run is reported, never dropped)")
            vals[name] = a
        if not (math.isfinite(self.system_assets) and self.system_assets > 0):
            raise ValueError("system_assets must be finite and > 0")
        object.__setattr__(self, "seeds", seeds)
        object.__setattr__(self, "networks", nets)
        object.__setattr__(self, "values", vals)
        object.__setattr__(self, "network_digests", dict(self.network_digests))
        object.__setattr__(self, "manifest", dict(self.manifest))

    @property
    def n_seeds(self) -> int:
        return len(self.seeds)

    def column(self, outcome: str, network: str) -> Array:
        """Values of one outcome on one network, one per seed."""
        if outcome not in self.values:
            raise KeyError(f"outcome {outcome!r} not in the cell (have {sorted(self.values)})")
        return np.asarray(self.values[outcome][:, self.networks.index(network)])


def outcome_vector(result: RunResult) -> dict[str, float]:
    """Scalar outcome vector of one run (`RunResult.outcomes()`, spec 7) plus any_failure = 1[F_n > 0] and,
    with the PD-bias channel on, the spec 2.2.10 outcomes (`RunResult.pd_outcomes()`)."""
    out = dict(result.outcomes())
    out[ANY_FAILURE] = float(result.n_failed > 0)
    for key, value in result.pd_outcomes().items():
        if key in out:
            raise ValueError(f"PD-bias outcome {key!r} shadows an outcome")
        out[key] = value
    return out


def suppressed_outcomes(cell: CellRuns) -> dict[str, str]:
    """Outcomes of a cell that a committed table must suppress (G52, ADR-0054 pt 7): an aggregate whose count
    column has 0 < count < MIN_GROUP_BANKS in some run. Maps outcome -> reason."""
    out: dict[str, str] = {}
    for count, names in PD_SUPPRESSION_RULES:
        if count not in cell.values:
            continue
        c = cell.values[count]
        if np.any((c > 0) & (c < MIN_GROUP_BANKS)):
            for name in names:
                out[name] = (f"suppressed (G52: fewer than {MIN_GROUP_BANKS} banks behind it in some run, "
                             f"{count})")
    return out


def run_cell(config: ModelConfig, state: Any, networks: Mapping[str, Any], seeds: Sequence[int], *,
             shock_factory: Callable[[ModelConfig], ShockInput] = CreditShock.from_config,
             extra: Mapping[str, RunMetric] | None = None,
             data_hashes: Mapping[str, str] | None = None, irb: Any = None) -> CellRuns:
    """Run one cell: every seed over every network (`engine.run.run`), same config. One shock input per seed
    (`shock_factory(config)`); `extra` maps names to per-run metrics f(result, shock) (e.g. indices,
    `metrics.indices.index_metrics`), evaluated right after the run; `irb`: the IRB coverage the PD-bias
    channel needs (`credit.pdbias.IRBCoverage`). Returns the seeds x networks table."""
    if not networks:
        raise ValueError("the band needs at least one network")
    seeds = tuple(_seed(s) for s in seeds)
    extra = dict(extra or {})
    names = tuple(networks)
    rows: list[list[dict[str, float]]] = []
    digests: dict[str, str] = {}
    state_digest = None
    system_assets = float("nan")
    for seed in seeds:
        shock = shock_factory(config)
        row = []
        for name in names:
            r = run(config, state, networks[name], shock, seed, data_hashes=data_hashes, irb=irb)
            vec = outcome_vector(r)
            for key, fn in extra.items():
                if key in vec:
                    raise ValueError(f"extra metric {key!r} shadows an outcome")
                vec[key] = float(fn(r, shock))
            row.append(vec)
            digests.setdefault(name, r.manifest["inputs"]["network_sha256"])
            if digests[name] != r.manifest["inputs"]["network_sha256"]:
                raise ValueError(f"network {name!r} changed between seeds")
            state_digest = r.manifest["inputs"]["state_sha256"]
            system_assets = float(np.sum(r.initial_total_assets))
        rows.append(row)
    keys = list(rows[0][0])
    values = {k: np.array([[row[k] for row in rows[s]] for s in range(len(seeds))]) for k in keys}
    manifest = {"module": "financeos.metrics.outcomes.run_cell",
                "spec": "docs/01_SCIENCE_SPEC.md sections 7, 8.1; ADR-0041", "git": git_hash(),
                "config": dataclasses.asdict(config), "seeds": list(seeds),
                "networks": dict(digests), "state_sha256": state_digest, "extra": sorted(extra),
                "data": dict(data_hashes or {})}
    return CellRuns(seeds=seeds, networks=names, values=values, system_assets=system_assets,
                    network_digests=digests, state_digest=state_digest, manifest=manifest)


def check_paired(cell: CellRuns, reference: CellRuns) -> None:
    """Raise ValueError unless the two cells can be paired run by run (ADR-0041 pt 5): same seeds in the same
    order, same networks with the same digests, same t = 0 state digest."""
    if cell.seeds != reference.seeds:
        raise ValueError("cells are not paired: different seeds or seed order (common random numbers)")
    if cell.networks != reference.networks:
        raise ValueError("cells are not paired: different networks")
    for k in cell.networks:
        a, b = cell.network_digests.get(k), reference.network_digests.get(k)
        if a != b:
            raise ValueError(f"cells are not paired: network {k!r} differs (digest)")
    if cell.state_digest != reference.state_digest:
        raise ValueError("cells are not paired: different t = 0 states")
    if not math.isclose(cell.system_assets, reference.system_assets, rel_tol=1e-12):
        raise ValueError("cells are not paired: different system size")


def _finite(x: Array, outcome: str) -> Array:
    if not np.all(np.isfinite(x)):
        raise ValueError(f"{outcome}: non-finite values (use ttf_summary for TTF)")
    return x


def _band(cell: CellRuns, per_network: Callable[[int, str], Estimate]) -> BandEstimate:
    return BandEstimate.from_estimates({k: per_network(i, k) for i, k in enumerate(cell.networks)})


def estimate(cell: CellRuns, outcome: str, statistic: Statistic, *, resamples: int, seed: int,
             level: float = CONFIDENCE) -> BandEstimate:
    """Statistic of one outcome over seeds, per network, with Monte Carlo SE and bootstrap CI; band over
    networks."""
    resamples = _resamples(resamples)

    def one(i: int, k: str) -> Estimate:
        x = _finite(cell.column(outcome, k), outcome)
        se = mc_standard_error(x) if statistic.kind == "mean" else None
        return _bootstrap([x], statistic, rng=_generator(seed, i), resamples=resamples, level=level,
                          analytic_se=se)

    return _band(cell, one)


def contrast(cell: CellRuns, reference: CellRuns, outcome: str, statistic: Statistic, *, resamples: int,
             seed: int, level: float = CONFIDENCE) -> BandEstimate:
    """Paired contrast stat(cell) - stat(reference) per network (common random numbers; pairing checked).
    For the mean this is the mean of the per-run differences, SE = sd(differences) / sqrt(n)."""
    check_paired(cell, reference)
    resamples = _resamples(resamples)

    def one(i: int, k: str) -> Estimate:
        x = _finite(cell.column(outcome, k), outcome)
        y = _finite(reference.column(outcome, k), outcome)
        se = mc_standard_error(x - y) if statistic.kind == "mean" else None
        return _bootstrap([x, y], lambda a, b: statistic(a) - statistic(b), rng=_generator(seed, i),
                          resamples=resamples, level=level, analytic_se=se)

    return _band(cell, one)


def delta_l(cell: CellRuns, reference: CellRuns, *, resamples: int, seed: int,
            level: float = CONFIDENCE) -> BandEstimate:
    """DeltaL(x; x_ref) = E[L_sys(x)] - E[L_sys(x_ref)] (spec 8), paired by seed and network."""
    return contrast(cell, reference, "L_sys", MEAN, resamples=resamples, seed=seed, level=level)


def sar(cell: CellRuns, reference: CellRuns, *, resamples: int, seed: int, level: float = CONFIDENCE,
        outcome: str = "L_sys") -> BandEstimate:
    """SAR = DeltaL / E[L_sys(x_ref)] (ratio of means) per network, defined only if E[L_sys(x_ref)] >
    epsilon = SAR_EPS_RTOL x system assets (spec 8, ADR-0041 pt 6); undefined networks have value NaN and a
    note. Always report it with `delta_l` and the reference mean."""
    check_paired(cell, reference)
    resamples = _resamples(resamples)
    eps = SAR_EPS_RTOL * reference.system_assets

    def ratio(a: Array, b: Array) -> Array:
        ma, mb = np.mean(a, axis=-1), np.mean(b, axis=-1)
        safe = np.where(mb > eps, mb, 1.0)
        return np.asarray(np.where(mb > eps, (ma - mb) / safe, np.nan))

    def one(i: int, k: str) -> Estimate:
        x = _finite(cell.column(outcome, k), outcome)
        y = _finite(reference.column(outcome, k), outcome)
        note = "" if float(np.mean(y)) > eps else "undefined: reference mean <= epsilon (report DeltaL, Tail)"
        return _bootstrap([x, y], ratio, rng=_generator(seed, i), resamples=resamples, level=level,
                          analytic_se=None, note=note)

    return _band(cell, one)


def tail(cell: CellRuns, outcome: str = "L_sys", *, resamples: int, seed: int,
         levels: Sequence[float] = TAIL_LEVELS, level: float = CONFIDENCE) -> dict[str, BandEstimate]:
    """VaR_q and ES_q of one outcome over seeds, per network (spec 7 Tail, ADR-0041 pt 3)."""
    out = {}
    for q in levels:
        for st in (var(q), es(q)):
            out[st.name] = estimate(cell, outcome, st, resamples=resamples, seed=seed, level=level)
    return out


@dataclass(frozen=True)
class TTFSummary:
    """TTF (ADR-0041 pt 7): share of runs with a failure, and the mean TTF over runs with a failure (n =
    number of such runs; undefined without failures). inf is never averaged."""

    failure_share: BandEstimate
    ttf_given_failure: BandEstimate


def ttf_summary(cell: CellRuns, *, resamples: int, seed: int, level: float = CONFIDENCE) -> TTFSummary:
    share = estimate(cell, ANY_FAILURE, MEAN, resamples=resamples, seed=seed, level=level)
    resamples = _resamples(resamples)

    def cond_mean(a: Array) -> Array:
        fin = np.isfinite(a)
        cnt = fin.sum(axis=-1)
        tot = np.where(fin, a, 0.0).sum(axis=-1)
        return np.asarray(np.where(cnt > 0, tot / np.maximum(cnt, 1), np.nan))

    def one(i: int, k: str) -> Estimate:
        t = cell.column("TTF", k)
        if np.isnan(t).any() or np.any(t < 1):
            raise ValueError("TTF must be >= 1 or inf")
        fin = t[np.isfinite(t)]
        e = _bootstrap([t], cond_mean, rng=_generator(seed, i), resamples=resamples, level=level,
                       analytic_se=mc_standard_error(fin) if fin.size >= 2 else None,
                       note="" if fin.size else "undefined: no run with a failure")
        return dataclasses.replace(e, n=int(fin.size))

    return TTFSummary(failure_share=share, ttf_given_failure=_band(cell, one))


@dataclass(frozen=True)
class CellSummary:
    """Spec 7 vector of one cell (ADR-0041 pt 8): means, L_sys tail measures, TTF; every entry a band."""

    means: Mapping[str, BandEstimate]
    tails: Mapping[str, BandEstimate]
    ttf: TTFSummary
    resamples: int
    seed: int
    n_seeds: int
    networks: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {"means": {k: v.as_dict() for k, v in self.means.items()},
                "tails": {k: v.as_dict() for k, v in self.tails.items()},
                "ttf": {"failure_share": self.ttf.failure_share.as_dict(),
                        "ttf_given_failure": self.ttf.ttf_given_failure.as_dict()},
                "resamples": self.resamples, "seed": self.seed, "n_seeds": self.n_seeds,
                "networks": list(self.networks)}


def summarize_cell(cell: CellRuns, *, resamples: int, seed: int, outcomes: Sequence[str] = SPEC_OUTCOMES,
                   level: float = CONFIDENCE) -> CellSummary:
    """Means of `outcomes`, VaR/ES of L_sys at TAIL_LEVELS and the TTF summary, each per network with its
    band."""
    means = {o: estimate(cell, o, MEAN, resamples=resamples, seed=seed, level=level) for o in outcomes}
    return CellSummary(means=means, tails=tail(cell, "L_sys", resamples=resamples, seed=seed, level=level),
                       ttf=ttf_summary(cell, resamples=resamples, seed=seed, level=level),
                       resamples=_resamples(resamples), seed=_seed(seed), n_seeds=cell.n_seeds,
                       networks=cell.networks)
