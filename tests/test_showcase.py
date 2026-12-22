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
    import re

    text = re.sub(r"data:font/woff2;base64,[A-Za-z0-9+/=]+", "", doc)  # embedded font bytes are not text
    for name in BANK_NAMES:
        assert name not in text
    assert "UZH" not in text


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


def test_shapley_and_equilibrium_readers() -> None:
    band = S.shapley_band()
    assert set(band["row"]) >= {"main_theta02_a1", "corner_theta02_a1"}
    assert set(band["player"]) == {"total", *S.SHAPLEY_PLAYERS}
    cb = S.shapley_coalitions()
    assert (cb.groupby("row").size() == 32).all()  # 2^5 coalitions per row (spec 8.3)
    assert (cb["L_sys_min"] <= cb["L_sys_max"]).all()
    pl = S.equilibrium_planner()
    assert {"row", "alpha", "W_min", "W_max"} <= set(pl.columns)
    assert (pl.groupby("row").size() == 11).all() and (pl["W_min"] <= pl["W_max"]).all()
    eq = S.equilibrium_band()
    assert eq["converged"].sum() == 368 and eq["ext_identity"].sum() == 368
    # provenance detail is derived from the manifest (networks x seeds), never "runtime measurement"
    for run in ("shapley_v1", "equilibrium_v1"):
        assert S.provenance(run).detail == "23 networks × 200 seeds per row"


def test_shapley_and_equilibrium_texts_come_from_data() -> None:
    band, cb = S.shapley_band(), S.shapley_coalitions()
    corner = S.shapley_reading(band, cb, "corner_theta02_a1")
    assert "added by the channels" in corner and "all channels off" in corner
    # CI statements are counted per network, not read off the band's extreme bounds
    c0 = S.shapley_reading(band, cb, "corner_theta0_a1")
    assert "Interbank clearing 0.0–0.5% (95% CI covers zero on 1 of 23 networks)" in c0
    main = S.shapley_reading(band, cb, "main_theta02_a1")
    assert "covers zero on every network" in main
    assert "Zero by identity" in main and "Deposit run" in main
    eq = S.equilibrium_reading(S.equilibrium_band())
    assert "368 of 368" in eq and "identity" in eq


def test_row_titles() -> None:
    assert S.row_title("corner_theta02_a1") == "Stress corner, θ 0.2, all banks adopt"
    assert S.row_title("main_theta0_ell1") == "Base scenario, θ 0, failure costs owners' equity (ℓ 1)"
    assert S.row_title("main_theta02_a05") == "Base scenario, θ 0.2, adoption share 0.5"


def test_shapley_and_planner_figures() -> None:
    band, cb, pl = S.shapley_band(), S.shapley_coalitions(), S.equilibrium_planner()
    fig = F.shapley_forest(band, "corner_theta02_a1", "L_sys")
    assert sum(len(t.y) for t in fig.data if t.name == "Shapley value, range over networks") == 5
    empty = F.shapley_forest(band, "main_theta02_a1", "F_n")  # no bank fails: annotation, no NaN chart
    assert not empty.data
    i = S.interaction(cb, "corner_theta02_a1")
    assert i["interaction"] > 0 and S.interaction(cb, "main_theta02_a1")["interaction"] == 0
    dots = F.coalition_dots(cb, "corner_theta02_a1")
    assert sum(len(t.y) for t in dots.data if t.mode and "markers" in t.mode) == 32
    curve = F.planner_curve(pl, "corner_theta02")
    assert sum(len(t.x) for t in curve.data if t.name == "W, range over networks") == 11


