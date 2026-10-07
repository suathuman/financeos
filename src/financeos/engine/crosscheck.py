"""Independent clearing implementations used to cross-check `engine.clearing` (docs/11 C1, ADR-0024).

Not used by the engine. Two references, both written without reusing `engine.clearing` code:

1. NEVA (Barucca et al. 2020, Math. Finance 30(4), DOI 10.1111/mafi.12272; code
   github.com/marcobardoscia/neva, LGPLv3, pinned commit in pyproject, optional extra `crosscheck`).
   NEVA values equities by iterating E_i = A^e_i - L^e_i + sum_j A_ij V(E_j) - L^ib_i from book equity.
   Its Eisenberg-Noe valuation function is V(E_j) = 1 if E_j > 0 else max((E_j + Lbar_j) / Lbar_j, 0)
   with Lbar_j = L^ib_j + L^e_j, i.e. external liabilities rank pari passu with interbank ones.
   Mapping (`neva_clearing`): A^e_i = e_i (external assets after the shock), L^ib_i = sum_j L_ij,
   L^e_i = ext_i (owed to EXT, ADR-0018), A_ij = L_ji. Then p_i = V(E_i) x pbar_i is the clearing payment
   with EXT paid pro rata, as in `engine.clearing`. With `augmented=True`, EXT is instead an explicit NEVA
   bank (no liabilities, holds the claims ext_i), so EXT also runs through NEVA's network path.
2. Optimisation (`lp_clearing`, scipy HiGHS). The greatest clearing vector p* is the greatest fixed point
   of the monotone map Phi(p) = min(pbar, max(0, e + Pi^T p)). By Tarski every post-fixed point
   p <= Phi(p) satisfies p <= p*, so p* is the unique maximiser of sum(p) over post-fixed points (our
   derivation; Eisenberg & Noe 2001 give an optimisation characterisation for e >= 0 [VERIFY statement]).
   With e >= 0 the set is {0 <= p <= pbar, p <= e + Pi^T p}: an LP (`linprog`). With some e_i < 0 the
   max(0, .) makes it non-convex; a binary z_i (bank i pays 0) gives the exact MILP
   p_i - (Pi^T p)_i - M_i z_i <= e_i, p_i <= pbar_i (1 - z_i), M_i = -e_i (`milp`); with the zero set
   found by the MILP fixed, the remaining payments are re-solved as the LP at tolerance `tol`.

Units: CHF mn, as in `engine.clearing`. Tolerances are set and documented in the cross-check tests.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

# Agreement required between `engine.clearing` and every reference: max_i |p_i - q_i| <= CROSSCHECK_RTOL x
# max(max pbar, 1). Binding bound: the engine accepts a fixed-point residual of 1e-9 x max pbar (ADR-0024).
CROSSCHECK_RTOL = 1e-9


def _inputs(liabilities: np.ndarray, external_assets: np.ndarray,
            external_liabilities: np.ndarray | None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    L = np.asarray(liabilities, dtype=float)
    e = np.asarray(external_assets, dtype=float)
    ext = np.zeros(len(e)) if external_liabilities is None else np.asarray(external_liabilities, dtype=float)
    if L.ndim != 2 or L.shape != (len(e), len(e)) or ext.shape != e.shape:
        raise ValueError("shape mismatch")
    if np.any(L < 0) or np.any(np.diag(L) != 0) or np.any(ext < 0):
        raise ValueError("liabilities must be non-negative with zero diagonal")
    return L, e, ext


def _neva() -> Any:
    with warnings.catch_warnings():  # NEVA's docstrings contain invalid escapes (SyntaxWarning on compile)
        warnings.simplefilter("ignore", SyntaxWarning)
        import neva

    return neva


def _neva_eisenberg_noe(equity: float, liabtot: float) -> float:
    from neva import ibeval

    return float(ibeval.eisenberg_noe(equity, liabtot))


def neva_clearing(liabilities: np.ndarray, external_assets: np.ndarray,
                  external_liabilities: np.ndarray | None = None, *, augmented: bool = False,
                  tol: float = 1e-14, max_iter: int = 1_000_000) -> tuple[np.ndarray, int]:
    """Clearing payments from NEVA's Eisenberg-Noe valuation (module docstring). Returns (p, iterations).

    `augmented=True` models EXT as an explicit NEVA bank. `tol` is NEVA's stopping rule (sum of relative
    equity changes between two iterations). Raises RuntimeError if NEVA stops at `max_iter`.
    """
    neva = _neva()
    L, e, ext = _inputs(liabilities, external_assets, external_liabilities)
    n = len(e)
    if augmented:
        banks = [neva.Bank(extasset=float(e[i]), extliab=0.0, ibliabtot=float(L[i].sum() + ext[i]),
                           name=str(i)) for i in range(n)]
        banks.append(neva.Bank(extasset=0.0, extliab=0.0, ibliabtot=0.0, name="EXT"))
        claims = np.zeros((n + 1, n + 1))  # claims[i, j] = what i lends to j = L[j, i]
        claims[:n, :n] = L.T
        claims[n, :n] = ext
    else:
        banks = [neva.Bank(extasset=float(e[i]), extliab=float(ext[i]), ibliabtot=float(L[i].sum()),
                           name=str(i)) for i in range(n)]
        claims = L.T
    for i, bank in enumerate(banks):
        bank.set_ibasset([(banks[j], float(claims[i, j])) for j in range(len(banks)) if claims[i, j] > 0])
    system = neva.BankingSystem(banks, tol=tol, maxiter=max_iter, save_history=True)
    for bank in system:
        bank.ibeval = lambda eq, b=bank: _neva_eisenberg_noe(eq, b.ibliabtot + b.extliab)
    system.fixedpoint_equity()
    iterations = len(system.history) - 1
    if iterations >= max_iter:
        raise RuntimeError(f"NEVA did not converge in {max_iter} iterations")
    equity = np.array(system.get_equity()[:n], dtype=float)
    p_bar = L.sum(axis=1) + ext
    value = np.array([_neva_eisenberg_noe(equity[i], p_bar[i]) if p_bar[i] > 0 else 0.0 for i in range(n)])
    return value * p_bar, iterations


def lp_clearing(liabilities: np.ndarray, external_assets: np.ndarray,
                external_liabilities: np.ndarray | None = None, *, tol: float = 1e-10) -> np.ndarray:
    """Greatest clearing vector as max sum(p) over post-fixed points (module docstring), scipy HiGHS.

    Inputs are scaled by s = max(pbar, |e|, 1) before solving. LP if e >= 0 (`tol` = HiGHS primal and dual
    feasibility tolerance on the scaled problem), otherwise the MILP with one binary per bank with e_i < 0
    (scipy's `milp` takes no feasibility tolerance: HiGHS default; relative MIP gap 0).
    """
    L, e, ext = _inputs(liabilities, external_assets, external_liabilities)
    n = len(e)
    p_bar = L.sum(axis=1) + ext
    s = max(float(p_bar.max(initial=0.0)), float(np.abs(e).max(initial=0.0)), 1.0)
    pb, es = p_bar / s, e / s
    safe = np.where(p_bar > 0, p_bar, 1.0)
    Pi = np.where(p_bar[:, None] > 0, L / safe[:, None], 0.0)
    A = np.eye(n) - Pi.T  # (I - Pi^T) p <= e
    neg = np.flatnonzero(es < 0)
    if neg.size == 0:
        res = linprog(-np.ones(n), A_ub=A, b_ub=es, bounds=list(zip(np.zeros(n), pb, strict=True)),
                      method="highs", options={"primal_feasibility_tolerance": tol,
                                               "dual_feasibility_tolerance": tol})
        if res.status != 0:
            raise RuntimeError(f"linprog failed: {res.message}")
        return np.clip(np.asarray(res.x[:n]), 0.0, pb) * s
    k = neg.size
    Z = np.zeros((n, k))
    Z[neg, np.arange(k)] = es[neg]  # -M_i z_i with M_i = -e_i
    rows_fix = np.zeros((n, n + k))
    rows_fix[:, :n] = np.eye(n)
    rows_fix[neg, n + np.arange(k)] = pb[neg]  # p_i + pbar_i z_i <= pbar_i
    cons = [LinearConstraint(np.hstack([A, Z]), -np.inf, es), LinearConstraint(rows_fix, -np.inf, pb)]
    c = np.concatenate([-np.ones(n), np.zeros(k)])
    res = milp(c, constraints=cons, integrality=np.concatenate([np.zeros(n), np.ones(k)]),
               bounds=Bounds(np.zeros(n + k), np.concatenate([pb, np.ones(k)])),
               options={"mip_rel_gap": 0.0})  # milp exposes no feasibility tolerance: HiGHS default
    if res.status == 4:  # HiGHS "Solve error" on some random cases (seed 4096): same problem without presolve
        res = milp(c, constraints=cons, integrality=np.concatenate([np.zeros(n), np.ones(k)]),
                   bounds=Bounds(np.zeros(n + k), np.concatenate([pb, np.ones(k)])),
                   options={"mip_rel_gap": 0.0, "presolve": False})
    if res.status != 0:
        raise RuntimeError(f"milp failed: {res.message}")
    # Refine: with the zero-payers fixed by the MILP, the rest is the LP above at tolerance `tol`.
    zero = np.zeros(n, dtype=bool)
    zero[neg] = np.asarray(res.x[n:]) > 0.5
    keep = ~zero
    ub = np.where(zero, 0.0, pb)
    ref = linprog(-np.ones(n), A_ub=A[keep], b_ub=es[keep], bounds=list(zip(np.zeros(n), ub, strict=True)),
                  method="highs", options={"primal_feasibility_tolerance": tol,
                                           "dual_feasibility_tolerance": tol})
    if ref.status != 0:
        raise RuntimeError(f"LP refinement of the MILP solution failed: {ref.message}")
    return np.clip(np.asarray(ref.x[:n]), 0.0, pb) * s


def max_rel_diff(p: np.ndarray, q: np.ndarray, p_bar: np.ndarray) -> float:
    """max_i |p_i - q_i| / max(max pbar, 1): the comparison metric of the cross-check (ADR-0024)."""
    scale = max(float(np.max(p_bar, initial=0.0)), 1.0)
    return float(np.max(np.abs(np.asarray(p) - np.asarray(q)), initial=0.0) / scale)


# ---------- shared test networks (tests/test_clearing_crosscheck.py, scripts/clearing_crosscheck.py) -------

@dataclass(frozen=True)
class Case:
    """One clearing problem: L[i, j] = i owes j, e = external assets after the shock, ext = owed to EXT.

    `expected` is an analytic answer where one is derived by hand (handmade cases only), else None.
    """

    family: str
    name: str
    L: np.ndarray
    e: np.ndarray
    ext: np.ndarray
    expected: np.ndarray | None = None


def handmade_cases() -> list[Case]:
    """Small networks with answers derived by hand (derivation in each comment). CHF mn."""
    z = np.zeros
    ring = np.array([[0, 10, 0], [0, 0, 10], [10, 0, 0]], dtype=float)
    chain = np.array([[0, 10, 0], [0, 0, 10], [0, 0, 0]], dtype=float)
    pair = np.array([[0, 10], [10, 0]], dtype=float)
    return [
        # ring, no external assets: every p = c(1,1,1), c in [0, 10] clears; the greatest is c = 10
        Case("handmade", "ring_greatest", ring, z(3), z(3), np.array([10.0, 10.0, 10.0])),
        # chain A -> B -> C: A has 4, pays 4; B receives 4, pays 4; C owes nothing
        Case("handmade", "chain_default", chain, np.array([4.0, 0.0, 0.0]), z(3), np.array([4.0, 4.0, 0.0])),
        # negative external assets: B has 13 >= 10 and pays A in full; A has -5 + 10 = 5 and pays 5 of 10
        Case("handmade", "negative_e_partial", pair, np.array([-5.0, 13.0]), z(2), np.array([5.0, 10.0])),
        # A has -12 + 10 = -2 < 0 and pays 0; B has 13 + 0 >= 10 and pays in full
        Case("handmade", "negative_e_zero", pair, np.array([-12.0, 13.0]), z(2), np.array([0.0, 10.0])),
        # cycle of defaulters with EXT: p = 1 + (10/15) p by symmetry -> p = 3 each (pbar = 15)
        Case("handmade", "defaulter_cycle_ext", pair, np.array([1.0, 1.0]), np.array([5.0, 5.0]),
             np.array([3.0, 3.0])),
        # bank owing only EXT: pays min(pbar, e) = 6 of 8; the other bank owes nothing
        Case("handmade", "ext_only_debtor", np.zeros((2, 2)), np.array([6.0, 1.0]), np.array([8.0, 0.0]),
             np.array([6.0, 0.0])),
        # pro rata with EXT: A owes B 6 and EXT 4 (pbar 10) but has only 5 -> pays 5 (B gets 3, EXT 2)
        Case("handmade", "pro_rata_ext", np.array([[0, 6], [0, 0]], dtype=float), np.array([5.0, 0.0]),
             np.array([4.0, 0.0]), np.array([5.0, 0.0])),
        # cycle restores a bank: A owes B 6 and EXT 4, has 5; B owes A 5, has 2. From pbar: A has 5 + 5 = 10,
        # B has 2 + 6 = 8 >= 5, so the greatest clearing vector is full payment (10, 5)
        Case("handmade", "cycle_full_payment", np.array([[0, 6], [5, 0]], dtype=float), np.array([5.0, 2.0]),
             np.array([4.0, 0.0]), np.array([10.0, 5.0])),
    ]


def random_case(rng: np.random.Generator, name: str) -> Case:
    """Random network: 2-14 nodes, density ~0.4, log-uniform scale 1-1e6 CHF mn, EXT on half the nodes,
    external assets negative for some nodes in half of the draws."""
    n = int(rng.integers(2, 15))
    scale = 10 ** rng.uniform(0, 6)
    L = rng.exponential(1, (n, n)) * (rng.random((n, n)) < 0.4) * scale
    np.fill_diagonal(L, 0.0)
    ext = rng.exponential(1, n) * (rng.random(n) < 0.5) * scale
    if rng.random() < 0.5:
        e = rng.normal(0.3, 1.0, n) * scale
    else:
        e = np.abs(rng.normal(0.3, 1.0, n)) * scale
    return Case("random", name, L, e, ext)


# Shock scenarios on the 2025 networks. NOT calibrated and not results (G42): they only create defaults so
# that the solvers are compared where they can differ. Losses are fractions of non-network assets.
UNIFORM_LOSSES = (0.02, 0.05, 0.10)
SINGLE_NODE_EXTRA_LOSS = 0.05


def cases_2025(table: Any, marginals: Any, family: str, *, seed: int, draws: int) -> list[Case]:
    """Clearing problems on reconstructed 2025 networks (maxent, ACvP-prior, greedy, `draws` ensemble draws).

    Clearing balance sheet: obligations = network liabilities + EXT (`marginals.ext_liabilities`); senior
    non-bank liabilities are netted from the external assets, e_i = equity_i + reported interbank
    liabilities_i - network claims_i, so without a shock e_i + full inflows - pbar_i = equity_i. Scenarios:
    no shock; uniform loss x of non-network assets (x in UNIFORM_LOSSES); per node k with obligations, a
    loss of its equity plus SINGLE_NODE_EXTRA_LOSS of its non-network assets.
    """
    from financeos.network.reconstruct import acvp_sparse, ensemble, maximum_entropy, minimum_density

    a, liab = marginals.assets, marginals.liabilities
    equity = np.asarray(table["equity"], dtype=float)
    total = np.asarray(table["total_assets"], dtype=float)
    if not (np.all(np.isfinite(equity)) and np.all(np.isfinite(total))):
        raise ValueError("equity and total assets are needed for every node")
    nets = {"maxent": maximum_entropy(a, liab), "acvp": acvp_sparse(a, liab, seed=seed),
            "greedy": minimum_density(a, liab)}
    for k, X in enumerate(ensemble(a, liab, draws, seed)):
        nets[f"ensemble_{k}"] = X
    ext = marginals.ext_liabilities
    e0 = equity + marginals.reported_liabilities - a
    non_network = total - a
    out: list[Case] = []
    for net, X in nets.items():
        L = X.T  # X[i, j] = i lends to j  ->  L[j, i] = j owes i
        p_bar = L.sum(axis=1) + ext
        out.append(Case(family, f"{net}/no_shock", L, e0.copy(), ext))
        for x in UNIFORM_LOSSES:
            out.append(Case(family, f"{net}/uniform_{x:.2f}", L, e0 - x * non_network, ext))
        for node in np.flatnonzero(p_bar > 0):
            e = e0.copy()
            e[node] -= max(equity[node], 0.0) + SINGLE_NODE_EXTRA_LOSS * non_network[node]
            out.append(Case(family, f"{net}/single_node_{int(node)}", L, e, ext))
    return out


def compare(case: Case) -> dict[str, Any]:
    """Engine vs NEVA (native, augmented) vs LP/MILP on one case: max_rel_diff per reference, defaults."""
    from financeos.engine.clearing import eisenberg_noe

    p_bar = case.L.sum(axis=1) + case.ext
    p = eisenberg_noe(case.L, case.e, external_liabilities=case.ext)
    q, iters = neva_clearing(case.L, case.e, case.ext)
    q_aug, _ = neva_clearing(case.L, case.e, case.ext, augmented=True)
    r = lp_clearing(case.L, case.e, case.ext)
    scale = max(float(p_bar.max(initial=0.0)), 1.0)
    return {
        "family": case.family, "name": case.name, "n": len(case.e),
        "neva": max_rel_diff(p, q, p_bar), "neva_augmented": max_rel_diff(p, q_aug, p_bar),
        "lp": max_rel_diff(p, r, p_bar), "milp": bool(np.any(case.e < 0)), "neva_iterations": iters,
        "expected": None if case.expected is None else max_rel_diff(p, case.expected, p_bar),
        "defaults": int(np.sum(p < p_bar - 1e-9 * scale)),
    }
