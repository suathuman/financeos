"""Typed, strict schema for experiment configs (spec section 12, ADR-0011).

All dataclasses are frozen and have **no default values**: every parameter must be stated in the
config (normally inherited from ``experiments/configs/base.yaml``). Units follow spec section 0:
money in CHF millions, rates as decimals, ``size_bp`` in basis points, ``steps`` in model time steps.
"""

from __future__ import annotations

import dataclasses
import functools
import math
import types
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints


class ConfigError(ValueError):
    """Raised for any invalid config: unknown/missing keys, wrong types, out-of-domain values."""


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise ConfigError(msg)


def _unit(name: str, x: float, *, lo_open: bool = False, hi_open: bool = False) -> None:
    lo_ok = x > 0 if lo_open else x >= 0
    hi_ok = x < 1 if hi_open else x <= 1
    lo, hi = ("(" if lo_open else "["), (")" if hi_open else "]")
    _check(lo_ok and hi_ok, f"{name} must be in {lo}0, 1{hi}, got {x}")


# --- model sections ----------------------------------------------------------------------------


@dataclass(frozen=True)
class NetworkConfig:
    # ensemble = full band (spec 03 section 5.4); acvp / minimum_density (greedy) / maximum_entropy = one
    # benchmark only (robustness rows). ADR-0016, ADR-0020.
    method: Literal["ensemble", "maximum_entropy", "minimum_density", "acvp"]
    draws: int  # number of reconstructed network draws
    # Interbank marginals (ADR-0018): creditor_exact (main), debtor_exact / proportional (robustness).
    marginals: Literal["creditor_exact", "debtor_exact", "proportional"]
    # Intragroup positions (ADR-0022, ADR-0023): parent_removed (main), kept (robustness a), group_removed
    # (robustness b). The proportional placeholder has no EXT, so it needs `kept`.
    intragroup: Literal["parent_removed", "kept", "group_removed"]

    def __post_init__(self) -> None:
        _check(self.draws >= 1, f"draws must be >= 1, got {self.draws}")
        _check(self.marginals != "proportional" or self.intragroup == "kept",
               f"marginals proportional needs intragroup kept (ADR-0023), got {self.intragroup}")


@dataclass(frozen=True)
class ShockConfig:
    """Shock scenario (spec section 6 step 3). All magnitudes required for every type (ADR-0011.6)."""

    type: Literal["rate", "housing", "liquidity", "combined"]
    size_bp: float  # rate shock, basis points
    housing_drop: float  # fractional house-price fall, decimal
    funding_drop: float  # fractional funding outflow, decimal

    def __post_init__(self) -> None:
        _check(self.size_bp >= 0, f"size_bp must be >= 0, got {self.size_bp}")
        _unit("housing_drop", self.housing_drop, hi_open=True)
        _unit("funding_drop", self.funding_drop, hi_open=True)


@dataclass(frozen=True)
class SegmentConfig:
    """One loan segment of the credit layer (spec 2.1, ADR-0032). All six keys required, null allowed.

    approval_share a_s in (0, 1); macro_loading beta_s in [0, 1); default_threshold d_s (units of the
    default index); lgd in (0, 1]; macro_per_bp: factor M per basis point of the rate shock (>= 0);
    macro_per_housing_drop: factor M per unit of fractional house-price fall (>= 0). null = no sourced value
    (G76, G77); `credit.decisions.CreditShock.from_config` refuses it.
    """

    approval_share: float | None
    macro_loading: float | None
    default_threshold: float | None
    lgd: float | None
    macro_per_bp: float | None
    macro_per_housing_drop: float | None

    _required_nullable = ("approval_share", "macro_loading", "default_threshold", "lgd", "macro_per_bp",
                          "macro_per_housing_drop")

    def __post_init__(self) -> None:
        if self.approval_share is not None:
            _unit("approval_share", self.approval_share, lo_open=True, hi_open=True)
        if self.macro_loading is not None:
            _unit("macro_loading", self.macro_loading, hi_open=True)
        if self.lgd is not None:
            _unit("lgd", self.lgd, lo_open=True)
        for name in ("macro_per_bp", "macro_per_housing_drop"):
            v = getattr(self, name)
            if v is not None:
                _check(v >= 0, f"{name} must be >= 0 (a larger shock never lowers losses), got {v}")


