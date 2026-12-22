"""Readers for committed artifacts (ADR-0091). Read-only; every value comes from a file in the repository.

Results live in `docs/results/<run_id>/` (tables + `manifest.json`), data in `data/external/`. Banks appear
only
under their anonymous public label (`data.build.label_public`) and only with *reported* balance-sheet facts or
a stated model provider; simulated outcomes are never shown per bank (Hard Rule 6).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import pandas as pd
import yaml

from financeos.provenance import REPO_ROOT

ROOT = REPO_ROOT  # the repository; the demo needs a checkout (ADR-0094)
RESULTS = ROOT / "docs" / "results"
BANKS = ROOT / "data" / "external" / "banks"

_NUM = r"-?[\d']+(?:\.\d+)?(?:e[+-]?\d+)?"
_BAND = re.compile(rf"^\s*({_NUM})(?:\s*\.\.\s*({_NUM}))?(?:\s*\[\s*({_NUM})\s*,\s*({_NUM})\s*\])?\s*$")


def _num(s: str) -> float:
    return float(s.replace("'", ""))


def parse_band(cell: Any) -> tuple[float, float, float]:
    """Parse a report cell into (value, ci_low, ci_high).

    Accepted forms: `27.2`, `27.2 [-13.8, 67.2]`, `4'784.4 .. 4'790.0 [4'700.1, 4'800.2]` (band min .. max
    over networks, then extreme CI bounds; the value is the band midpoint). Thousands separators `'` are
    removed.
    Anything else ("none", "no effect to remove", NaN) gives (nan, nan, nan).
    """
    nan = float("nan")
    if isinstance(cell, int | float):
        v = float(cell)
        return v, v, v
    if not isinstance(cell, str):
        return nan, nan, nan
    m = _BAND.match(cell)
    if m is None:
        return nan, nan, nan
    lo_band = _num(m.group(1))
    hi_band = _num(m.group(2)) if m.group(2) else lo_band
    value = (lo_band + hi_band) / 2
    if m.group(3) is not None:
        return value, _num(m.group(3)), _num(m.group(4))
    return value, lo_band, hi_band


@dataclass(frozen=True)
class Provenance:
    """What a reader shows under every figure: run, git commit, seeds and the generating command."""

    run_id: str
    git: str
    seeds: str
    detail: str

    def line(self) -> str:
        return f"Source: `docs/results/{self.run_id}` · git `{self.git}` · seeds {self.seeds} · {self.detail}"


def manifest(run_id: str) -> dict[str, Any]:
    path = RESULTS / run_id / "manifest.json"
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
    return data


def provenance(run_id: str) -> Provenance:
    m = manifest(run_id)
    seeds = m.get("seeds", m.get("seed", "n/a"))
    if isinstance(seeds, Mapping):
        seeds = f"{seeds['start']}..{seeds['start'] + seeds['count'] - 1}"
    elif isinstance(seeds, list):
        seeds = f"{seeds[0]}..{seeds[-1]}" if seeds else "n/a"
    runs = m.get("runs", m.get("n_runs"))
    nets = m.get("networks")
    if runs is not None:
        detail = f"{int(runs):,} engine runs"
    elif "replications" in m:
        detail = f"{int(m['replications']):,} replications"
    elif "draws" in m:
        detail = f"{int(m['draws']):,} permutation draws"
    elif "reps" in m:
        detail = f"{int(m['reps']):,} replications"
    elif isinstance(nets, Mapping) and isinstance(m.get("seeds"), Mapping):
        detail = f"{len(nets)} networks × {int(m['seeds']['count'])} seeds per row"
    else:
        detail = "runtime measurement"
    return Provenance(run_id=run_id, git=str(m.get("git", "n/a"))[:7], seeds=str(seeds), detail=detail)


def read_table(run_id: str, name: str) -> pd.DataFrame:
    return pd.read_csv(RESULTS / run_id / name)


# --- data layer -------------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _bank_build() -> Any:
    from financeos.data import build as B

    return B.build(B.DEFAULT_BANKS_DIR, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST, sample="2025_v2")


APPROACH = {"irb": "IRB", "sa_only": "Standardised", "unknown": "Not disclosed"}


def display_group(group: str) -> str:
    """Coarse bank group for display: any group with fewer than 3 sample banks is merged into "Other banks"
    so a
    group label never identifies a bank (G52)."""
    return {"cantonal": "Cantonal banks", "regional": "Regional banks"}.get(group, "Other banks")


def bank_overview() -> pd.DataFrame:
    """Reported 31.12.2025 facts of the 30 sample banks, anonymous labels only (CHF mn, ratios as shares)."""
    t = _bank_build().table
    b = t[t["node_type"] == "bank"].copy()
    out = pd.DataFrame(
        {
            "label": b["label_public"],
            "bank_id": b["bank_id"],
            "group": b["group"].map(display_group),
            "total_assets": b["total_assets"].astype(float),
            "rwa": b["rwa"].astype(float),
            "cet1_ratio": b["cet1_ratio"].astype(float),
            "mortgage_share": (b["mortgages"].astype(float) / b["total_assets"].astype(float)),
            "approach": b["irb_approach"].map(APPROACH).fillna("Not disclosed"),
            "capital_requirement": b["capital_requirement"].astype(float),
        }
    )
    return out.reset_index(drop=True)


SHARED = "Shared vendor model (one provider)"


def provider_category(provider: str) -> str:
    """Group the stated rating-model provider (ADR-0087) into four display categories."""
    p = provider.lower()
    if "rsn" in p:
        return SHARED
    if "not named" in p:
        return "Shared vendor (not named)"
    if p == "not stated":
        return "Not stated in reports"
    return "Own / group-internal model"


def model_sharing() -> pd.DataFrame:
    """One row per sample bank: anonymous label, stated provider category, AI/ML statement found."""
    with (BANKS / "model_network_2025.yaml").open(encoding="utf-8") as f:
        banks = yaml.safe_load(f)["banks"]
    labels = bank_overview().set_index("bank_id")
    rows = []
    for bank_id, entry in banks.items():
        rows.append(
            {
                "label": labels.loc[bank_id, "label"],
                "bank_id": bank_id,
                "group": labels.loc[bank_id, "group"],
                "total_assets": labels.loc[bank_id, "total_assets"],
                "category": provider_category(str(entry["rating_model"]["provider"])),
                "ai_ml_stated": bool(entry.get("ai_ml_statement", {}).get("found", False)),
                "ai_ml_meaning": "; ".join(
                    e.get("meaning", "") for e in entry.get("ai_ml_statement", {}).get("evidence", [])
                ),
            }
        )
    return pd.DataFrame(rows)


def ai_mentions(sharing: pd.DataFrame) -> str:
    """One sentence on AI statements in the reports, built from the R1 map's `meaning` fields."""
    hits = sharing[sharing["ai_ml_stated"]]
    if hits.empty:
        return f"No sample bank's reports mention AI applications (0 of {len(sharing)})."
    what = " | ".join(sorted(set(hits["ai_ml_meaning"])))
    return f"Reports mentioning AI applications: {len(hits)} of {len(sharing)} ({what})."