def test_policy_readers_and_figure() -> None:
    band, summary = S.policy_band(), S.policy_summary()
    assert S.policy_label("cap_0.25") == "Adoption cap 25%"
    assert S.policy_label("split_0.10") == "Fallback on 10% of the book"
    main = S.policy_reading(band, summary, "main_theta02_a1")
    assert "the same on every network" in main and "No bank fails" in main and "100–100" not in main
    corner = S.policy_reading(band, summary, "corner_theta02_a1")
    assert "on all 23 networks" in corner and "more failed banks" in corner
    zero = band[(band["outcome"] == "L_sys") & (band["adopters"] == 0)]["level"].unique().tolist()
    assert zero == ["cap_0.25"] and S.largest_bank_share() > 0.25  # computed, not typed: G52-safe aggregate
    assert S.policy_planner_check(band, "corner_theta02_a1", "corner_theta02") is not None
    fig = F.policy_dots(band, "corner_theta02_a1")
    labelled = [t for t in fig.data if t.mode == "markers+text"]
    assert sum(len(t.y) for t in labelled) == 6
    assert all(" to " in x for t in labelled for x in t.text)  # varies over networks: ranges, no midpoint
    flat = [t for t in F.policy_dots(band, "main_theta02_a1").data if t.mode == "markers+text"]
    assert all(" to " not in x for t in flat for x in t.text)
    assert not F.policy_dots(band, "main_theta02_a1", "F_n").data  # nobody fails: a note, not six zero dots


def test_committed_page_counts_policy_levels_per_row() -> None:
    """The evidence line counts levels per scenario (6), never level x row pairs (12)."""
    from financeos.showcase.export import DEFAULT_OUT

    page = DEFAULT_OUT.read_text(encoding="utf-8")
    n = S.policy_band()["level"].nunique()
    assert f"all {n} policy levels" in page and "12 of 12" not in page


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


# --- design tokens (ADR-0093) ---------------------------------------------------------------------------


