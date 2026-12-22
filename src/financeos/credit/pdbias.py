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
    """Bank-table fields of the channel per node (spec 2.2.4, 2.2.5, 2.2.5a, 2.2.6): labels (anonymous), IRB
    coverage share[i, s] (0 for standardised and rest nodes), rwa_irb[i] (CHF mn; NaN where unknown),
    provision basis per node (None for rest nodes); book anchors (ADR-0060 pt 1; NaN where not disclosed):
    prefloor[i, s] = pre-floor IRB RWA of the book, sa_book[i, s] = its SA-BIZ recalculation (CHF mn),
    rwa_pre_of[i] = RWA before the output floor, rwa_sa_total[i] = the output-floor base,
    output_floor_applied[i] (decimal); requirement[i] = disclosed going-concern requirement (decimal of RWA),
    requirement_lower_bound[i]; capital_offset[i] = disclosed regulatory capital - book equity (CHF mn, any
    sign; NaN where not disclosed), the numerator offset of the requirement view (ADR-0084);
    corporate_floor_adj[i] = sectoral-floor adjustment on the corporate book (CHF mn, ADR-0085). Built from
    `data.build` (ADR-0052 pt 9, ADR-0053 pt 2, ADR-0060)."""

    labels: tuple[str, ...]
    share: np.ndarray
    rwa_irb: np.ndarray
    provision_basis: tuple[str | None, ...]
    prefloor: np.ndarray | None = None
    sa_book: np.ndarray | None = None
    rwa_pre_of: np.ndarray | None = None
    rwa_sa_total: np.ndarray | None = None
    output_floor_applied: np.ndarray | None = None
    requirement: np.ndarray | None = None
    requirement_lower_bound: np.ndarray | None = None
    capital_offset: np.ndarray | None = None
    corporate_floor_adj: np.ndarray | None = None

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
        for name, shape in (("prefloor", (n, len(SEGMENTS))), ("sa_book", (n, len(SEGMENTS))),
                            ("rwa_pre_of", (n,)), ("rwa_sa_total", (n,)), ("output_floor_applied", (n,)),
                            ("requirement", (n,)), ("corporate_floor_adj", (n,))):
            v = getattr(self, name)
            a = np.full(shape, np.nan) if v is None else np.array(v, dtype=float, copy=True)
            if a.shape != shape:
                raise ValueError(f"{name} needs shape {shape}")
            if np.any(a[np.isfinite(a)] < 0):
                raise ValueError(f"{name} must be >= 0")
            a.setflags(write=False)
            object.__setattr__(self, name, a)
        off = (np.full(n, np.nan) if self.capital_offset is None
               else np.array(self.capital_offset, float, copy=True))
        if off.shape != (n,):
            raise ValueError("capital_offset needs one value per node")
        off.setflags(write=False)
        object.__setattr__(self, "capital_offset", off)
        lb = self.requirement_lower_bound
        b = np.zeros(n, bool) if lb is None else np.array(lb, dtype=bool, copy=True)
        if b.shape != (n,):
            raise ValueError("requirement_lower_bound needs one value per node")
        b.setflags(write=False)
        object.__setattr__(self, "requirement_lower_bound", b)

    @classmethod
    def from_table(cls, table: pd.DataFrame) -> IRBCoverage:
        """From the bank table (rows in node order); NaN shares (rest nodes) -> 0 (no capital use); floor and
        requirement columns NaN where missing (or absent from an older table)."""
        share = np.column_stack([np.nan_to_num(table[f"irb_share_{s}"].to_numpy(dtype=float), nan=0.0)
                                 for s in SEGMENTS])
        basis = tuple(None if (p is None or (isinstance(p, float) and math.isnan(p))) else str(p)
                      for p in table["provision_basis"])

        def col(name: str) -> np.ndarray:
            return (table[name].to_numpy(dtype=float) if name in table
                    else np.full(len(table), np.nan))

        lb = (table["capital_requirement_lower_bound"].fillna(False).to_numpy(dtype=bool)
              if "capital_requirement_lower_bound" in table else None)
        return cls(labels=tuple(table["label_public"]), share=share,
                   rwa_irb=table["rwa_irb"].to_numpy(dtype=float), provision_basis=basis,
                   prefloor=np.column_stack([col(f"rwa_irb_{s}_prefloor") for s in SEGMENTS]),
                   sa_book=np.column_stack([col(f"rwa_sa_{s}") for s in SEGMENTS]),
                   rwa_pre_of=col("rwa_pre_output_floor"), rwa_sa_total=col("rwa_sa_total"),
                   output_floor_applied=col("output_floor_applied"), requirement=col("capital_requirement"),
                   requirement_lower_bound=lb, capital_offset=col("regulatory_capital") - col("equity"),
                   corporate_floor_adj=col("corporate_floor_adj"))

    @classmethod
    def standardised(cls, state: SystemState) -> IRBCoverage:
        """Every node on the standardised approach, incurred provisions (test and what-if helper)."""
        return cls(labels=state.labels, share=np.zeros((state.n, len(SEGMENTS))),
                   rwa_irb=np.full(state.n, np.nan),
                   provision_basis=tuple("incurred" if b else None for b in state.is_bank))

    @property
    def has_book(self) -> np.ndarray:
        """Nodes with both book anchors of both segments (pre-floor IRB RWA and SA equivalent)."""
        assert self.prefloor is not None and self.sa_book is not None
        return np.asarray(np.isfinite(self.prefloor).all(axis=1) & np.isfinite(self.sa_book).all(axis=1))

    def check_state(self, state: SystemState) -> None:
        if self.labels != state.labels:
            raise PDBiasConfigError("IRB coverage labels do not match the state's nodes (same bank table?)")