def pd_gap_reading(gap: pd.DataFrame, theta: float, providers: int) -> str:
    """Plain reading of the Q1 curve, numbers formatted from the table (alpha 0 vs alpha 1, both views)."""
    d = gap[(gap["theta"] == theta) & (gap["providers"] == providers)].set_index("alpha")
    a0, a1 = d.loc[0.0], d.loc[1.0]
    trend = "falls" if a1["econ"] < a0["econ"] else "rises"
    return (
        f"Without floors the mean unheld requirement is CHF {a0['econ']:,.0f} mn when every bank uses "
        f"its own "
        f"model (alpha 0) and CHF {a1['econ']:,.0f} mn when all adopt the shared model (alpha 1): it {trend} "
        f"with adoption, in line with the shared model's smaller error (the PD error scales with each "
        f"model's "
        f"sigma, ADR-0052). With the Swiss floors it is "
        f"CHF {a0['reg']:,.0f} mn and CHF {a1['reg']:,.0f} mn."
    )


def verified_cells() -> dict[str, int]:
    """Status counts of the page checks of the 2025 extracts (`verification.json`): pass, pass-manual, ..."""
    with (BANKS / "2025" / "verification.json").open(encoding="utf-8") as f:
        v = json.load(f)
    counts: dict[str, int] = {}
    for bank in v["banks"].values():
        for status in bank["fields"].values():
            counts[status] = counts.get(status, 0) + 1
    return counts


