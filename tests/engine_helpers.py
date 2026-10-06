"""Test helpers for the engine core (ADR-0025..0028): random states, scaling, one test-only step.

`one_step` chains the separately callable pieces in the spec 6 order for one step (credit losses ->
deposit flows -> fire-sale round -> clearing -> failure checks -> L_sys). It exists only to test the
invariants; the engine loop is `engine.run` (next build-plan task). All parameter values here are test
values, not calibrated numbers.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from financeos.engine.failure import (
    ClearingOutcome,
    FailureCheck,
    LossBreakdown,
    apply_failures,
    check_failures,
    clear,
    deadweight_costs,
    systemic_loss,
)
from financeos.engine.firesale import FireSaleParams
from financeos.engine.liquidity import (
    LiquidityStep,
    RunParams,
    funding_shock_outflow,
    meet_outflows,
    run_outflow,
    total_outflow,
)
from financeos.engine.state import NODE_BANK, NODE_ROS, SystemState, apply_credit_losses

MONEY_FIELDS = ("buffer", "holdings", "mortgages", "corporate_loans", "other_assets", "ext_interbank_assets",
                "network", "ext_liabilities", "deposits", "other_liabilities", "rwa", "lcr_outflow", "sold",
                "cum_credit_loss", "cum_mtm_loss")


def random_state(seed: int, n: int, k: int = 1, n_rest: int = 1, density: float = 0.5) -> SystemState:
    """Random state with positive equity for every node (CHF mn); the last `n_rest` nodes are rest nodes."""
    rng = np.random.default_rng(seed)
    network = rng.uniform(0, 50, (n, n)) * (rng.uniform(size=(n, n)) < density)
    np.fill_diagonal(network, 0.0)
    ext = rng.uniform(0, 30, n) * (rng.uniform(size=n) < 0.7)
    buffer = rng.uniform(0, 40, n)
    holdings = rng.uniform(0, 60, (n, k))
    mort, corp = rng.uniform(0, 300, n), rng.uniform(0, 100, n)
    ext_ib, other_a = rng.uniform(0, 20, n), rng.uniform(0, 30, n)
    deposits = rng.uniform(50, 300, n)
    equity = rng.uniform(5, 40, n)
    total = buffer + holdings.sum(axis=1) + mort + corp + ext_ib + other_a + network.sum(axis=0)
    other_l = total - equity - deposits - network.sum(axis=1) - ext
    top_up = np.maximum(-other_l, 0.0) + rng.uniform(0, 20, n)  # keep other liabilities >= 0, equity fixed
    other_a = other_a + top_up
    total = total + top_up
    other_l = other_l + top_up
    n_rest = min(n_rest, n - 1)
    node_type = tuple([NODE_BANK] * (n - n_rest) + [NODE_ROS] * n_rest)
    bank = np.array([t == NODE_BANK for t in node_type])
    rwa = np.where(bank, equity / rng.uniform(0.06, 0.30, n), np.nan)  # capital ratios 6-30 %
    lcr_out = np.where(bank, (buffer + 1.0) / rng.uniform(1.1, 2.0, n), np.nan)
    z = np.zeros(n)
    return SystemState(
        labels=tuple(f"N{i}" for i in range(n)), node_type=node_type,
        asset_classes=tuple(f"class{j}" for j in range(k)), buffer=buffer, holdings=holdings,
        prices=np.ones(k), mortgages=mort, corporate_loans=corp, other_assets=other_a,
        ext_interbank_assets=ext_ib, network=network, ext_liabilities=ext, deposits=deposits,
        other_liabilities=other_l, rwa=rwa, lcr_outflow=lcr_out, sold=np.zeros(k), cum_credit_loss=z,
        cum_mtm_loss=z, failed_solvency=np.zeros(n, bool), failed_liquidity=np.zeros(n, bool))


def scaled(state: SystemState, c: float) -> SystemState:
    """Every CHF amount times c (units of holdings too, prices unchanged)."""
    return state.replace(**{f: getattr(state, f) * c for f in MONEY_FIELDS})


@dataclass(frozen=True)
class StepParams:
    mortgage_loss: float  # share of the mortgage book lost (direct credit loss)
    corporate_loss: float
    funding_drop: float
    run: RunParams
    firesale: FireSaleParams
    clearing: bool
    solvency_threshold: float
    deadweight_rate: float
    default_costs: bool


@dataclass(frozen=True)
class StepResult:
    state: SystemState
    liquidity: LiquidityStep
    clearing: ClearingOutcome
    check: FailureCheck
    loss: LossBreakdown
    direct: float


def all_off(firesale: FireSaleParams | None = None) -> dict:
    fs = firesale or FireSaleParams([1.0], [100.0], enabled=False)
    return dict(run=RunParams(0.05, 0.1, enabled=False), firesale=FireSaleParams(fs.impact, fs.depth, False),
                clearing=False, solvency_threshold=0.0, deadweight_rate=0.0, default_costs=False)


def one_step(state0: SystemState, p: StepParams) -> StepResult:
    s = apply_credit_losses(state0, p.mortgage_loss * state0.mortgages,
                            p.corporate_loss * state0.corporate_loans)
    pre = clear(s, enabled=p.clearing)
    out = total_outflow(s, funding_shock_outflow(s, p.funding_drop), run_outflow(s, pre.net_worth, p.run))
    liq = meet_outflows(s, out, p.firesale)
    s = liq.state
    c = clear(s, enabled=p.clearing)
    chk = check_failures(s, c, liq.unmet, liq.outflow, p.solvency_threshold)
    dw = deadweight_costs(state0.total_assets, chk.newly_failed, p.deadweight_rate, enabled=p.default_costs)
    s = apply_failures(s, chk)
    loss = systemic_loss(clear(state0, enabled=p.clearing), c, state0.is_bank, float(dw.sum()))
    return StepResult(state=s, liquidity=liq, clearing=c, check=chk, loss=loss,
                      direct=float(s.cum_credit_loss.sum()))


# --- configs for engine.run (ADR-0029, ADR-0030) ------------------------------------------------------------
# Every parameter value below is a TEST VALUE, not a calibrated or sourced number (G64, G65, G67).
TEST_FIRESALE = {"impact": 1.0, "depth": 150.0}  # test values
TEST_RUN = {"capital_threshold": 0.03, "outflow_share": 0.15}  # test values
TEST_DEADWEIGHT = 0.1  # test value


def model_config(state: SystemState | None = None, *, n_banks: int | None = None, rest: bool | None = None,
                 steps: int = 4, shock_type: str = "combined", funding_drop: float = 0.2,
                 clearing: bool = True, firesale_on: bool = True, run_on: bool = True,
                 default_costs: bool = True,
                 deadweight_rate: float | None = TEST_DEADWEIGHT, depth: float = TEST_FIRESALE["depth"],
                 impact: float = TEST_FIRESALE["impact"], tol: float = 0.0, **overrides: dict):
    """base.yaml + engine test values; n_banks / rest-node flag taken from `state` unless given. `overrides`
    are deep-merged last (sections such as firesale={...}, failure={...}, network={...})."""
    from pathlib import Path

    import yaml

    from financeos.config.loader import deep_merge
    from financeos.config.schema import ModelConfig, build

    base = yaml.safe_load((Path(__file__).resolve().parents[1] / "experiments/configs/base.yaml").read_text())
    if state is not None:
        n_banks = int(state.is_bank.sum()) if n_banks is None else n_banks
        rest = bool(state.is_rest.any()) if rest is None else rest
    d = deep_merge(base, {
        "n_banks": n_banks, "include_rest_of_system": rest,
        "shock": {"type": shock_type, "funding_drop": funding_drop},
        "channels": {"clearing": clearing, "firesale": firesale_on, "run": run_on,
                     "default_costs": default_costs, "housing": False, "ai_signal": False,
                     "pd_bias": False},
        "firesale": {"impact": impact, "depth": depth}, "deposit_run": dict(TEST_RUN),
        # test value: the zero-equity rule the engine tests and golden references were written with
        # (ADR-0051 pt 1 moved the main specification to regulatory_minimum)
        "failure": {"deadweight_cost_rate": deadweight_rate, "solvency_threshold": 0.0},
        "time": {"steps": steps, "convergence_tol": tol}})
    d = deep_merge(d, overrides)
    return build(ModelConfig, d)


def lending(state: SystemState) -> np.ndarray:
    """The state's network in the reconstruction convention X[i, j] = i lends to j."""
    return state.network.T.copy()