# --- parameters ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PDBiasParams:
    """Everything the channel reads from one config (spec 2.2, ADR-0052 pt 16, ADR-0060). irb is None when a
    constant is null (then no bank may have IRB coverage); f_e = solvency threshold f_E (decimal);
    output_floor: `bank` (each bank's applied value, else output_floor_default), a number, or None (off);
    mortgage_floor: f_m or None (off); requirement_view: `total_requirement` (r_i from the data) or `minimum`
    (r_i = f_E); requirement_numerator: `regulatory_capital` (book net worth + the disclosed capital offset,
    ADR-0084) or `book_equity` (net worth, the `pd_pilot_v2` definition); corporate_floor: `none` (main) or
    `data` (the corporate book floored at its disclosed post-floor RWA, ADR-0085)."""

    capital: bool
    provisions: bool
    anchor: str
    trigger_view: str
    capital_response: str
    partial_ratio: float
    level_link: str
    irb_source: str
    systematic_shift: float
    output_floor: float | str | None
    output_floor_default: float
    mortgage_floor: float | None
    requirement_view: str
    requirement_numerator: str
    corporate_floor: str
    irb: IRBParams | None
    f_e: float
    addon_per_hhi: float = 0.0  # concentration add-on c (ADR-0098): addon_i = c x PC for adopters, decimal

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
        return cls(capital=pb.uses.capital, provisions=pb.uses.provisions, anchor=pb.anchor,
                   trigger_view=pb.trigger_view, capital_response=pb.capital_response,
                   partial_ratio=pb.partial_ratio, level_link=pb.level_link, irb_source=pb.irb_source,
                   systematic_shift=pb.systematic_shift, output_floor=pb.output_floor,
                   output_floor_default=pb.output_floor_default, mortgage_floor=pb.mortgage_floor,
                   requirement_view=pb.requirement_view, requirement_numerator=pb.requirement_numerator,
                   corporate_floor=pb.corporate_floor,
                   irb=irb, f_e=f_e, addon_per_hhi=addon_per_hhi(config))

    def output_floor_of(self, coverage: IRBCoverage) -> np.ndarray:
        """f_OF per node (NaN = no output floor): ADR-0060 pt 6."""
        assert coverage.output_floor_applied is not None and coverage.rwa_sa_total is not None
        n = len(coverage.labels)
        if self.output_floor is None:
            f = np.full(n, np.nan)
        elif self.output_floor == "bank":
            f = np.where(np.isfinite(coverage.output_floor_applied), coverage.output_floor_applied,
                         self.output_floor_default)
        else:
            f = np.full(n, float(self.output_floor))
        return np.where(np.isfinite(coverage.rwa_sa_total), f, np.nan)

    def requirement_of(self, coverage: IRBCoverage, bank: np.ndarray) -> np.ndarray:
        """r_i per node (NaN = missing, rest nodes): ADR-0058 pt 1, ADR-0060 pt 7."""
        assert coverage.requirement is not None
        if self.requirement_view == "minimum":
            return np.where(bank, self.f_e, np.nan)
        return np.where(bank, coverage.requirement, np.nan)

    def requirement_offset_of(self, coverage: IRBCoverage, bank: np.ndarray) -> np.ndarray:
        """Numerator offset of the requirement view per node (ADR-0084): the disclosed capital offset for
        banks with one under `regulatory_capital`, else 0 (book equity)."""
        assert coverage.capital_offset is not None
        if self.requirement_numerator == "book_equity":
            return np.zeros(len(bank))
        return np.where(bank & np.isfinite(coverage.capital_offset), coverage.capital_offset, 0.0)

    @property
    def main_view(self) -> bool:
        """The main specification's trigger state: reported data, reported trigger, no capital response (the
        engine then leaves the t = 0 state untouched, ADR-0052 pt 7)."""
        return (self.anchor == "reported_data" and self.trigger_view == "reported"
                and self.capital_response == "none")