# --- results ----------------------------------------------------------------------------------------


def r2a_rows() -> pd.DataFrame:
    """R2 Arm A (ADR-0090): excess loss comovement Delta of the shared-model group, with the permutation
    null."""
    return read_table("r2a_v1", "rows.csv")


def pd_gap(table: str = "q1_gap_main.csv", run_id: str = "pd_pilot_v3") -> pd.DataFrame:
    """Upward requirement gap Req_unc (CHF mn) by theta, providers and adoption, regulatory vs economic
    view."""
    t = read_table(run_id, table)
    out = t[["theta", "providers", "alpha", "PC"]].copy()
    for col, key in (("Req_unc mean (reg)", "reg"), ("Req_unc mean (econ)", "econ")):
        parsed = t[col].map(parse_band)
        out[key] = [p[0] for p in parsed]
        out[f"{key}_lo"] = [p[1] for p in parsed]
        out[f"{key}_hi"] = [p[2] for p in parsed]
    return out


def pd_containment(statistic: str = "E[Req_unc]") -> pd.DataFrame:
    """Share of the floor-free requirement gap removed by both Swiss floors, by scenario (pd_pilot_v3 Q-C)."""
    t = read_table("pd_pilot_v3", "qc_containment.csv")
    t = t[t["X"] == statistic].copy()
    col = "removed by both floors (vs econ)"
    t["removed_both"] = pd.to_numeric(t[col], errors="coerce")
    t["removed_sectoral"] = pd.to_numeric(t["removed by sectoral floor 0.60"], errors="coerce")
    t["removed_output"] = pd.to_numeric(t["removed by applied output floor"], errors="coerce")
    return t[["parent", "theta", "providers", "alpha", "removed_both", "removed_sectoral", "removed_output"]]


def pilot_curves(outcome: str = "Lsys", gain: str = "0.1") -> pd.DataFrame:
    """pilot_v1 figure table: network band of an outcome against rho_A per shock type, theta and alpha."""
    t = pd.read_csv(RESULTS / "pilot_v1" / "figures" / f"main_{outcome}_vs_rho_gain{gain}.csv")
    return t[["shock.type", "theta", "alpha", "rho_A", "min", "max", "ci_low", "ci_high"]]


def run_caveats(run_id: str) -> list[str]:
    """Bold titles of the bullets of `docs/results/<run_id>/CAVEATS.md` (caveats added after a run),
    e.g. "funding_drop unsourced (G114)"."""
    path = RESULTS / run_id / "CAVEATS.md"
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^- \*\*(.+?)\*\*", line)
        if m:
            out.append(m.group(1))
    return out


def report_caveat(run_id: str) -> str:
    """The caveat paragraph of a generated report (first paragraph starting with **Caveat**), if any."""
    text = (RESULTS / run_id / "report.md").read_text(encoding="utf-8")
    for para in text.split("\n\n"):
        if para.startswith("**Caveat"):
            return para.strip()
    return ""


# --- equilibrium and channel attribution (ADR-0095, ADR-0096) ----------------------------------------

SHAPLEY_PLAYERS = ("ai_correlation", "clearing", "firesale", "housing", "run")
PLAYER_LABEL = {
    "ai_correlation": "Shared-error correlation ρ_A (latent)",
    "clearing": "Interbank clearing",
    "firesale": "Fire sales",
    "housing": "House-price feedback",
    "run": "Deposit run",
}


