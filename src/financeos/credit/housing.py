"""Housing channel: national house-price index, credit growth and collateral-based mortgage LGD.

Spec 01 sections 5.3 and 5.3.1; ADR-0040. Used by `engine.run` with `channels.housing` on.

Units: the index HPI, loan-to-value ratios, shortfalls, LGDs and credit growth are dimensionless decimals
(credit growth per model step); loan books in CHF mn.

- `update_hpi(hpi_prev, eta, g_prev, drop)`: HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t).
- `node_capacity`, `credit_growth`: g_t = - o sum_i M_i (1 - c_i(t)) / sum_i M_i over all nodes, c_i = the
  step's lending capacity of a sample bank (ADR-0037), 1 for rest nodes.
- `collateral_shortfall(h, ltv, w, c)`: S(h) = sum_k w_k max(0, 1 - (1 - c) h / LTV_k).
- `mortgage_lgd(h, lgd_m, ltv, w, c)`: LGD(h) = min(1, LGD_m + S(h) - S(1)); LGD(1) = LGD_m exactly.

No parameter has a source (G11: eta; G95: o; G96: LTV buckets, weights, sale cost): every value comes from the
config, null values are refused (`HousingConfigError`, re-raised by `engine.run` as `EngineConfigError`).
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np

HOUSING_TYPES = ("housing", "combined")  # shock types with a house-price fall (ADR-0032 pt 4, ADR-0040 pt 2)
HOUSING_SHOCK_STEP = 1  # the scenario's fall hits at the shock step, like the funding shock (ADR-0029 pt 2)
WEIGHT_SUM_TOL = 1e-9  # LTV bucket shares must sum to 1 within this

_GAP = {"credit_elasticity": "G11", "origination_rate": "G95", "ltv": "G96", "ltv_weights": "G96",
        "sale_cost": "G96"}
_KEYS = tuple(_GAP)


class HousingConfigError(ValueError):
    """The config cannot drive the housing channel (a null parameter: no sourced value, or inconsistent
    values). The message names the key and the gap (ADR-0040 pt 9)."""


@runtime_checkable
class CollateralSource(Protocol):
    """A shock input whose mortgage losses were computed at one constant LGD (`CreditShock`, ADR-0040 pt 6);
    the housing channel rescales them to the LGD of the current index."""

    @property
    def mortgage_lgd(self) -> float: ...


# --- pure functions -----------------------------------------------------------------------------------------


def collateral_shortfall(hpi: float, ltv: Any, weights: Any, sale_cost: float) -> float:
    """S(h): share of the mortgage exposure not covered by the collateral after the forced-sale discount c at
    index h = `hpi`, for t = 0 loan-to-value buckets `ltv` (> 0) with exposure shares `weights`. In [0, 1];
    non-increasing in h."""
    ltv_a = np.asarray(ltv, dtype=float)
    cover = (1.0 - sale_cost) * hpi / ltv_a
    return float(np.asarray(weights, dtype=float) @ np.maximum(0.0, 1.0 - cover))


def mortgage_lgd(hpi: float, lgd_m: float, ltv: Any, weights: Any, sale_cost: float) -> float:
    """LGD(h) = min(1, LGD_m + S(h) - S(1)) (ADR-0040 pt 4): the observed LGD at t = 0 prices plus the
    increase of the collateral shortfall. LGD(1) = LGD_m exactly (S(1) - S(1) = 0); non-increasing in h."""
    extra = collateral_shortfall(hpi, ltv, weights, sale_cost) - collateral_shortfall(1.0, ltv, weights,
                                                                                    sale_cost)
    return float(min(1.0, lgd_m + extra))


def update_hpi(hpi_prev: float, elasticity: float, growth_prev: float, drop: float) -> float:
    """HPI_t = HPI_{t-1} (1 + eta g_{t-1} - h_t) (ADR-0040 pt 2); g = 0 and h = 0 leave the index unchanged
    bit for bit."""
    return float(hpi_prev * (1.0 + elasticity * growth_prev - drop))


def node_capacity(is_bank: Any, lending: Any, reacting: Any, cut: float) -> np.ndarray:
    """Lending capacity per node in a step: l_i (1 - k_cut r_i) for sample banks (ADR-0037), 1 for rest nodes
    (no lending decision)."""
    keep = np.where(np.asarray(reacting, dtype=bool), 1.0 - cut, 1.0)
    bank = np.asarray(is_bank, dtype=bool)
    return np.where(bank, np.asarray(lending, dtype=bool) * keep, 1.0)


def credit_growth(mortgage_books: Any, capacity: Any, origination_rate: float) -> float:
    """g = - o sum_i M_i (1 - c_i) / sum_i M_i (ADR-0040 pt 3): deviation of national mortgage credit growth
    from the no-shock path in one step. Books below 0 (state-tolerance residuals) count as 0; with no mortgage
    book there is nothing to deviate (0)."""
    books = np.maximum(np.asarray(mortgage_books, dtype=float), 0.0)
    total = float(books.sum())
    if total <= 0.0:
        return 0.0
    short = float((books * (1.0 - np.asarray(capacity, dtype=float))).sum() / total)
    return float(-origination_rate * short)


# --- parameters ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HousingParams:
    """Housing-channel parameters (config `housing`, ADR-0040 pt 9) plus the scenario's fall.

    credit_elasticity eta >= 0; origination_rate o in [0, 1] (per step); ltv: t = 0 loan-to-value buckets
    (> 0); ltv_weights: exposure shares (>= 0, sum 1); sale_cost c in [0, 1); eta o < 1. scenario_drop: h_1 =
    `shock.housing_drop` for shock types `housing` / `combined`, else 0. No defaults, no nulls.
    """

    credit_elasticity: float
    origination_rate: float
    ltv: tuple[float, ...]
    ltv_weights: tuple[float, ...]
    sale_cost: float
    scenario_drop: float

    def __post_init__(self) -> None:
        for name in ("credit_elasticity", "origination_rate", "sale_cost", "scenario_drop"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
                raise HousingConfigError(f"{name} must be a finite number, got {v!r}")
        object.__setattr__(self, "ltv", tuple(float(x) for x in self.ltv))
        object.__setattr__(self, "ltv_weights", tuple(float(x) for x in self.ltv_weights))
        check_housing_values(self.credit_elasticity, self.origination_rate, self.ltv, self.ltv_weights,
                             self.sale_cost, HousingConfigError)
        if not 0.0 <= self.scenario_drop < 1.0:
            raise HousingConfigError("scenario_drop must be in [0, 1)")

    @classmethod
    def from_config(cls, config: Any) -> HousingParams:
        """Read `housing` and the shock; refuse null keys with the gap that explains them (ADR-0040 pt 9)."""
        h = config.housing
        values = {k: getattr(h, k) for k in _KEYS}
        missing = [k for k, v in values.items() if v is None]
        if missing:
            gaps = sorted({_GAP[k] for k in missing})
            raise HousingConfigError(
                f"channels.housing is on but housing {missing} are null: no sourced value "
                f"({', '.join(gaps)}); give explicit values (a sweep or test config marked as such) or "
                "switch the channel off")
        sh = config.shock
        drop = float(sh.housing_drop) if sh.type in HOUSING_TYPES else 0.0
        return cls(scenario_drop=drop, **values)

    def shortfall(self, hpi: float) -> float:
        return collateral_shortfall(hpi, self.ltv, self.ltv_weights, self.sale_cost)

    def lgd(self, hpi: float, lgd_m: float) -> float:
        return mortgage_lgd(hpi, lgd_m, self.ltv, self.ltv_weights, self.sale_cost)

    def check_anchor(self, lgd_m: float) -> None:
        """S(1) <= LGD_m: the non-collateral part of the observed LGD must be >= 0 (ADR-0040 pt 4)."""
        s1 = self.shortfall(1.0)
        if s1 > lgd_m:
            raise HousingConfigError(
                f"collateral shortfall at t = 0 prices S(1) = {s1:.6g} exceeds credit.mortgage.lgd = "
                f"{lgd_m:.6g}: the observed LGD cannot be below the collateral shortfall (ADR-0040 pt 4)")

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def check_housing_values(eta: float | None, o: float | None, ltv: Any, weights: Any, c: float | None,
                         error: type[ValueError]) -> None:
    """Domain checks shared by the config schema (nulls allowed there) and `HousingParams` (spec 12)."""
    if eta is not None and eta < 0:
        raise error(f"credit_elasticity must be >= 0, got {eta}")
    if o is not None and not 0.0 <= o <= 1.0:
        raise error(f"origination_rate must be in [0, 1], got {o}")
    if c is not None and not 0.0 <= c < 1.0:
        raise error(f"sale_cost must be in [0, 1), got {c}")
    if eta is not None and o is not None and not eta * o < 1.0:
        raise error(f"credit_elasticity x origination_rate (eta o) must be < 1 so the index stays positive, "
                    f"got {eta * o}")
    if ltv is not None:
        if len(ltv) < 1 or not all(math.isfinite(x) and x > 0 for x in ltv):
            raise error(f"ltv must be a non-empty list of finite values > 0, got {list(ltv)}")
    if weights is not None:
        if not all(math.isfinite(x) and x >= 0 for x in weights):
            raise error(f"ltv_weights must be finite and >= 0, got {list(weights)}")
        if abs(sum(weights) - 1.0) > WEIGHT_SUM_TOL:
            raise error(f"ltv_weights must sum to 1, got sum {sum(weights)}")
    if ltv is not None and weights is not None and len(ltv) != len(weights):
        raise error(f"ltv_weights must have one share per ltv bucket ({len(ltv)}), got {len(weights)}")