def addon_per_hhi(config: ModelConfig) -> float:
    """c of a `concentration_addon` policy (ADR-0098), else 0. Refused unless the channel and the `capital`
    use are on: the add-on lives in the capital views (pt 6)."""
    from financeos.config.schema import ConcentrationAddon

    pol = config.policy
    if not isinstance(pol, ConcentrationAddon):
        return 0.0
    if not (config.channels.pd_bias and config.pd_bias.uses.capital):
        raise PDBiasConfigError("concentration_addon needs channels.pd_bias and pd_bias.uses.capital on "
                                "(ADR-0098 pt 6)")
    return float(pol.cet1_addon_per_hhi)


def provider_hhi(total_assets: np.ndarray, bank: np.ndarray, provider: np.ndarray, providers: int) -> float:
    """PC of one assignment (spec 8.2, ADR-0042 pt 2): HHI over the sample banks' t = 0 asset shares with each
    provider's adopters pooled and each in-house bank (provider -1) its own source. Same value as
    `metrics.indices.provider_concentration` (tested), kept here to avoid an import cycle."""
    w = np.asarray(total_assets, dtype=float)[bank]
    g = np.asarray(provider, dtype=int)[bank]
    s = w / w.sum()
    pooled = np.array([s[g == k].sum() for k in range(providers)])
    return float(np.sum(pooled**2) + np.sum(s[g == -1] ** 2))


# --- capital views (spec 2.2.4-2.2.6) -----------------------------------------------------------------------


def _ro(x: Any, dtype: Any = float) -> np.ndarray:
    a = np.array(x, dtype=dtype, copy=True)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class CapitalViews:
    """One run's PD-bias quantities per node (rest nodes: NaN PDs, zero EAD / gap / change). level[i, s]: y;
    pd_true, pd_rep[i, s]: TTC PDs (pd_rep after the systematic shift); pd_ref[i, s]: reference PD at b = y =
    0 (NaN unless anchor reference_data); coverage[i, s]: c; ead[i, s] = c x t = 0 book; book_change_rep /
    book_change_true[i, s]: D^v_s, the IRB RWA change of book s against the data in view v (CHF mn, ADR-0060
    pt 3); rwa_rep, rwa_true[i]: regulatory reported and true RWA (floors in both views, ADR-0057; NaN for
    rest nodes); rwa_rep_econ, rwa_true_econ[i]: the economic (unfloored) measure of `pd_pilot_v1` (ADR-0057
    pt 4); gap = rwa_true - rwa_rep, gap_econ likewise; requirement[i]: r_i (NaN where missing, ADR-0058);
    requirement_offset[i]: numerator offset of the requirement view (CHF mn, ADR-0084);
    equity_change[i]: capital-response change of t = 0 equity (0 with `none`), including k x addon x RWA^rep
    under a concentration add-on; addon[i]: the add-on (decimal of RWA, c x PC for adopters, 0 in-house and
    for rest nodes; ADR-0098); provision_rep /
    provision_true[i]: provision stocks at M = 0 for expected-loss banks (0 otherwise; NaN when the use is
    off); adopter[i]; gap_bound[i] / gap_bound_econ[i]: the non-negativity bound of IRB RWA bound in this run
    (book level / total level)."""

    level: np.ndarray
    pd_true: np.ndarray
    pd_rep: np.ndarray
    pd_ref: np.ndarray
    coverage: np.ndarray
    ead: np.ndarray
    book_change_rep: np.ndarray
    book_change_true: np.ndarray
    rwa_rep: np.ndarray
    rwa_true: np.ndarray
    rwa_rep_econ: np.ndarray
    rwa_true_econ: np.ndarray
    gap: np.ndarray
    gap_econ: np.ndarray
    requirement: np.ndarray
    requirement_offset: np.ndarray
    equity_change: np.ndarray
    provision_rep: np.ndarray
    provision_true: np.ndarray
    adopter: np.ndarray
    gap_bound: np.ndarray
    gap_bound_econ: np.ndarray
    addon: np.ndarray

    @property
    def irb_bank(self) -> np.ndarray:
        """Sample banks with positive IRB coverage in some segment (the banks whose RWA the channel moves)."""
        return np.asarray(self.coverage.sum(axis=1) > 0)