def row_title(row: str) -> str:
    """Readable scenario name of an equilibrium/Shapley row id, e.g. 'corner_theta02_a1' ->
    'Stress corner, θ 0.2, all banks adopt'. Built from the id's parts, never typed per row."""
    parts = row.split("_")
    out = ["Stress corner" if parts[0] == "corner" else "Base scenario"]
    for p in parts[1:]:
        if p.startswith("theta"):
            v = p.removeprefix("theta")
            out.append(f"θ {'0.' + v[1:] if len(v) > 1 else v}")
        elif p.startswith("ell"):
            out.append(f"failure costs owners' equity (ℓ {p.removeprefix('ell')})")
        elif p == "a1":
            out.append("all banks adopt")
        elif p.startswith("a0"):
            out.append(f"adoption share 0.{p.removeprefix('a0')}")
    return ", ".join(out)


def shapley_band(run_id: str = "shapley_v1") -> pd.DataFrame:
    """Shapley value per row, outcome and player as a band over networks, CHF mn (L_sys) or banks (F_n).
    Player `total` is v(all channels on) - v(all off): the loss the channels add, not L_sys itself."""
    return read_table(run_id, "band.csv")


def shapley_ci_covers_zero(run_id: str = "shapley_v1") -> pd.DataFrame:
    """Per row, outcome and player: networks whose own 95% CI covers zero (`covers`) out of `networks`,
    from the per-network table. The band's extreme bounds cannot answer this (they may come from different
    networks)."""
    t = read_table(run_id, "summary.csv")
    t = t.assign(covers=(t["lo"] <= 0) & (t["hi"] >= 0))
    return t.groupby(["row", "outcome", "player"], as_index=False).agg(
        covers=("covers", "sum"), networks=("covers", "size"))


def shapley_coalitions(run_id: str = "shapley_v1") -> pd.DataFrame:
    """Mean outcome of each of the 2^5 coalitions per row, min .. max over networks (spec 8.3)."""
    return read_table(run_id, "coalition_band.csv")


def ablation_band(run_id: str = "ablation_v1") -> pd.DataFrame:
    """Leave-one-out (`loo`: all on minus all on but k) and add-one (`add`: k alone minus all off) per row,
    outcome and channel, band over networks (ADR-0099)."""
    return read_table(run_id, "band.csv")


def ablation_ci_covers_zero(run_id: str = "ablation_v1") -> pd.DataFrame:
    """Per row, outcome, channel and ablation: networks whose own 95% CI covers zero (`covers`) out of
    `networks`, from the per-network table (the band's extreme bounds cannot answer this)."""
    t = read_table(run_id, "summary.csv")
    t = t.assign(covers=(t["lo"] <= 0) & (t["hi"] >= 0))
    return t.groupby(["row", "outcome", "player", "ablation"], as_index=False).agg(
        covers=("covers", "sum"), networks=("covers", "size"))


def ablation_reading(band: pd.DataFrame, row: str, covers: pd.DataFrame | None = None) -> str:
    """Plain reading of one ablation row, formatted from the committed tables: per channel that does something
    (largest leave-one-out first), the change in mean systemic loss when it is switched off from the full
    model and when it is on alone, with the networks whose 95% CI covers zero."""
    b = band[(band["row"] == row) & (band["outcome"] == "L_sys")]
    cov = ablation_ci_covers_zero() if covers is None else covers
    cov = cov[(cov["row"] == row) & (cov["outcome"] == "L_sys")].set_index(["player", "ablation"])
    null = b["null_identity"].astype(int) == b["networks"].astype(int)

    def part(r: Any, verb: str) -> str:
        if int(r["null_identity"]) == int(r["networks"]):
            return f"{verb} nothing"
        lo, hi = float(r["mean_min"]), float(r["mean_max"])
        if lo < 0 < hi:
            text = f"changes it by between {_chf(lo)} and {_chf(hi)}"
        elif hi <= 0:
            text = f"lowers it by {_rng(-hi, -lo)}" if verb == "adds" else f"raises it by {_rng(-hi, -lo)}"
        else:
            text = f"{verb} {_rng(lo, hi)}"
        c = cov.loc[(r["player"], r["ablation"])]
        return text + _covers_text(int(c["covers"]), int(c["networks"]))

    loo = b[(b["ablation"] == "loo") & ~null].sort_values("mean_max", ascending=False)
    items = []
    for _, r in loo.iterrows():
        add = b[(b["ablation"] == "add") & (b["player"] == r["player"])].iloc[0]
        items.append(f"{PLAYER_LABEL[r['player']]}: switching it off {part(r, 'removes')}, on its own it "
                     f"{part(add, 'adds')}")
    if not items:
        return "No channel changes the systemic loss in this scenario."
    return "Mean systemic loss, range over networks. " + "; ".join(items) + "."


