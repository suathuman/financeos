"""Deterministic simulation loop (spec 01 section 6.1, ADR-0029; config keys ADR-0030).

Units: CHF mn for every amount; prices per unit (1 unit = CHF 1 mn at t = 0); ratios as decimals; steps are
model time steps (weekly, `time.steps`).

`run(config, state, network, shock, seed)` takes a t = 0 `SystemState`, one reconstructed network and a shock
input, and runs steps t = 1..T in the order of ADR-0029 point 3: housing update (channel on, ADR-0040) ->
credit losses (mortgage LGD from the index with the housing channel on) -> AI-signal reactions (channel on,
ADR-0035) -> clearing (valuation, run trigger) -> deposit flows (funding shock at t = 1, runs) -> buffer ->
fire-sale round (liquidity need and AI target sales) -> clearing -> failure checks (+ deadweight costs) ->
public stress index (and the step's credit growth for the housing channel). It stops early at an exact
(tolerance 0) or approximate fixed point (ADR-0029 point 7).
`run_band` runs one config over the networks of the reporting band and returns ranges.

The shock input gives direct credit losses: given (`DirectLossShock`) or from the credit layer
(`credit.decisions.CreditShock`, spec 2.1); it checks before step 1 that it was built for the run's config and
state (ADR-0034 pt 3). The AI-signal channel (spec 5.5.1) needs the credit layer's technology assignment; the
public distress signal can trigger runs as a robustness row (ADR-0036); dCredit is the change in lending
capacity (ADR-0037). The housing channel (spec 5.3.1, ADR-0040) needs the credit layer's mortgage LGD and
moves the national house-price index with the scenario's fall and the lending capacity; it has no random
input. No global random state: a generator built from `seed` is handed to the shock input, and the AI
misreadings come from a separate stream of the same seed; same inputs -> bit-identical outputs. With the AI
channel and the public-signal run link off, the run executes exactly the operations of PR #13; with the
housing channel off, those of PR #15 (both tested against stored outputs).
"""
from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np

from financeos.config.schema import ModelConfig
from financeos.credit.housing import (
    HOUSING_SHOCK_STEP,
    CollateralSource,
    HousingConfigError,
    HousingParams,
    credit_growth,
    node_capacity,
    update_hpi,
)
from financeos.engine.aisignal import (
    SignalParams,
    TechnologySource,
    d_credit,
    lending_capacity,
    misreading,
    public_index,
    reactions,
    target_fraction,
)
from financeos.engine.failure import (
    LossBreakdown,
    apply_failures,
    check_failures,
    clear,
    deadweight_costs,
    resolve_solvency_threshold,
    systemic_loss,
)
from financeos.engine.firesale import FireSaleParams
from financeos.engine.liquidity import (
    RunParams,
    funding_shock_outflow,
    meet_outflows,
    run_outflow,
    total_outflow,
)
from financeos.engine.state import STATE_RTOL, SystemState, apply_credit_losses
from financeos.network.reconstruct import acvp_sparse, band_networks, maximum_entropy, minimum_density
from financeos.provenance import digest, git_hash

if TYPE_CHECKING:  # credit.pdbias imports credit.decisions, which imports this module
    from financeos.credit.pdbias import CapitalViews, IRBCoverage, PDBiasParams

FUNDING_SHOCK_TYPES = ("liquidity", "combined")  # funding outflow at step 1 (ADR-0029 pt 2)
FUNDING_SHOCK_STEP = 1


class EngineConfigError(ValueError):
    """The config cannot be run by `engine.run` (null parameter of a switched-on channel, or a channel /
    specification that is not implemented yet). The message names the gap or milestone (ADR-0030)."""


