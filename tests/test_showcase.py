"""Presentation layer (ADR-0091): readers, live explorer, theory lab, figures, static export."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from financeos.showcase import figures as F
from financeos.showcase import live as L
from financeos.showcase import sources as S
from financeos.showcase import theory_lab as T

BANK_NAMES = (
    "raiffeisen",
    "postfinance",
    "valiant",
    "migros",
    "Raiffeisen",
    "PostFinance",
    "Valiant",
    "Migros",
)


@pytest.mark.parametrize(
    "cell, expected",
    [
        ("27.2", (27.2, 27.2, 27.2)),
        ("27.2 [-13.8, 67.2]", (27.2, -13.8, 67.2)),
        ("4'784.4 .. 4'790.0 [4'700.1, 4'800.2]", (4787.2, 4700.1, 4800.2)),
        ("1.005 .. 1.005", (1.005, 1.005, 1.005)),
        (12, (12.0, 12.0, 12.0)),
    ],
)
def test_parse_band(cell: object, expected: tuple[float, float, float]) -> None:
    assert S.parse_band(cell) == pytest.approx(expected)


@pytest.mark.parametrize("cell", ["none", "no effect to remove", float("nan"), None, "1 [2"])
def test_parse_band_rejects(cell: object) -> None:
    v = S.parse_band(cell)
    assert all(math.isnan(x) for x in v) or cell != cell  # NaN input passes through as NaN


@pytest.mark.parametrize(
    "provider, cat",
    [
        ("RSN Risk Solution Network AG", S.SHARED),
        ("RSN Risk Solution Network AG (PD and LGD data)", S.SHARED),
        ("not named (shared vendor system)", "Shared vendor (not named)"),
        ("not stated", "Not stated in reports"),
        ("own", "Own / group-internal model"),
        ("UBS Group (group-wide)", "Own / group-internal model"),
    ],
)
def test_provider_category(provider: str, cat: str) -> None:
    assert S.provider_category(provider) == cat


def test_bank_layer_is_anonymous_and_complete() -> None:
    b = S.bank_overview()
    sh = S.model_sharing()
    assert len(b) == len(sh) == 30
    assert b["label"].str.fullmatch(r"B-[0-9A-F]{4}").all()
    assert b["label"].is_unique
    assert ((b["cet1_ratio"] > 0) & (b["cet1_ratio"] < 1)).all()
    assert (b["group"].value_counts() >= 3).all()  # no group label identifies a bank (G52)
    assert set(sh["category"]) <= {
        S.SHARED,
        "Shared vendor (not named)",
        "Not stated in reports",
        "Own / group-internal model",
    }


def test_repo_facts_are_counted() -> None:
    f = S.repo_facts()
    assert f["banks"] == 30
    assert f["adrs"] >= 70 and f["test_functions"] > 500
    assert 0 < f["gaps_closed"] <= f["gaps_total"]
    assert f["checked_pass"] <= f["checked_cells"]


def test_result_readers_and_provenance() -> None:
    gap = S.pd_gap()
    assert {"reg", "econ", "reg_lo", "reg_hi"} <= set(gap.columns)
    zero = gap[gap["theta"] == 0.0]
    assert (zero["reg"] == 0).all() and (zero["econ"] == 0).all()  # theta = 0 hides nothing (ADR-0061 pt 7)
    assert (gap["reg_lo"] <= gap["reg_hi"]).all()
    cont = S.pd_containment()
    assert set(cont["parent"]) == {"main", "stress_q9999", "stress_corner"}
    assert len(S.r2a_rows()) >= 6
    p = S.provenance("pd_pilot_v3")
    assert p.git == "26820fc" and p.seeds == "4200000..4200099"
    assert "Exploratory" in S.report_caveat("pd_pilot_v3")


def test_scenario_validation() -> None:
    with pytest.raises(ValueError):
        L.Scenario(shock="meteor")
    with pytest.raises(ValueError):
        L.Scenario(alpha=1.5)
    with pytest.raises(ValueError):
        L.Scenario(n_seeds=0)
    with pytest.raises(ValueError):
        L.Scenario(severity=0.0)


def test_live_runs_are_aggregate_and_reproducible() -> None:
    sc = L.Scenario(severity=1.4, n_seeds=3)
    a = L.run_scenario(sc)
    L._run_cached.cache_clear()  # recompute: compare two engine runs, not a cache hit with itself
    b = L.run_scenario(sc)
    assert a.equals(b)
    assert list(a["seed"]) == [L.SEED_START, L.SEED_START + 1, L.SEED_START + 2]
    parts = a[["shareholders_banks", "shareholders_rest", "external_creditors", "senior", "deadweight"]].sum(
        axis=1
    )
    np.testing.assert_allclose(parts, a["L_sys"], rtol=1e-12)
    assert (a["failed_banks"] <= 30).all()
    s = L.summary(a)
    assert s["mean_L_sys"] <= s["max_L_sys"]


def test_live_alpha_zero_does_not_depend_on_rho() -> None:
    """CLAUDE.md section 6: alpha = 0 -> outcomes do not depend on rho_A."""
    lo = L.run_scenario(L.Scenario(alpha=0.0, rho_A=0.0, n_seeds=2))
    hi = L.run_scenario(L.Scenario(alpha=0.0, rho_A=1.0, n_seeds=2))
    assert lo.equals(hi)


def test_live_severity_raises_direct_loss() -> None:
    """Monotonic sanity: a larger adverse shock never lowers expected direct losses."""
    d = [
        L.run_scenario(L.Scenario(severity=s, n_seeds=2))["direct_credit_loss"].mean()
        for s in (0.8, 1.2, 1.6)
    ]
    assert d[0] <= d[1] <= d[2]


def test_theory_lab_props() -> None:
    lin = T.panel(1.0, 500, 5.0, coarse=3)
    assert not lin["in_p2"].any()  # Prop. 1: no wedge without convex failure costs
    conv = T.panel(3.0, 500, T.base()["failure_cost"])  # theory note Figure 1 panel, scan base otherwise
    assert 0 < conv["in_p2"].sum() <= 8  # theory note: P2 in at most 8 of 315 cells per panel
    assert not T.panel(3.0, 8000, T.base()["failure_cost"], coarse=3)["in_p2"].any()  # empty at m = 8000
    assert (conv["ext"] >= -1e-12).all()


def test_figures_build() -> None:
    figs = [
        F.banks_scatter(S.bank_overview()),
        F.sharing_bar(S.model_sharing()),
        F.theory_heatmap(T.panel(3.0, 500, 5.0, coarse=3), "t"),
        F.pilot_lines(S.pilot_curves(), "rate", 0.0),
        F.pd_gap_lines(S.pd_gap(), 0.2, 1),
        F.containment_bars(S.pd_containment(), 0.2, 1.0),
        F.r2a_forest(S.r2a_rows()),
    ]
    runs = L.run_scenario(L.Scenario(n_seeds=2))
    figs.append(F.loss_components(runs))
    for fig in figs:
        assert len(fig.data) >= 1


@pytest.mark.slow
def test_export_is_self_contained_and_anonymous() -> None:
    from financeos.showcase.export import build

    doc, manifest = build(seeds=2)
    assert doc.startswith("<!DOCTYPE html>") and "Plotly" in doc
    assert "<script src=" not in doc  # no network dependency
    assert manifest["seeds"] == {"start": L.SEED_START, "count": 2}
    for name in BANK_NAMES:
        assert name not in doc
    assert "UZH" not in doc


def test_live_reidentification_rule() -> None:
    """ADR-0045 pt 10: a scenario where some run has 1 or 2 failed banks shows no loss split."""
    sc = L.Scenario(severity=1.05, n_seeds=4)
    r = L.run_scenario(sc)
    assert ((r["failed_banks"] > 0) & (r["failed_banks"] < 3)).any()  # this calibration point has such runs
    assert r["suppressed"].all()
    for col in L.SUPPRESSED:
        assert r[col].isna().all()
    assert r["L_sys"].notna().all()
    assert math.isnan(L.summary(r)["amplification"])
    fig = F.loss_components(r)
    assert not fig.data  # annotation only
    ok = L.run_scenario(L.Scenario(severity=1.4, n_seeds=2))
    assert not ok["suppressed"].any() and ok["deadweight"].notna().all()


@pytest.mark.parametrize("shock", L.SHOCK_TYPES)
def test_live_every_shock_type_runs(shock: str) -> None:
    for sev in (0.5, 2.0):
        r = L.run_scenario(L.Scenario(shock=shock, severity=sev, alpha=1.0, rho_A=1.0, theta=0.5, n_seeds=2))
        assert r["L_sys"].notna().all()


def test_texts_come_from_data() -> None:
    sh = S.model_sharing()
    assert f"{int(sh['ai_ml_stated'].sum())} of 30" in S.ai_mentions(sh)
    text = S.pd_gap_reading(S.pd_gap(), 0.2, 1)
    assert "CHF" in text and "alpha 0" in text
    assert any("G114" in c for c in S.run_caveats("pilot_v1"))
    assert (S.bank_overview()["approach"] == "IRB").sum() == 3


def test_labels_come_from_config() -> None:
    f = L.base_facts()
    assert f["failure_pct"] == pytest.approx(8.0) and f["n_banks"] == 30
    assert f"+{f['size_bp']:g} bp" in L.severity_label()


def test_paired_effect_is_paired() -> None:
    base = L.Scenario(severity=1.4, n_seeds=4)
    eff = L.paired_effect(base, (1.4,))
    a = L.run_scenario(L.Scenario(severity=1.4, alpha=0.0, n_seeds=4))
    b = L.run_scenario(base)
    assert eff["diff_mean"].iloc[0] == pytest.approx((b["L_sys"] - a["L_sys"]).mean())
    assert eff["diff_lo"].iloc[0] <= eff["diff_mean"].iloc[0] <= eff["diff_hi"].iloc[0]
    zero = L.paired_effect(L.Scenario(alpha=0.0, n_seeds=3), (1.0,))
    assert zero["diff_mean"].iloc[0] == 0.0
    assert "severities" in L.effect_reading(eff)


def test_scatter_shows_every_bank() -> None:
    fig = F.banks_scatter(S.bank_overview())
    assert sum(len(t.x) for t in fig.data) == 30


def test_committed_showcase_is_not_stale() -> None:
    """The committed page was built from the result tables as they are now (else: `make showcase`)."""
    import json

    from financeos.showcase.export import DEFAULT_OUT, SOURCE_FILES, _sha, input_hashes

    manifest = json.loads((DEFAULT_OUT.parent / "manifest.json").read_text())
    assert set(manifest["sources"]) == set(SOURCE_FILES)
    for name, digest in manifest["sources"].items():
        assert _sha(S.RESULTS / name) == digest, f"{name} changed since docs/showcase was built"
    assert manifest["inputs"] == input_hashes(), "configs or bank data changed since docs/showcase was built"
    assert manifest["facts"] == S.repo_facts(), "repository counts on the page are out of date"


@pytest.mark.slow
def test_pdf_export(tmp_path: Path) -> None:
    from financeos.showcase.export import DEFAULT_OUT, find_chrome, write_pdf

    if find_chrome() is None:
        pytest.skip("no Chrome / Chromium on this machine")
    pdf = write_pdf(DEFAULT_OUT, tmp_path / "demo.pdf")
    head = pdf.read_bytes()[:5]
    assert head == b"%PDF-" and pdf.stat().st_size > 100_000