@dataclass(frozen=True)
class CreditConfig:
    """Credit decision layer (spec sections 2, 2.1). Give exactly one of ``accuracy_gain`` or ``sigma_A``.

    ``accuracy_gain`` g := sigma_H - sigma_A (ADR-0007), additive in error-scale units. theta: share of error
    variance that is model-level, in [0, 1) (ADR-0017); beta_spread: delta of beta_j = beta_s +/- delta
    (ADR-0019 pt 2); macro_sd: sd of the macro noise around the scenario factor; loss_steps: steps over which
    the scenario loss is booked in equal parts (ADR-0032).
    """

    sigma_H: float
    rho_A: float
    providers: int
    accuracy_gain: float | None
    sigma_A: float | None
    theta: float
    beta_spread: float
    macro_sd: float
    loss_steps: int
    mortgage: SegmentConfig
    corporate: SegmentConfig

    def __post_init__(self) -> None:
        _check(self.sigma_H > 0, f"sigma_H must be > 0, got {self.sigma_H}")
        _check(
            (self.accuracy_gain is None) != (self.sigma_A is None),
            "exactly one of accuracy_gain or sigma_A must be given (spec section 2, ADR-0007)",
        )
        if self.accuracy_gain is not None:
            _check(self.accuracy_gain >= 0, f"accuracy_gain must be >= 0, got {self.accuracy_gain}")
            _check(
                self.accuracy_gain < self.sigma_H,
                f"accuracy_gain must be < sigma_H so that sigma_A > 0, got {self.accuracy_gain} "
                f"with sigma_H = {self.sigma_H}",
            )
        else:
            assert self.sigma_A is not None
            _check(
                0 < self.sigma_A <= self.sigma_H,
                f"sigma_A must be in (0, sigma_H], got {self.sigma_A} with sigma_H = {self.sigma_H}",
            )
        _unit("rho_A", self.rho_A)
        _check(self.providers >= 1, f"providers must be >= 1, got {self.providers}")
        _unit("theta", self.theta, hi_open=True)
        _check(self.beta_spread >= 0, f"beta_spread must be >= 0, got {self.beta_spread}")
        _check(self.macro_sd >= 0, f"macro_sd must be >= 0, got {self.macro_sd}")
        _check(self.loss_steps >= 1, f"loss_steps must be >= 1, got {self.loss_steps}")
        for name in ("mortgage", "corporate"):
            beta = getattr(self, name).macro_loading
            if beta is not None:
                _check(beta - self.beta_spread >= 0 and beta + self.beta_spread < 1,
                       f"{name}.macro_loading +/- beta_spread must stay in [0, 1), got {beta} +/- "
                       f"{self.beta_spread} (ADR-0019 pt 2)")

    @property
    def gain(self) -> float:
        """Accuracy gain g = sigma_H - sigma_A."""
        if self.accuracy_gain is not None:
            return self.accuracy_gain
        assert self.sigma_A is not None
        return self.sigma_H - self.sigma_A

    @property
    def sigma_A_resolved(self) -> float:
        """Error scale of the shared model, sigma_A = sigma_H - g."""
        return self.sigma_A if self.sigma_A is not None else self.sigma_H - self.gain


