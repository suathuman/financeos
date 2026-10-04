"""Interbank network reconstruction from marginals (docs/03_DATA_SPEC.md section 5, ADR-0016).

X[i, j] = lending from bank i to bank j (CHF mn). Row sums = interbank assets, column sums = interbank
liabilities, zero diagonal, non-negative. All three methods keep the marginals exactly (up to `tol`):

maximum_entropy: Upper & Worms (2004) style, RAS/IPF with zero diagonal (dense benchmark, 5.1).
minimum_density: Anand, Craig & von Peter (2015) style sparse benchmark with exact marginals (5.2).
ensemble: K admissible networks whose link counts lie between the two benchmarks (5.3).
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal

import numpy as np

from financeos.data.snb import DomesticShares, net_intragroup

# Remaining volume at or below ZERO_RTOL * total counts as exhausted in the sparse fill (CHF mn rounding
# noise, not data). Far below the 1e-9 total-mismatch tolerance of `check_feasible`.
ZERO_RTOL = 1e-12


MarginalsMethod = Literal["creditor_exact", "debtor_exact", "proportional"]
MARGINALS_METHODS: tuple[str, ...] = ("creditor_exact", "debtor_exact", "proportional")
# Which intragroup positions leave the network (ADR-0022, ADR-0023): parent-bank positions (main), none
# (robustness a, PR #9 behaviour), parent + subsidiary + affiliated positions (robustness b).
INTRAGROUP_MODES: tuple[str, ...] = ("parent_removed", "kept", "group_removed")


@dataclass(frozen=True)
class IntragroupPosition:
    """Interbank positions of a sample bank with one group counterpart, removed from the network.

    `due_from` (CHF mn) = the bank's claims on the counterpart, `due_to` = its liabilities to it (related-
    party note, "of which: due from / to banks"). The counterpart reports the mirror positions in its own
    due to / due from banks [ASSUMPTION ADR-0022 point 2] and sits in the rest-of-system node of
    `counterpart_category` (SNB code). `kind`: "parent" (counterpart category from the SNB list column
    "Bank category of highest group entity"), "subsidiary" or "affiliated" (own category, ADR-0022 point 4).
    """

    label: str
    category: str
    counterpart_category: str
    due_from: float
    due_to: float
    kind: str


@dataclass(frozen=True)
class InterbankMarginals:
    """Network marginals of a bank table and the external positions around them (CHF mn, table order).

    `assets` / `liabilities` are the row / column sums of the reconstructed domestic network (ADR-0018).
    Per node, the reported balance-sheet lines are split without changing them:

    - creditor_exact (main, ADR-0018 point 3): reported_assets = assets + foreign_assets;
      reported_liabilities = liabilities + ext_liabilities, where ext_liabilities = ext_domestic
      (domestic liabilities above the creditors' reported volume) + foreign_liabilities. EXT is one
      external creditor: no balance sheet, never defaults, receives its share of clearing payments.
    - debtor_exact (robustness, ADR-0018 point 4a as read in ADR-0021): every domestic liability stays
      in the network; claims are scaled up by T_L / T_A. The added claims `asset_reclass` = assets -
      domestic claims are moved from the bank's non-interbank assets (an external debtor's claims), so
      total assets do not change; the engine must subtract `asset_reclass` from external assets.
      Foreign liabilities -> EXT.
    - proportional (robustness, ADR-0018 point 4b = old ADR-0016 point 6): reported totals, liabilities
      rescaled to total assets, no EXT; deletes (1 - factor) of every bank's borrowing.

    `factor`: creditor_exact T_A / T_L (in-network share of domestic liabilities), debtor_exact T_L / T_A
    (claims scale), proportional the `reconcile_totals` factor. Record `provenance()` with every result.

    Intragroup positions (ADR-0022, creditor_exact / debtor_exact only): `intragroup_assets` /
    `intragroup_liabilities` are the reported claims / liabilities taken out before the domestic split
    (a sample bank's own positions with its group counterpart, and the mirror positions in the rest node of
    the counterpart's category). The removed claims stay external assets at book; the removed liabilities
    are owed to EXT (included in `ext_liabilities`). Then reported_assets = assets - asset_reclass +
    foreign_assets + intragroup_assets. None when no position is removed (bit-identical to ADR-0018 only).
    """

    labels: tuple[str, ...]
    assets: np.ndarray
    liabilities: np.ndarray
    factor: float
    method: str = "proportional"
    reported_assets: np.ndarray | None = None
    reported_liabilities: np.ndarray | None = None
    claims_share: np.ndarray | None = None
    liabilities_share: np.ndarray | None = None
    foreign_assets: np.ndarray | None = None
    foreign_liabilities: np.ndarray | None = None
    ext_domestic: np.ndarray | None = None
    asset_reclass: np.ndarray | None = None
    total_claims_domestic: float = math.nan
    total_liabilities_domestic: float = math.nan
    share_source: dict[str, Any] | None = None
    intragroup_assets: np.ndarray | None = None
    intragroup_liabilities: np.ndarray | None = None
    intragroup: tuple[IntragroupPosition, ...] = ()

    @property
    def ext_liabilities(self) -> np.ndarray:
        """Amount each node owes the external creditor EXT (zeros for `proportional`)."""
        out = np.zeros(len(self.labels))
        if self.ext_domestic is not None:
            out = out + self.ext_domestic
        if self.foreign_liabilities is not None and self.method != "proportional":
            out = out + self.foreign_liabilities
        if self.intragroup_liabilities is not None:
            out = out + self.intragroup_liabilities
        return out

    def provenance(self) -> dict[str, Any]:
        """Manifest record (ADR-0018 point 5): method, T_A, T_L, factor, shares, per-node EXT amounts."""

        def per_node(x: np.ndarray | None) -> dict[str, float] | None:
            return None if x is None else {lab: float(v) for lab, v in zip(self.labels, x, strict=True)}

        return {
            "method": self.method, "adr": "ADR-0018", "units": "CHF mn",
            "total_claims_domestic_T_A": self.total_claims_domestic,
            "total_liabilities_domestic_T_L": self.total_liabilities_domestic,
            "network_volume": float(self.assets.sum()), "factor": self.factor,
            "ext_total": float(self.ext_liabilities.sum()),
            "category_shares": self.share_source,
            "intragroup_adr": "ADR-0022", "intragroup_positions": [asdict(p) for p in self.intragroup],
            "nodes": {
                "network_assets": per_node(self.assets), "network_liabilities": per_node(self.liabilities),
                "claims_share": per_node(self.claims_share),
                "liabilities_share": per_node(self.liabilities_share),
                "foreign_assets": per_node(self.foreign_assets),
                "foreign_liabilities": per_node(self.foreign_liabilities),
                "ext_domestic": per_node(self.ext_domestic),
                "ext_liabilities": per_node(self.ext_liabilities),
                "asset_reclass": per_node(self.asset_reclass),
                "intragroup_assets": per_node(self.intragroup_assets),
                "intragroup_liabilities": per_node(self.intragroup_liabilities),
            },
        }


def reconcile_totals(assets: np.ndarray, liabilities: np.ndarray) -> tuple[np.ndarray, float]:
    """Rescale interbank liabilities so their total equals total interbank assets.

    Returns (scaled liabilities, factor). Reported totals rarely match exactly (reporting dates,
    counterparties outside the sample); the data pipeline must call this explicitly and record
    `factor` in provenance. `maximum_entropy` never rescales silently.
    """
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    if liab.sum() <= 0 or a.sum() <= 0:
        raise ValueError("total interbank assets and liabilities must be positive")
    factor = float(a.sum() / liab.sum())
    return liab * factor, factor


def interbank_marginals(table: Any, shares: DomesticShares | None = None, *,
                        method: MarginalsMethod = "creditor_exact",
                        intragroup: Sequence[IntragroupPosition] = (),
                        label_column: str = "label_public") -> InterbankMarginals:
    """Network marginals from the `financeos.data.build` bank table (ADR-0018, ADR-0021; spec 03 5.0).

    Reads columns interbank_assets / interbank_liabilities (reported due from / due to banks, CHF mn) and,
    except for `proportional`, snb_category. Every row is kept in table order; a missing value is an error.
    Domestic claims a_i = due_from_banks_i x FBA I/T and domestic liabilities l_i = due_to_banks_i x VBA I/T
    of the node's SNB category (`shares`, read from babilpobgua by `financeos.data.snb.domestic_shares`)
    [ASSUMPTION: one share per category]. For a rest-of-system node (category aggregate minus sample
    banks) this equals the category's domestic value minus the sample banks' domestic estimates, so the
    nodes of a category add up to the SNB domestic value. T_A = sum a_i, T_L = sum l_i; both main
    methods need T_L >= T_A (true in the data, ADR-0018 facts) and raise otherwise.
    See `InterbankMarginals` for the three methods.

    `intragroup` (ADR-0022 point 2, ADR-0023; needs the column node_type): each position takes `due_from` /
    `due_to` out of the bank's reported claims / liabilities and the mirror amounts (`due_to` / `due_from`)
    out of the rest node of `counterpart_category`; the category values of `shares` are netted by the same
    amounts (`financeos.data.snb.net_intragroup`) and the shares recomputed, so a rest node's domestic
    estimate = netted category value - the sample banks' netted estimates. A negative netted value raises
    ValueError (never clipped). Not defined for `proportional` (ValueError). Empty = ADR-0018 unchanged.
    """
    if method not in MARGINALS_METHODS:
        raise ValueError(f"method must be one of {MARGINALS_METHODS}, got {method!r}")
    a_rep = np.asarray(table["interbank_assets"], dtype=float)
    l_rep = np.asarray(table["interbank_liabilities"], dtype=float)
    labels = tuple(str(x) for x in table[label_column])
    finite = np.isfinite(a_rep) & np.isfinite(l_rep)
    bad = [lab for lab, ok in zip(labels, finite, strict=True) if not ok]
    if bad:
        raise ValueError(f"interbank marginals missing for {bad}; fill or drop them explicitly")
    if method == "proportional":
        if intragroup:
            raise ValueError("intragroup netting is not defined for the proportional placeholder "
                             "(ADR-0023); use creditor_exact or debtor_exact")
        liab, factor = reconcile_totals(a_rep, l_rep)
        check_feasible(a_rep, liab)
        return InterbankMarginals(labels=labels, assets=a_rep, liabilities=liab, factor=factor,
                                  method=method, reported_assets=a_rep, reported_liabilities=l_rep)
    if shares is None:
        raise ValueError(f"method {method!r} needs the SNB domestic shares "
                         "(financeos.data.snb.domestic_shares)")
    if np.any(a_rep < 0) or np.any(l_rep < 0):
        raise ValueError("reported interbank positions must be non-negative")
    codes = [str(c) for c in table["snb_category"]]
    ig_a = ig_l = None
    a_net, l_net = a_rep, l_rep
    if intragroup:
        ig_a, ig_l = _intragroup_removals(table, labels, codes, intragroup)
        a_net, l_net = a_rep - ig_a, l_rep - ig_l
        neg = [lab for lab, x, y in zip(labels, a_net, l_net, strict=True) if x < 0 or y < 0]
        if neg:
            raise ValueError(f"intragroup netting makes reported interbank positions negative for {neg} "
                             "(ADR-0022 point 2)")
        cat_a = dict.fromkeys(codes, 0.0)
        cat_l = dict(cat_a)
        for c, x, y in zip(codes, ig_a, ig_l, strict=True):
            cat_a[c] += float(x)
            cat_l[c] += float(y)
        shares = net_intragroup(shares, {c: x for c, x in cat_a.items() if x},  # SnbError is a ValueError
                                {c: x for c, x in cat_l.items() if x})
    s_a = np.array([shares.claims_share(c) for c in codes])
    s_l = np.array([shares.liabilities_share(c) for c in codes])
    dom_a = a_net * s_a
    dom_l = l_net * s_l
    foreign_a = a_net - dom_a
    foreign_l = l_net - dom_l
    t_a, t_l = float(dom_a.sum()), float(dom_l.sum())
    if t_a <= 0:
        raise ValueError("total domestic interbank claims must be positive")
    if t_l < t_a * (1 - 1e-12):
        raise ValueError(f"domestic claims {t_a:.6g} exceed domestic liabilities {t_l:.6g}; ADR-0018 "
                         "assumes T_L >= T_A (decide the other case in an ADR first)")
    zero = np.zeros(len(labels))
    if method == "creditor_exact":
        factor = t_a / t_l
        assets, liab = dom_a, dom_l * factor
        ext_dom, reclass = dom_l - liab, zero
    else:  # debtor_exact
        factor = t_l / t_a
        assets, liab = dom_a * factor, dom_l
        ext_dom, reclass = zero, assets - dom_a
    check_feasible(assets, liab)
    return InterbankMarginals(
        labels=labels, assets=assets, liabilities=liab, factor=factor, method=method,
        reported_assets=a_rep, reported_liabilities=l_rep, claims_share=s_a, liabilities_share=s_l,
        foreign_assets=foreign_a, foreign_liabilities=foreign_l, ext_domestic=ext_dom, asset_reclass=reclass,
        total_claims_domestic=t_a, total_liabilities_domestic=t_l, share_source=shares.as_dict(),
        intragroup_assets=ig_a, intragroup_liabilities=ig_l, intragroup=tuple(intragroup))


def _intragroup_removals(table: Any, labels: tuple[str, ...], codes: list[str],
                         positions: Sequence[IntragroupPosition]) -> tuple[np.ndarray, np.ndarray]:
    """Per-node reported claims / liabilities removed by `positions` (bank side + rest-node mirror)."""
    if "node_type" not in table:
        raise ValueError("intragroup netting needs the column node_type (bank / rest_of_system)")
    kinds = [str(x) for x in table["node_type"]]
    index = {lab: i for i, lab in enumerate(labels)}
    ig_a, ig_l = np.zeros(len(labels)), np.zeros(len(labels))
    for p in positions:
        i = index.get(p.label)
        if i is None or kinds[i] != "bank":
            raise ValueError(f"intragroup position for {p.label!r}: no sample bank with this label")
        if codes[i] != p.category:
            raise ValueError(f"intragroup position for {p.label!r}: category {p.category} but the table "
                             f"says {codes[i]}")
        if not (math.isfinite(p.due_from) and math.isfinite(p.due_to)) or p.due_from < 0 or p.due_to < 0:
            raise ValueError(f"intragroup position for {p.label!r}: amounts must be finite and >= 0")
        rest = [k for k, (c, t) in enumerate(zip(codes, kinds, strict=True))
                if c == p.counterpart_category and t == "rest_of_system"]
        if len(rest) != 1:
            raise ValueError(f"intragroup position for {p.label!r}: need exactly one rest node of category "
                             f"{p.counterpart_category}, found {len(rest)}")
        ig_a[i] += p.due_from
        ig_l[i] += p.due_to
        ig_a[rest[0]] += p.due_to  # the counterpart's claim on the bank (mirror of the bank's liability)
        ig_l[rest[0]] += p.due_from
    return ig_a, ig_l


def check_feasible(assets: np.ndarray, liabilities: np.ndarray, rtol: float = 1e-9) -> None:
    """Raise ValueError if no non-negative zero-diagonal matrix has these marginals.

    Necessary conditions: equal totals, non-negative entries, and no bank lends (borrows) more than
    all other banks together borrow (lend): a_i <= T - l_i and l_j <= T - a_j. They are also
    sufficient: `minimum_density` constructs a matrix whenever they hold (ADR-0016 point 3).
    """
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    if a.shape != liab.shape or a.ndim != 1:
        raise ValueError("assets and liabilities must be 1-D arrays of equal length")
    if np.any(a < 0) or np.any(liab < 0) or not (np.all(np.isfinite(a)) and np.all(np.isfinite(liab))):
        raise ValueError("marginals must be finite and non-negative")
    total = a.sum()
    if total <= 0:
        raise ValueError("total interbank assets must be positive")
    if abs(total - liab.sum()) > rtol * total:
        raise ValueError(f"totals differ (assets {total:.6g} vs liabilities {liab.sum():.6g}); "
                         "call reconcile_totals first and record the factor")
    slack = rtol * total
    if np.any(a > total - liab + slack) or np.any(liab > total - a + slack):
        raise ValueError("marginals infeasible with zero diagonal (one bank dominates the market)")


def n_links(X: np.ndarray) -> int:
    """Number of strictly positive exposures."""
    return int(np.count_nonzero(np.asarray(X) > 0))


def admissible_pairs(assets: np.ndarray, liabilities: np.ndarray) -> np.ndarray:
    """Boolean mask of pairs that may carry an exposure: i != j, a_i > 0, l_j > 0.

    `maximum_entropy` is positive on exactly these pairs (positive prior, positive scaling factors), so
    their count is the link count of the dense benchmark.
    """
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    mask = np.outer(a > 0, liab > 0)
    np.fill_diagonal(mask, False)
    return mask


def density(X: np.ndarray, assets: np.ndarray, liabilities: np.ndarray) -> float:
    """Links / admissible pairs (see `admissible_pairs`)."""
    return n_links(X) / int(admissible_pairs(assets, liabilities).sum())


def _ras(a: np.ndarray, liab: np.ndarray, support: np.ndarray, tol: float, max_iter: int) -> np.ndarray:
    """RAS/IPF from the prior a_i l_j / T restricted to `support` (boolean mask, zero diagonal).

    Converges to the entropy-closest matrix with this support whenever a matrix that is strictly positive
    on `support` has the marginals (Sinkhorn; ADR-0016 point 5). `tol` is relative to total exposure.
    """
    total = a.sum()
    X = np.outer(a, liab) / total * support
    for _ in range(max_iter):
        r = X.sum(axis=1)
        X *= np.divide(a, r, out=np.zeros_like(a), where=r > 0)[:, None]
        c = X.sum(axis=0)
        X *= np.divide(liab, c, out=np.zeros_like(liab), where=c > 0)[None, :]
        err = max(np.max(np.abs(X.sum(axis=1) - a)), np.max(np.abs(X.sum(axis=0) - liab)))
        if err < tol * total:
            return X
    raise RuntimeError("RAS did not converge")


def maximum_entropy(assets: np.ndarray, liabilities: np.ndarray,
                    tol: float = 1e-10, max_iter: int = 100_000) -> np.ndarray:
    """X[i, j] = lending from i to j (CHF mn). Row sums = assets, column sums = liabilities.

    Totals must already match (see `reconcile_totals`). `tol` is relative to total exposure. RAS is slow
    when a bank is close to the feasibility bound a_i = T - l_i; `max_iter` was raised from 10,000 to
    100,000 (ADR-0016 point 5), which changes no converged result (same iterations, same stopping rule).
    """
    check_feasible(assets, liabilities)
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    support = ~np.eye(len(a), dtype=bool)
    return _ras(a, liab, support, tol, max_iter)


FillRule = Literal["largest", "value", "random_order"]


def _sparse_fill(a: np.ndarray, liab: np.ndarray, rule: FillRule,
                 rng: np.random.Generator | None = None, start: np.ndarray | None = None) -> np.ndarray:
    """Sequential sparse allocation with exact marginals (ADR-0016 points 2-3).

    `start` (optional): a partial allocation (non-negative, zero diagonal, row/column sums <= a / l)
    that is completed; the diagonal-repair bound below holds for any such start (ADR-0020 point 5).

    Each step picks an off-diagonal pair (i, j) with remaining assets of i and remaining liabilities of j
    both positive and books the largest possible exposure min(a_i, l_j), which exhausts row i or column j.
    Pair choice: "largest" = largest possible exposure (ties: lowest row-major index), "value" = at random
    with probability proportional to that exposure, "random_order" = uniformly at random. If only one
    bank k is left owing itself r (the diagonal), r is rerouted through existing links (diagonal repair).
    """
    n = len(a)
    total = a.sum()
    eps = ZERO_RTOL * total
    X = np.zeros((n, n)) if start is None else np.array(start, dtype=float)
    ar = a - X.sum(axis=1)
    lr = liab - X.sum(axis=0)
    off = ~np.eye(n, dtype=bool)

    def book(i: int, j: int) -> None:
        x = min(ar[i], lr[j])
        X[i, j] += x
        ar[i] -= x
        lr[j] -= x

    if rule == "random_order":
        assert rng is not None
        pairs = np.flatnonzero(off)
        for idx in rng.permutation(pairs):
            i, j = divmod(int(idx), n)
            if ar[i] > eps and lr[j] > eps:
                book(i, j)
    else:
        while True:
            cap = np.minimum.outer(np.where(ar > eps, ar, 0.0), np.where(lr > eps, lr, 0.0)) * off
            if not np.any(cap > 0):
                break
            if rule == "largest":
                idx = int(np.argmax(cap))
            else:
                assert rng is not None
                p = cap.ravel() / cap.sum()
                idx = int(rng.choice(n * n, p=p))
            book(*divmod(idx, n))

    rows = np.flatnonzero(ar > eps)
    cols = np.flatnonzero(lr > eps)
    if len(rows) and len(cols):
        # Stuck: only (k, k) is left. Mass outside row and column k is T - a_k - l_k + r >= r by the
        # feasibility condition a_k + l_k <= T, so the reroute X[i,j] -> X[i,k] + X[k,j] always finishes.
        if not (len(rows) == len(cols) == 1 and rows[0] == cols[0]):  # pragma: no cover - by construction
            raise RuntimeError("sparse fill stopped with off-diagonal volume left")
        k = int(rows[0])
        r = min(ar[k], lr[k])
        while r > eps:
            outside = X.copy()
            outside[k, :] = 0.0
            outside[:, k] = 0.0
            idx = int(np.argmax(outside))
            i, j = divmod(idx, n)
            d = min(outside[i, j], r)
            if d <= 0:  # pragma: no cover - excluded by check_feasible
                raise RuntimeError("diagonal repair failed: marginals infeasible")
            X[i, j] = 0.0 if d == X[i, j] else X[i, j] - d
            X[i, k] += d
            X[k, j] += d
            r -= d
    return X


def minimum_density(assets: np.ndarray, liabilities: np.ndarray, *, n_restarts: int = 0,
                    seed: int | None = None) -> np.ndarray:
    """Sparse benchmark (Anand, Craig & von Peter 2015 style; spec 03 section 5.2, ADR-0016).

    Deterministic core: book the largest possible exposure first until all marginals are exhausted, with
    a diagonal repair if the last bank would owe itself. At most (number of non-zero marginals - 1) links
    before a repair. Optional `n_restarts` stochastic fills (pair chosen with probability proportional to
    its possible exposure, ACvP's value-function idea [VERIFY]) with `seed`; the fill with the fewest links
    wins, ties keep the deterministic fill. Marginals are exact (no penalty trade-off, ADR-0016 point 1).
    Finding the true minimum is NP-hard in general, so the result is a sparse upper bound on it.
    """
    check_feasible(assets, liabilities)
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    if n_restarts < 0:
        raise ValueError("n_restarts must be >= 0")
    best = _sparse_fill(a, liab, "largest")
    if n_restarts:
        if seed is None or seed < 0:
            raise ValueError("n_restarts > 0 needs an explicit non-negative seed")
        rng = np.random.default_rng(seed)
        for _ in range(n_restarts):
            X = _sparse_fill(a, liab, "value", rng)
            if n_links(X) < n_links(best):
                best = X
    return best


@dataclass(frozen=True)
class ACvPParams:
    """Parameters of the ACvP-prior sparse benchmark (Anand, Craig & von Peter, Bundesbank DP 02/2014,
    Algorithm 1; ADR-0020). No defaults: `ACVP_BASE` is the set fixed before any result.

    V(X) = -link_cost x links - sum_i alpha (AD_i / T)^2 - sum_j delta (LD_j / T)^2, AD / LD = unallocated
    assets / liabilities, T = total volume (deviations as shares of T so V is scale-free [ASSUMPTION]).
    theta = Metropolis inverse temperature (math.inf = accept only if V does not fall); delete_prob =
    epsilon, probability that a proposal also deletes one random existing link; loading = lambda, a new
    link books lambda x min(AD_i, LD_j); stop_share = stop once this share of T is allocated; trials =
    independent runs from one seeded generator, the run with the fewest final links wins (ties: first).
    """

    link_cost: float
    alpha: float
    delta: float
    theta: float
    delete_prob: float
    loading: float
    stop_share: float
    trials: int

    def __post_init__(self) -> None:
        if not (math.isfinite(self.link_cost) and self.link_cost >= 0):
            raise ValueError("link_cost must be finite and >= 0")
        if not all(math.isfinite(w) and w > 0 for w in (self.alpha, self.delta)):
            raise ValueError("alpha and delta must be finite and > 0")
        if not self.theta > 0:
            raise ValueError("theta must be > 0 (math.inf allowed)")
        if not 0 <= self.delete_prob < 1:
            raise ValueError("delete_prob must be in [0, 1)")
        if not 0 < self.loading <= 1:
            raise ValueError("loading must be in (0, 1]")
        if not 0 < self.stop_share <= 1:
            raise ValueError("stop_share must be in (0, 1]")
        if self.trials < 1:
            raise ValueError("trials must be >= 1")


# Pre-fixed base (ADR-0020 point 3): lambda = 1 and the 99.9% stop are ACvP's (ADR-0016 amendment);
# c = 0, theta = inf, epsilon = 0 are the exact-marginal limit of ADR-0016 point 1 (marginal misfit
# infinitely costly relative to links), in which alpha and delta do not move the result; trials = 100
# is [ASSUMPTION]. Published values of c, alpha, delta, theta, epsilon: [VERIFY] (G58).
ACVP_BASE = ACvPParams(link_cost=0.0, alpha=1.0, delta=1.0, theta=math.inf, delete_prob=0.0,
                       loading=1.0, stop_share=0.999, trials=100)


@dataclass(frozen=True)
class ACvPResult:
    """Outcome of `acvp_sparse_details`: the network and what the stochastic stage did (for reports)."""

    network: np.ndarray
    trial: int  # index of the winning trial
    links: int
    links_at_stop: int  # links when the Metropolis stage stopped (before the exact completion)
    completed_share: float  # share of T placed by stage 2 (<= 1 - stop_share when stop_reason = "volume")
    steps: int  # proposals in the winning trial
    stop_reason: str  # "volume" (stop_share reached) or "diagonal" (only one node owing itself was left)


def _acvp_value(X: np.ndarray, a: np.ndarray, liab: np.ndarray, total: float, p: ACvPParams) -> float:
    ad = (a - X.sum(axis=1)) / total
    ld = (liab - X.sum(axis=0)) / total
    return float(-p.link_cost * n_links(X) - p.alpha * np.sum(ad * ad) - p.delta * np.sum(ld * ld))


def _acvp_run(a: np.ndarray, liab: np.ndarray, p: ACvPParams, rng: np.random.Generator,
              max_steps: int) -> tuple[np.ndarray, int, int, float, str]:
    """One run of the ACvP stage, then the exact completion.

    Returns (X, links at stop, steps, share of the volume placed by the completion, stop reason).
    """
    n = len(a)
    total = float(a.sum())
    eps = ZERO_RTOL * total
    off = ~np.eye(n, dtype=bool)
    X = np.zeros((n, n))
    V = _acvp_value(X, a, liab, total, p)
    steps = 0
    reason = "volume"
    while X.sum() < p.stop_share * total:
        ad = a - X.sum(axis=1)
        ld = liab - X.sum(axis=0)
        ok = np.outer(ad > eps, ld > eps) & off
        if not ok.any():
            reason = "diagonal"  # only one node owing itself is left; the completion repairs it
            break
        steps += 1
        if steps > max_steps:
            raise RuntimeError(f"ACvP stage did not reach {p.stop_share:.4g} of the volume in {max_steps} "
                               "proposals; parameters stall the chain")
        adp = np.where(ad > eps, ad, 1.0)
        ldp = np.where(ld > eps, ld, 1.0)
        q = np.where(ok, np.maximum(adp[:, None] / ldp[None, :], ldp[None, :] / adp[:, None]), 0.0)
        idx = int(rng.choice(n * n, p=q.ravel() / q.sum()))
        i, j = divmod(idx, n)
        Xp = X.copy()
        Xp[i, j] += p.loading * min(ad[i], ld[j])
        if p.delete_prob > 0 and rng.uniform() < p.delete_prob:
            existing = np.flatnonzero(X.ravel() > 0)
            existing = existing[existing != idx]
            if len(existing):
                Xp.flat[int(rng.choice(existing))] = 0.0
        Vp = _acvp_value(Xp, a, liab, total, p)
        if Vp >= V or (math.isfinite(p.theta) and rng.uniform() < math.exp(p.theta * (Vp - V))):
            X, V = Xp, Vp
    completed = max(0.0, 1.0 - float(X.sum()) / total)
    return _sparse_fill(a, liab, "largest", start=X), n_links(X), steps, completed, reason


def acvp_sparse_details(assets: np.ndarray, liabilities: np.ndarray, *, seed: int,
                        params: ACvPParams = ACVP_BASE, max_steps: int = 1_000_000) -> ACvPResult:
    """ACvP-prior sparse benchmark with exact marginals (spec 03 section 5.2a, ADR-0020).

    Stage 1 (Anand, Craig & von Peter, DP 02/2014, Algorithm 1, as summarised in the ADR-0016
    amendment): propose pair (i, j), i != j, AD_i > 0, LD_j > 0, with probability proportional to
    max(AD_i / LD_j, LD_j / AD_i) on the current unallocated volumes (favours pairs of very different
    size) [VERIFY: current vs initial volumes, G58]; book lambda x min(AD_i, LD_j); with probability epsilon
    also delete one random existing link; accept if V does not fall, else with probability
    exp(theta (V' - V)); stop when stop_share of the volume is allocated.
    Stage 2 (ours, ADR-0016 point 1): complete the residual exactly with the largest-first fill and the
    diagonal repair (`_sparse_fill` from the stage-1 matrix), so marginals hold exactly.
    `params.trials` runs from `default_rng(seed)`; fewest final links wins. Same inputs -> bit-identical.
    """
    check_feasible(assets, liabilities)
    if seed < 0:
        raise ValueError("seed must be a non-negative integer")
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    rng = np.random.default_rng(seed)
    best: ACvPResult | None = None
    for t in range(params.trials):
        X, at_stop, steps, completed, reason = _acvp_run(a, liab, params, rng, max_steps)
        res = ACvPResult(network=X, trial=t, links=n_links(X), links_at_stop=at_stop,
                         completed_share=completed, steps=steps, stop_reason=reason)
        if best is None or res.links < best.links:
            best = res
    assert best is not None
    return best


def acvp_sparse(assets: np.ndarray, liabilities: np.ndarray, *, seed: int,
                params: ACvPParams = ACVP_BASE, max_steps: int = 1_000_000) -> np.ndarray:
    """The network of `acvp_sparse_details` (main sparse benchmark, ADR-0020)."""
    return acvp_sparse_details(assets, liabilities, seed=seed, params=params, max_steps=max_steps).network


def ensemble(assets: np.ndarray, liabilities: np.ndarray, n_draws: int, seed: int, *,
             tol: float = 1e-10, max_iter: int = 100_000, max_patterns: int = 10_000) -> list[np.ndarray]:
    """K admissible networks between the two benchmarks (spec 03 section 5.3, ADR-0016 points 4-5).

    Draw k: target link count L_k = ceil(L_md + u_k (L_me - L_md)) with stratified u_k = (k + U_k) / K
    (L_md = links of `minimum_density`, L_me = admissible pairs = links of `maximum_entropy`).
    Support = union of random-order sparse fills (each one an exact admissible network) until it has
    >= L_k links (or `max_patterns` fills; only binding at the bound a_i = T - l_i, where some pairs
    must be zero).
    Weights = RAS on that support from the maxent prior a_i l_j, i.e. the maximum-entropy network given the
    sampled sparse pattern. Every draw keeps the marginals, has a zero diagonal, no negative entry, and
    L_md <= links <= L_me. Same (marginals, n_draws, seed) -> bit-identical draws. The benchmarks are not
    part of the list; they are the band edges and are computed separately.
    """
    check_feasible(assets, liabilities)
    if n_draws < 1:
        raise ValueError("n_draws must be >= 1")
    if seed < 0:
        raise ValueError("seed must be a non-negative integer")
    a = np.asarray(assets, dtype=float)
    liab = np.asarray(liabilities, dtype=float)
    lo = n_links(minimum_density(a, liab))
    hi = int(admissible_pairs(a, liab).sum())  # = n_links(maximum_entropy(a, liab)), without running RAS
    rng = np.random.default_rng(seed)
    u = (np.arange(n_draws) + rng.uniform(size=n_draws)) / n_draws
    draws = []
    for k in range(n_draws):
        target = min(hi, math.ceil(lo + u[k] * (hi - lo)))
        support = np.zeros((len(a), len(a)), dtype=bool)
        for _ in range(max_patterns):
            support |= _sparse_fill(a, liab, "random_order", rng) > 0
            if int(support.sum()) >= target:
                break
        draws.append(_ras(a, liab, support, tol, max_iter))
    return draws


def band_networks(assets: np.ndarray, liabilities: np.ndarray, *, n_draws: int, seed: int,
                  acvp_params: ACvPParams = ACVP_BASE) -> dict[str, np.ndarray]:
    """All networks of the reporting band (spec 03 section 5.4, ADR-0020 point 6), in a fixed order:
    "maxent" (dense benchmark), "acvp" (main sparse benchmark), "greedy" (second sparse benchmark,
    `minimum_density` with R = 0), then "draw_000" ... (ensemble). A network-dependent result is
    reported as the range over all of them. `seed` seeds the ACvP trials and the ensemble separately
    (each function builds its own generator from it).
    """
    nets = {"maxent": maximum_entropy(assets, liabilities),
            "acvp": acvp_sparse(assets, liabilities, seed=seed, params=acvp_params),
            "greedy": minimum_density(assets, liabilities)}
    for k, X in enumerate(ensemble(assets, liabilities, n_draws=n_draws, seed=seed)):
        nets[f"draw_{k:03d}"] = X
    return nets
