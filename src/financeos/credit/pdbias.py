"""PD-bias channel: reported vs true default probabilities, IRB capital, provisions (spec 01 section 2.2).

ADR-0052 (design), ADR-0053 (constants, coverage, readings, capital rows), ADR-0054 (implementation choices).
The channel never changes an approval or a credit loss of `credit.decisions` (spec 2.1): it adds what a bank
and its supervisor *believe* (the reported PD of the approved pool) and the capital, provisions and triggers
that follow from that belief.

Units: PDs, risk weights, coverage shares and ratios are decimals; books, EAD, RWA, equity changes and
provisions are CHF mn; the factor M, the model draw b and the level draw y are in standard-deviation units.

Error law (spec 2.2.1): bank i, segment s, technology (sigma_i, rho_i, provider g), model draw b_is of 2.1 and
the level draw y_is = sqrt(rho_i) Ybar_{g,s} + sqrt(1 - rho_i) Ytilde_{i,s} from its own generator
SeedSequence(seed, spawn_key=(2,)) (order Ytilde (nodes x segments), then Ybar (providers x segments), always
in full). w = sigma sqrt(1 - theta), s = sigma sqrt(theta), v = sqrt(1 + w^2), tau = 2.1 rank cut-off at tilt
s b; Delta_z = s (y - b z / v^2).

    PD^true = (1 / (2 a)) sum_z Phi2(-d / sqrt 2, k_z; -1 / (sqrt 2 v)),   k_z = (tau - s b z) / v
    PD^rep  = (1 / (2 a)) sum_z Phi2(-(d + Delta_z) / sqrt 2, k_z; -1 / (sqrt 2 v))   (x (1 - g_sys))

IRB risk weight (spec 2.2.3; BCBS 2005, Basel III final as applied in Switzerland, ADR-0053 pt 1):
RW_s(PD) = 12.5 c_sf K_s(max(PD, pd_floor)),
K = LGD [Phi((Phi^-1(PD) + sqrt(R) Phi^-1(q)) / sqrt(1 - R)) - PD] x MA; mortgages R = 0.15, MA = 1;
corporates R(PD) = 0.12 w + 0.24 (1 - w), w = (1 - e^(-50 PD)) / (1 - e^(-50)),
MA = (1 + (M - 2.5) bm) / (1 - 1.5 bm), bm = (0.11852 - 0.05478 ln PD)^2.

`capital_views` turns one run's credit realization into the reported and true RWA of every sample bank, the
capital response (rows) and the provision stocks (spec 2.2.4-2.2.6). Nothing here is calibrated: constants and
switches come from the config; null constants are refused where they are needed (ADR-0052 pt 16).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import special

from financeos.config.schema import ModelConfig
from financeos.credit.decisions import (
    SEGMENTS,
    TECH_SHARED,
    CreditParams,
    CreditRealization,
    SegmentParams,
    bvn_cdf,
    loss_rate,
    rank_cutoff,
)
from financeos.engine.state import SystemState

PD_STREAM = 2  # spawn key of the level-draw generator (spec 2.2.9; 2.1 = default_rng(seed), 5.5.1 = (1,))
_Z_TYPES = (1.0, -1.0)
_SQ2 = math.sqrt(2.0)
BOOK_FIELD = {"mortgage": "mortgages", "corporate": "corporate_loans"}
PROVISION_BASES = ("expected_loss", "incurred")


class PDBiasConfigError(ValueError):
    """The config or the data cannot drive the PD-bias channel (null constant needed by an IRB bank, a use
    without data, a floor without SA weights). The message names the gap (ADR-0052 pt 16)."""


# --- PDs (spec 2.2.2) ---------------------------------------------------------------------------------------


def _law(sigma: np.ndarray, theta: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    w = sigma * math.sqrt(1.0 - theta)
    return w, sigma * math.sqrt(theta), np.sqrt(1.0 + w * w)


def pool_pd(b: Any, y: Any, sigma: Any, *, theta: float, segment: SegmentParams,
            reported: bool) -> np.ndarray:
    """TTC PD of the approved pool (spec 2.2.2), elementwise in (b, y, sigma): true (reported=False; y unused)
    or the model's reported PD under its development-sample calibration (without the systematic shift).
    At theta = 0 both are computed from identical arguments, so they are equal bit for bit."""
    b, y, sigma = np.broadcast_arrays(np.asarray(b, dtype=float), np.asarray(y, dtype=float),
                                      np.asarray(sigma, dtype=float))
    w, s, v = _law(sigma, theta)
    tau = rank_cutoff(s * b, w, segment.approval_share)
    total = np.zeros(b.shape)
    for z in _Z_TYPES:
        k = (tau - s * b * z) / v
        d = segment.default_threshold
        dd = d + s * (y - b * z / (v * v)) if reported else d + np.zeros(b.shape)
        total = total + bvn_cdf(-dd / _SQ2, k, -1.0 / (_SQ2 * v))
    return np.asarray(0.5 * total / segment.approval_share)


def pit_default_rate(factor: float, b: Any, y: Any, sigma: Any, *, theta: float, beta_spread: float,
                     segment: SegmentParams, reported: bool) -> np.ndarray:
    """Point-in-time default share of the approved pool at factor M (spec 2.2.2): true = 2.1 loss rate / LGD;
    reported = the same with d replaced by d + Delta_z (the model uses the true loadings, [ASSUMPTION])."""
    b, y, sigma = np.broadcast_arrays(np.asarray(b, dtype=float), np.asarray(y, dtype=float),
                                      np.asarray(sigma, dtype=float))
    if not reported:  # the true law has one code path: the 2.1 loss rate (ADR-0052 pt 13)
        return np.asarray(loss_rate(factor, b, sigma, theta=theta, beta_spread=beta_spread, segment=segment)
                          / segment.lgd)
    w, s, v = _law(sigma, theta)
    tau = rank_cutoff(s * b, w, segment.approval_share)
    total = np.zeros(b.shape)
    for z in _Z_TYPES:
        beta = segment.macro_loading + beta_spread * z
        q = math.sqrt(2.0 - beta)
        dd = segment.default_threshold + s * (y - b * z / (v * v))
        total = total + bvn_cdf((math.sqrt(beta) * factor - dd) / q, (tau - s * b * z) / v, -1.0 / (q * v))
    return np.asarray(0.5 * total / segment.approval_share)


# --- IRB risk weight (spec 2.2.3) ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IRBParams:
    """IRB constants (ADR-0053 pt 1). All required here; a null config value is refused before (G120)."""

    confidence: float
    mortgage_correlation: float
    scaling_factor: float
    corporate_maturity: float
    pd_floor: float


def corporate_r(pd: Any) -> np.ndarray:
    """Basel II corporate asset correlation R(PD) (BCBS 2005; no SME adjustment, ADR-0038 pt 10)."""
    p = np.asarray(pd, dtype=float)
    w = (1.0 - np.exp(-50.0 * p)) / (1.0 - math.exp(-50.0))
    return np.asarray(0.12 * w + 0.24 * (1.0 - w))


def irb_capital(pd: Any, segment: str, lgd: float, irb: IRBParams) -> np.ndarray:
    """K_s(PD) per unit EAD (before 12.5 and the scaling factor), PD floored at irb.pd_floor (spec 2.2.3)."""
    p = np.maximum(np.asarray(pd, dtype=float), irb.pd_floor)
    if np.any(p <= 0) or np.any(p >= 1):
        raise ValueError("PD must be in (0, 1) after the floor")
    if segment == "mortgage":
        r = np.full(p.shape, irb.mortgage_correlation)
        ma = np.ones(p.shape)
    elif segment == "corporate":
        r = corporate_r(p)
        bm = (0.11852 - 0.05478 * np.log(p)) ** 2
        ma = (1.0 + (irb.corporate_maturity - 2.5) * bm) / (1.0 - 1.5 * bm)
    else:
        raise ValueError(f"unknown segment {segment!r}")
    g = float(special.ndtri(irb.confidence))
    cond = special.ndtr((special.ndtri(p) + np.sqrt(r) * g) / np.sqrt(1.0 - r))
    return np.asarray(lgd * (cond - p) * ma)


def risk_weight(pd: Any, segment: str, lgd: float, irb: IRBParams) -> np.ndarray:
    """RW_s(PD) = 12.5 c_sf K_s(max(PD, pd_floor)) (decimal; 1.0 = 100%)."""
    return np.asarray(12.5 * irb.scaling_factor * irb_capital(pd, segment, lgd, irb))


# --- draws (spec 2.2.9) -------------------------------------------------------------------------------------


def level_generator(seed: int) -> np.random.Generator:
    """The level-draw generator of a run: SeedSequence(seed, spawn_key=(2,)), independent of the 2.1 generator
    default_rng(seed) and of the AI-signal stream (1,) (ADR-0052 pt 3)."""
    return np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(PD_STREAM,)))


def level_draws(seed: int, n: int, providers: int) -> tuple[np.ndarray, np.ndarray]:
    """(Ytilde (n x segments), Ybar (providers x segments)), drawn in this order and always in full."""
    rng = level_generator(seed)
    ytilde = rng.standard_normal((n, len(SEGMENTS)))
    ybar = rng.standard_normal((providers, len(SEGMENTS)))
    return ytilde, ybar


# --- data ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class IRBCoverage:
    """Bank-table fields of the channel per node (spec 2.2.4, 2.2.6): labels (anonymous), IRB coverage
    share[i, s] (0 for standardised and rest nodes), rwa_irb[i] (CHF mn; NaN where unknown), provision basis
    per node (None for rest nodes). Built from `data.build` (ADR-0052 pt 9, ADR-0053 pt 2)."""

    labels: tuple[str, ...]
    share: np.ndarray
    rwa_irb: np.ndarray
    provision_basis: tuple[str | None, ...]

    def __post_init__(self) -> None:
        n = len(self.labels)
        sh = np.array(self.share, dtype=float, copy=True)
        rw = np.array(self.rwa_irb, dtype=float, copy=True)
        if sh.shape != (n, len(SEGMENTS)) or rw.shape != (n,) or len(self.provision_basis) != n:
            raise ValueError("coverage arrays need one row per node")
        if not np.all(np.isfinite(sh)) or np.any(sh < 0) or np.any(sh > 1):
            raise ValueError("IRB coverage shares must be in [0, 1]")
        if any(p is not None and p not in PROVISION_BASES for p in self.provision_basis):
            raise ValueError(f"provision basis must be one of {PROVISION_BASES}")
        sh.setflags(write=False)
        rw.setflags(write=False)
        object.__setattr__(self, "share", sh)
        object.__setattr__(self, "rwa_irb", rw)
        object.__setattr__(self, "labels", tuple(str(x) for x in self.labels))
        object.__setattr__(self, "provision_basis", tuple(self.provision_basis))

    @classmethod
    def from_table(cls, table: pd.DataFrame) -> IRBCoverage:
        """From the bank table (rows in node order); NaN shares (rest nodes) -> 0 (no capital use)."""
        share = np.column_stack([np.nan_to_num(table[f"irb_share_{s}"].to_numpy(dtype=float), nan=0.0)
                                 for s in SEGMENTS])
        basis = tuple(None if (p is None or (isinstance(p, float) and math.isnan(p))) else str(p)
                      for p in table["provision_basis"])
        return cls(labels=tuple(table["label_public"]), share=share,
                   rwa_irb=table["rwa_irb"].to_numpy(dtype=float), provision_basis=basis)

    @classmethod
    def standardised(cls, state: SystemState) -> IRBCoverage:
        """Every node on the standardised approach, incurred provisions (test and what-if helper)."""
        return cls(labels=state.labels, share=np.zeros((state.n, len(SEGMENTS))),
                   rwa_irb=np.full(state.n, np.nan),
                   provision_basis=tuple("incurred" if b else None for b in state.is_bank))

    def check_state(self, state: SystemState) -> None:
        if self.labels != state.labels:
            raise PDBiasConfigError("IRB coverage labels do not match the state's nodes (same bank table?)")


# --- parameters ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PDBiasParams:
    """Everything the channel reads from one config (spec 2.2, ADR-0052 pt 16). irb is None when a constant is
    null (then no bank may have IRB coverage); f_e = solvency threshold f_E (decimal)."""

    capital: bool
    provisions: bool
    anchor: str
    trigger_view: str
    capital_response: str
    partial_ratio: float
    level_link: str
    irb_source: str
    systematic_shift: float
    output_floor: float | None
    mortgage_floor: float | None
    sa_risk_weight: tuple[float | None, float | None]
    irb: IRBParams | None
    f_e: float

    @classmethod
    def from_config(cls, config: ModelConfig, f_e: float) -> PDBiasParams:
        pb = config.pd_bias
        if pb.uses.limits:
            raise PDBiasConfigError("pd_bias.uses.limits is on: undrawn commitments are not in the bank "
                                    "table and the conversion factor and line-cut rule have no source "
                                    "(G122); switch it off")
        k = pb.irb
        irb = None
        if k.scaling_factor is not None and k.corporate_maturity is not None and k.pd_floor is not None:
            irb = IRBParams(confidence=k.confidence, mortgage_correlation=k.mortgage_correlation,
                            scaling_factor=k.scaling_factor, corporate_maturity=k.corporate_maturity,
                            pd_floor=k.pd_floor)
        floors = pb.output_floor is not None or pb.mortgage_floor is not None
        sa = (pb.sa_risk_weight.mortgage, pb.sa_risk_weight.corporate)
        if pb.uses.capital and pb.anchor == "reference_data" and floors:
            need = [s for s, w in zip(SEGMENTS, sa, strict=True) if w is None
                    and (pb.output_floor is not None or s == "mortgage")]
            if need:
                raise PDBiasConfigError(f"pd_bias floors with anchor reference_data need sa_risk_weight "
                                        f"{need}: SA-BIZ weights not read yet (G127); set the floors to null "
                                        "(labelled row) or give the weights")
        return cls(capital=pb.uses.capital, provisions=pb.uses.provisions, anchor=pb.anchor,
                   trigger_view=pb.trigger_view, capital_response=pb.capital_response,
                   partial_ratio=pb.partial_ratio, level_link=pb.level_link, irb_source=pb.irb_source,
                   systematic_shift=pb.systematic_shift, output_floor=pb.output_floor,
                   mortgage_floor=pb.mortgage_floor, sa_risk_weight=sa, irb=irb, f_e=f_e)

    @property
    def main_view(self) -> bool:
        """The main specification's trigger state: reported data, reported trigger, no capital response (the
        engine then leaves the t = 0 state untouched, ADR-0052 pt 7)."""
        return (self.anchor == "reported_data" and self.trigger_view == "reported"
                and self.capital_response == "none")


# --- capital views (spec 2.2.4-2.2.6) -----------------------------------------------------------------------


def _ro(x: Any, dtype: Any = float) -> np.ndarray:
    a = np.array(x, dtype=dtype, copy=True)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class CapitalViews:
    """One run's PD-bias quantities per node (rest nodes: NaN PDs, zero EAD / gap / change). level[i, s]: y;
    pd_true, pd_rep[i, s]: TTC PDs (pd_rep after the systematic shift); pd_ref[i, s]: reference PD at b = y =
    0 (NaN unless anchor reference_data); coverage[i, s]: c; ead[i, s] = c x t = 0 book; rwa_rep, rwa_true[i]:
    reported and true RWA (NaN for rest nodes); gap = rwa_true - rwa_rep; equity_change[i]: capital-response
    change of t = 0 equity (0 with `none`); provision_rep / provision_true[i]: provision stocks at M = 0 for
    expected-loss banks (0 otherwise; NaN when the use is off); adopter[i]; gap_bound[i]: the lower bound of
    the IRB gap (true IRB RWA >= 0) bound in this run."""

    level: np.ndarray
    pd_true: np.ndarray
    pd_rep: np.ndarray
    pd_ref: np.ndarray
    coverage: np.ndarray
    ead: np.ndarray
    rwa_rep: np.ndarray
    rwa_true: np.ndarray
    gap: np.ndarray
    equity_change: np.ndarray
    provision_rep: np.ndarray
    provision_true: np.ndarray
    adopter: np.ndarray
    gap_bound: np.ndarray

    @property
    def irb_bank(self) -> np.ndarray:
        """Sample banks with positive IRB coverage in some segment (the banks whose RWA the channel moves)."""
        return np.asarray(self.coverage.sum(axis=1) > 0)


def _floored(rw: np.ndarray, floor: float | None, sa: float | None) -> np.ndarray:
    if floor is None:
        return rw
    assert sa is not None
    return np.maximum(rw, floor * sa)


def capital_views(params: PDBiasParams, credit: CreditParams, realization: CreditRealization,
                  state: SystemState, coverage: IRBCoverage, seed: int) -> CapitalViews:
    """Reported and true RWA, capital response and provisions of every sample bank (spec 2.2.4-2.2.6).

    state: the run's t = 0 state (books, RWA, book equity); realization: the 2.1 draws of the run (technology,
    providers, b); seed: the run seed (level-draw stream). Raises PDBiasConfigError when a needed constant is
    null."""
    coverage.check_state(state)
    n, ns = state.n, len(SEGMENTS)
    bank = np.asarray(state.is_bank, dtype=bool)
    adopt = np.array([t == TECH_SHARED for t in realization.technology])
    ytilde, ybar = level_draws(seed, n, credit.providers)  # always in full (ADR-0052 pt 3)
    sr, sq = math.sqrt(credit.rho_A), math.sqrt(1.0 - credit.rho_A)
    prov = np.maximum(np.asarray(realization.provider), 0)
    b = np.asarray(realization.model_draw, dtype=float)
    if params.level_link == "independent":
        y = np.where(adopt[:, None], sr * ybar[prov] + sq * ytilde, ytilde)
    elif params.level_link == "same":
        y = b.copy()
    else:  # opposite
        y = -b
    y = np.where(bank[:, None], y, np.nan)
    sigma = np.where(adopt, credit.sigma_A, credit.sigma_H)

    if params.irb_source == "data":
        c = np.where(bank[:, None], coverage.share, 0.0)
    elif params.irb_source == "none":
        c = np.zeros((n, ns))
    else:  # all: every sample bank fully on IRB (what-if row)
        c = np.where(bank[:, None], 1.0, 0.0)
    if not params.capital:
        c = np.zeros((n, ns))
    books = np.column_stack([np.maximum(np.asarray(getattr(state, BOOK_FIELD[s]), dtype=float), 0.0)
                             for s in SEGMENTS])
    ead = c * books

    keep = 1.0 - params.systematic_shift
    pd_true = np.full((n, ns), np.nan)
    pd_rep = np.full((n, ns), np.nan)
    pd_ref = np.full((n, ns), np.nan)
    idx = np.flatnonzero(bank)
    reference = params.anchor == "reference_data"
    for j, name in enumerate(SEGMENTS):
        seg = credit.segment(name)
        if idx.size == 0:
            continue
        bj, yj, sj = b[idx, j], y[idx, j], sigma[idx]
        pd_true[idx, j] = pool_pd(bj, yj, sj, theta=credit.theta, segment=seg, reported=False)
        pd_rep[idx, j] = keep * pool_pd(bj, yj, sj, theta=credit.theta, segment=seg, reported=True)
        if reference:
            zero = np.zeros(idx.size)
            pd_ref[idx, j] = keep * pool_pd(zero, zero, sj, theta=credit.theta, segment=seg, reported=True)

    rwa = np.asarray(state.rwa, dtype=float)
    gap_true = np.zeros(n)
    gap_rep = np.zeros(n)
    if np.any(c > 0):
        if params.irb is None:
            raise PDBiasConfigError("pd_bias.irb scaling_factor / corporate_maturity / pd_floor are null "
                                    "but a bank has IRB coverage (G120); give the constants or set "
                                    "irb_source none")
        for j, name in enumerate(SEGMENTS):
            on = idx[c[idx, j] > 0]
            if on.size == 0:
                continue
            lgd = credit.segment(name).lgd
            rw_t = risk_weight(pd_true[on, j], name, lgd, params.irb)
            rw_r = risk_weight(pd_rep[on, j], name, lgd, params.irb)
            if reference:
                rw_0 = risk_weight(pd_ref[on, j], name, lgd, params.irb)
                mf = params.mortgage_floor if name == "mortgage" else None
                sa = params.sa_risk_weight[j]
                gap_true[on] += ead[on, j] * (rw_t - rw_0)
                gap_rep[on] += ead[on, j] * (_floored(rw_r, mf, sa) - _floored(rw_0, mf, sa))
            else:
                gap_true[on] += ead[on, j] * (rw_t - rw_r)
    # Risk weights are >= 0, so neither view's IRB RWA can fall below zero: each gap is bounded below by minus
    # the IRB part of the reported RWA (rwa_irb from the data; all of it under irb_source `all`). The bound
    # binds only in the far tail of the level draw (ADR-0054 pt 5, G128); exact no-op when a gap is 0.
    irb_part = rwa if params.irb_source == "all" else coverage.rwa_irb
    lo = np.where(np.isnan(irb_part), -np.inf, -np.nan_to_num(irb_part, nan=0.0))
    bound_hit = bank & ((gap_true < lo) | (gap_rep < lo))
    gap_true = np.maximum(gap_true, lo)
    gap_rep = np.maximum(gap_rep, lo)
    if reference:
        rwa_rep = rwa + gap_rep
        if params.output_floor is not None and np.any(c > 0):
            sa_rw = np.array([w if w is not None else np.nan for w in params.sa_risk_weight])
            rwa_sa = rwa - np.nan_to_num(coverage.rwa_irb, nan=0.0) + ead @ np.nan_to_num(sa_rw, nan=0.0)
            rwa_rep = np.where(c.sum(axis=1) > 0, np.maximum(rwa_rep, params.output_floor * rwa_sa), rwa_rep)
        rwa_true = rwa + gap_true
    else:
        rwa_rep = rwa.copy()  # the data, unchanged (ADR-0052 pt 6)
        rwa_true = rwa + gap_true
    rwa_rep = np.where(bank, rwa_rep, np.nan)
    rwa_true = np.where(bank, rwa_true, np.nan)

    equity_change = np.zeros(n)
    if params.capital_response != "none":
        k = 1.0 if params.capital_response == "constant_ratio" else params.partial_ratio
        e0 = state.book_equity
        ratio = np.where(bank, (rwa_rep - rwa) / np.where(bank, rwa, 1.0), 0.0)
        equity_change = np.where(bank, k * e0 * ratio, 0.0)  # additive: zero change -> E exactly (pt 13c)

    prov_rep = np.full(n, np.nan)
    prov_true = np.full(n, np.nan)
    if params.provisions:
        prov_rep, prov_true = np.zeros(n), np.zeros(n)
        el = np.array([p == "expected_loss" for p in coverage.provision_basis]) & bank
        for j, name in enumerate(SEGMENTS):
            on = np.flatnonzero(el)
            if on.size == 0:
                continue
            seg = credit.segment(name)
            th, bs = credit.theta, credit.beta_spread
            dr_t = pit_default_rate(0.0, b[on, j], y[on, j], sigma[on], theta=th, beta_spread=bs, segment=seg,
                                    reported=False)
            dr_r = keep * pit_default_rate(0.0, b[on, j], y[on, j], sigma[on], theta=th, beta_spread=bs,
                                           segment=seg, reported=True)
            prov_true[on] += seg.lgd * books[on, j] * dr_t
            prov_rep[on] += seg.lgd * books[on, j] * dr_r

    return CapitalViews(level=_ro(y), pd_true=_ro(pd_true), pd_rep=_ro(pd_rep), pd_ref=_ro(pd_ref),
                        coverage=_ro(c), ead=_ro(ead), rwa_rep=_ro(rwa_rep), rwa_true=_ro(rwa_true),
                        gap=_ro(np.where(bank, rwa_true - rwa_rep, 0.0)), equity_change=_ro(equity_change),
                        provision_rep=_ro(prov_rep), provision_true=_ro(prov_true), adopter=_ro(adopt, bool),
                        gap_bound=_ro(bound_hit, bool))