def equilibrium_band(run_id: str = "equilibrium_v1") -> pd.DataFrame:
    return read_table(run_id, "band.csv")


def equilibrium_planner(run_id: str = "equilibrium_v1") -> pd.DataFrame:
    """Planner curve W(alpha) = E[L_sys] on seed half B (the half EXT is measured on), min .. max over
    networks, CHF mn."""
    t = read_table(run_id, "planner.csv")
    g = t.groupby(["row", "alpha"])["W_half_b"]
    return pd.DataFrame({"W_min": g.min(), "W_max": g.max()}).reset_index()


def _chf(x: float) -> str:
    if x == 0:
        return "CHF 0"
    if abs(x) >= 1000:
        return f"CHF {x / 1000:,.1f} bn"
    return f"CHF {x:,.0f} mn" if abs(x) >= 10 else f"CHF {x:,.2f} mn"


def _rng(lo: float, hi: float, fmt: Any = _chf) -> str:
    """'CHF 327.0–332.6 bn' for a band, one value when both ends format the same."""
    a, b = fmt(lo), fmt(hi)
    if a == b:
        return a
    unit = b.rsplit(" ", 1)[1] if " " in b else ""
    if unit and a.endswith(" " + unit) and b.startswith("CHF "):
        return f"{a.removesuffix(' ' + unit)}–{b.removeprefix('CHF ')}"
    if a.endswith("%") and b.endswith("%"):
        return f"{a[:-1]}–{b}"
    return f"{a}–{b}"


def _covers_text(k: int, n: int) -> str:
    if k == 0:
        return ""
    if k == n:
        return " (95% CI covers zero on every network)"
    return f" (95% CI covers zero on {k} of {n} networks)"


def shapley_reading(band: pd.DataFrame, coalitions: pd.DataFrame, row: str,
                    covers: pd.DataFrame | None = None) -> str:
    """Plain reading of one Shapley row: baseline, added loss, largest players and null players, all
    formatted from the committed tables."""
    b = band[(band["row"] == row) & (band["outcome"] == "L_sys")].set_index("player")
    cov = (shapley_ci_covers_zero() if covers is None else covers)
    cov = cov[(cov["row"] == row) & (cov["outcome"] == "L_sys")].set_index("player")
    c = coalitions[coalitions["row"] == row].set_index("coalition")
    none, total = c.loc["none"], b.loc["total"]
    players = b.drop("total")
    is_null = players["null_identity"].astype(int) == players["networks"].astype(int)
    null = [PLAYER_LABEL[p] for p in players.index[is_null]]
    live = players[~is_null].sort_values("share_max", ascending=False)
    parts = [
        f"With all channels off the mean systemic loss is {_rng(none['L_sys_min'], none['L_sys_max'])}; "
        f"the channels add {_rng(total['phi_min'], total['phi_max'])}."
    ]
    if not live.empty:
        shares = "; ".join(
            f"{PLAYER_LABEL[p]} {_rng(r['share_min'] * 100, r['share_max'] * 100, lambda v: f'{v:.1f}%')}"
            + _covers_text(int(cov.loc[p, "covers"]), int(cov.loc[p, "networks"]))
            for p, r in live.iterrows()
        )
        parts.append(f"Shares of the loss added by the channels: {shares}.")
    if null:
        parts.append(f"Zero by identity on every seed: {', '.join(null)}.")
    return " ".join(parts)