# --- parameters --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class EngineParams:
    """Engine parameters read from one `ModelConfig` (ADR-0030). Values of switched-off channels may be None.

    firesale_impact theta (dimensionless), firesale_depth (CHF mn): one value for every asset class.
    run_threshold tau_run on NW / RWA, run_share omega per step; deadweight_rate c_dw (share of t = 0 total
    assets); solvency_threshold f_E; funding_drop = share of customer deposits leaving at step 1 for shock
    types `liquidity` / `combined`; steps = T (maximum rounds); convergence_tol (ADR-0029 pt 7).
    ai_signal: AI-signal parameters (None = channel off, ADR-0035); observable: public stress index
    (ADR-0035 pt 1); public_run / public_run_threshold: runs triggered by the public distress signal
    S_{t-1} > s_run (robustness row, ADR-0036; public_run False = main specification).
    housing: housing-channel parameters incl. the scenario's house-price fall (None = channel off, ADR-0040).
    pd_bias: PD-bias channel parameters (None = channel off; spec 2.2, ADR-0052, ADR-0054).
    """

    shock_type: str
    funding_drop: float
    clearing: bool
    firesale_on: bool
    firesale_impact: float | None
    firesale_depth: float | None
    run_on: bool
    run_threshold: float | None
    run_share: float | None
    default_costs: bool
    deadweight_rate: float | None
    solvency_threshold: float
    steps: int
    convergence_tol: float
    ai_signal: SignalParams | None
    observable: str
    public_run: bool
    public_run_threshold: float | None
    housing: HousingParams | None
    pd_bias: PDBiasParams | None

    @classmethod
    def from_config(cls, config: ModelConfig) -> EngineParams:
        """Read and check the parameters; raise EngineConfigError for anything engine.run cannot run."""
        ch = config.channels
        housing = None
        if ch.housing:
            try:
                housing = HousingParams.from_config(config)
            except HousingConfigError as exc:
                raise EngineConfigError(str(exc)) from None
        if config.contagion != "eisenberg_noe":
            raise EngineConfigError(f"contagion {config.contagion!r} is a robustness variant that needs its "
                                    "own loop (ADR-0002: never stacked on Eisenberg-Noe); not implemented")
        if config.firesale.price_impact_form != "exponential":
            raise EngineConfigError(f"price_impact_form {config.firesale.price_impact_form!r} is not "
                                    "implemented (spec 5.2 exponential form only)")
        fs, dr, fl = config.firesale, config.deposit_run, config.failure
        if ch.firesale and (fs.impact is None or fs.depth is None):
            raise EngineConfigError("channels.firesale is on but firesale.impact / firesale.depth are null: "
                                    "no sourced value (G64); give explicit values or switch the channel off")
        if ch.run and (dr.capital_threshold is None or dr.outflow_share is None):
            raise EngineConfigError("channels.run is on but deposit_run.capital_threshold / outflow_share "
                                    "are null: no sourced value (G65); give explicit values or switch it off")
        if ch.default_costs and fl.deadweight_cost_rate is None:
            raise EngineConfigError("channels.default_costs is on but failure.deadweight_cost_rate is null: "
                                    "no sourced value (G67); give an explicit value or switch it off")
        ai_params = None
        if ch.ai_signal:
            ai = config.ai_signal
            missing = {"G83": [k for k in ("reaction_threshold", "noise_scale") if getattr(ai, k) is None],
                       "G84": [k for k in ("lending_cut", "securities_sale") if getattr(ai, k) is None]}
            if any(missing.values()):
                keys = [k for v in missing.values() for k in v]
                gaps = ", ".join(g for g, v in missing.items() if v)
                raise EngineConfigError(f"channels.ai_signal is on but ai_signal {keys} are null: no sourced "
                                        f"value ({gaps}); give explicit values or switch the channel off")
            assert ai.reaction_threshold is not None and ai.noise_scale is not None
            assert ai.lending_cut is not None and ai.securities_sale is not None
            ai_params = SignalParams(reaction_threshold=ai.reaction_threshold, noise_scale=ai.noise_scale,
                                     lending_cut=ai.lending_cut, securities_sale=ai.securities_sale)
        public_run = ch.run and dr.on_public_signal
        if public_run and dr.signal_threshold is None:
            raise EngineConfigError("deposit_run.on_public_signal is on but deposit_run.signal_threshold is "
                                    "null: no sourced value (G85); give an explicit value (robustness row) "
                                    "or keep the main specification (on_public_signal: false)")
        try:
            f_e = resolve_solvency_threshold(fl.solvency_threshold)
        except ValueError as exc:
            raise EngineConfigError(str(exc)) from None
        pd_params = None
        if getattr(config.policy, "name", None) == "concentration_addon" and not ch.pd_bias:
            raise EngineConfigError("concentration_addon needs channels.pd_bias and pd_bias.uses.capital on "
                                    "(ADR-0098 pt 6)")
        if ch.pd_bias:
            from financeos.credit.pdbias import PDBiasConfigError, PDBiasParams
            try:
                pd_params = PDBiasParams.from_config(config, f_e)
            except PDBiasConfigError as exc:
                raise EngineConfigError(str(exc)) from None
        return cls(shock_type=config.shock.type, funding_drop=config.shock.funding_drop, clearing=ch.clearing,
                   firesale_on=ch.firesale, firesale_impact=fs.impact, firesale_depth=fs.depth,
                   run_on=ch.run, run_threshold=dr.capital_threshold, run_share=dr.outflow_share,
                   default_costs=ch.default_costs, deadweight_rate=fl.deadweight_cost_rate,
                   solvency_threshold=f_e, steps=config.time.steps,
                   convergence_tol=config.time.convergence_tol, ai_signal=ai_params,
                   observable=config.public_signal.observable, public_run=public_run,
                   public_run_threshold=dr.signal_threshold if public_run else None, housing=housing,
                   pd_bias=pd_params)

    def firesale(self, n_classes: int) -> FireSaleParams:
        """Fire-sale parameters for `n_classes` classes. Channel off without values: theta 0, depth 1 (not
        parameter values: with enabled=False the impact is 0 whatever they are, ADR-0026 pt 6)."""
        impact = 0.0 if self.firesale_impact is None else self.firesale_impact
        depth = 1.0 if self.firesale_depth is None else self.firesale_depth
        return FireSaleParams(np.full(n_classes, impact), np.full(n_classes, depth), enabled=self.firesale_on)

    @property
    def run(self) -> RunParams:
        """Run parameters; channel off without values: placeholders that are never read (enabled=False)."""
        tau = 0.0 if self.run_threshold is None else self.run_threshold
        share = 0.0 if self.run_share is None else self.run_share
        return RunParams(capital_threshold=tau, outflow_share=share, enabled=self.run_on)

    @property
    def funding_shock(self) -> bool:
        return self.shock_type in FUNDING_SHOCK_TYPES

    @property
    def ai_on(self) -> bool:
        return self.ai_signal is not None

    @property
    def housing_on(self) -> bool:
        return self.housing is not None

    @property
    def pd_bias_on(self) -> bool:
        return self.pd_bias is not None

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


# --- shock input -------------------------------------------------------------------------------------------


class ShockInput(Protocol):
    """Shock input of a run (ADR-0029 pt 2): `DirectLossShock` or `credit.decisions.CreditShock`.

    last_step: last step with a scheduled credit loss (>= 1). check_run(config, state): raise ValueError if
    the input was not built for this run's config / state (ADR-0034 pt 3; called before step 1).
    credit_losses(t, state, rng) returns the (mortgage, corporate) direct losses of step t per node, CHF mn
    (zero after last_step); called for t = 1, 2, ... with the same generator. fingerprint(): sha256 of the
    shock's inputs for the manifest.
    """

    @property
    def last_step(self) -> int: ...

    def check_run(self, config: ModelConfig, state: SystemState) -> None: ...

    def credit_losses(self, t: int, state: SystemState,
                      rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]: ...

    def fingerprint(self) -> str: ...


