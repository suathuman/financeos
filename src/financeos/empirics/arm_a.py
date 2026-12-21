"""R2 Arm A inputs and runs (ADR-0088, ADR-0090): loss-rate panel, home-canton unemployment control,
membership.

Outcome y_bt = -loss_change_bt / (due_from_customers + mortgage_loans)_{b,t-1} in percent (years 2016-2024);
control x_bt = change of the home canton's SECO annual-average unemployment rate (pp; the Swiss rate for the
banks in NATIONWIDE); membership = the banks that state the shared provider in `model_network_2025.yaml`."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import yaml

from financeos.provenance import REPO_ROOT
from financeos.data.snb import load_bank_list
from financeos.empirics import comovement as C

ROOT = REPO_ROOT  # repository, or the bundled inputs of an installed package (ADR-0094)
PANEL = ROOT / "data" / "external" / "banks" / "history" / "loss_panel_2015_2024.yaml"
UNEMP = ROOT / "data" / "external" / "seco" / "canton_unemployment_2015_2024.yaml"
NETWORK = ROOT / "data" / "external" / "banks" / "model_network_2025.yaml"
SNB_LIST = ROOT / "data" / "external" / "banks" / "snb_list_2025.yaml"
SNB_XLSX = ROOT / "data" / "external" / "snb" / "2026-10-03" / "verzbankenkonzern.en.xlsx"
SAMPLE = ROOT / "data" / "external" / "banks" / "samples" / "2025_v2.yaml"
YEARS = tuple(range(2016, 2025))
NATIONWIDE = ("ubs_ch", "raiffeisen", "postfinance", "migros")  # ADR-0090 pt 2: Swiss rate


@dataclass(frozen=True)
class ArmAData:
    banks: tuple[str, ...]
    y: np.ndarray  # (n, years) loss rate in percent, NaN missing
    x: np.ndarray  # (n, years) change of home-canton unemployment rate, pp
    member: np.ndarray  # bool, states the shared provider
    unnamed_vendor: np.ndarray  # bool, states a shared vendor without naming it
    cantonal: np.ndarray  # bool, SNB category cantonal
    overview: np.ndarray  # bool (n, years): cell from a later 5-year overview
    pre_break: np.ndarray  # bool (n, years): year before a scope break of the bank


def _val(entry: dict | None) -> float:
    v = (entry or {}).get("value")
    return float("nan") if v is None else float(v)


def load(include_overview: bool = False) -> ArmAData:
    panel = yaml.safe_load(PANEL.read_text(encoding="utf-8"))["banks"]
    unemp = yaml.safe_load(UNEMP.read_text(encoding="utf-8"))["years"]
    net = yaml.safe_load(NETWORK.read_text(encoding="utf-8"))["banks"]
    banks = tuple(yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))["banks"])
    snb = yaml.safe_load(SNB_LIST.read_text(encoding="utf-8"))["banks"]
    listed = load_bank_list(SNB_XLSX, "2025_Banks_group_entities")
    n, t = len(banks), len(YEARS)
    y, x = np.full((n, t), np.nan), np.full((n, t), np.nan)
    overview, pre_break = np.zeros((n, t), bool), np.zeros((n, t), bool)
    member, unnamed, cantonal = np.zeros(n, bool), np.zeros(n, bool), np.zeros(n, bool)

    def rate(year: int, code: str) -> float:
        e = unemp[year]
        cell = e["CH"] if code == "CH" else e["rates"][code]
        return float(cell["raw"])

    for i, b in enumerate(banks):
        prov = str(net[b]["rating_model"]["provider"])
        member[i] = "RSN" in prov
        unnamed[i] = "not named" in prov
        uid = snb[b].get("uid")
        cantonal[i] = uid is not None and listed[uid].group == "cantonal"
        code = "CH" if b in NATIONWIDE or uid is None else listed[uid].canton
        years = panel[b]
        scopes = {yr: (years.get(yr) or {}).get("scope") for yr in range(2015, 2025)}
        for j, yr in enumerate(YEARS):
            cur, prev = years.get(yr) or {}, years.get(yr - 1) or {}
            ov = bool(cur.get("source_pdf") or prev.get("source_pdf"))
            overview[i, j] = ov
            loans = _val(prev.get("due_from_customers")) + _val(prev.get("mortgage_loans"))
            loss = _val(cur.get("loss_change"))
            if (ov and not include_overview) or not np.isfinite(loans) or loans <= 0:
                continue
            y[i, j] = -100.0 * loss / loans
            x[i, j] = rate(yr, code) - rate(yr - 1, code)
        last_change = max(
            (
                yr
                for yr in range(2016, 2025)
                if scopes.get(yr) and scopes.get(yr - 1) and scopes[yr] != scopes[yr - 1]
            ),
            default=None,
        )
        if last_change is not None:
            pre_break[i] = np.array([yr <= last_change for yr in YEARS])
    return ArmAData(banks, y, x, member, unnamed, cantonal, overview, pre_break)


def partial_out(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Two-way demeaned y with the two-way demeaned x partialled out (one common slope, FWL)."""
    obs = np.isfinite(y) & np.isfinite(x)
    ry = C.residuals(np.where(obs, y, np.nan))
    rx = C.residuals(np.where(obs, x, np.nan))
    a, b = ry[obs], rx[obs]
    beta = float(a @ b / (b @ b)) if b @ b > 0 else 0.0
    return np.where(obs, ry - beta * rx, np.nan)


def delta_test(
    r: np.ndarray, member: np.ndarray, category: np.ndarray, *, draws: int, seed: int
) -> C.PermutationResult:
    """Permutation test on pre-computed residuals (comovement.permutation_test re-residualises raw data)."""
    corr = C.pair_correlations(r)
    d = C.delta(corr, member)
    rng = np.random.default_rng(seed)
    null = np.empty(draws)
    for k in range(draws):
        mp = member.copy()
        for c in np.unique(category):
            idx = np.flatnonzero(category == c)
            mp[idx] = member[idx][rng.permutation(idx.size)]
        null[k] = C.delta(corr, mp)
    ok = np.isfinite(null)
    p = (1 + int(np.sum(null[ok] >= d))) / (1 + int(ok.sum()))
    iu = np.triu_indices(len(member), 1)
    fin = np.isfinite(corr[iu])
    return C.PermutationResult(
        d,
        p,
        null,
        int((member[iu[0]] & member[iu[1]] & fin).sum()),
        int(((member[iu[0]] != member[iu[1]]) & fin).sum()),
    )
