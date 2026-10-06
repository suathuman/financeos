"""P2 inference rule (spec 01 section 9; ADR-0008, implemented by ADR-0043, test statistic amended by
ADR-0048 pt 1 and ADR-0049: single split).

The constants below are the pre-registered values (`docs/preregistration.md`, "Operational rule"); a test
checks that the two agree. `p2_decision` is the only function that decides P2.

Units: W and every gap in CHF mn (L_sys); p-values and shares are decimals.

Steps (per primary cell and network): seeds in two contiguous halves A, B; alpha*_A = largest minimiser of W
on A (relative ties count for the larger alpha); T = W(1) - W(alpha*_A) on B only; one-sided paired bootstrap
of the seed indices of half B with alpha*_A fixed, p = (1 + #{T* - T >= T}) / (B + 1). Holm across the primary
cells within each network (FWER 0.05). Supported iff for some cell the share of ensemble draws (`draw_*`) with
a rejection is >= 0.8; benchmarks are tested and reported, not counted. The cross-fitted gap of ADR-0043 (both
directions averaged) is computed and reported as a secondary statistic; it is never the decision (its
bootstrap was liberal on engine nulls, `g99_size_v1`, ADR-0047).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import numpy as np

from financeos.metrics.outcomes import CellRuns, check_paired, value_at_risk

PRIMARY_KAPPA = 0.0  # ADR-0008 pt 1: W = E[L_sys]
SECONDARY_KAPPAS = (0.5, 1.0)  # ADR-0008 pt 1: secondary, always reported, not a P2 decision
W_TAIL_LEVEL = 0.99  # Q_0.99 in W (spec 3)
MAX_PRIMARY_CELLS = 4  # ADR-0008 pt 2
FWER = 0.05  # ADR-0008 pt 4
SUPPORT_SHARE = 0.8  # ADR-0008 pt 5
P2_RESAMPLES = 9999  # ADR-0043 pt 5
TIE_RTOL = 1e-12  # ADR-0043 pt 3
DRAW_PREFIX = "draw_"  # ensemble draws in `network.reconstruct.band_networks` (ADR-0043 pt 7)
OUTCOME = "L_sys"


def welfare(losses: Any, kappa: float) -> np.ndarray:
    """W_kappa = mean + kappa x VaR_0.99 along the last axis (spec 3; VaR as in ADR-0041 pt 3)."""
    a = np.asarray(losses, dtype=float)
    w = np.mean(a, axis=-1)
    if kappa != 0.0:
        w = w + kappa * value_at_risk(a, W_TAIL_LEVEL)
    return np.asarray(w)


def _check_kappa(kappa: float) -> None:
    if kappa != PRIMARY_KAPPA and kappa not in SECONDARY_KAPPAS:
        raise ValueError(f"kappa {kappa} is not pre-registered (primary {PRIMARY_KAPPA}, secondary "
                         f"{SECONDARY_KAPPAS})")


def _check_losses(losses: Mapping[float, Any]) -> tuple[tuple[float, ...], np.ndarray]:
    alphas = tuple(sorted(float(a) for a in losses))
    if 1.0 not in alphas or alphas[0] >= 1.0:
        raise ValueError("P2 needs alpha = 1 and at least one alpha < 1")
    if any(not 0.0 <= a <= 1.0 for a in alphas):
        raise ValueError("alpha must be in [0, 1]")
    arr = np.array([np.asarray(losses[a], dtype=float) for a in alphas])
    if arr.ndim != 2 or not np.all(np.isfinite(arr)):
        raise ValueError("losses must be finite, one value per seed, the same seeds for every alpha")
    n = arr.shape[1]
    if n < 4 or n % 2:
        raise ValueError("the seed count must be even and >= 4 (two halves, ADR-0043 pt 2)")
    return alphas, arr


def halves(n: int) -> tuple[np.ndarray, np.ndarray]:
    """Seed positions of half A (first n / 2) and half B (rest), ADR-0043 pt 2."""
    if n < 4 or n % 2:
        raise ValueError("the seed count must be even and >= 4")
    return np.arange(n // 2), np.arange(n // 2, n)


def select_alpha(alphas: Sequence[float], w: Any) -> float:
    """Largest alpha minimising W; values within TIE_RTOL x max(1, max |W|) of the minimum are ties."""
    wv = np.asarray(w, dtype=float)
    tol = TIE_RTOL * max(1.0, float(np.max(np.abs(wv))))
    best = float(np.min(wv))
    return max(a for a, x in zip(alphas, wv, strict=True) if x - best <= tol)


@dataclass(frozen=True)
class CrossFit:
    """alpha_star_a: chosen on half A (evaluated on B); gap_b = W(1) - W(alpha_star_a) on B; symmetrically for
    alpha_star_b / gap_a; gap = (gap_a + gap_b) / 2 = T."""

    alpha_star_a: float
    alpha_star_b: float
    gap_a: float
    gap_b: float
    gap: float


def _gaps(arr: np.ndarray, alphas: Sequence[float], ia: np.ndarray, ib: np.ndarray, sel_a: int, sel_b: int,
          kappa: float, one: int) -> tuple[Any, Any]:
    """(gap_a, gap_b) for index arrays ia, ib (seed positions, possibly resampled: shape (..., n / 2))."""
    gap_b = welfare(arr[one][ib], kappa) - welfare(arr[sel_a][ib], kappa)
    gap_a = welfare(arr[one][ia], kappa) - welfare(arr[sel_b][ia], kappa)
    return gap_a, gap_b


def cross_fit(losses: Mapping[float, Any], kappa: float = PRIMARY_KAPPA) -> CrossFit:
    """Cross-fitted gap W(1) - W(alpha*) (ADR-0043 pts 2-4) for one cell on one network: a SECONDARY statistic
    since ADR-0048 pt 1 (reported, never the decision). losses[alpha] = L_sys per seed (CHF mn), paired by
    seed."""
    _check_kappa(kappa)
    alphas, arr = _check_losses(losses)
    ia, ib = halves(arr.shape[1])
    a_star = select_alpha(alphas, welfare(arr[:, ia], kappa))
    b_star = select_alpha(alphas, welfare(arr[:, ib], kappa))
    one = alphas.index(1.0)
    gap_a, gap_b = _gaps(arr, alphas, ia, ib, alphas.index(a_star), alphas.index(b_star), kappa, one)
    return CrossFit(alpha_star_a=a_star, alpha_star_b=b_star, gap_a=float(gap_a), gap_b=float(gap_b),
                    gap=float(0.5 * (gap_a + gap_b)))


@dataclass(frozen=True)
class SingleSplit:
    """The decision statistic (ADR-0048 pt 1): alpha_star = largest minimiser of W on half A; gap = T = W(1) -
    W(alpha_star) on half B (CHF mn). alpha_star = 1 gives gap exactly 0."""

    alpha_star: float
    gap: float


def single_split(losses: Mapping[float, Any], kappa: float = PRIMARY_KAPPA) -> SingleSplit:
    """Single-split gap (ADR-0048 pt 1, ADR-0049) for one cell on one network. losses[alpha] = L_sys per seed
    (CHF mn), paired by seed. Half A only chooses alpha*; half B only estimates the gap."""
    _check_kappa(kappa)
    alphas, arr = _check_losses(losses)
    ia, ib = halves(arr.shape[1])
    a_star = select_alpha(alphas, welfare(arr[:, ia], kappa))
    gap = welfare(arr[alphas.index(1.0)][ib], kappa) - welfare(arr[alphas.index(a_star)][ib], kappa)
    return SingleSplit(alpha_star=a_star, gap=float(gap))


@dataclass(frozen=True)
class P2Test:
    """One cell on one network: the single split and its one-sided bootstrap p-value (ADR-0048 pt 1);
    cross_fit is the ADR-0043 statistic, reported as secondary, never used for the decision."""

    split: SingleSplit
    p_value: float
    resamples: int
    cross_fit: CrossFit


def p2_test(losses: Mapping[float, Any], *, kappa: float, resamples: int, rng: np.random.Generator) -> P2Test:
    """One-sided paired bootstrap test of H0: W(1) - W(alpha*_A) <= 0 on half B, alpha*_A fixed (ADR-0049):
    `resamples` x (n / 2) seed indices drawn with replacement from half B (the same indices for alpha = 1 and
    alpha*_A), T* = W(1) - W(alpha*_A) on them, p = (1 + #{T* - T >= T}) / (B + 1)."""
    if isinstance(resamples, bool) or not isinstance(resamples, int) or resamples < 1:
        raise ValueError("resamples must be a positive integer")
    sp = single_split(losses, kappa)
    cf = cross_fit(losses, kappa)
    alphas, arr = _check_losses(losses)
    _, ib = halves(arr.shape[1])
    rb = ib[rng.integers(0, ib.size, size=(resamples, ib.size))]
    t_star = np.asarray(welfare(arr[alphas.index(1.0)][rb], kappa)
                        - welfare(arr[alphas.index(sp.alpha_star)][rb], kappa))
    t = sp.gap
    p = (1.0 + float(np.sum(t_star - t >= t))) / (resamples + 1.0)
    return P2Test(split=sp, p_value=p, resamples=resamples, cross_fit=cf)


def holm(p_values: Mapping[str, float], fwer: float = FWER) -> dict[str, bool]:
    """Holm step-down: sort p ascending (ties in the given order); reject the i-th while p_(j) <= fwer / (m
    - j + 1) for every j <= i (ADR-0043 pt 6)."""
    names = list(p_values)
    m = len(names)
    order = sorted(range(m), key=lambda i: (p_values[names[i]], i))
    out = {k: False for k in names}
    for j, i in enumerate(order):
        if p_values[names[i]] <= fwer / (m - j):
            out[names[i]] = True
        else:
            break
    return out


def check_seeds_disjoint(pilot_seeds: Iterable[int], seeds: Iterable[int]) -> None:
    """Raise if a confirmatory seed was a pilot seed (pre-registration: pilot seeds never reused)."""
    reused = sorted(set(int(s) for s in pilot_seeds) & set(int(s) for s in seeds))
    if reused:
        raise ValueError(f"pilot seeds reused in the confirmatory cells: {reused[:10]}")


def _check_alpha_labels(label: str, cells: Mapping[float, CellRuns]) -> None:
    """Cells built by `run_cell` carry their config: the alpha key must be the config's alpha, and the cells
    of one primary cell must differ in nothing else (a mislabelled alpha would invert the test)."""
    rest = []
    for a, c in cells.items():
        cfg = c.manifest.get("config")
        if cfg is None:
            continue  # hand-made cell without a config
        if float(cfg["adoption"]["alpha"]) != float(a):
            used = cfg["adoption"]["alpha"]
            raise ValueError(f"cell {label!r}: key alpha {a} but the runs used alpha {used}")
        rest.append({**cfg, "adoption": {**cfg["adoption"], "alpha": None}})
    if any(r != rest[0] for r in rest[1:]):
        raise ValueError(f"cell {label!r}: the runs differ in more than alpha")


@dataclass(frozen=True)
class P2Decision:
    """Result of the pre-registered P2 rule (ADR-0008, ADR-0043, ADR-0048 pt 1).

    tests[cell][network]: P2Test; rejected[network][cell]: Holm decision; share[cell]: share of ensemble draws
    with a rejection; supported: some cell with share >= SUPPORT_SHARE; draws / benchmarks: network names
    counted / reported only. primary: kappa == 0 (a secondary kappa is never a P2 decision).
    """

    kappa: float
    cells: tuple[str, ...]
    draws: tuple[str, ...]
    benchmarks: tuple[str, ...]
    tests: Mapping[str, Mapping[str, P2Test]]
    rejected: Mapping[str, Mapping[str, bool]]
    share: Mapping[str, float]
    supported: bool
    resamples: int
    seed: int

    @property
    def primary(self) -> bool:
        return self.kappa == PRIMARY_KAPPA

    @property
    def conforms_to_preregistration(self) -> bool:
        return self.primary and self.resamples == P2_RESAMPLES


def p2_decision(primary_cells: Mapping[str, Mapping[float, CellRuns]], *, pilot_seeds: Iterable[int],
                seed: int,
                kappa: float = PRIMARY_KAPPA, resamples: int = P2_RESAMPLES) -> P2Decision:
    """Apply the pre-registered P2 rule. primary_cells[label][alpha] = the cell's runs at that alpha (all
    paired)."""
    _check_kappa(kappa)
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer (recorded in the pre-registration)")
    labels = tuple(primary_cells)
    if not 1 <= len(labels) <= MAX_PRIMARY_CELLS:
        raise ValueError(f"1 to {MAX_PRIMARY_CELLS} primary cells (ADR-0008 pt 2), got {len(labels)}")
    first: CellRuns | None = None
    for lab in labels:
        cells = primary_cells[lab]
        if not cells:
            raise ValueError(f"primary cell {lab!r} has no runs")
        _check_alpha_labels(lab, cells)
        for c in cells.values():
            if first is None:
                first = c
            check_paired(c, first)
            if OUTCOME not in c.values:
                raise ValueError(f"cell {lab!r} has no {OUTCOME}")
    assert first is not None
    check_seeds_disjoint(pilot_seeds, first.seeds)
    networks = first.networks
    draws = tuple(k for k in networks if k.startswith(DRAW_PREFIX))
    if not draws:
        raise ValueError("the band has no ensemble draws: the P2 rule needs them (ADR-0008 pt 5)")
    benchmarks = tuple(k for k in networks if k not in draws)

    tests: dict[str, dict[str, P2Test]] = {}
    for ci, lab in enumerate(labels):
        tests[lab] = {}
        for k, net in enumerate(networks):
            losses = {a: cell.column(OUTCOME, net) for a, cell in primary_cells[lab].items()}
            rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(ci, k)))
            tests[lab][net] = p2_test(losses, kappa=kappa, resamples=resamples, rng=rng)
    rejected = {net: holm({lab: tests[lab][net].p_value for lab in labels}) for net in networks}
    counts = {lab: sum(rejected[d][lab] for d in draws) for lab in labels}
    share = {lab: counts[lab] / len(draws) for lab in labels}
    # exact rational comparison: 4 of 5 draws is exactly 80%
    supported = any(Fraction(counts[lab], len(draws)) >= Fraction(str(SUPPORT_SHARE)) for lab in labels)
    return P2Decision(kappa=kappa, cells=labels, draws=draws, benchmarks=benchmarks, tests=tests,
                      rejected=rejected, share=share, supported=supported, resamples=resamples, seed=seed)