@dataclass(frozen=True)
class AdoptionConfig:
    """alpha: share of sample banks adopting technology A (spec 3). assignment: who adopts (ADR-0033);
    `profile` names the adopters explicitly (spec 3.1, ADR-0095): one boolean per sample bank in table order,
    with
    adopter_count(alpha, n) == sum(profile)."""

    alpha: float  # share of banks adopting technology A (spec section 3)
    assignment: Literal["by_size", "random", "profile"]
    profile: tuple[bool, ...] | None = None

    def __post_init__(self) -> None:
        _unit("alpha", self.alpha)
        if (self.assignment == "profile") != (self.profile is not None):
            raise ConfigError("adoption.profile is given exactly when assignment is 'profile' (ADR-0095)")
        if self.profile is not None:
            if not self.profile or not all(isinstance(x, bool) for x in self.profile):
                raise ConfigError("adoption.profile must be a non-empty list of booleans")
            n, k = len(self.profile), sum(self.profile)
            want = math.floor(self.alpha * n + 0.5)
            if want != k:
                raise ConfigError(
                    f"adoption.alpha {self.alpha} gives {want} of {n} adopters, the profile "
                    f"has {k} (ADR-0095 pt 1)"
                )


@dataclass(frozen=True)
class ChannelsConfig:
    """Amplification channel switches (spec section 5) and deadweight default costs (section 7)."""

    clearing: bool
    firesale: bool
    housing: bool
    run: bool
    ai_signal: bool
    default_costs: bool
    pd_bias: bool  # PD-bias channel (spec 2.2, ADR-0052, ADR-0054); not an amplification channel


@dataclass(frozen=True)
class FailureConfig:
    # f_E in "E_i <= f_E * RWA_i" (spec section 4), or the regulatory minimum alternative
    solvency_threshold: float | Literal["regulatory_minimum"]
    # c_dw: deadweight cost per failed bank as a share of its t = 0 total assets (ADR-0028 pt 5); null = no
    # sourced value (G67), refused by engine.run when channels.default_costs is on (ADR-0030)
    deadweight_cost_rate: float | None

    _required_nullable = ("deadweight_cost_rate",)

    def __post_init__(self) -> None:
        if not isinstance(self.solvency_threshold, str):
            _check(
                self.solvency_threshold >= 0,
                f"solvency_threshold must be >= 0, got {self.solvency_threshold}",
            )
        if self.deadweight_cost_rate is not None:
            _unit("deadweight_cost_rate", self.deadweight_cost_rate)


@dataclass(frozen=True)
class FiresaleConfig:
    price_impact_form: Literal["exponential", "linear"]  # spec 5.2
    # theta_k (dimensionless) and depth_k (CHF mn), one value for every asset class (ADR-0026, ADR-0030);
    # null = no sourced value (G64), refused by engine.run when channels.firesale is on
    impact: float | None
    depth: float | None

    _required_nullable = ("impact", "depth")

    def __post_init__(self) -> None:
        if self.impact is not None:
            _check(self.impact >= 0, f"impact must be >= 0, got {self.impact}")
        if self.depth is not None:
            _check(self.depth > 0, f"depth must be > 0, got {self.depth}")


@dataclass(frozen=True)
class DepositRunConfig:
    """Deposit run (spec 5.4, ADR-0027): tau_run on NW / RWA and omega = share of deposits lost per step.

    on_public_signal: runs also triggered by the public distress signal (ADR-0036; main false, robustness row
    true); signal_threshold s_run > 0 on the public stress index S (dimensionless). null = no sourced value
    (G65, G85), refused by engine.run when the run channel (and, for s_run, the link) is on (ADR-0030).
    """

    capital_threshold: float | None
    outflow_share: float | None
    on_public_signal: bool
    signal_threshold: float | None

    _required_nullable = ("capital_threshold", "outflow_share", "signal_threshold")

    def __post_init__(self) -> None:
        if self.outflow_share is not None:
            _unit("outflow_share", self.outflow_share)
        if self.signal_threshold is not None:
            _check(self.signal_threshold > 0, f"signal_threshold must be > 0, got {self.signal_threshold}")


@dataclass(frozen=True)
class PublicSignalConfig:
    """Public stress index S_t (spec 5.5.1, ADR-0035 pt 1): `price` = drawdown of the t = 0 securities
    portfolio (main), `failures` = asset share of failed sample banks (robustness)."""

    observable: Literal["price", "failures"]