def interaction(coalitions: pd.DataFrame, row: str, a: str = "firesale", b: str = "run") -> dict[str, float]:
    """Loss added over all-off by a alone, b alone, both, and their interaction
    v(a+b) - v(a) - v(b) + v(none), CHF mn, from the network-band midpoints of the coalition table."""
    c = coalitions[coalitions["row"] == row].set_index("coalition")
    v = (c["L_sys_min"] + c["L_sys_max"]) / 2
    both = "+".join(p for p in SHAPLEY_PLAYERS if p in (a, b))
    return {
        "none": float(v["none"]),
        "a": float(v[a] - v["none"]),
        "b": float(v[b] - v["none"]),
        "both": float(v[both] - v["none"]),
        "interaction": float(v[both] - v[a] - v[b] + v["none"]),
    }


def interaction_reading(coalitions: pd.DataFrame, row: str) -> str:
    i = interaction(coalitions, row)
    return (
        f"Over all channels off, a deposit run alone adds {_chf(i['b'])}, fire sales alone add "
        f"{_chf(i['a'])}, "
        f"and both together add {_chf(i['both'])}: {_chf(i['interaction'])} of that comes only from the two "
        f"acting together (midpoints of the range over networks)."
    )


def equilibrium_reading(band: pd.DataFrame, run_id: str = "equilibrium_v1") -> str:
    """What the equilibrium run found, counted from its band and per-network planner tables."""
    planner = read_table(run_id, "planner.csv")
    n, conv = int(band["networks"].sum()), int(band["converged"].sum())
    same = int(((band["alpha_priv_min"] == band["alpha_star_min"])
                & (band["alpha_priv_max"] == band["alpha_star_max"])).sum())
    ident = int(band["ext_identity"].sum())
    falling = all(
        (g.sort_values("alpha")[h].diff().dropna() < 0).all()
        for _, g in planner.groupby(["row", "network"])
        for h in ("W_half_a", "W_half_b")
    )
    return (
        f"Best-response dynamics converged from {conv} of {n} starts; in {same} of {len(band)} row-start "
        f"pairs the private adoption share equals the planner's. EXT = 0 by identity in {ident} of {conv} "
        f"equilibria (the equilibrium and the planner give the same loss on every seed), so the bootstrap "
        f"interval is degenerate and is no test. "
        + ("W falls strictly with adoption on every row, network and seed half"
           if falling else "W does not fall strictly with adoption everywhere")
        + f"; the smallest gain a bank gives up by deviating is {_chf(float(band['dev_gain_min'].min()))}."
    )


# --- repository facts ---------------------------------------------------------------------------------


def repo_facts() -> dict[str, int]:
    """Counts computed from the repository: ADRs, test functions, gaps, result runs, verified data cells."""
    gaps = (ROOT / "docs" / "GAP_REGISTER.md").read_text(encoding="utf-8").splitlines()
    gap_rows = [r for r in gaps if r.startswith("| G")]
    tests = sum(
        len(re.findall(r"^\s*def test_", p.read_text(encoding="utf-8"), flags=re.M))
        for p in (ROOT / "tests").glob("test_*.py")
    )
    cells = verified_cells()
    return {
        "adrs": len(list((ROOT / "docs" / "decisions").glob("ADR-*.md"))),
        "test_functions": tests,
        "gaps_total": len(gap_rows),
        "gaps_closed": sum("CLOSED" in r for r in gap_rows),
        "result_runs": sum(1 for p in RESULTS.iterdir() if (p / "manifest.json").exists()),
        "checked_cells": sum(cells.values()),
        "checked_pass": cells.get("pass", 0) + cells.get("pass-manual", 0),
        "banks": len(bank_overview()),
    }


def policy_band(run_id: str = "policies_v1") -> pd.DataFrame:
    """Policy contrasts (ADR-0097): per row, level and outcome the change against `policy: none` as a band
    over networks, CHF mn (F_n in banks), with the realised adopters."""
    return read_table(run_id, "band.csv")