def _schedule(x: Any, name: str) -> np.ndarray:
    a = np.array(x, dtype=float, copy=True)
    if a.ndim == 1:
        a = a[None, :]
    if a.ndim != 2 or a.shape[0] < 1 or a.shape[1] < 1:
        raise ValueError(f"{name} must have shape (n,) or (steps, n)")
    if not np.all(np.isfinite(a)) or np.any(a < 0):
        raise ValueError(f"{name} must be finite and non-negative")
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class DirectLossShock:
    """Direct credit losses per node (CHF mn), the M2 shock input (ADR-0029 pt 2).

    mortgage_loss, corporate_loss: shape (n,) = all at step 1, or (S, n) = row s at step s + 1. Each loss must
    not exceed the loan book at its step (checked when booked). Deterministic: `rng` is not used.
    """

    mortgage_loss: Any
    corporate_loss: Any

    def __post_init__(self) -> None:
        m = _schedule(self.mortgage_loss, "mortgage_loss")
        c = _schedule(self.corporate_loss, "corporate_loss")
        if m.shape != c.shape:
            raise ValueError("mortgage_loss and corporate_loss must have the same shape")
        object.__setattr__(self, "mortgage_loss", m)
        object.__setattr__(self, "corporate_loss", c)

    @classmethod
    def none(cls, n: int) -> DirectLossShock:
        """No credit loss (one step of zeros)."""
        return cls(np.zeros(n), np.zeros(n))

    @property
    def last_step(self) -> int:
        return int(self.mortgage_loss.shape[0])

    def check_run(self, config: ModelConfig, state: SystemState) -> None:
        """Only the node count can be checked (the losses are given, not built from the config)."""
        if self.mortgage_loss.shape[1] != state.n:
            raise ValueError(f"shock has {self.mortgage_loss.shape[1]} nodes, state has {state.n}")

    def credit_losses(self, t: int, state: SystemState,
                      rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        if self.mortgage_loss.shape[1] != state.n:
            raise ValueError(f"shock has {self.mortgage_loss.shape[1]} nodes, state has {state.n}")
        if t < 1:
            raise ValueError("steps start at 1")
        if t > self.last_step:
            return np.zeros(state.n), np.zeros(state.n)
        return self.mortgage_loss[t - 1].copy(), self.corporate_loss[t - 1].copy()

    def fingerprint(self) -> str:
        return digest("DirectLossShock", self.mortgage_loss, self.corporate_loss)


# --- results -----------------------------------------------------------------------------------------------


def _ro(x: Any, dtype: Any = float) -> np.ndarray:
    a = np.array(x, dtype=dtype, copy=True)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class StepRecord:
    """Channel bookkeeping of one step (CHF mn per node unless stated; ADR-0029 pt 8).

    credit_loss: direct losses booked; net_worth_pre: NW of the valuation clearing (run trigger input);
    run_triggered: banks with a run this step; funding_outflow, run_outflow: demanded before the deposit cap;
    outflow: total demanded (capped at deposits); paid_buffer; sale_demand = outflow - paid_buffer (fire-sale
    demand); proceeds; sold[i, k] units; mtm_loss (all holders); unmet (stays owed); prices after the round
    (per class); payments, net_worth: end-of-step clearing; newly_failed; deadweight.
    AI signal and lending (ADR-0035, ADR-0037): signal_read = S_{t-1} read in this step; lending = sample
    banks not failed at the start of the step; ai_reacted = reacting banks (all False with the channel off);
    ai_target = target sale fraction per node; lending_capacity = capacity as a share of the no-shock
    capacity.
    Housing (ADR-0040): hpi = index HPI_t used for this step's losses (1 with the channel off); mortgage_lgd =
    LGD(HPI_t) and credit_growth = g_t of this step (both NaN with the channel off).
    """

    step: int
    credit_loss: np.ndarray
    net_worth_pre: np.ndarray
    run_triggered: np.ndarray
    funding_outflow: np.ndarray
    run_outflow: np.ndarray
    outflow: np.ndarray
    paid_buffer: np.ndarray
    sale_demand: np.ndarray
    proceeds: np.ndarray
    sold: np.ndarray
    mtm_loss: np.ndarray
    unmet: np.ndarray
    prices: np.ndarray
    payments: np.ndarray
    net_worth: np.ndarray
    newly_failed: np.ndarray
    deadweight: np.ndarray
    signal_read: float
    lending: np.ndarray
    ai_reacted: np.ndarray
    ai_target: np.ndarray
    lending_capacity: float
    hpi: float
    mortgage_lgd: float
    credit_growth: float


@dataclass(frozen=True)
class PDBiasResult:
    """PD-bias channel record of one run (spec 2.2.10, ADR-0052 pt 14, ADR-0054). Per node (sample banks; rest
    nodes carry no value): views = `credit.pdbias.CapitalViews` (PDs, coverage, EAD, RWA^rep / RWA^true,
    equity change, provisions); net_worth_0 = NW of the t = 0 clearing (after any capital response);
    breach_rep / breach_true[t - 1, i]: NW_i(t) <= f_E RWA^v_i after the step-t clearing (diagnostic flags,
    on the path the trigger view produced); f_e: f_E; trigger_view: which view set the failure and run flags.
    """

    views: CapitalViews
    net_worth_0: np.ndarray
    breach_rep: np.ndarray
    breach_true: np.ndarray
    f_e: float
    trigger_view: str


PD_BASE = ("RG", "RG_share", "TS_rep_0", "TS_true_0", "TS_rep_T", "TS_true_T", "HS", "F_n_true", "F_a_true",
           "HF", "F_n_rep_view", "DL_true_breaches", "DL_never_reported", "DL_lag_sum", "Req_true",
           "Req_uncovered", "RG_A", "RG_H", "HS_A", "HS_H", "n_rwa_true_nonpos", "n_gap_bound")
PD_SHARED = ("PG", "dE", "n_irb", "n_irb_A", "n_irb_H")
PD_REQUIREMENT = ("TS_req_rep_0", "TS_req_true_0", "TS_req_rep_T", "TS_req_true_T", "HS_req", "F_n_req_rep",
                  "F_n_req_true", "DL_req_true_breaches", "DL_req_never_reported", "DL_req_lag_sum",
                  "HB_min_undetected", "n_req", "n_req_missing")
ECON = "_econ"
# regulatory measure under the existing names (ADR-0057 pt 4), economic with suffix _econ, requirement view
PD_OUTCOMES = (*PD_BASE, *PD_SHARED, *(f"{k}{ECON}" for k in PD_BASE), *PD_REQUIREMENT)


def breach_flags(nw_path: np.ndarray, bank: np.ndarray, threshold: np.ndarray) -> np.ndarray:
    """(steps, n): sample bank i breaches NW_i(t) <= threshold_i after the step-t clearing (NaN threshold ->
    no breach)."""
    return np.asarray(bank & (nw_path <= threshold))


def _nw_path(records: tuple[StepRecord, ...], n: int) -> np.ndarray:
    return np.array([r.net_worth for r in records]).reshape(len(records), n)


def _first_step(flags: np.ndarray) -> np.ndarray:
    """First step (1-based) with a True flag per node, -1 if none; flags (steps, n)."""
    if flags.shape[0] == 0:
        return np.full(flags.shape[1], -1)
    hit = flags.any(axis=0)
    return np.where(hit, np.argmax(flags, axis=0) + 1, -1)


SCALAR_OUTCOMES = ("L_sys", "L_shareholders_banks", "L_shareholders_rest", "L_ext", "L_senior",
                   "L_deadweight", "direct_credit_loss", "mtm_loss", "F_n", "F_a", "F_solvency",
                   "F_liquidity", "TTF", "LiqShort", "clearing_shortfall", "ros_insolvent", "steps",
                   "dCredit", "HPI")


@dataclass(frozen=True)
class RunResult:
    """Outcome of one run (spec 7, ADR-0029 pt 8). Amounts CHF mn; never reduced to one number.

    loss: L_sys components relative to the t = 0 clearing of the input state (same clearing mode).
    failed_solvency / failed_liquidity: final flags per node; failure_step: first failure step (-1 = none).
    unmet: (steps run, n) unmet need per step; price_path: (steps run + 1, K) prices from t = 0.
    payments, net_worth: final clearing; initial_total_assets: t = 0 book total assets (for F_a, deadweight).
    stationary: stopped at a fixed point before T (ADR-0029 pt 7); steps: steps run; horizon: T.
    public_signal: (steps run + 1,) public stress index S_0..S_steps (ADR-0035 pt 1); lending, ai_reacted:
    (steps run, n) lending set and AI reactions per step; ai_misreading: log misreading per node (None with
    the channel off); d_credit: dCredit, change in new-lending capacity vs the no-shock run (ADR-0037).
    hpi_path: (steps run + 1,) house-price index HPI_0..HPI_steps; hpi_horizon: HPI_T at the horizon
    (continued with the repeating credit growth after an early stop); both 1 with the housing channel off
    (ADR-0040 pt 8).
    """

    labels: tuple[str, ...]
    node_type: tuple[str, ...]
    asset_classes: tuple[str, ...]
    is_bank: np.ndarray
    loss: LossBreakdown
    direct_credit_loss: float
    mtm_loss: float
    failed_solvency: np.ndarray
    failed_liquidity: np.ndarray
    failure_step: np.ndarray
    ros_insolvent: tuple[str, ...]
    unmet: np.ndarray
    price_path: np.ndarray
    payments: np.ndarray
    p_bar: np.ndarray
    net_worth: np.ndarray
    initial_total_assets: np.ndarray
    steps: int
    horizon: int
    stationary: bool
    records: tuple[StepRecord, ...]
    final_state: SystemState
    manifest: Mapping[str, Any]
    public_signal: np.ndarray
    lending: np.ndarray
    ai_reacted: np.ndarray
    ai_misreading: np.ndarray | None
    d_credit: float
    hpi_path: np.ndarray
    hpi_horizon: float
    pd_bias: PDBiasResult | None = None

    @property
    def failed(self) -> np.ndarray:
        return self.failed_solvency | self.failed_liquidity

    @property
    def l_sys(self) -> float:
        return self.loss.total

    @property
    def n_failed(self) -> int:
        """F_n: number of failed sample banks (rest nodes never fail)."""
        return int(self.failed.sum())

    @property
    def failed_asset_share(self) -> float:
        """F_a: t = 0 total assets of failed sample banks / of all sample banks."""
        a = self.initial_total_assets
        return float(a[self.failed].sum() / a[self.is_bank].sum())

    @property
    def ttf(self) -> float:
        """Time to first failure in steps; inf if no bank fails."""
        hit = self.failure_step[self.failure_step > 0]
        return float(hit.min()) if hit.size else float("inf")

    @property
    def liq_short(self) -> float:
        """LiqShort: unmet need summed over steps and nodes (CHF mn)."""
        return float(self.unmet.sum())

    @property
    def clearing_shortfall(self) -> float:
        """Unpaid junior obligations sum(p_bar - p) at the end (zero with clearing off)."""
        return float((self.p_bar - self.payments).sum())

    def outcomes(self) -> dict[str, float]:
        """Scalar outcome vector (names in SCALAR_OUTCOMES) plus the final price of every class."""
        lb = self.loss
        out = {"L_sys": lb.total, "L_shareholders_banks": lb.shareholders_banks,
               "L_shareholders_rest": lb.shareholders_rest, "L_ext": lb.ext, "L_senior": lb.senior,
               "L_deadweight": lb.deadweight, "direct_credit_loss": self.direct_credit_loss,
               "mtm_loss": self.mtm_loss, "F_n": float(self.n_failed), "F_a": self.failed_asset_share,
               "F_solvency": float(self.failed_solvency.sum()),
               "F_liquidity": float(self.failed_liquidity.sum()),
               "TTF": self.ttf, "LiqShort": self.liq_short, "clearing_shortfall": self.clearing_shortfall,
               "ros_insolvent": float(len(self.ros_insolvent)), "steps": float(self.steps),
               "dCredit": self.d_credit, "HPI": self.hpi_horizon}
        for k, name in enumerate(self.asset_classes):
            out[f"price_{name}"] = float(self.price_path[-1, k])
        return out

    def pd_outcomes(self, views: CapitalViews | None = None) -> dict[str, float]:
        """PD-bias outcomes (spec 2.2.10, names in PD_OUTCOMES; ADR-0054, ADR-0060), {} with the channel off.

        views: the run's own views (default) or another configuration's views of the same run, valid when the
        run's state is untouched by the channel (a main view; ADR-0060 pt 10). Breach flags come from the
        recorded net-worth path. Regulatory measure (floors in both views, ADR-0057) under the plain names,
        economic measure with suffix `_econ`. RG = sum f_E (RWA^true - RWA^rep) (CHF mn), RG_share = sum
        (RWA^true - RWA^rep) / sum RWA^rep; TS^v at t = 0 and T = sum max(0, f_E RWA^v - NW); HS = TS^true(T)
        - TS^rep(T); F_n_true / F_a_true: banks failed in the run or breaching the true minimum at some step;
        HF = F_n_true - F_n; F_n_rep_view: the same for the reported view; DL_*: true breaches, those never
        breached in the reported view, and the summed lag (first reported - first true step) over the others;
        PG = sum (P^true - P^rep) (0 with the use off); Req_true / Req_uncovered: sum over IRB banks of f_E
        RWA^true and of max(0, f_E RWA^true - f_E RWA^rep); dE: total capital-response equity change; n_irb:
        banks with IRB coverage. Group values (A = adopters, H = in-house) with the number of IRB banks behind
        them: suppressed below 3 when reported (G52). Requirement view (ADR-0058, regulatory views, banks with
        r_i): TS_req at t = 0 and T, HS_req, F_n_req_* (banks breaching r_i in that view), DL_req_*,
        HB_min_undetected (banks with r_i: true breach of f_E without a reported breach of r_i at or before
        that step), n_req / n_req_missing."""
        pb = self.pd_bias
        if pb is None:
            return {}
        v = pb.views if views is None else views
        f = pb.f_e
        bank = np.asarray(self.is_bank, bool)
        nw_path = _nw_path(self.records, len(bank))
        failed = self.failed & bank
        a = self.initial_total_assets
        irb = v.irb_bank & bank
        adopt = np.asarray(v.adopter, bool) & bank
        house = bank & ~adopt
        addon = np.where(bank, np.asarray(v.addon, dtype=float), 0.0)

        def ts(rwa: np.ndarray, nw: np.ndarray, r: Any = f) -> np.ndarray:
            return np.where(bank, np.maximum(0.0, r * rwa - nw), 0.0)

        def measure(rep_v: np.ndarray, tru_v: np.ndarray, bound: np.ndarray
                    ) -> tuple[dict[str, float], np.ndarray]:
            rep = np.where(bank, rep_v, 0.0)
            tru = np.where(bank, tru_v, 0.0)
            ts_rep_t, ts_true_t = ts(rep, self.net_worth), ts(tru, self.net_worth)
            first_rep = _first_step(breach_flags(nw_path, bank, f * rep))
            first_true = _first_step(breach_flags(nw_path, bank, f * tru))
            true_set = failed | (first_true > 0)
            rep_set = failed | (first_rep > 0)
            both = (first_true > 0) & (first_rep > 0)
            req_t = f * tru
            unc = np.where(irb, np.maximum(0.0, req_t - (f + addon) * rep), 0.0)  # ADR-0098 pt 3
            rg_i = f * (tru - rep)
            hs_i = ts_true_t - ts_rep_t
            return {"RG": float(rg_i.sum()), "RG_share": float((tru - rep).sum() / rep.sum()),
                    "TS_rep_0": float(ts(rep, pb.net_worth_0).sum()),
                    "TS_true_0": float(ts(tru, pb.net_worth_0).sum()),
                    "TS_rep_T": float(ts_rep_t.sum()), "TS_true_T": float(ts_true_t.sum()),
                    "HS": float(ts_true_t.sum() - ts_rep_t.sum()),
                    "F_n_true": float(true_set.sum()), "F_a_true": float(a[true_set].sum() / a[bank].sum()),
                    "HF": float(true_set.sum() - self.n_failed), "F_n_rep_view": float(rep_set.sum()),
                    "DL_true_breaches": float((first_true > 0).sum()),
                    "DL_never_reported": float(((first_true > 0) & (first_rep < 0)).sum()),
                    "DL_lag_sum": float((first_rep - first_true)[both].sum()),
                    "Req_true": float(req_t[irb].sum()), "Req_uncovered": float(unc.sum()),
                    "RG_A": float(rg_i[adopt].sum()), "RG_H": float(rg_i[house].sum()),
                    "HS_A": float(hs_i[adopt].sum()), "HS_H": float(hs_i[house].sum()),
                    "n_rwa_true_nonpos": float((bank & ~(tru > 0)).sum()),
                    "n_gap_bound": float((np.asarray(bound) & bank).sum())}, first_true

        reg, first_true = measure(v.rwa_rep, v.rwa_true, v.gap_bound)
        econ, _ = measure(v.rwa_rep_econ, v.rwa_true_econ, v.gap_bound_econ)
        pg = 0.0
        if not np.all(np.isnan(v.provision_true)):
            pg = float(np.nansum(v.provision_true - v.provision_rep))
        shared = {"PG": pg, "dE": float(v.equity_change.sum()), "n_irb": float(irb.sum()),
                  "n_irb_A": float((irb & adopt).sum()), "n_irb_H": float((irb & house).sum())}
        # requirement view (ADR-0058; diagnostic thresholds r_i on the regulatory views)
        r = np.asarray(v.requirement, dtype=float)
        off = np.asarray(v.requirement_offset, dtype=float)  # ADR-0084: regulatory capital - book equity
        has_r = bank & np.isfinite(r)
        rr = np.where(has_r, r, np.nan)
        rep = np.where(bank, v.rwa_rep, 0.0)
        tru = np.where(bank, v.rwa_true, 0.0)

        def ts_req(rwa: np.ndarray, nw: np.ndarray) -> float:
            return float(np.where(has_r, np.maximum(0.0, np.nan_to_num(rr) * rwa - (nw + off)), 0.0).sum())

        fr_rep = _first_step(breach_flags(nw_path + off, has_r, rr * rep))
        fr_true = _first_step(breach_flags(nw_path + off, has_r, rr * tru))
        both = (fr_true > 0) & (fr_rep > 0)
        # early warning on one numerator (ADR-0089): the true 8% breach is measured on the same K as the r_i
        # breach (NW + offset); with book_equity the offset is 0 and this is the pd_pilot_v2 definition
        first_true_k = _first_step(breach_flags(nw_path + off, bank, f * tru))
        undetected = has_r & (first_true_k > 0) & ((fr_rep < 0) | (fr_rep > first_true_k))
        req = {"TS_req_rep_0": ts_req(rep, pb.net_worth_0), "TS_req_true_0": ts_req(tru, pb.net_worth_0),
               "TS_req_rep_T": ts_req(rep, self.net_worth), "TS_req_true_T": ts_req(tru, self.net_worth)}
        req["HS_req"] = req["TS_req_true_T"] - req["TS_req_rep_T"]
        req.update({"F_n_req_rep": float((fr_rep > 0).sum()), "F_n_req_true": float((fr_true > 0).sum()),
                    "DL_req_true_breaches": float((fr_true > 0).sum()),
                    "DL_req_never_reported": float(((fr_true > 0) & (fr_rep < 0)).sum()),
                    "DL_req_lag_sum": float((fr_rep - fr_true)[both].sum()),
                    "HB_min_undetected": float(undetected.sum()), "n_req": float(has_r.sum()),
                    "n_req_missing": float((bank & ~np.isfinite(r)).sum())})
        out = {**reg, **shared, **{f"{k}{ECON}": x for k, x in econ.items()}, **req}
        return {k: out[k] for k in PD_OUTCOMES}


# --- the loop ----------------------------------------------------------------------------------------------


def _check_config_matches_state(config: ModelConfig, state: SystemState) -> None:
    n_banks = int(state.is_bank.sum())
    if n_banks != config.n_banks:
        raise EngineConfigError(f"config n_banks = {config.n_banks} but the state has {n_banks} sample banks "
                                "(G73); the manifest would misreport the run")
    has_rest = bool(state.is_rest.any())
    if has_rest != config.include_rest_of_system:
        raise EngineConfigError(f"config include_rest_of_system = {config.include_rest_of_system} but the "
                                f"state {'has' if has_rest else 'has no'} rest-of-system nodes")


def _check_initial(state: SystemState) -> None:
    if (np.any(state.cum_credit_loss != 0) or np.any(state.cum_mtm_loss != 0) or np.any(state.sold != 0)
            or state.failed.any()):
        raise ValueError("state must be a t = 0 state: no bookkeeping, no failure flag (ADR-0029 pt 1)")


def with_network(state: SystemState, network: Any) -> SystemState:
    """The state with network X (X[i, j] = i lends to j) as its liabilities X^T. X must be finite,
    non-negative, zero-diagonal and reproduce the state's network marginals (rtol 1e-9 of the largest
    balance sheet), so no balance sheet changes beyond that tolerance (ADR-0029 pt 1)."""
    X = np.asarray(network, dtype=float)
    if X.shape != (state.n, state.n):
        raise ValueError(f"network must be ({state.n}, {state.n})")
    if not np.all(np.isfinite(X)) or np.any(X < 0):
        raise ValueError("network must be finite and non-negative")
    if np.any(np.diag(X) != 0):
        raise ValueError("network must have a zero diagonal")
    atol = STATE_RTOL * max(float(np.max(np.abs(state.total_assets), initial=0.0)), 1.0)
    for got, want, side in ((X.sum(axis=1), state.network_claims, "row (claims)"),
                            (X.sum(axis=0), state.network_liabilities, "column (liabilities)")):
        if not np.allclose(got, want, rtol=0.0, atol=atol):
            raise ValueError(f"network {side} sums do not match the state's marginals")
    return state.replace(network=X.T.copy())


def _state_digest(state: SystemState) -> str:
    return digest(*(getattr(state, f.name) for f in dataclasses.fields(state)))


def _seed(seed: Any) -> int:
    if isinstance(seed, bool) or not isinstance(seed, int | np.integer) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    return int(seed)


def run(config: ModelConfig, state: SystemState, network: Any, shock: ShockInput, seed: int, *,
        data_hashes: Mapping[str, str] | None = None, irb: IRBCoverage | None = None) -> RunResult:
    """One deterministic run (spec 6.1, ADR-0029). See the module docstring for the order of a step.

    config: one ModelConfig (grid cell); state: t = 0 SystemState; network: X (i lends to j), CHF mn, with the
    state's marginals; shock: ShockInput (DirectLossShock or CreditShock); seed: non-negative int (generator
    for the shock input); data_hashes: provenance of the inputs (bank-table digest, snapshot), copied to the
    manifest; irb: the bank table's IRB coverage and provision basis (`credit.pdbias.IRBCoverage`), required
    with the PD-bias channel on (spec 2.2.4).
    Raises EngineConfigError if the config cannot be run, ValueError on inconsistent inputs.
    """
    params = EngineParams.from_config(config)
    seed = _seed(seed)
    _check_config_matches_state(config, state)
    _check_initial(state)
    shock.check_run(config, state)
    if params.ai_on and not isinstance(shock, TechnologySource):
        raise EngineConfigError("channels.ai_signal is on but the shock input has no technology assignment "
                                f"({type(shock).__name__}): the AI-signal channel needs the credit layer "
                                "(credit.decisions.CreditShock), ADR-0035 pt 10")
    hp = params.housing
    lgd_m = float("nan")
    if hp is not None:
        if not isinstance(shock, CollateralSource):
            raise EngineConfigError("channels.housing is on but the shock input has no mortgage LGD "
                                    f"({type(shock).__name__}): the housing channel rescales the credit "
                                    "layer's mortgage losses (credit.decisions.CreditShock), ADR-0040 pt 6")
        lgd_m = float(shock.mortgage_lgd)
        try:
            hp.check_anchor(lgd_m)
        except HousingConfigError as exc:
            raise EngineConfigError(str(exc)) from None
    pdp = params.pd_bias
    if pdp is not None:
        from financeos.credit.decisions import CreditShock
        if not isinstance(shock, CreditShock):
            raise EngineConfigError("channels.pd_bias is on but the shock input has no model draws "
                                    f"({type(shock).__name__}): the PD-bias channel needs the credit layer "
                                    "(credit.decisions.CreditShock), spec 2.2")
        if irb is None:
            raise EngineConfigError("channels.pd_bias is on but no IRB coverage was given (run(..., "
                                    "irb=...), credit.pdbias.IRBCoverage.from_table of the bank table, "
                                    "ADR-0052 pt 9)")
    s0 = with_network(state, network)
    n, k = s0.n, len(s0.asset_classes)
    fs_params, run_params = params.firesale(k), params.run
    rng = np.random.default_rng(seed)
    pre_losses: tuple[np.ndarray, np.ndarray] | None = None
    views: CapitalViews | None = None
    if pdp is not None:
        # The realization is drawn before the t = 0 clearing (the capital response changes t = 0 equity). It
        # is the same first use of the same generator as step 1 of the loop, on the same state, so the 2.1
        # draws, the lending record and the losses are unchanged (ADR-0054 pt 2).
        from financeos.credit.pdbias import PDBiasConfigError, capital_views
        assert irb is not None
        pre_losses = shock.credit_losses(1, s0, rng)
        realization = shock.realization  # type: ignore[attr-defined]  # CreditShock, checked above
        try:
            views = capital_views(pdp, shock.params, realization, s0, irb, seed)  # type: ignore[attr-defined]
        except PDBiasConfigError as exc:
            raise EngineConfigError(str(exc)) from None
        if not pdp.main_view:  # main specification: the t = 0 state is untouched (ADR-0052 pt 7)
            if pdp.capital_response != "none":  # equity <-> other liabilities, assets unchanged (pt 8)
                left = s0.other_liabilities - views.equity_change
                if np.any(s0.is_bank & (views.addon > 0) & (left < 0)):  # ADR-0098 pt 4 (G167)
                    raise EngineConfigError("capital response: the equity raised exceeds the other "
                                            "liabilities of a bank carrying the add-on (ADR-0098 pt 4); "
                                            "lower the add-on")
                s0 = s0.replace(other_liabilities=left)
            trigger_rwa = views.rwa_rep if pdp.trigger_view == "reported" else views.rwa_true
            if np.any(s0.is_bank & ~(trigger_rwa > 0)):  # ADR-0054 pt 5, G128
                raise ValueError(f"pd_bias trigger view {pdp.trigger_view!r}: RWA <= 0 for a sample bank "
                                 "(the pool-PD IRB gap exceeds its RWA; G128); the run cannot set flags "
                                 "on it")
            s0 = s0.replace(rwa=np.where(s0.is_bank, trigger_rwa, s0.rwa))
    base = clear(s0, enabled=params.clearing)
    a0 = s0.total_assets
    if a0[s0.is_bank].sum() <= 0:
        raise ValueError("sample banks need positive total assets (F_a)")
    scale = max(float(np.max(np.abs(a0), initial=0.0)), 1.0)
    last_step = int(shock.last_step)
    if last_step < 1:
        raise ValueError("shock.last_step must be >= 1")
    # AI signal and lending capacity (ADR-0035..0037): t = 0 references
    h0_class, p0, h0_units = s0.holdings.sum(axis=0), s0.prices.copy(), s0.holdings.sum(axis=1)
    weights = np.where(s0.is_bank, s0.mortgages + s0.corporate_loans, 0.0)
    ai = params.ai_signal
    cut = ai.lending_cut if ai is not None else 0.0
    misread: np.ndarray | None = None
    signal = [0.0]  # S_0 = 0
    lend_rows: list[np.ndarray] = []
    react_rows: list[np.ndarray] = []
    capacities: list[float] = []
    # housing channel (ADR-0040): index HPI_0 = 1, credit growth g_0 = 0, t = 0 mortgage books as weights
    hpi = [1.0]
    growth = 0.0

    s = s0
    post = base
    records: list[StepRecord] = []
    prices = [s0.prices.copy()]
    unmet_rows: list[np.ndarray] = []
    failure_step = np.full(n, -1, dtype=int)
    deadweight_total = 0.0
    stationary = False
    for t in range(1, params.steps + 1):
        lend = s.is_bank & ~s.failed  # lending set: not failed at the start of the step (ADR-0034)
        # (a) direct credit losses of this step
        step_losses = pre_losses if (t == 1 and pre_losses is not None) else shock.credit_losses(t, s, rng)
        m, c = (np.asarray(x, dtype=float) for x in step_losses)
        if m.shape != (n,) or c.shape != (n,):
            raise ValueError("shock credit losses must have one value per node")
        if params.shock_type == "liquidity" and (np.any(m != 0) or np.any(c != 0)):
            raise ValueError("a liquidity shock has no credit losses (ADR-0029 pt 2)")
        # (a0) housing update before the step's losses, then mortgage losses at LGD(HPI_t) (ADR-0040 pts 2, 5)
        hpi_t, lgd_t, growth_t = hpi[-1], float("nan"), float("nan")
        if hp is not None:
            drop = hp.scenario_drop if t == HOUSING_SHOCK_STEP else 0.0
            hpi_t = update_hpi(hpi[-1], hp.credit_elasticity, growth, drop)
            lgd_t = hp.lgd(hpi_t, lgd_m)
            m = m * (lgd_t / lgd_m)  # LGD(1) / LGD_m = 1.0 exactly: an index at 1 changes nothing
        s = apply_credit_losses(s, m, c)
        # (a') AI-signal reactions on S_{t-1} (ADR-0035 pts 2-7); executed in (d)
        target: np.ndarray | None = None
        reacting = np.zeros(n, dtype=bool)
        if ai is not None:
            if misread is None:
                profile = shock.technology_profile()  # type: ignore[attr-defined]  # TechnologySource, checked
                if profile.n != n:
                    raise ValueError(f"technology profile has {profile.n} nodes, state has {n}")
                misread = misreading(seed, profile, ai.noise_scale)
            reacting = reactions(signal[-1], misread, ai.reaction_threshold, lend)
            target = target_fraction(s.holdings, h0_units, ai.securities_sale, reacting)
        capacity = lending_capacity(weights, lend, reacting, cut)
        if hp is not None:  # this step's credit growth moves the index at t + 1 (ADR-0040 pt 3)
            growth_t = credit_growth(s0.mortgages, node_capacity(s0.is_bank, lend, reacting, cut),
                                     hp.origination_rate)
        # (b) valuation clearing: NW after this step's losses (run trigger, ADR-0027 pt 3)
        pre = clear(s, enabled=params.clearing)
        # (c) deposit flows (public distress signal flags every sample bank: robustness row, ADR-0036)
        funding = (funding_shock_outflow(s, params.funding_drop)
                   if params.funding_shock and t == FUNDING_SHOCK_STEP else np.zeros(n))
        flagged = None
        if params.public_run:
            assert params.public_run_threshold is not None
            flagged = s.is_bank & (signal[-1] > params.public_run_threshold)
        run_o = run_outflow(s, pre.net_worth, run_params, flagged)
        out = total_outflow(s, funding, run_o)
        # (d) buffer -> fire-sale round (liquidity need and AI target sales) -> unmet
        liq = meet_outflows(s, out, fs_params, target)
        s = liq.state
        # (e) clearing after the mark-to-market, (f) failure checks and deadweight costs
        post = clear(s, enabled=params.clearing)
        chk = check_failures(s, post, liq.unmet, liq.outflow, params.solvency_threshold)
        dw = deadweight_costs(a0, chk.newly_failed, params.deadweight_rate or 0.0,
                              enabled=params.default_costs)
        s = apply_failures(s, chk)
        failure_step = np.where(chk.newly_failed, t, failure_step)
        deadweight_total += float(dw.sum())
        prices.append(s.prices.copy())
        unmet_rows.append(liq.unmet.copy())
        signal_read = signal[-1]
        signal.append(public_index(s, h0_class, p0, a0, params.observable))
        lend_rows.append(lend)
        react_rows.append(reacting)
        capacities.append(capacity)
        hpi.append(hpi_t)
        if hp is not None:
            growth = growth_t
        records.append(StepRecord(
            step=t, credit_loss=_ro(m + c), net_worth_pre=_ro(pre.net_worth),
            run_triggered=_ro(run_o > 0, bool),
            funding_outflow=_ro(funding), run_outflow=_ro(run_o), outflow=_ro(liq.outflow),
            paid_buffer=_ro(liq.paid_buffer), sale_demand=_ro(liq.outflow - liq.paid_buffer),
            proceeds=_ro(liq.firesale.proceeds), sold=_ro(liq.firesale.sold),
            mtm_loss=_ro(liq.firesale.mtm_loss),
            unmet=_ro(liq.unmet), prices=_ro(s.prices), payments=_ro(post.payments),
            net_worth=_ro(post.net_worth), newly_failed=_ro(chk.newly_failed, bool), deadweight=_ro(dw),
            signal_read=signal_read, lending=_ro(lend, bool), ai_reacted=_ro(reacting, bool),
            ai_target=_ro(np.zeros(n) if target is None else target), lending_capacity=capacity,
            hpi=hpi_t, mortgage_lgd=lgd_t, credit_growth=growth_t))
        change = float(m.sum() + c.sum() + liq.outflow.sum())
        if ai is not None:  # AI target sales change the state without an outflow (ADR-0035 pt 7)
            change += float(liq.firesale.proceeds.sum())
        if t >= last_step and not chk.newly_failed.any() and change <= params.convergence_tol * scale:
            stationary = True
            break

    hpi_horizon = hpi[-1]
    if hp is not None:  # after an early stop g repeats (fixed point): continue the index to T (ADR-0040 pt 5)
        for _ in range(params.steps - len(records)):
            hpi_horizon = update_hpi(hpi_horizon, hp.credit_elasticity, growth, 0.0)
    loss = systemic_loss(base, post, s0.is_bank, deadweight_total)
    ros = tuple(lab for lab, r, nw in zip(s.labels, s.is_rest, post.net_worth, strict=True) if r and nw <= 0)
    manifest = {
        "engine": "financeos.engine.run",
        "spec": "docs/01_SCIENCE_SPEC.md sections 5.3.1, 5.5.1, 6.1, 7; ADR-0029, ADR-0030, ADR-0035..0037, "
                "ADR-0040",
        "git": git_hash(),
        "seed": seed,
        "config": dataclasses.asdict(config),
        "parameters": params.as_dict(),
        "inputs": {"state_sha256": _state_digest(state), "network_sha256": digest(np.asarray(network, float)),
                   "shock_sha256": shock.fingerprint(),
                   "ai_misreading_sha256": None if misread is None else digest(misread)},
        "data": dict(data_hashes or {}),
    }
    pd_record = None
    if views is not None:
        assert pdp is not None
        assert irb is not None
        inputs = manifest["inputs"]
        assert isinstance(inputs, dict)
        inputs["irb_coverage_sha256"] = digest(irb.share, irb.rwa_irb, str(irb.provision_basis))
        # diagnostic breach flags (spec 2.2.10) after each step's clearing, from the recorded net worth (the
        # same arrays and comparison as in the loop; ADR-0060 pt 11)
        nw_path = _nw_path(tuple(records), n)
        bank = s0.is_bank
        f = params.solvency_threshold
        b_rep = breach_flags(nw_path, bank, f * np.where(bank, views.rwa_rep, 0.0))
        b_true = breach_flags(nw_path, bank, f * np.where(bank, views.rwa_true, 0.0))
        pd_record = PDBiasResult(views=views, net_worth_0=_ro(base.net_worth), breach_rep=_ro(b_rep, bool),
                                 breach_true=_ro(b_true, bool), f_e=f, trigger_view=pdp.trigger_view)
    return RunResult(
        labels=s.labels, node_type=s.node_type, asset_classes=s.asset_classes, is_bank=_ro(s.is_bank, bool),
        loss=loss, direct_credit_loss=float(s.cum_credit_loss.sum()), mtm_loss=float(s.cum_mtm_loss.sum()),
        failed_solvency=_ro(s.failed_solvency, bool), failed_liquidity=_ro(s.failed_liquidity, bool),
        failure_step=_ro(failure_step, int), ros_insolvent=ros, unmet=_ro(np.array(unmet_rows)),
        price_path=_ro(np.array(prices)), payments=_ro(post.payments), p_bar=_ro(post.p_bar),
        net_worth=_ro(post.net_worth), initial_total_assets=_ro(a0), steps=len(records), horizon=params.steps,
        stationary=stationary, records=tuple(records), final_state=s, manifest=manifest,
        public_signal=_ro(np.array(signal)), lending=_ro(np.array(lend_rows), bool),
        ai_reacted=_ro(np.array(react_rows), bool), ai_misreading=misread,
        d_credit=d_credit(capacities, params.steps), hpi_path=_ro(np.array(hpi)), hpi_horizon=hpi_horizon,
        pd_bias=pd_record)


# --- network band ------------------------------------------------------------------------------------------


def band_for_config(config: ModelConfig, state: SystemState, seed: int) -> dict[str, np.ndarray]:
    """Networks (X, i lends to j) of the reporting band that `config.network.method` asks for, built on the
    state's network marginals (ADR-0029 pt 11): ensemble -> `band_networks` (maxent, acvp, greedy and
    `network.draws` ensemble draws); maximum_entropy / acvp / minimum_density -> that benchmark only."""
    a, liab = state.network_claims, state.network_liabilities
    method = config.network.method
    if method == "ensemble":
        return band_networks(a, liab, n_draws=config.network.draws, seed=_seed(seed))
    if method == "maximum_entropy":
        return {"maxent": maximum_entropy(a, liab)}
    if method == "acvp":
        return {"acvp": acvp_sparse(a, liab, seed=_seed(seed))}
    if method == "minimum_density":
        return {"greedy": minimum_density(a, liab)}
    raise EngineConfigError(f"unknown network method {method!r}")


@dataclass(frozen=True)
class OutcomeRange:
    """Range of one scalar outcome over the band: extremes and the networks at the ends (first in band order
    on ties). Reported, never replaced by a central value."""

    minimum: float
    maximum: float
    argmin: str
    argmax: str


@dataclass(frozen=True)
class BandResult:
    """Runs of one config over a network band (ADR-0029 pt 11): every single result and per-outcome ranges."""

    results: Mapping[str, RunResult]
    ranges: Mapping[str, OutcomeRange]
    manifest: Mapping[str, Any]

    @property
    def networks(self) -> tuple[str, ...]:
        return tuple(self.results)


def run_band(config: ModelConfig, state: SystemState, networks: Mapping[str, Any], shock: ShockInput,
             seed: int, *, data_hashes: Mapping[str, str] | None = None,
             irb: IRBCoverage | None = None) -> BandResult:
    """`run` over every network of the band (same config, shock, seed); outcomes reported as ranges."""
    if not networks:
        raise ValueError("the band needs at least one network")
    results = {name: run(config, state, X, shock, seed, data_hashes=data_hashes, irb=irb)
               for name, X in networks.items()}
    names = list(results)
    table = {name: r.outcomes() for name, r in results.items()}
    ranges = {}
    for key in table[names[0]]:
        vals = np.array([table[nm][key] for nm in names])
        ranges[key] = OutcomeRange(minimum=float(vals.min()), maximum=float(vals.max()),
                                   argmin=names[int(np.argmin(vals))], argmax=names[int(np.argmax(vals))])
    manifest = {"networks": {nm: r.manifest["inputs"]["network_sha256"] for nm, r in results.items()},
                "run": {k: v for k, v in results[names[0]].manifest.items() if k != "inputs"}}
    return BandResult(results=results, ranges=ranges, manifest=manifest)