@dataclass(frozen=True)
class AISignalConfig:
    """AI-signal channel (spec 5.5.1, ADR-0035). reaction_threshold tau_AI > 0 on the model's reading of S;
    noise_scale kappa >= 0 (log misreading per unit of the technology's error scale sigma); lending_cut k_cut
    and securities_sale s_sell in [0, 1]. null = no sourced value (G83, G84); engine.run refuses the channel
    while any of them is null (ADR-0030 pattern)."""

    reaction_threshold: float | None
    noise_scale: float | None
    lending_cut: float | None
    securities_sale: float | None

    _required_nullable = ("reaction_threshold", "noise_scale", "lending_cut", "securities_sale")

    def __post_init__(self) -> None:
        if self.reaction_threshold is not None:
            _check(self.reaction_threshold > 0,
                   f"reaction_threshold must be > 0, got {self.reaction_threshold}")
        if self.noise_scale is not None:
            _check(self.noise_scale >= 0, f"noise_scale must be >= 0, got {self.noise_scale}")
        if self.lending_cut is not None:
            _unit("lending_cut", self.lending_cut)
        if self.securities_sale is not None:
            _unit("securities_sale", self.securities_sale)


@dataclass(frozen=True)
class HousingConfig:
    """Housing channel (spec 5.3.1, ADR-0040). credit_elasticity eta >= 0 (house-price growth per unit of
    mortgage credit growth); origination_rate o in [0, 1] (gross new mortgage lending per step / t = 0
    mortgage book); ltv: t = 0 loan-to-value buckets (> 0); ltv_weights: their exposure shares (>= 0, sum 1);
    sale_cost c in [0, 1) (share of the collateral value lost in a forced sale); eta o < 1. null = no sourced
    value (G11, G95, G96); engine.run refuses the channel while any of them is null (ADR-0030 pattern)."""

    credit_elasticity: float | None
    origination_rate: float | None
    ltv: tuple[float, ...] | None
    ltv_weights: tuple[float, ...] | None
    sale_cost: float | None

    _required_nullable = ("credit_elasticity", "origination_rate", "ltv", "ltv_weights", "sale_cost")

    def __post_init__(self) -> None:
        from financeos.credit.housing import check_housing_values

        check_housing_values(self.credit_elasticity, self.origination_rate, self.ltv, self.ltv_weights,
                             self.sale_cost, ConfigError)


@dataclass(frozen=True)
class TimeConfig:
    steps: int  # T, number of model steps (weekly) = maximum number of rounds of engine.run (ADR-0029)
    # early stop of engine.run: step change <= tol x largest t = 0 balance sheet; 0 = exact fixed point
    convergence_tol: float

    def __post_init__(self) -> None:
        _check(self.steps >= 1, f"steps must be >= 1, got {self.steps}")
        _check(self.convergence_tol >= 0, f"convergence_tol must be >= 0, got {self.convergence_tol}")


# --- PD-bias channel (spec 2.2, ADR-0052, ADR-0053, ADR-0054) -------------------------------------------


@dataclass(frozen=True)
class PDBiasUses:
    """Uses of the reported PD (ADR-0052 pt 1): capital (main), provisions (diagnostic, G119 / G78), limits
    (no data, refused, G122)."""

    capital: bool
    provisions: bool
    limits: bool


