"""Report of the PD pilot after ADR-0057 / ADR-0058 (`pd_pilot_v2`, design ADR-0061, implementation ADR-0060).

Units: CHF mn for RG, Req, TS, HS and L_sys; decimals for shares and PC; steps for lags. Reads the raw arrays
of `experiments.pdpilot.write_raw` (results/<run_id>/, git-ignored) and writes tables, figures, report.md and
a manifest to docs/results/<run_id>/. A diagnostic cell (ADR-0060 pt 10) stores only the outcomes that can
differ from its parent; every other outcome is taken from the parent cell (same runs). Bands are the extremes
over the networks of the per-network statistic over seeds, [extreme CI bounds] (ADR-0041); tails are p90
(lower empirical quantile) and the sample maximum, never a p99 (ADR-0061 pt 5). G52: aggregates with 1-2 banks
behind them are suppressed (`metrics.outcomes.suppressed_outcomes`); no output carries a bank label.
Exploratory: pilot seeds, never a P2 decision or a confirmatory claim.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from financeos.experiments.pdpilot import EXISTING, SHARE_RULE, _pc, load_raw
from financeos.experiments.report import md_table
from financeos.provenance import REPO_ROOT
from financeos.metrics.inference import DRAW_PREFIX
from financeos.metrics.outcomes import (
    MEAN,
    BandEstimate,
    CellRuns,
    contrast,
    estimate,
    suppressed_outcomes,
    var,
)
from financeos.provenance import git_hash

MAIN, OFF = "main", "off_check"
PARENTS = ("main", "stress_q9999", "stress_corner")
TRUE_ROWS = {"trigger_true": "main", "stress_corner_true": "stress_corner"}
REF_ROWS = ("reference_none", "reference_partial", "reference_constant")
WHAT_IF = ("sys_shift_0135", "sys_shift_0498", "irb_all")
ELEMENTS = (
    "qc_no_sectoral",
    "qc_no_output",
    "qc_req_minimum",
    "floor_065",
    "floor_070",
    "floor_0725",
    "of_0725",
    "qc_corporate_floor",
    "qc_req_book_equity",
)
DESIGN = {"pd_pilot_v2": "ADR-0061", "pd_pilot_v3": "ADR-0086"}  # design ADR per run id
HIDDEN = ("RG", "HS", "HF", "dE", "HS_req", "DL_req_never_reported", "HB_min_undetected", "DL_never_reported")
P90 = var(0.90)
CAVEAT = (
    "Exploratory pilot (pilot seeds; never a P2 decision). rho_A and theta are latent mechanism parameters, "
    "not "
    "measurements of Swiss banks (Hard Rule 3). Main specification: reported data, reported trigger, no "
    "capital "
    "response, floors in both views (mortgage floor 0.60, each bank's applied output floor), requirement "
    "view "
    "r_i = the bank's disclosed going-concern requirement (diagnostic only; the failure rule stays 8%). It "
    "changes "
    "no existing loss by construction; loss effects come from the rows. Regulatory measure = floored (main, "
    "plain "
    "names), economic = unfloored (`_econ`, the pd_pilot_v1 definition). IRB coverage and book anchors from "
    "verified Pillar 3 cells only (3 IRB banks; missing -> standardised); pool-level PDs (G121, G128); the "
    "floor "
    "anchoring does not reproduce every bank's OV1 5a (G134); NW is book equity, not regulatory capital "
    "(ADR-0038 pt 6). Provisions off (every bank `incurred`, G127), limits off (G122)."
)

Key = tuple[str, float, float, int]


def _fmt(x: float, nd: int = 1) -> str:
    if not math.isfinite(x):
        return "n/a"
    if abs(x) >= 1e5 or (0 < abs(x) < 1e-3):
        return f"{x:.3g}"
    return f"{x:,.{nd}f}".replace(",", "'")


def _band(b: BandEstimate, nd: int = 1, ci: bool = True) -> str:
    core = (
        _fmt(b.minimum, nd) if b.minimum == b.maximum else f"{_fmt(b.minimum, nd)} .. {_fmt(b.maximum, nd)}"
    )
    return f"{core} [{_fmt(b.ci_low, nd)}, {_fmt(b.ci_high, nd)}]" if ci else core


def _range(vals: Sequence[float], nd: int = 1) -> str:
    v = [x for x in vals if math.isfinite(x)]
    if not v:
        return "n/a"
    lo, hi = min(v), max(v)
    return _fmt(lo, nd) if lo == hi else f"{_fmt(lo, nd)} .. {_fmt(hi, nd)}"


class Cells:
    """Index of the pilot's cells by (variant, theta, alpha, providers); diagnostic cells merged onto their
    parent's values (the parent's runs)."""

    def __init__(self, meta: list[dict[str, Any]], raw: Mapping[int, CellRuns]) -> None:
        self.idx: dict[Key, int] = {}
        self.parent_of: dict[str, str | None] = {}
        for m in meta:
            p = m["params"]
            self.idx[(m["variant"], float(p["theta"]), float(p["alpha"]), int(p["providers"]))] = m["index"]
            self.parent_of[m["variant"]] = m.get("diagnostic_of")
        self.raw = dict(raw)
        self._merged: dict[int, CellRuns] = {}
        keys = list(self.idx)
        self.variants = sorted({k[0] for k in keys})
        self.thetas = sorted({k[1] for k in keys})
        self.alphas = sorted({k[2] for k in keys})
        self.provs = sorted({k[3] for k in keys})

    def get(self, v: str, th: float, a: float, g: int) -> CellRuns | None:
        i = self.idx.get((v, th, a, g))
        if i is None:
            return None
        par = self.parent_of.get(v)
        if par is None:
            return self.raw[i]
        if i not in self._merged:
            base = self.get(par, th, a, g)
            assert base is not None
            c = self.raw[i]
            self._merged[i] = CellRuns(
                seeds=c.seeds,
                networks=c.networks,
                values={**base.values, **c.values},
                system_assets=base.system_assets,
                network_digests=c.network_digests,
                state_digest=c.state_digest,
            )
        return self._merged[i]

    def has(self, v: str) -> bool:
        return v in self.variants


def _per_net(c: CellRuns, o: str, f: Callable[[np.ndarray], float]) -> list[float]:
    return [f(c.column(o, k)) for k in c.networks]


def _max_band(c: CellRuns, o: str) -> str:
    return _range(_per_net(c, o, lambda x: float(np.max(x))))


def _ratio_band(c: CellRuns, num: str, den: str, *, complement: bool = False) -> str:
    vals = []
    for k in c.networks:
        d = float(c.column(den, k).sum())
        if d > 0:
            r = float(c.column(num, k).sum()) / d
            vals.append(1.0 - r if complement else r)
    return _range(vals, 3)


def _lag_band(c: CellRuns, prefix: str = "DL_req") -> str:
    vals = []
    for k in c.networks:
        n = float(
            c.column(f"{prefix}_true_breaches", k).sum() - c.column(f"{prefix}_never_reported", k).sum()
        )
        if n > 0:
            vals.append(float(c.column(f"{prefix}_lag_sum", k).sum()) / n)
    return _range(vals, 2)


def _share_band(main: CellRuns, off: CellRuns, o: str, stat: Callable[[np.ndarray], float]) -> str:
    """Per network: 1 - X(main) / X(element off); 'no effect to remove' when X(off) = 0 on every network."""
    vals, zero = [], 0
    for k in main.networks:
        xo, xm = stat(off.column(o, k)), stat(main.column(o, k))
        if xo > 0:
            vals.append(1.0 - xm / xo)
        else:
            zero += 1
    if not vals:
        return "no effect to remove"
    s = _range(vals, 3)
    return s + (f" ({zero} networks with no effect)" if zero else "")


def _rule_holds(b: BandEstimate) -> tuple[bool, float]:
    draws = [k for k in b.per_network if k.startswith(DRAW_PREFIX)]
    share = sum(1 for k in draws if b.per_network[k].ci_low > 0) / len(draws)
    return share >= SHARE_RULE, share


def _same(a: CellRuns, b: CellRuns, keys: Sequence[str]) -> bool:
    return all(np.array_equal(a.values[k], b.values[k]) for k in keys if k in a.values and k in b.values)


def _checks(cs: Cells) -> list[str]:
    out = []
    pairs = [(k, i) for k, i in cs.idx.items() if k[0] == OFF]
    ok = all(_same(cs.raw[i], cs.get(MAIN, *k[1:]), EXISTING) for k, i in pairs)  # type: ignore[arg-type]
    out.append(
        f"1. Main specification vs channel off ({len(pairs)} paired cells): every existing outcome bit for "
        f"bit equal: **{'yes' if ok else 'NO'}**."
    )
    rows = [(k, i) for k, i in cs.idx.items() if k[0] not in PARENTS + (OFF,)]
    par = {**TRUE_ROWS, **{r: MAIN for r in REF_ROWS + WHAT_IF}}
    zero = [
        (k, cs.parent_of.get(k[0]) or par.get(k[0]))
        for k, _ in rows
        if k[1] == 0.0 and not k[0].startswith("sys_shift")
    ]
    ok0 = all(_same(cs.get(*k), cs.get(p, *k[1:]), EXISTING) for k, p in zero if p)  # type: ignore[arg-type]
    hid_cells = [k for k in cs.idx if k[1] == 0.0 and k[0] != OFF and not k[0].startswith("sys_shift")]
    hid_vals = [c.values for c in (cs.get(*k) for k in hid_cells) if c is not None]
    hid = all(np.all(v[o] == 0.0) for v in hid_vals for o in HIDDEN if o in v)
    out.append(
        f"2. theta = 0: every row equals its parent in every existing outcome ({len(zero)} cells): "
        f"**{'yes' if ok0 else 'NO'}**; {', '.join(HIDDEN)} exactly 0 in every theta = 0 run of "
        f"{len(hid_cells)} cells (systematic-shift rows excluded: they hide by design): "
        f"**{'yes' if hid else 'NO'}**."
    )
    for p in PARENTS:
        if not cs.has(p):
            continue
        for th in [t for t in cs.thetas if t > 0]:
            num = den = 0.0
            rg = rge = 0.0
            for g in cs.provs:
                for a in cs.alphas:
                    c = cs.get(p, th, a, g)
                    if c is None:
                        continue
                    num += float(c.values["Req_uncovered"].sum())
                    den += float(c.values["Req_uncovered_econ"].sum())
                    rg += float(np.abs(c.values["RG"]).sum())
                    rge += float(np.abs(c.values["RG_econ"]).sum())
            rr = num / den if den > 0 else float("nan")
            ratio = _fmt(rg / rge if rge else float("nan"), 4)
            out.append(
                f"3. ADR-0057 pt 6 ({p}, theta {th:g}): summed upward requirement gap regulatory / "
                f"economic = {_fmt(rr, 4)}; summed |RG| regulatory / economic = {ratio}."
            )
    b_reg = sum(int(np.sum(c.values["n_gap_bound"])) for c in cs.raw.values() if "n_gap_bound" in c.values)
    b_econ = sum(
        int(np.sum(c.values["n_gap_bound_econ"])) for c in cs.raw.values() if "n_gap_bound_econ" in c.values
    )
    nonpos = sum(
        int(np.sum(c.values["n_rwa_true_nonpos"])) for c in cs.raw.values() if "n_rwa_true_nonpos" in c.values
    )
    by: dict[tuple[str, float], list[float]] = {}
    for k, i in cs.idx.items():
        c = cs.raw[i]
        if cs.parent_of.get(k[0]) is None and "n_gap_bound" in c.values:  # t = 0 quantity: first network
            acc = by.setdefault((k[0], k[1]), [0.0, 0.0])
            acc[0] += float(c.values["n_gap_bound"][:, 0].sum())
            acc[1] += float(c.values["n_irb"][:, 0].sum())
    parts = [f"{v} theta {th:g}: {int(a[0])} of {int(a[1])} ({a[0] / a[1]:.3f})"
             for (v, th), a in sorted(by.items()) if a[0] > 0 and a[1] > 0]
    hit = "; ".join(parts) or "none"
    out.append(
        f"4. Non-negativity bounds: book-level (regulatory) bound in {b_reg} bank-runs, total-level "
        f"(economic, ADR-0054 pt 5) in {b_econ}; regulatory RWA^true <= 0 in {nonpos} (all networks). By "
        f"row and theta, network-independent, bank x seed-cells of IRB banks: {hit}. The book bound acts "
        "only on a fall of a book's true IRB RWA below 0 (the pool-PD scale of a book against the bank's "
        "book RWA, G128): it raises the most negative RG values; it can raise Req_unc only where another "
        "book of the same bank rises by more than the bounded book's pre-floor IRB RWA."
    )
    rg_net = all(
        np.all(cs.raw[i].values["RG"] == cs.raw[i].values["RG"][:, :1])
        for k, i in cs.idx.items()
        if "RG" in cs.raw[i].values
    )
    out.append(f"5. RG does not depend on the network (a t = 0 quantity): **{'yes' if rg_net else 'NO'}**.")
    for r, p in {**TRUE_ROWS, **{x: MAIN for x in REF_ROWS + WHAT_IF}}.items():
        if not cs.has(r):
            continue
        dl = df = 0.0
        for k in [k for k in cs.idx if k[0] == r]:
            c, m = cs.get(*k), cs.get(p, *k[1:])
            assert c is not None and m is not None
            dl = max(dl, float(np.max(np.abs(c.values["L_sys"] - m.values["L_sys"]))))
            df = max(df, float(np.max(np.abs(c.values["F_n"] - m.values["F_n"]))))
        out.append(
            f"6. {r} vs {p}, run by run: max |L_sys difference| = {dl:.3g} CHF mn, max |F_n difference| = "
            f"{df:g}."
        )
    for p in PARENTS + tuple(TRUE_ROWS):
        if not cs.has(p):
            continue
        cells = [cs.get(*k) for k in cs.idx if k[0] == p]
        fmax = max(float(np.max(c.values["F_n"])) for c in cells if c is not None)
        tb = sum(float(c.values["DL_req_true_breaches"].sum()) for c in cells if c is not None)
        hb = sum(float(c.values["DL_req_never_reported"].sum()) for c in cells if c is not None)
        tb8 = sum(float(c.values["DL_true_breaches"].sum()) for c in cells if c is not None)
        hb8 = sum(float(c.values["DL_never_reported"].sum()) for c in cells if c is not None)
        out.append(
            f"7. ADR-0058 pt 4 ({p}, all cells and runs): largest F_n = {fmax:g}; true r_i breaches "
            f"(bank-runs) {tb:g}, of which never reported {hb:g}; true 8% breaches {tb8:g}, never reported "
            f"{hb8:g}."
        )
    return out


def _headroom_lines(sample: str = "2025_v1", numerator: str = "book_equity") -> list[str]:
    """Disclosed headroom (total capital ratio - r_i) from the committed bank table of the run's sample:
    ranges, no labels. numerator: the requirement view's (ADR-0084)."""
    from financeos.data.build import DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, build

    t = build(DEFAULT_BANKS_DIR, DEFAULT_SNB_DIR, DEFAULT_SNB_LIST, sample=sample).table
    b = t[t.node_type == "bank"]
    head = 100 * (b.total_capital_ratio - b.capital_requirement)
    irb = b.irb_approach == "irb"
    r = 100 * b.capital_requirement
    k = b.regulatory_capital if numerator == "regulatory_capital" else b.equity
    below = b.capital_requirement.notna() & (k / b.rwa < b.capital_requirement)
    above_disc = bool((b.total_capital_ratio[below] > b.capital_requirement[below]).all())
    proxy = (
        f"{int(below.sum())} bank(s) ({int((below & irb).sum())} of them IRB) have model book equity / RWA "
        f"below r_i already at the data, while {'every' if above_disc else 'not every'} such bank's "
        "disclosed total capital ratio is above r_i: their r_i breaches in both views are the book-equity "
        "proxy (ADR-0038 pt 6, ADR-0058 pt 3), not a disclosed shortfall, and the PD channel does not move "
        "a standardised bank's RWA."
    )
    return [
        f"Data facts (bank table, ADR-0058 pt 3; no labels): requirement r_i {_range(list(r.dropna()), 2)}% "
        f"of RWA for {int(r.notna().sum())} of {len(b)} banks "
        f"({int(b.capital_requirement_lower_bound.sum())} "
        "KM1 12e lower bounds); disclosed headroom (total capital ratio - r_i) "
        f"{_range(list(head.dropna()), 2)} "
        f"pp over all banks with r_i, {_range(list(head[irb].dropna()), 2)} pp over the 3 IRB banks. "
        + ("Requirement-view numerator: book net worth plus each bank's disclosed regulatory capital minus "
           "book equity (ADR-0084). " if numerator == "regulatory_capital" else
           "Model NW is book equity, so model distances to r_i are approximate. ")
        + (proxy if bool(below.any()) else "No bank is below its r_i at the data on this numerator.")
    ]