def policy_label(level: str, short: bool = False) -> str:
    """Readable name of a policy level id: 'cap_0.25' -> 'Adoption cap 25%', 'split_0.10' -> 'Fallback on 10%
    of the book'. Built from the id, never typed per level."""
    kind, _, v = level.partition("_")
    pct = f"{float(v) * 100:g}%"
    if short:
        return {"cap": f"Cap {pct}", "split": f"Fallback {pct}"}.get(kind, level)
    return {"cap": f"Adoption cap {pct}", "split": f"Fallback on {pct} of the book"}.get(kind, level)


def policy_summary(run_id: str = "policies_v1") -> pd.DataFrame:
    return read_table(run_id, "summary.csv")


def largest_bank_share() -> float:
    """Largest sample bank's share of sample-bank total assets (decides which caps admit no bank)."""
    a = bank_overview()["total_assets"]
    return float(a.max() / a.sum())


def policy_planner_check(band: pd.DataFrame, row: str, eq_row: str) -> tuple[str, str] | None:
    """The cap that admits no bank is alpha 0, a point of the planner curve: (its change in mean L_sys over
    networks, W(0) - W(1) over networks from `equilibrium_v1` planner.csv on seed half B). Different seeds,
    so the two are compared as ranges, never subtracted."""
    ls = band[(band["row"] == row) & (band["outcome"] == "L_sys") & (band["adopters"] == 0)]
    if ls.empty:
        return None
    t = read_table("equilibrium_v1", "planner.csv")
    q = t[t["row"] == eq_row].pivot(index="network", columns="alpha", values="W_half_b")
    d = q[0.0] - q[1.0]
    return _rng(ls["change_min"].min(), ls["change_max"].max()), _rng(d.min(), d.max())


def policy_reading(band: pd.DataFrame, summary: pd.DataFrame, row: str) -> str:
    """Plain-language reading of one row, every number from the run tables: how many levels raise / lower
    E[L_sys] with a CI beyond zero on every network, the range of the change, and the direct credit loss as a
    share of that change, per network and level (never across band ends)."""
    ls = band[(band["row"] == row) & (band["outcome"] == "L_sys")]
    fn = band[(band["row"] == row) & (band["outcome"] == "F_n")]
    n = int(ls["networks"].iloc[0])
    up = int((ls["ci_above_zero"] == ls["networks"]).sum())
    down = int((ls["ci_below_zero"] == ls["networks"]).sum())
    lo, hi = ls["change_min"].min(), ls["change_max"].max()
    flat = bool((ls["change_min_at"].fillna("") == "").all())  # band blanks the ends when min == max
    where = "the same on every network" if flat else f"on all {n} networks"
    text = (
        f"{up} of {len(ls)} policy levels raise mean systemic loss ({where}, 95% interval above zero), "
        f"{down} lower it; the change ranges from {_chf(lo)} to {_chf(hi)}."
    )
    s = summary[summary["row"] == row].pivot_table(
        index=["network", "level"], columns="outcome", values="change"
    )
    s = s[s["L_sys"] != 0]
    quiet = bool(
        (fn["change_min"] == 0).all() and (fn["change_max"] == 0).all() and (fn["reference_max"] == 0).all()
    )
    if quiet:
        text += (
            " No bank fails with or without a policy, so the whole change is the direct credit loss: the "
            "network plays no role, and the fallback's cost grows in proportion to the share of the book "
            "moved."
        )
    elif len(s):
        r = s["direct_credit_loss"] / s["L_sys"] * 100
        text += (
            " The direct credit loss of moving books back to the in-house model is "
            f"{_rng(r.min(), r.max(), _pct)} of that change; the rest comes from "
            f"{_rng(fn['change_min'].min(), fn['change_max'].max(), _num1)} more failed banks and their "
            "amplification."
        )
    return text


def _pct(x: float) -> str:
    return f"{x:.0f}%"


def _num1(x: float) -> str:
    return f"{x:.1f}"