@dataclass(frozen=True)
class IRBConstants:
    """IRB risk-weight constants (spec 2.2.3; BCBS 2005, Basel III final as applied in Switzerland, ADR-0053
    pt 1): confidence 0.999, mortgage asset correlation 0.15, scaling factor 1.0 (Basel II row 1.06),
    corporate effective maturity 2.5 years, PD floor 0.0005 (Basel II row 0.0003). null = refused when an IRB
    bank needs it."""

    confidence: float
    mortgage_correlation: float
    scaling_factor: float | None
    corporate_maturity: float | None
    pd_floor: float | None

    _required_nullable = ("scaling_factor", "corporate_maturity", "pd_floor")

    def __post_init__(self) -> None:
        _unit("confidence", self.confidence, lo_open=True, hi_open=True)
        _unit("mortgage_correlation", self.mortgage_correlation, lo_open=True, hi_open=True)
        if self.scaling_factor is not None:
            _check(self.scaling_factor > 0, f"scaling_factor must be > 0, got {self.scaling_factor}")
        if self.corporate_maturity is not None:
            _check(self.corporate_maturity > 0,
                   f"corporate_maturity must be > 0, got {self.corporate_maturity}")
        if self.pd_floor is not None:
            _unit("pd_floor", self.pd_floor, hi_open=True)


@dataclass(frozen=True)
class PDLimits:
    """Limits use (spec 2.2.7): conversion factor and PD cut; no source (G122), refused while null."""

    ccf: float | None
    pd_cut: float | None

    _required_nullable = ("ccf", "pd_cut")

    def __post_init__(self) -> None:
        if self.ccf is not None:
            _unit("ccf", self.ccf)
        if self.pd_cut is not None:
            _unit("pd_cut", self.pd_cut, lo_open=True, hi_open=True)


@dataclass(frozen=True)
class PDBiasConfig:
    """PD-bias channel (spec 2.2, ADR-0052 pt 16, ADR-0053, ADR-0054). Main specification: anchor
    `reported_data`, trigger_view `reported`, capital_response `none`, level_link `independent`, irb_source
    `data`, systematic_shift 0 (rows 0.135 / 0.498, ADR-0053 pt 4). partial_ratio = share of the capital-ratio
    gap closed in the `partial_ratio` row (0.36, Berrospide & Edge, ADR-0053 pt 6). Floors in both views
    (ADR-0057, ADR-0060): output_floor `bank` (each bank's applied value, OV1 line 26) / a number / null
    (off), output_floor_default 0.725 (CAO Art. 45a; banks without an applied value), mortgage_floor 0.60 (CAO
    Art. 148e let. a, 31.12.2025; rows 0.65 / 0.70 / 0.725) / null (off); SA equivalents come from the bank
    table (CMS2). requirement_view: `total_requirement` (the bank's disclosed requirement, ADR-0058) or
    `minimum` (f_E); diagnostic only. requirement_numerator (ADR-0084): `regulatory_capital` (book net worth
    plus each bank's disclosed regulatory capital minus book equity) or `book_equity` (pd_pilot_v2).
    corporate_floor (ADR-0085): `none` (main) or `data` (Q-C row: the corporate book floored at the disclosed
    sectoral-floor adjustment on corporate classes)."""

    uses: PDBiasUses
    anchor: Literal["reported_data", "reference_data"]
    trigger_view: Literal["reported", "true"]
    capital_response: Literal["none", "partial_ratio", "constant_ratio"]
    partial_ratio: float
    level_link: Literal["independent", "same", "opposite"]
    irb_source: Literal["data", "none", "all"]
    systematic_shift: float
    output_floor: float | Literal["bank"] | None
    output_floor_default: float
    mortgage_floor: float | None
    requirement_view: Literal["total_requirement", "minimum"]
    requirement_numerator: Literal["regulatory_capital", "book_equity"]
    corporate_floor: Literal["none", "data"]
    irb: IRBConstants
    limits: PDLimits

    _required_nullable = ("output_floor", "mortgage_floor")

    def __post_init__(self) -> None:
        _unit("partial_ratio", self.partial_ratio, lo_open=True)
        _unit("systematic_shift", self.systematic_shift, hi_open=True)
        _unit("output_floor_default", self.output_floor_default)
        for name in ("output_floor", "mortgage_floor"):
            v = getattr(self, name)
            if v is not None and v != "bank":
                _unit(name, v)
        _check(self.capital_response == "none" or self.anchor == "reference_data",
               f"capital_response {self.capital_response!r} needs anchor reference_data (ADR-0052 pt 8)")


