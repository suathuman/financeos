"""System state: immutable balance-sheet snapshot of every node (spec 01 section 4.1, ADR-0025).

Units: all amounts in CHF millions; prices per unit of a marketable asset class (1 unit = CHF 1 mn at
t = 0, price 1); ratios as decimals. Nodes are the rows of the bank table (`financeos.data.build`, spec 03
section 7): sample banks (node_type "bank") and rest-of-system nodes ("rest_of_system"), table order,
anonymous labels only.

Sources per field (see `SystemState`): bank-table columns (annual reports + Pillar 3 for sample banks, SNB
aggregate minus sample for rest nodes), the interbank marginals (ADR-0018/0021/0022) and one reconstructed
network (spec 03 section 5). The residual lines `other_assets` / `other_liabilities` make book equity at
t = 0 equal to reported equity, so no reported number changes.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any

import numpy as np

NODE_BANK = "bank"
NODE_ROS = "rest_of_system"
NODE_TYPES = (NODE_BANK, NODE_ROS)
STATE_RTOL = 1e-9  # sign checks and marginal checks, relative to the largest balance sheet (ADR-0025 pt 4)
MAIN_ASSET_CLASSES = ("securities",)  # one common class of non-HQLA marketable securities (G64)

_NODE_FIELDS = ("buffer", "mortgages", "corporate_loans", "other_assets", "ext_interbank_assets",
                "ext_liabilities", "deposits", "other_liabilities", "rwa", "lcr_outflow",
                "cum_credit_loss", "cum_mtm_loss")
_NON_NEGATIVE = ("buffer", "mortgages", "corporate_loans", "ext_interbank_assets", "ext_liabilities",
                 "deposits", "cum_credit_loss", "cum_mtm_loss")
_RESIDUALS = ("other_assets", "other_liabilities")


def _frozen(x: Any, dtype: Any = float) -> np.ndarray:
    a = np.array(x, dtype=dtype, copy=True)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class SystemState:
    """Balance sheets of all nodes at one step. Immutable: arrays are read-only copies.

    Assets (CHF mn):
      buffer[i]               liquidity buffer, paid out at par, not price-impacted. Sample bank: reported
                              HQLA (Pillar 3 LIQ1, after haircuts); rest node: liquid assets (cash + SNB
                              sight deposits) [ASSUMPTION ADR-0025 pt 2].
      holdings[i, k]          units of marketable non-HQLA asset class k (`asset_classes`); value
                              holdings @ prices. Built from securities (financial investments) minus the
                              HQLA held in securities (ADR-0025 pt 3).
      mortgages, corporate_loans   loan books at book value after credit losses (bank table).
      other_assets[i]         residual at book (may be negative; never clipped).
      ext_interbank_assets[i] foreign + intragroup claims on banks at book (ADR-0018 pt 2, ADR-0022 pt 3).
      network claims          column sums of `network` (derived).
    Liabilities (CHF mn):
      network[i, j]           nominal amount i owes j in the domestic network (reconstruction; zero diag).
      ext_liabilities[i]      owed to the external creditor EXT (ADR-0018 pt 3, ADR-0021).
      deposits[i]             customer deposits (bank table; split unpublished, G49).
      other_liabilities[i]    residual: bonds, mortgage-bond loans, other (senior in clearing, ADR-0025 pt 5).
    Other:
      rwa[i]                  RWA, fixed over the horizon (Pillar 3; NaN for rest nodes).
      lcr_outflow[i]          HQLA / LCR = reported 30-day stressed net outflow (NaN for rest nodes).
      prices[k], sold[k]      current price per unit and cumulative quantity sold (fire-sale channel).
      cum_credit_loss[i], cum_mtm_loss[i]   channel bookkeeping (CHF mn).
      failed_solvency[i], failed_liquidity[i]   absorbing failure flags (spec 4.2; banks only).
    """

    labels: tuple[str, ...]
    node_type: tuple[str, ...]
    asset_classes: tuple[str, ...]
    buffer: np.ndarray
    holdings: np.ndarray
    prices: np.ndarray
    mortgages: np.ndarray
    corporate_loans: np.ndarray
    other_assets: np.ndarray
    ext_interbank_assets: np.ndarray
    network: np.ndarray
    ext_liabilities: np.ndarray
    deposits: np.ndarray
    other_liabilities: np.ndarray
    rwa: np.ndarray
    lcr_outflow: np.ndarray
    sold: np.ndarray
    cum_credit_loss: np.ndarray
    cum_mtm_loss: np.ndarray
    failed_solvency: np.ndarray
    failed_liquidity: np.ndarray

    def __post_init__(self) -> None:
        n, k = len(self.labels), len(self.asset_classes)
        set_ = object.__setattr__
        set_(self, "labels", tuple(str(x) for x in self.labels))
        set_(self, "node_type", tuple(str(x) for x in self.node_type))
        set_(self, "asset_classes", tuple(str(x) for x in self.asset_classes))
        if len(set(self.labels)) != n:
            raise ValueError("labels must be unique")
        if len(self.node_type) != n or any(t not in NODE_TYPES for t in self.node_type):
            raise ValueError(f"node_type must have one entry in {NODE_TYPES} per node")
        if k < 1 or len(set(self.asset_classes)) != k:
            raise ValueError("at least one asset class, names unique")
        for name in _NODE_FIELDS:
            set_(self, name, _frozen(getattr(self, name)))
            if getattr(self, name).shape != (n,):
                raise ValueError(f"{name} must have shape ({n},)")
        for name in ("failed_solvency", "failed_liquidity"):
            set_(self, name, _frozen(getattr(self, name), dtype=bool))
            if getattr(self, name).shape != (n,):
                raise ValueError(f"{name} must have shape ({n},)")
        set_(self, "holdings", _frozen(self.holdings))
        set_(self, "network", _frozen(self.network))
        set_(self, "prices", _frozen(self.prices))
        set_(self, "sold", _frozen(self.sold))
        if self.holdings.shape != (n, k) or self.network.shape != (n, n):
            raise ValueError("holdings must be (n, K) and network (n, n)")
        if self.prices.shape != (k,) or self.sold.shape != (k,):
            raise ValueError("prices and sold must have one entry per asset class")
        rest = self.is_rest
        for name in _NODE_FIELDS:
            x = getattr(self, name)
            ok = np.isfinite(x)
            if name in ("rwa", "lcr_outflow"):
                ok = ok | (np.isnan(x) & rest)
            if not np.all(ok):
                raise ValueError(f"{name} must be finite (rwa/lcr_outflow may be NaN for rest nodes only)")
        for x, name in ((self.holdings, "holdings"), (self.network, "network"), (self.prices, "prices"),
                        (self.sold, "sold")):
            if not np.all(np.isfinite(x)):
                raise ValueError(f"{name} must be finite")
        tol = self.tolerance
        for name in _NON_NEGATIVE:
            if np.any(getattr(self, name) < -tol):
                raise ValueError(f"{name} must be non-negative")
        if np.any(self.holdings < -tol) or np.any(self.network < -tol) or np.any(self.sold < -tol):
            raise ValueError("holdings, network and sold must be non-negative")
        if np.any(np.diag(self.network) != 0):
            raise ValueError("network must have a zero diagonal")
        if np.any(self.prices <= 0):
            raise ValueError("prices must be positive")
        bank_rwa = self.rwa[self.is_bank]
        if np.any(~(bank_rwa > 0)):
            raise ValueError("every sample bank needs RWA > 0")
        bank_lcr = self.lcr_outflow[self.is_bank]
        if np.any(~(bank_lcr > 0)):
            raise ValueError("every sample bank needs lcr_outflow > 0")
        if np.any((self.failed_solvency | self.failed_liquidity) & self.is_rest):
            raise ValueError("rest-of-system nodes never carry failure flags (ADR-0028 pt 4)")

    # --- derived quantities ---------------------------------------------------------------------
    @property
    def n(self) -> int:
        return len(self.labels)

    @property
    def is_bank(self) -> np.ndarray:
        return np.array([t == NODE_BANK for t in self.node_type], dtype=bool)

    @property
    def is_rest(self) -> np.ndarray:
        return np.array([t == NODE_ROS for t in self.node_type], dtype=bool)

    @property
    def tolerance(self) -> float:
        """Absolute sign tolerance: STATE_RTOL x the largest balance-sheet amount (at least STATE_RTOL)."""
        parts = [np.abs(self.buffer), np.abs(self.mortgages), np.abs(self.corporate_loans),
                 np.abs(self.other_assets), np.abs(self.deposits), np.abs(self.other_liabilities),
                 np.abs(self.holdings).sum(axis=1), np.abs(self.network).sum(axis=1)]
        scale = max(max(float(np.max(p, initial=0.0)) for p in parts), 1.0)
        return STATE_RTOL * scale

    @property
    def securities_value(self) -> np.ndarray:
        """Market value of marketable non-HQLA holdings, CHF mn."""
        return self.holdings @ self.prices

    @property
    def network_claims(self) -> np.ndarray:
        """Nominal claims on network debtors (column sums of `network`), CHF mn."""
        return self.network.sum(axis=0)

    @property
    def network_liabilities(self) -> np.ndarray:
        return self.network.sum(axis=1)

    @property
    def p_bar(self) -> np.ndarray:
        """Total nominal junior obligations: network liabilities + EXT (ADR-0021 pt 6)."""
        return self.network_liabilities + self.ext_liabilities

    @property
    def non_network_assets(self) -> np.ndarray:
        return (self.buffer + self.securities_value + self.mortgages + self.corporate_loans
                + self.other_assets + self.ext_interbank_assets)

    @property
    def senior_liabilities(self) -> np.ndarray:
        """Deposits + other liabilities, senior to interbank and EXT obligations (ADR-0025 pt 5)."""
        return self.deposits + self.other_liabilities

    @property
    def external_assets(self) -> np.ndarray:
        """Clearing input e_i = non-network assets - senior liabilities (spec 4.1; may be negative)."""
        return self.non_network_assets - self.senior_liabilities

    @property
    def total_assets(self) -> np.ndarray:
        """Book total assets with network claims at nominal value."""
        return self.non_network_assets + self.network_claims

    @property
    def total_liabilities(self) -> np.ndarray:
        return self.senior_liabilities + self.p_bar

    @property
    def book_equity(self) -> np.ndarray:
        """Total assets - total liabilities, network claims at nominal (before clearing)."""
        return self.total_assets - self.total_liabilities

    @property
    def failed(self) -> np.ndarray:
        return self.failed_solvency | self.failed_liquidity

    def replace(self, **changes: Any) -> SystemState:
        """New state with `changes` (validated again); the original is untouched."""
        return dataclasses.replace(self, **changes)

    def residual_flags(self) -> dict[str, tuple[str, ...]]:
        """Labels whose residual lines are negative beyond the sign tolerance (kept, never clipped)."""
        tol = self.tolerance
        return {name: tuple(lab for lab, x in zip(self.labels, getattr(self, name), strict=True) if x < -tol)
                for name in _RESIDUALS}


def apply_credit_losses(state: SystemState, mortgage_loss: Any, corporate_loss: Any) -> SystemState:
    """Write down the loan books by direct credit losses (CHF mn per node, 0 <= loss <= book value).

    The losses come from the credit layer (spec section 2, M3); this function only books them and adds
    them to `cum_credit_loss` (bookkeeping for the L_sys invariant and attribution).
    """
    m = np.asarray(mortgage_loss, dtype=float) * np.ones(state.n)
    c = np.asarray(corporate_loss, dtype=float) * np.ones(state.n)
    tol = state.tolerance
    if not (np.all(np.isfinite(m)) and np.all(np.isfinite(c))):
        raise ValueError("credit losses must be finite")
    if np.any(m < -tol) or np.any(c < -tol):
        raise ValueError("credit losses must be non-negative")
    if np.any(m > state.mortgages + tol) or np.any(c > state.corporate_loans + tol):
        raise ValueError("a credit loss exceeds the loan book (LGD <= 1)")
    return state.replace(mortgages=state.mortgages - m, corporate_loans=state.corporate_loans - c,
                         cum_credit_loss=state.cum_credit_loss + m + c)


_TABLE_NEEDED = ("total_assets", "equity", "mortgages", "corporate_loans", "securities", "liquid_assets",
                 "customer_deposits")
_BANK_NEEDED = ("hqla", "lcr", "rwa")


def build_state(table: Any, marginals: Any, network_X: Any, *,
                label_column: str = "label_public") -> SystemState:
    """t = 0 state from the bank table, its interbank marginals and one reconstructed network.

    table: bank table of `financeos.data.build` (spec 03 section 7), all rows in table order.
    marginals: `InterbankMarginals` of that table (any method; main `creditor_exact`, ADR-0018/0022).
    network_X: X[i, j] = domestic lending of i to j (CHF mn), row sums = marginals.assets, column sums =
    marginals.liabilities (rtol 1e-9); the state's liabilities matrix is X^T.
    Raises ValueError on missing needed values, label mismatch or inconsistent marginals (ADR-0025 pt 8).
    """
    labels = tuple(str(x) for x in table[label_column])
    if tuple(marginals.labels) != labels:
        raise ValueError("bank table and marginals must have the same labels in the same order")
    n = len(labels)
    node_type = tuple(str(x) for x in table["node_type"])
    is_bank = np.array([t == NODE_BANK for t in node_type])
    col = {c: np.asarray(table[c], dtype=float) for c in _TABLE_NEEDED + _BANK_NEEDED}
    for c in _TABLE_NEEDED:
        bad = [lab for lab, x in zip(labels, col[c], strict=True) if not np.isfinite(x)]
        if bad:
            raise ValueError(f"{c} missing for {bad} (no value is filled in, ADR-0025 pt 8)")
    for c in _BANK_NEEDED:
        bad = [lab for lab, x, b in zip(labels, col[c], is_bank, strict=True) if b and not np.isfinite(x)]
        if bad:
            raise ValueError(f"{c} missing for sample banks {bad}")
    X = np.asarray(network_X, dtype=float)
    if X.shape != (n, n):
        raise ValueError(f"network must be ({n}, {n})")
    scale = max(float(np.abs(col["total_assets"]).max(initial=0.0)), 1.0)
    for got, want, side in ((X.sum(axis=1), marginals.assets, "row (claims)"),
                            (X.sum(axis=0), marginals.liabilities, "column (liabilities)")):
        if not np.allclose(got, want, rtol=0.0, atol=STATE_RTOL * scale):
            raise ValueError(f"network {side} sums do not match the marginals")

    zero = np.zeros(n)
    ext_ib = zero.copy()
    if marginals.method != "proportional":
        if marginals.foreign_assets is not None:
            ext_ib = ext_ib + marginals.foreign_assets
        if marginals.intragroup_assets is not None:
            ext_ib = ext_ib + marginals.intragroup_assets
    liquid, sec, hqla = col["liquid_assets"], col["securities"], col["hqla"]
    buffer = np.where(is_bank, hqla, liquid)
    in_securities = np.where(is_bank, np.clip(np.nan_to_num(hqla) - liquid, 0.0, np.maximum(sec, 0.0)), 0.0)
    holdings = sec - in_securities
    network_claims = X.sum(axis=1)
    L = X.T.copy()
    ext = np.asarray(marginals.ext_liabilities, dtype=float)
    other_assets = (col["total_assets"] - buffer - holdings - col["mortgages"] - col["corporate_loans"]
                    - network_claims - ext_ib)
    other_liabilities = (col["total_assets"] - col["equity"] - col["customer_deposits"] - L.sum(axis=1) - ext)
    with np.errstate(invalid="ignore", divide="ignore"):
        lcr_outflow = np.where(is_bank, hqla / col["lcr"], np.nan)
    return SystemState(
        labels=labels, node_type=node_type, asset_classes=MAIN_ASSET_CLASSES,
        buffer=buffer, holdings=holdings[:, None], prices=np.ones(1),
        mortgages=col["mortgages"], corporate_loans=col["corporate_loans"], other_assets=other_assets,
        ext_interbank_assets=ext_ib, network=L, ext_liabilities=ext, deposits=col["customer_deposits"],
        other_liabilities=other_liabilities, rwa=np.where(is_bank, col["rwa"], np.nan),
        lcr_outflow=lcr_outflow, sold=np.zeros(1), cum_credit_loss=zero, cum_mtm_loss=zero,
        failed_solvency=np.zeros(n, dtype=bool), failed_liquidity=np.zeros(n, dtype=bool))