def _sample_and_numerator(manifest: dict[str, Any]) -> tuple[str, str]:
    """The run's bank sample and requirement numerator from its config (defaults: the pd_pilot_v2 values)."""
    from financeos.config import load_config

    cfg = Path(manifest["config"])
    if not cfg.is_absolute() and not cfg.exists():
        cfg = REPO_ROOT / "experiments" / "configs" / cfg
    try:
        model = load_config(cfg).model
    except Exception:  # noqa: BLE001  (config moved or older schema: the v2 defaults)
        return "2025_v1", "book_equity"
    return model.bank_sample, model.pd_bias.requirement_numerator


def report(run_dir: Path, out_dir: Path, *, resamples: int, seed: int) -> dict[str, Any]:
    """Tables, figures and report.md of a PD pilot with diagnostic rows (ADR-0061 pt 6)."""
    meta, raw, manifest = load_raw(run_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cs = Cells(meta, raw)
    tables: dict[str, pd.DataFrame] = {}

    def est(c: CellRuns, o: str, stat: Any = MEAN, nd: int = 1) -> str:
        sup = suppressed_outcomes(c)
        if o in sup:
            return "suppressed (G52)"
        return _band(estimate(c, o, stat, resamples=resamples, seed=seed), nd)

    def sup_or(c: CellRuns, o: str, s: str) -> str:
        return "suppressed (G52)" if o in suppressed_outcomes(c) else s

    lines = [
        f"# PD-bias exploratory pilot `{manifest['run_id']}` (generated, do not edit)",
        "",
        f"Generated by `python -m financeos.experiments pd-pilot report` from the raw arrays of git "
        f"`{manifest['git']}` (config `{manifest['config']}`, sha256 `{manifest['config_sha256'][:16]}`); "
        f"{manifest['runs']:,} engine runs in {sum(1 for m in meta if not m.get('diagnostic_of'))} cells "
        "plus "
        f"{sum(1 for m in meta if m.get('diagnostic_of'))} diagnostic cells from the same runs; seeds "
        f"{manifest['seeds']['start']} + {manifest['seeds']['count']}, network band of "
        f"{len(manifest['networks'])} networks (seed {manifest['network_seed']}), bootstrap {resamples} "
        "resamples "
        f"(seed {seed}), wall {manifest['wall_seconds']:.0f} s on {manifest['workers']} workers. Design: "
        f"{DESIGN.get(manifest['run_id'], 'see the config header')}; "
        "implementation: ADR-0060 (and ADR-0081, ADR-0083 - ADR-0085 for pd_pilot_v3).",
        "",
        f"**Caveat.** {CAVEAT}",
        "",
        "Band = min .. max over the networks of the per-network statistic over seeds, [extreme CI bounds] "
        "(ADR-0041); never a mean over networks. p90 = lower empirical 90% quantile over seeds; max = sample "
        "maximum over seeds (band over networks, no CI). CHF mn unless stated.",
        "",
        "## 0. Stated in advance (ADR-0061 pt 7) and checked on the raw arrays",
        "",
        *_checks(cs),
        "",
        *_headroom_lines(*_sample_and_numerator(manifest)),
        "",
    ]

    # --- Q1 ---
    for p in PARENTS:
        if not cs.has(p):
            continue
        gap_rows, thr_rows = [], []
        for th in cs.thetas:
            for g in cs.provs:
                for a in cs.alphas:
                    c = cs.get(p, th, a, g)
                    if c is None:
                        continue
                    base = {"theta": th, "providers": g, "alpha": a, "PC": round(_pc(c), 4)}
                    gap_rows.append(
                        {
                            **base,
                            "RG mean (reg)": est(c, "RG"),
                            "RG mean (econ)": est(c, "RG_econ"),
                            "RG p90 (reg)": est(c, "RG", P90),
                            "RG max (reg)": sup_or(c, "RG", _max_band(c, "RG")),
                            "RG max (econ)": sup_or(c, "RG_econ", _max_band(c, "RG_econ")),
                            "Req_unc mean (reg)": est(c, "Req_uncovered"),
                            "Req_unc mean (econ)": est(c, "Req_uncovered_econ"),
                            "Req_unc p90 (reg)": est(c, "Req_uncovered", P90),
                            "Req_unc max (reg)": sup_or(c, "Req_uncovered", _max_band(c, "Req_uncovered")),
                            "Req_unc max (econ)": sup_or(
                                c, "Req_uncovered_econ", _max_band(c, "Req_uncovered_econ")
                            ),
                        }
                    )
                    thr_rows.append(
                        {
                            **base,
                            "F_n mean": est(c, "F_n", nd=3),
                            "HS mean (8%)": est(c, "HS"),
                            "HS max (8%)": sup_or(c, "HS", _max_band(c, "HS")),
                            "TS_req_true(T) mean": est(c, "TS_req_true_T"),
                            "HS_req mean": est(c, "HS_req"),
                            "HS_req max": sup_or(c, "HS_req", _max_band(c, "HS_req")),
                            "true r_i breaches never reported (share)": sup_or(
                                c,
                                "DL_req_never_reported",
                                _ratio_band(c, "DL_req_never_reported", "DL_req_true_breaches"),
                            ),
                            "mean lag at r_i (steps)": sup_or(c, "DL_req_lag_sum", _lag_band(c)),
                            "HB_min_undetected mean": est(c, "HB_min_undetected", nd=3),
                        }
                    )
        tables[f"q1_gap_{p}"] = pd.DataFrame(gap_rows)
        tables[f"q1_thresholds_{p}"] = pd.DataFrame(thr_rows)
        lines += [
            f"## Q1 `{p}`: regulatory vs economic requirement gap",
            "",
            "RG = f_E (RWA^true - RWA^rep) summed over sample banks; Req_unc = sum over IRB banks of max(0, "
            "f_E "
            "(RWA^true - RWA^rep)) (the upward gap: requirement the reported view does not hold). reg = "
            "floors in "
            "both views (main), econ = unfloored (pd_pilot_v1 definition).",
            "",
            "\n".join(md_table(tables[f"q1_gap_{p}"], fmt="{:g}")),
            "",
            f"### Q1 `{p}`: thresholds (8% minimum and r_i) and detection",
            "",
            "HS = TS^true(T) - TS^rep(T) against 8%; TS_req / HS_req against each bank's disclosed "
            "requirement r_i "
            "(banks with r_i); never reported = true r_i breaches without a reported r_i breach within the "
            "horizon (ratio of sums); lag = first reported minus first true r_i breach step over the others; "
            "HB_min_undetected = banks breaching the true 8% minimum with no reported r_i breach at or "
            "before.",
            "",
            "\n".join(md_table(tables[f"q1_thresholds_{p}"], fmt="{:g}")),
            "",
        ]

    # --- Q-C containment and Q3 ---
    qc_rows, qc_csv = [], []
    stats: list[tuple[str, str, Callable[[np.ndarray], float]]] = [
        ("E[Req_unc]", "Req_uncovered", lambda x: float(np.mean(x))),
        ("p90 Req_unc", "Req_uncovered", lambda x: float(P90(x))),
        ("max Req_unc", "Req_uncovered", lambda x: float(np.max(x))),
        ("E[HS_req]", "HS_req", lambda x: float(np.mean(x))),
        ("E[hidden r_i breaches]", "DL_req_never_reported", lambda x: float(np.mean(x))),
        ("E[HS]", "HS", lambda x: float(np.mean(x))),
    ]
    for p in PARENTS:
        if not cs.has(p):
            continue
        for th in [t for t in cs.thetas if t > 0]:
            for g in cs.provs:
                for a in cs.alphas:
                    m = cs.get(p, th, a, g)
                    if m is None:
                        continue
                    ns = cs.get(f"{p}__qc_no_sectoral", th, a, g)
                    no = cs.get(f"{p}__qc_no_output", th, a, g)
                    for label, o, f in stats:
                        if o in suppressed_outcomes(m):
                            continue
                        row: dict[str, Any] = {
                            "parent": p,
                            "theta": th,
                            "providers": g,
                            "alpha": a,
                            "X": label,
                            "X (main)": _range(_per_net(m, o, f)),
                        }
                        for e, lab in (("qc_no_sectoral", "sectoral floor 0.60"),
                                       ("qc_no_output", "applied output floor")):
                            off = cs.get(f"{p}__{e}", th, a, g)
                            row[f"removed by {lab}"] = "n/a" if off is None else _share_band(m, off, o, f)
                        for e in ("floor_065", "floor_070", "floor_0725"):
                            c = cs.get(f"{p}__{e}", th, a, g)
                            row[f"removed: mortgage floor {e[6:].replace('0', '0.', 1)} vs none"] = (
                                "n/a" if c is None or ns is None else _share_band(c, ns, o, f)
                            )
                        oc = cs.get(f"{p}__of_0725", th, a, g)
                        row["removed: output floor 0.725 (all) vs none"] = (
                            "n/a" if oc is None or no is None else _share_band(oc, no, o, f)
                        )
                        cf = cs.get(f"{p}__qc_corporate_floor", th, a, g)
                        if cf is not None:  # ADR-0085: share removed by adding the corporate floor row
                            row["removed by corporate floor row (vs main)"] = _share_band(cf, m, o, f)
                        be = cs.get(f"{p}__qc_req_book_equity", th, a, g)
                        if be is not None and o in suppressed_outcomes(be):
                            row["X (book-equity numerator)"] = "suppressed (G52)"
                        elif be is not None:  # ADR-0084: the pd_pilot_v2 numerator, for comparison
                            row["X (book-equity numerator)"] = _range(_per_net(be, o, f))
                        both = _share_band_econ(m, f) if o == "Req_uncovered" else ""
                        row["removed by both floors (vs econ)"] = both
                        qc_csv.append(row)
                        if a in (0.0, 1.0):
                            qc_rows.append(row)
                    rq = cs.get(f"{p}__qc_req_minimum", th, a, g)
                    if rq is not None:
                        qc_csv.append(
                            {
                                "parent": p,
                                "theta": th,
                                "providers": g,
                                "alpha": a,
                                "X": "early-warning share 1 - HB(r_i) / HB(8%)",
                                "X (main)": _share_band(
                                    m, rq, "HB_min_undetected", lambda x: float(np.sum(x))
                                ),
                            }
                        )
    tables["qc_containment"] = pd.DataFrame(qc_csv)
    show = pd.DataFrame(qc_rows)
    ew = tables["qc_containment"]
    ew = ew[ew["X"].astype(str).str.startswith("early-warning")] if not ew.empty else ew
    lines += [
        "## Q-C containment by rule element and Q3 (ADR-0059 pt 1, ADR-0061 pt 6)",
        "",
        "Share of an effect removed by a rule element = 1 - X(with the element) / X(element off), per "
        "network "
        "(band over networks); diagnostic rows from the same runs as their parent, so every comparison is "
        "exact "
        "pair by pair. Floor values: each mortgage floor against no mortgage floor (0.60 = the main "
        "specification), the output floor 0.725 for every bank against no output floor; both floors together "
        "against the economic (unfloored) measure. 'no effect to remove' = X is 0 without the element on "
        "every "
        "network. alpha 0 and 1 shown; every cell in `qc_containment.csv`.",
        "",
        "\n".join(md_table(show, fmt="{:g}")) if not show.empty else "(no rows)",
        "",
        "Requirement element (r_i replaced by 8%): early-warning share 1 - HB_min_undetected(r_i) / "
        "HB_min_undetected(8%), i.e. the share of true 8% breaches that a reported r_i breach flags at or "
        "before the step (summed over seeds per network):",
        "",
        "\n".join(
            md_table(
                ew.groupby(["parent", "theta"])["X (main)"]
                .agg(lambda s: "; ".join(sorted(set(s))))
                .reset_index(),
                fmt="{:g}",
            )
        )
        if not ew.empty
        else "(no rows)",
        "",
    ]

    # --- Q2 ---
    targets = [
        (f"E[{o}] ({p})", p, o)
        for p in ("main", "stress_corner")
        if cs.has(p)
        for o in ("HS", "HS_req", "DL_req_never_reported")
    ]
    targets += [(f"E[L_sys] ({r})", r, "L_sys") for r in (*TRUE_ROWS, *REF_ROWS) if cs.has(r)]
    q2_rows, q2_detail = [], []
    for th in [t for t in cs.thetas if t > 0]:
        row = {"theta": th}
        for label, v, o in targets:
            pts = []
            for g in cs.provs:
                ref = cs.get(v, th, 0.0, g)
                for a in cs.alphas:
                    c = cs.get(v, th, a, g)
                    if a == 0.0 or c is None or ref is None or o in suppressed_outcomes(c):
                        continue
                    b = contrast(c, ref, o, MEAN, resamples=resamples, seed=seed)
                    holds, share = _rule_holds(b)
                    pts.append((_pc(c), g, a, holds))
                    q2_detail.append(
                        {
                            "theta": th,
                            "X": label,
                            "providers": g,
                            "alpha": a,
                            "PC": round(_pc(c), 4),
                            "contrast vs alpha 0": _band(b),
                            "share of draws with CI low > 0": round(share, 3),
                            "rule holds": holds,
                        }
                    )
            pts.sort()
            hold = [x for x in pts if x[3]]
            row[label] = "none" if not hold else f"{hold[0][0]:.4f} (G {hold[0][1]}, alpha {hold[0][2]})"
        q2_rows.append(row)
    tables["q2_threshold"] = pd.DataFrame(q2_rows)
    tables["q2_contrasts"] = pd.DataFrame(q2_detail)
    lines += [
        "## Q2 Concentration threshold PC* (exploratory; ADR-0052 pt 14 rule, means only)",
        "",
        "PC*_X = smallest grid PC at which the paired contrast of E[X] against alpha = 0 (same providers, "
        "theta, "
        "row, seeds, networks) has its lower 95% bootstrap bound above 0 in >= 80% of the ensemble networks; "
        "'none' if never. **'none' where nothing approaches 8% or r_i says only that nothing approaches the "
        "thresholds with this sample and calibration; it does not show that provider concentration is "
        "unimportant** (the requirement-gap distribution above is reported in CHF either way). Every "
        "contrast: "
        "`q2_contrasts.csv`.",
        "",
        "\n".join(md_table(tables["q2_threshold"], fmt="{:g}")),
        "",
    ]

    # --- rows vs parents, what-if rows ---
    rv = []
    for r, p in {**TRUE_ROWS, **{x: MAIN for x in REF_ROWS}}.items():
        for th in [t for t in cs.thetas if t > 0]:
            for g in cs.provs:
                for a in cs.alphas:
                    c, m = cs.get(r, th, a, g), cs.get(p, th, a, g)
                    if c is None or m is None:
                        continue
                    rv.append(
                        {
                            "row": r,
                            "parent": p,
                            "theta": th,
                            "providers": g,
                            "alpha": a,
                            "E[L_sys] row - parent": _band(
                                contrast(c, m, "L_sys", MEAN, resamples=resamples, seed=seed)
                            ),
                            "E[F_n] row - parent": _band(
                                contrast(c, m, "F_n", MEAN, resamples=resamples, seed=seed), 3
                            ),
                            "dE mean": est(c, "dE"),
                        }
                    )
    tables["rows_vs_parent"] = pd.DataFrame(rv)
    wi = []
    for r in WHAT_IF:
        for th in cs.thetas:
            for g in cs.provs:
                for a in (0.0, 1.0):
                    c = cs.get(r, th, a, g)
                    if c is None:
                        continue
                    wi.append(
                        {
                            "row": r,
                            "theta": th,
                            "providers": g,
                            "alpha": a,
                            "RG mean (reg)": est(c, "RG"),
                            "RG mean (econ)": est(c, "RG_econ"),
                            "Req_unc mean (reg)": est(c, "Req_uncovered"),
                            "Req_unc mean (econ)": est(c, "Req_uncovered_econ"),
                            "Req_unc max (reg)": sup_or(c, "Req_uncovered", _max_band(c, "Req_uncovered")),
                            "HS_req mean": est(c, "HS_req"),
                            "hidden r_i breaches mean": est(c, "DL_req_never_reported", nd=3),
                            "F_n mean": est(c, "F_n", nd=3),
                        }
                    )
    tables["what_if_rows"] = pd.DataFrame(wi)
    lines += [
        "## Loss effects of the rows against their parents (paired, same seeds and networks)",
        "",
        "dE = total change of t = 0 equity from the capital response (reference rows, regulatory reported "
        "RWA). "
        "Every cell: `rows_vs_parent.csv`.",
        "",
        "\n".join(
            md_table(tables["rows_vs_parent"][tables["rows_vs_parent"]["alpha"].isin([0.0, 1.0])], fmt="{:g}")
        )
        if rv
        else "(no rows)",
        "",
        "## Systematic understatement and `irb_source: all` (what-if rows; alpha 0 and 1)",
        "",
        "sys_shift: every IRB bank reports (1 - g) PD (Behn et al. rows, hides by design at theta 0); "
        "irb_all: "
        "every sample bank on IRB (banks without book anchors: total bound, output floor at 0.725 where SA "
        "only; ADR-0060 pt 3).",
        "",
        "\n".join(md_table(tables["what_if_rows"], fmt="{:g}")) if wi else "(no rows)",
        "",
    ]
    figs = _figures(out_dir, cs)
    lines += ["## Figures", ""] + [f"- `{f.name}`" for f in figs] + [""]
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    rep = {
        **manifest,
        "report": {
            "git": git_hash(),
            "module": "financeos.experiments.pdreport",
            "resamples": resamples,
            "seed": seed,
            "tables": sorted(f"{n}.csv" for n in tables),
            "figures": [f.name for f in figs],
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
    return rep


def _share_band_econ(m: CellRuns, f: Callable[[np.ndarray], float]) -> str:
    vals = []
    for k in m.networks:
        xe = f(m.column("Req_uncovered_econ", k))
        if xe > 0:
            vals.append(1.0 - f(m.column("Req_uncovered", k)) / xe)
    return _range(vals, 3) if vals else "no effect to remove"


def _figures(out_dir: Path, cs: Cells) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    paths = []
    th_pos = [t for t in cs.thetas if t > 0]
    parents = [p for p in PARENTS if cs.has(p)]
    if parents and th_pos:
        fig, axes = plt.subplots(
            len(parents), len(th_pos), figsize=(4.4 * len(th_pos), 3.2 * len(parents)), squeeze=False
        )
        for i, p in enumerate(parents):
            for j, th in enumerate(th_pos):
                ax = axes[i][j]
                for g in cs.provs:
                    pts = []
                    for a in cs.alphas:
                        c = cs.get(p, th, a, g)
                        if c is None:
                            continue
                        mx = max(_per_net(c, "Req_uncovered", lambda x: float(np.max(x))))
                        me = max(_per_net(c, "Req_uncovered_econ", lambda x: float(np.max(x))))
                        pts.append((_pc(c), mx, me))
                    pts.sort()
                    x = [q[0] for q in pts]
                    line = ax.plot(x, [q[2] for q in pts], ls="--", lw=0.9)[0]
                    ax.plot(
                        x, [q[1] for q in pts], marker="o", lw=1.2, color=line.get_color(), label=f"G = {g}"
                    )
                ax.set_title(f"{p}, theta {th:g}", fontsize=9)
                ax.set_xlabel("provider concentration PC")
                ax.axhline(0.0, color="grey", lw=0.5)
            axes[i][0].set_ylabel("max upward req. gap (CHF mn)")
        axes[0][0].legend(fontsize=7)
        fig.suptitle(
            "Max over seeds of the upward requirement gap: regulatory (solid) vs economic (dashed); "
            "max over networks. Exploratory",
            fontsize=9,
        )
        fig.tight_layout()
        p1 = out_dir / "q1_requirement_gap_reg_vs_econ.png"
        fig.savefig(p1, dpi=130)
        plt.close(fig)
        paths.append(p1)
    return paths


__all__ = ["report"]