# --- policies (spec RQ3; parameters are placeholders until M4 defines them in the spec) ---------


@dataclass(frozen=True)
class AdoptionCap:
    name: Literal["adoption_cap"]
    max_provider_share: float

    def __post_init__(self) -> None:
        _unit("max_provider_share", self.max_provider_share, lo_open=True)


@dataclass(frozen=True)
class FallbackModel:
    name: Literal["fallback_model"]
    crosscheck_share: float
    disagreement_threshold: float

    def __post_init__(self) -> None:
        _unit("crosscheck_share", self.crosscheck_share)
        _check(self.disagreement_threshold >= 0, "disagreement_threshold must be >= 0")


@dataclass(frozen=True)
class ReferencePortfolio:
    name: Literal["reference_portfolio"]
    detection_lag_steps: int

    def __post_init__(self) -> None:
        _check(self.detection_lag_steps >= 0, "detection_lag_steps must be >= 0")


@dataclass(frozen=True)
class ConcentrationAddon:
    name: Literal["concentration_addon"]
    cet1_addon_per_hhi: float

    def __post_init__(self) -> None:
        _check(self.cet1_addon_per_hhi >= 0, "cet1_addon_per_hhi must be >= 0")


@dataclass(frozen=True)
class HumanOverride:
    name: Literal["human_override"]
    share: float

    def __post_init__(self) -> None:
        _unit("share", self.share)


PolicySpec = AdoptionCap | FallbackModel | ReferencePortfolio | ConcentrationAddon | HumanOverride

OutputName = Literal["L_sys", "F_n", "F_a", "dCredit", "LiqShort", "TTF", "Tail"]  # spec section 7


@dataclass(frozen=True)
class ModelConfig:
    """One fully specified simulation configuration (everything except grids/variants)."""

    n_banks: int
    bank_sample: str  # named bank sample (ADR-0081): data/external/banks/samples/<name>.yaml
    include_rest_of_system: bool
    network: NetworkConfig
    shock: ShockConfig
    credit: CreditConfig
    adoption: AdoptionConfig
    channels: ChannelsConfig
    policy: (
        Literal["none"]
        | AdoptionCap
        | FallbackModel
        | ReferencePortfolio
        | ConcentrationAddon
        | HumanOverride
    )
    contagion: Literal["eisenberg_noe", "debtrank"]  # ADR-0002: never stacked
    failure: FailureConfig
    firesale: FiresaleConfig
    deposit_run: DepositRunConfig
    public_signal: PublicSignalConfig
    ai_signal: AISignalConfig
    housing: HousingConfig
    pd_bias: PDBiasConfig
    time: TimeConfig
    seeds: int  # number of Monte Carlo seeds per cell
    outputs: tuple[OutputName, ...]

    def __post_init__(self) -> None:
        _check(self.n_banks >= 1, f"n_banks must be >= 1, got {self.n_banks}")
        _check(self.seeds >= 1, f"seeds must be >= 1, got {self.seeds}")
        _check(self.credit.loss_steps <= self.time.steps,
               f"credit.loss_steps ({self.credit.loss_steps}) must be <= time.steps ({self.time.steps})")
        _check(len(self.outputs) > 0, "outputs must not be empty")
        _check(
            len(set(self.outputs)) == len(self.outputs),
            f"outputs has duplicate entries: {self.outputs}",
        )


# --- generic strict builder ---------------------------------------------------------------------

# Fields typed ``X | None`` are optional *alternatives* (e.g. sigma_A vs accuracy_gain): they may be
# omitted and then are None, unless the class lists them in ``_required_nullable`` (ADR-0030: required key,
# null allowed). Every other field is required.


@functools.cache
def hints(cls: type) -> dict[str, Any]:
    return get_type_hints(cls)


def _is_union(tp: Any) -> bool:
    return get_origin(tp) in (Union, types.UnionType)


def is_optional(tp: Any) -> bool:
    return _is_union(tp) and type(None) in get_args(tp)