def _contrast(fg: str, bg: str) -> float:
    def lum(h: str) -> float:
        c = [int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_tokens_meet_wcag_aa() -> None:
    from financeos.showcase import theme as th

    for fg, bg in (
        (th.INK, th.PAPER),
        (th.INK_2, th.PAPER),
        (th.INK_2, th.GROUND),
        (th.ACCENT, th.PAPER),
        (th.CAUTION, th.CAUTION_BG),
        (th.INK, th.CAUTION_BG),
    ):
        assert _contrast(fg, bg) >= 4.5, (fg, bg)


def test_font_subsets_cover_the_symbols_the_pages_use() -> None:
    from financeos.showcase import theme as th

    def covered(ch: str, ranges: str) -> bool:
        for part in ranges.split(","):
            a, _, b = part.strip().removeprefix("U+").partition("-")
            if int(a, 16) <= ord(ch) <= int(b or a, 16):
                return True
        return False

    for family in (th.SANS, th.SERIF):
        faces = [f for f in th.FONT_FACES if f.family == family and f.style == "normal"]
        for ch in "αγθρσφΔ−×·–—’" + "abcXYZ0123456789%":
            assert any(covered(ch, f.unicode_range) for f in faces), (family, ch)
    for f in th.FONT_FACES:
        assert f.path.read_bytes()[:4] == b"wOF2"
    assert "SIL Open Font License" in (th.FONT_DIR / "OFL.txt").read_text(encoding="utf-8")


def test_chart_font_is_valid_css() -> None:
    from financeos.showcase import theme as th

    assert th.CHART_FONT.startswith(f"'{th.SANS}'")  # a bare family name ending in a digit is invalid CSS


@pytest.mark.slow
def test_page_embeds_its_fonts_and_loads_nothing_remote() -> None:
    from financeos.showcase.export import build

    doc, _ = build(seeds=2)
    assert doc.count("data:font/woff2;base64,") == 5
    for bad in (
        "fonts.googleapis",
        "fonts.gstatic",
        "@import",
        "<link ",
        "src='http",
        'src="http',
        "url(http",
    ):
        assert bad not in doc, bad


def test_dashboard_theme_mirrors_the_tokens() -> None:
    """ADR-0093: .streamlit/config.toml carries the same colours and fonts as showcase.theme."""
    import tomllib

    from financeos.showcase import theme as th

    root = Path(__file__).resolve().parents[1]
    cfg = tomllib.loads((root / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    t = cfg["theme"]
    assert cfg["server"]["enableStaticServing"] is True
    assert (t["primaryColor"], t["backgroundColor"], t["secondaryBackgroundColor"], t["textColor"]) == (
        th.ACCENT,
        th.PAPER,
        th.GROUND,
        th.INK,
    )
    assert t["font"].startswith(th.SANS.replace(" ", "")) and t["headingFont"].startswith(
        th.SERIF.replace(" ", "")
    )
    faces = {(f["family"], f["url"].rsplit("/", 1)[-1], f["unicodeRange"]) for f in t["fontFaces"]}
    assert faces == {(f.family.replace(" ", ""), f.file, f.unicode_range) for f in th.FONT_FACES}
    for f in th.FONT_FACES:  # served copies are byte-identical to the packaged fonts
        assert (root / "apps" / "dashboard" / "static" / "fonts" / f.file).read_bytes() == f.path.read_bytes()


def test_docs_theme_is_generated_from_the_tokens() -> None:
    import runpy

    root = Path(__file__).resolve().parents[1]
    gen = runpy.run_path(str(root / "scripts" / "gen_docs_theme.py"))
    assert (root / "docs" / "stylesheets" / "extra.css").read_text(encoding="utf-8") == gen["render"]()
    from financeos.showcase import theme as th

    for f in th.FONT_FACES:
        assert (root / "docs" / "stylesheets" / "fonts" / f.file).read_bytes() == f.path.read_bytes()


def test_ablation_reading_comes_from_the_committed_table() -> None:
    """ADR-0099: numbers formatted from ablation_v1 tables; null channels skipped; CI coverage counted per
    network (summary.csv), never from the band's extreme bounds; a range crossing zero is not called a
    removal."""
    band = S.ablation_band()
    b = band[(band["row"] == "corner_theta02_a1") & (band["outcome"] == "L_sys")]
    b = b.set_index(["player", "ablation"])
    text = S.ablation_reading(band, "corner_theta02_a1")
    run = b.loc[("run", "loo")]
    assert f"switching it off removes {S._rng(run['mean_min'], run['mean_max'])}" in text
    assert "Fire sales: switching it off removes" in text and "on its own it adds nothing" in text
    rho = b.loc[("ai_correlation", "loo")]
    assert rho["mean_min"] < 0 < rho["mean_max"]
    assert "ρ_A (latent): switching it off changes it by between" in text
    cov = S.ablation_ci_covers_zero()
    c = cov.set_index(["row", "outcome", "player", "ablation"]).loc[
        ("corner_theta02_a1", "L_sys", "ai_correlation", "loo")]
    assert S._covers_text(int(c["covers"]), int(c["networks"])) in text
    main = S.ablation_reading(band, "main_theta02_a1")
    assert "Deposit run" not in main and "Fire sales" not in main  # null by identity in the main rows
    assert text.index("Deposit run") < text.index("Fire sales")  # largest leave-one-out first


def test_ablation_figure_dodges_series_and_marks_identity_zeros() -> None:
    ab, sh = S.ablation_band(), S.shapley_band()
    fig = F.ablation_dots(ab, sh, "corner_theta02_a1")
    assert [t.name for t in fig.data] == [
        "removed when switched off (leave-one-out)", "added alone (add-one)", "Shapley value"]
    assert all(t.orientation == "h" and len(t.y) == 5 for t in fig.data)
    ys = [list(t.y) for t in fig.data]
    assert all(len({y[k] for y in ys}) == 3 for k in range(5))  # three distinct rows per channel
    for t in fig.data:
        assert all(math.isfinite(x) for x in t.x)
    labels = list(fig.layout.yaxis.ticktext)
    add = fig.data[1]
    fs = labels.index(S.PLAYER_LABEL["firesale"])
    assert add.marker.symbol[fs] == "diamond-open" and add.x[fs] == 0.0  # fire sale alone: identity zero
    assert fig.data[0].marker.symbol[fs] == "circle"
    main = F.ablation_dots(ab, sh, "main_theta02_a1")
    assert all(len(t.y) == 2 for t in main.data)  # housing and rho_A; the rest listed as doing nothing
    assert "Doing nothing here" in main.layout.title.text