# --- credit layer (credit.decisions, ADR-0032..0034) --------------------------------------------------------
# TEST VALUES, not sourced numbers (G76, G77). The mortgage segment copies the theory toy's base
# (experiments/configs/theory/two_bank.yaml: a 0.6, beta 0.3, d 1.5, lgd 0.45; M = 1 at the 200 bp shock).
TEST_MORTGAGE = {"approval_share": 0.6, "macro_loading": 0.3, "default_threshold": 1.5, "lgd": 0.45,
                 "macro_per_bp": 0.005, "macro_per_housing_drop": 5.0}
TEST_CORPORATE = {"approval_share": 0.5, "macro_loading": 0.2, "default_threshold": 1.8, "lgd": 0.6,
                  "macro_per_bp": 0.004, "macro_per_housing_drop": 2.0}


def credit_config(state: SystemState | None = None, *, theta: float = 0.2, beta_spread: float = 0.1,
                  macro_sd: float = 0.0, loss_steps: int = 1, rho_A: float = 0.8, accuracy_gain: float = 0.1,
                  sigma_H: float = 0.8, providers: int = 1, alpha: float = 0.5, assignment: str = "by_size",
                  shock_type: str = "rate", size_bp: float = 200.0, housing_drop: float = 0.15,
                  mortgage: dict | None = None, corporate: dict | None = None, **kw: object):
    """`model_config` with the credit layer's test values (TEST_MORTGAGE / TEST_CORPORATE); `kw` goes to
    `model_config` (channels, steps, overrides)."""
    credit = {"sigma_H": sigma_H, "accuracy_gain": accuracy_gain, "rho_A": rho_A, "providers": providers,
              "theta": theta, "beta_spread": beta_spread, "macro_sd": macro_sd, "loss_steps": loss_steps,
              "mortgage": {**TEST_MORTGAGE, **(mortgage or {})},
              "corporate": {**TEST_CORPORATE, **(corporate or {})}}
    extra = dict(kw)
    extra.setdefault("steps", max(loss_steps, 4))
    return model_config(state, shock_type=shock_type, credit=credit,
                        adoption={"alpha": alpha, "assignment": assignment},
                        shock={"size_bp": size_bp, "housing_drop": housing_drop}, **extra)