def _where(path: str) -> str:
    return f"{path}: " if path else ""


def _type_name(v: object) -> str:
    return type(v).__name__


def build(tp: Any, value: Any, path: str = "") -> Any:
    """Build a value of type ``tp`` from parsed YAML, rejecting anything not exactly allowed."""
    if dataclasses.is_dataclass(tp) and isinstance(tp, type):
        return _build_dataclass(tp, value, path)
    origin = get_origin(tp)
    if origin is Literal:
        allowed = get_args(tp)
        if isinstance(value, bool) or value not in allowed:
            raise ConfigError(f"{_where(path)}must be one of {list(allowed)}, got {value!r}")
        return value
    if _is_union(tp):
        return _build_union(tp, value, path)
    if origin is tuple:
        (item_tp, _ellipsis) = get_args(tp)
        if not isinstance(value, list):
            raise ConfigError(f"{_where(path)}expected a list, got {_type_name(value)}")
        return tuple(build(item_tp, v, f"{path}[{i}]") for i, v in enumerate(value))
    if tp is bool:
        if not isinstance(value, bool):
            raise ConfigError(f"{_where(path)}expected bool, got {_type_name(value)}")
        return value
    if tp is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(f"{_where(path)}expected int, got {_type_name(value)} {value!r}")
        return value
    if tp is float:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ConfigError(f"{_where(path)}expected a number, got {_type_name(value)} {value!r}")
        if not math.isfinite(value):
            raise ConfigError(f"{_where(path)}must be finite, got {value!r}")
        return float(value)
    if tp is str:
        if not isinstance(value, str):
            raise ConfigError(f"{_where(path)}expected str, got {_type_name(value)}")
        return value
    raise TypeError(
        f"unsupported schema type {tp!r} at {path}"
    )  # programming error, not config error


def _build_dataclass(cls: type, value: Any, path: str) -> Any:
    name = path or cls.__name__
    if not isinstance(value, Mapping):
        raise ConfigError(f"{name}: expected a mapping, got {_type_name(value)}")
    fields = hints(cls)
    unknown = sorted(set(value) - set(fields))
    if unknown:
        raise ConfigError(f"{_where(path)}unknown key(s) {unknown}; allowed: {sorted(fields)}")
    # `_required_nullable` (ADR-0030): may be null but must be written, so a missing key never means null
    required_nullable = getattr(cls, "_required_nullable", ())
    missing = [
        k for k, t in fields.items()
        if k not in value and (not is_optional(t) or k in required_nullable)
    ]
    if missing:
        raise ConfigError(f"{_where(path)}missing required key(s) {missing}")
    kwargs = {
        k: (build(t, value[k], f"{path}.{k}" if path else k) if k in value else None)
        for k, t in fields.items()
    }
    try:
        return cls(**kwargs)
    except ConfigError as exc:
        raise ConfigError(f"{_where(path)}{exc}") from None


def _build_union(tp: Any, value: Any, path: str) -> Any:
    args = get_args(tp)
    if value is None:
        if type(None) in args:
            return None
        raise ConfigError(f"{_where(path)}must not be null")
    members = [a for a in args if a is not type(None)]
    classes: list[type] = [a for a in members if isinstance(a, type) and dataclasses.is_dataclass(a)]
    if isinstance(value, Mapping) and classes:
        # discriminated by a Literal `name` field (policies)
        by_name = {get_args(hints(c)["name"])[0]: c for c in classes if "name" in hints(c)}
        if len(by_name) == len(classes):
            key = value.get("name")
            if key not in by_name:
                raise ConfigError(f"{_where(path)}unknown name {key!r}; allowed: {sorted(by_name)}")
            return build(by_name[key], value, path)
    errors = []
    for member in members:
        try:
            return build(member, value, path)
        except ConfigError as exc:
            errors.append(str(exc))
    unique = list(dict.fromkeys(errors))
    raise ConfigError(f"{_where(path)}no allowed form matched {value!r}: " + " | ".join(unique))