def floored_rwa(rwa: np.ndarray, change: np.ndarray, *, has_book: np.ndarray, prefloor: np.ndarray,
                sa_book: np.ndarray, rwa_pre_of: np.ndarray, rwa_sa_total: np.ndarray, f_of: np.ndarray,
                mortgage_floor: float | None, lo_total: np.ndarray,
                corporate_floor_adj: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Regulatory RWA (ADR-0060 pt 3) for book changes `change`[i, s] against the data, and the bound flags.

    Banks with book anchors: B_m(D) = max(max(P_m + D, 0), f_m S_m), B_c(D) = max(P_c + D, 0) (with
    `corporate_floor_adj` a_c: max(max(P_c + D, 0), P_c + a_c), the ADR-0085 row), X(D) = X_0 +
    sum_s [B_s(D_s) - B_s(0)] (X_0 = KM1 4a, rwa where missing), F(D) = max(X(D), f_OF A); RWA = rwa + F(D) -
    F(0). Other banks: D = sum_s D_s bounded below by lo_total; with an output floor F(D) = max(rwa + D, f_OF
    A), else RWA = rwa + D (the economic value, bit for bit). Changes of 0 return rwa exactly."""
    n = rwa.shape[0]
    out = np.array(rwa, dtype=float, copy=True)
    hit = np.zeros(n, bool)
    of_on = np.isfinite(f_of)
    jm, jc = SEGMENTS.index("mortgage"), SEGMENTS.index("corporate")
    hb = np.flatnonzero(has_book)
    if hb.size:
        p, sa, d = prefloor[hb], sa_book[hb], change[hb]
        raw = p + d
        hit[hb] = np.any(raw < 0, axis=1)
        floor_m = (mortgage_floor * sa[:, jm]) if mortgage_floor is not None else np.zeros(hb.size)

        def book_m(x: np.ndarray) -> np.ndarray:
            v = np.maximum(x, 0.0)
            return np.maximum(v, floor_m) if mortgage_floor is not None else v

        dm = book_m(raw[:, jm]) - book_m(p[:, jm])
        # the corporate floor binds at the data only where it adjusted the book (a_c > 0); a_c = 0 or not
        # identified: its level is unknown and at most P_c, so no corporate floor (ADR-0085 pt 3)
        ac = np.zeros(hb.size) if corporate_floor_adj is None else np.nan_to_num(corporate_floor_adj[hb])
        floor_c = np.where(ac > 0, p[:, jc] + ac, -np.inf)
        dc = (np.maximum(np.maximum(raw[:, jc], 0.0), floor_c)
              - np.maximum(np.maximum(p[:, jc], 0.0), floor_c))
        x0 = np.where(np.isfinite(rwa_pre_of[hb]), rwa_pre_of[hb], rwa[hb])
        x = x0 + dm + dc
        base = np.where(of_on[hb], f_of[hb] * rwa_sa_total[hb], -np.inf)
        out[hb] = rwa[hb] + (np.maximum(x, base) - np.maximum(x0, base))
    ob = np.flatnonzero(~has_book)
    if ob.size:
        total = np.zeros(ob.size)
        for j in range(change.shape[1]):
            total = total + change[ob, j]
        hit[ob] = total < lo_total[ob]
        total = np.maximum(total, lo_total[ob])
        on = of_on[ob]
        base = np.where(on, f_of[ob] * rwa_sa_total[ob], -np.inf)
        floored = rwa[ob] + (np.maximum(rwa[ob] + total, base) - np.maximum(rwa[ob], base))
        out[ob] = np.where(on, floored, rwa[ob] + total)
    return out, hit


def capital_views(params: PDBiasParams, credit: CreditParams, realization: CreditRealization,
                  state: SystemState, coverage: IRBCoverage, seed: int) -> CapitalViews:
    """Reported and true RWA in both measures, requirement, capital response and provisions of every sample
    bank (spec 2.2.4-2.2.6, ADR-0060).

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
    else:  # all: every sample bank fully on IRB (what-if row); shape (n, segments)
        c = np.where(bank[:, None], np.ones((n, ns)), 0.0)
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
    d_true = np.zeros((n, ns))
    d_rep = np.zeros((n, ns))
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
                d_true[on, j] = ead[on, j] * (rw_t - rw_0)
                d_rep[on, j] = ead[on, j] * (rw_r - rw_0)
            else:
                d_true[on, j] = ead[on, j] * (rw_t - rw_r)
    # Economic measure (ADR-0057 pt 4, the pd_pilot_v1 definition): unfloored, gap bounded below by minus the
    # IRB part of the reported RWA (rwa_irb; all of it under irb_source `all`; ADR-0054 pt 5, G128).
    gap_true = np.zeros(n)
    gap_rep = np.zeros(n)
    for j in range(ns):
        gap_true += d_true[:, j]
        gap_rep += d_rep[:, j]
    irb_part = rwa if params.irb_source == "all" else coverage.rwa_irb
    lo = np.where(np.isnan(irb_part), -np.inf, -np.nan_to_num(irb_part, nan=0.0))
    bound_econ = bank & ((gap_true < lo) | (gap_rep < lo))
    gap_true = np.maximum(gap_true, lo)
    gap_rep = np.maximum(gap_rep, lo)
    rwa_rep_e = rwa + gap_rep if reference else rwa.copy()  # reported_data: the data, unchanged (pt 6)
    rwa_true_e = rwa + gap_true
    # Regulatory measure (ADR-0057 pt 2, ADR-0060 pt 3): floors in both views, delta form against the data.
    assert coverage.prefloor is not None and coverage.sa_book is not None
    assert coverage.rwa_pre_of is not None and coverage.rwa_sa_total is not None
    has_book = bank & coverage.has_book
    kw = dict(has_book=has_book, prefloor=np.nan_to_num(coverage.prefloor),
              sa_book=np.nan_to_num(coverage.sa_book),
              rwa_pre_of=coverage.rwa_pre_of, rwa_sa_total=coverage.rwa_sa_total,
              f_of=np.where(bank, params.output_floor_of(coverage), np.nan),
              mortgage_floor=params.mortgage_floor, lo_total=lo,
              corporate_floor_adj=(coverage.corporate_floor_adj if params.corporate_floor == "data"
                                   else None))
    rwa_true_r, hit_t = floored_rwa(np.where(bank, rwa, 0.0), d_true, **kw)
    if reference:
        rwa_rep_r, hit_r = floored_rwa(np.where(bank, rwa, 0.0), d_rep, **kw)
    else:
        rwa_rep_r, hit_r = rwa.copy(), np.zeros(n, bool)
    bound_reg = bank & (hit_t | hit_r)
    rwa_rep_r = np.where(bank, rwa_rep_r, np.nan)
    rwa_true_r = np.where(bank, rwa_true_r, np.nan)
    rwa_rep_e = np.where(bank, rwa_rep_e, np.nan)
    rwa_true_e = np.where(bank, rwa_true_e, np.nan)

    addon = np.zeros(n)
    if params.addon_per_hhi > 0:  # ADR-0098 pt 1: c x PC of the run's own assignment, adopters only
        pc = provider_hhi(state.total_assets, bank, np.asarray(realization.provider), credit.providers)
        addon = np.where(bank & adopt, params.addon_per_hhi * pc, 0.0)
    equity_change = np.zeros(n)
    if params.capital_response != "none":
        k = 1.0 if params.capital_response == "constant_ratio" else params.partial_ratio
        e0 = state.book_equity
        ratio = np.where(bank, (rwa_rep_r - rwa) / np.where(bank, rwa, 1.0), 0.0)
        equity_change = np.where(bank, k * e0 * ratio, 0.0)  # additive: zero change -> E exactly (pt 13c)
        if params.addon_per_hhi > 0:  # ADR-0098 pt 4: the buffer raised at the same speed k
            equity_change = equity_change + np.where(bank, k * addon * np.where(bank, rwa_rep_r, 0.0), 0.0)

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
                        coverage=_ro(c), ead=_ro(ead), book_change_rep=_ro(d_rep),
                        book_change_true=_ro(d_true),
                        rwa_rep=_ro(rwa_rep_r), rwa_true=_ro(rwa_true_r), rwa_rep_econ=_ro(rwa_rep_e),
                        rwa_true_econ=_ro(rwa_true_e),
                        gap=_ro(np.where(bank, rwa_true_r - rwa_rep_r, 0.0)),
                        gap_econ=_ro(np.where(bank, rwa_true_e - rwa_rep_e, 0.0)),
                        requirement=_ro(params.requirement_of(coverage, bank)),
                        requirement_offset=_ro(params.requirement_offset_of(coverage, bank)),
                        equity_change=_ro(equity_change), provision_rep=_ro(prov_rep),
                        provision_true=_ro(prov_true), adopter=_ro(adopt, bool),
                        gap_bound=_ro(bound_reg, bool),
                        gap_bound_econ=_ro(bound_econ, bool), addon=_ro(addon))