# --- AI-signal channel (engine.aisignal, ADR-0035..0037) ----------------------------------------------------
# TEST VALUES, not sourced numbers (G83, G84, G85).
TEST_AI = {"reaction_threshold": 0.2, "noise_scale": 1.5, "lending_cut": 0.5, "securities_sale": 0.3}


def ai_config(state: SystemState | None = None, *, ai: dict | None = None, observable: str = "price",
              on: bool = True, public_run: bool = False, signal_threshold: float | None = None,
              housing_on: bool = False, housing: dict | None = None, pd_on: bool = False, **kw: object):
    """`credit_config` with the AI-signal channel on (TEST_AI values, `ai` overrides) and the public-signal
    run link as given; `kw` goes to `credit_config` (theta, alpha, rho_A, channels, steps, ...).
    `housing_on` switches the housing channel on with TEST_HOUSING (`housing` overrides; ADR-0040)."""
    extra = dict(kw)
    extra.setdefault("shock_type", "combined")
    extra.setdefault("steps", 6)
    over = {"channels": {"ai_signal": on, "housing": housing_on, "pd_bias": pd_on},
            "ai_signal": {**TEST_AI, **(ai or {})},
            "public_signal": {"observable": observable},
            "deposit_run": {"on_public_signal": public_run, "signal_threshold": signal_threshold}}
    if housing_on or housing is not None:
        over["housing"] = {**TEST_HOUSING, **(housing or {})}
    return credit_config(state, **over, **extra)


# --- housing channel (credit.housing, ADR-0040) -------------------------------------------------------------
# TEST VALUES, not sourced numbers (G11, G95, G96). S(1) = 0.0404 <= the test mortgage LGD 0.45; eta o = 0.1.
TEST_HOUSING = {"credit_elasticity": 2.0, "origination_rate": 0.05, "ltv": [0.5, 0.75, 0.95, 1.1],
                "ltv_weights": [0.3, 0.3, 0.25, 0.15], "sale_cost": 0.1}


def housing_config(state: SystemState | None = None, *, housing: dict | None = None, ai_on: bool = False,
                   on: bool = True, **kw: object):
    """`ai_config` with the housing channel on (`on`) and TEST_HOUSING values (`housing` overrides); the
    AI-signal channel off unless `ai_on`. `kw` goes to `ai_config` / `credit_config`."""
    return ai_config(state, on=ai_on, housing_on=on, housing=housing if on else {**(housing or {})}, **kw)
