"""Pages of the FinanceOS demo dashboard (ADR-0091); `app.py` wires them into `st.navigation`.

Reads committed artifacts only, plus labelled live engine / theory calls. Every number on screen comes from
`financeos.showcase` (files in the repository or code run at display time); nothing is typed by hand.
"""

from __future__ import annotations

import re
from dataclasses import replace

import pandas as pd
import streamlit as st

from financeos.showcase import figures as F
from financeos.showcase import live as L
from financeos.showcase import mechanism
from financeos.showcase import sources as S
from financeos.showcase import theme as th
from financeos.showcase import theory_lab as T


def setup() -> None:
    """Page config and the shared stylesheet (tokens from `showcase.theme`); called once per run."""
    st.set_page_config(page_title="FinanceOS (working title)", page_icon=":material/hub:", layout="wide")
    st.markdown(
        f"""<style>
      {th.css_variables()}
      {mechanism.CSS}
      .block-container {{padding-top: 2.2rem; max-width: 1200px;}}
      [data-testid="stMetricValue"] {{font-family: var(--serif); font-weight: 600; font-size: 1.75rem;}}
      [data-testid="stMetric"] {{border-top: 2px solid var(--ink); padding-top: .4rem;}}
      .fo-masthead {{display:flex; justify-content:space-between; gap:1rem; flex-wrap:wrap; font-size:.9rem;
                    border-bottom:1px solid var(--line); padding-bottom:.6rem; margin-bottom:1.6rem;}}
      .fo-masthead b {{font-family: var(--serif);}} .fo-masthead span {{color: var(--caution);}}
      .fo-lede {{font-size:1.15rem; line-height:1.55; color:var(--ink2); max-width:64ch;}}
      .fo-note {{color:var(--ink2); font-size:0.9rem;}}
      .fo-finding {{border-top:2px solid var(--ink); padding-top:.6rem; margin-bottom:.8rem;}}
      .fo-caveat {{border-left:3px solid var(--caution); padding:.55rem .9rem; background:var(--caution-bg);
                  color:var(--ink); font-size:0.92rem; margin:.5rem 0 1rem 0; border-radius:0 4px 4px 0;}}
      .fo-caveat b {{color: var(--caution);}}
      .mechanism {{margin: 1.6rem 0 .6rem;}}
    </style>""",
        unsafe_allow_html=True,
    )


def note(text: str) -> None:
    st.markdown(f"<div class='fo-note'>{text}</div>", unsafe_allow_html=True)


def caveat(text: str) -> None:
    """An exploratory / caveat box; **bold** in source text becomes the box's label style."""
    html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    st.markdown(f"<div class='fo-caveat'>{html}</div>", unsafe_allow_html=True)


def chart(fig: object) -> None:
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


@st.cache_data(show_spinner=False)
def facts() -> dict[str, int]:
    return S.repo_facts()


@st.cache_data(show_spinner=False)
def banks() -> pd.DataFrame:
    return S.bank_overview()


@st.cache_data(show_spinner=False)
def sharing() -> pd.DataFrame:
    return S.model_sharing()


@st.cache_data(show_spinner="Solving the two-bank game on every cell ...")
def theory_panel(gamma: float, m: int, phi: float) -> pd.DataFrame:
    return T.panel(gamma, m, phi)


@st.cache_data(show_spinner="Running the engine ...")
def live_worlds(sc: L.Scenario) -> pd.DataFrame:
    return L.worlds(sc)


@st.cache_data(show_spinner="Running the engine ...")
def live_runs(sc: L.Scenario) -> pd.DataFrame:
    return L.run_scenario(sc)


SEVERITIES = (0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
CURVE_SEEDS = 20


@st.cache_data(show_spinner="Running paired scenarios ...")
def live_effect(sc: L.Scenario, sev: tuple[float, ...]) -> pd.DataFrame:
    return L.paired_effect(sc, sev)


@st.cache_data(show_spinner="Sweeping shock severity ...")
def live_curve(sc: L.Scenario, sev: tuple[float, ...]) -> pd.DataFrame:
    return L.severity_curve(sc, sev)


# --- pages ------------------------------------------------------------------------------------------------


def finding(title: str, text: str) -> None:
    st.markdown(f"<div class='fo-finding'><b>{title}</b> {text}</div>", unsafe_allow_html=True)


def overview() -> None:
    f = facts()
    sh = sharing()
    n_rsn = int((sh["category"] == S.SHARED).sum())
    st.markdown(
        "<div class='fo-masthead'><b>FinanceOS (working title)</b><span>Research prototype on public data. "
        "All results are exploratory.</span></div>",
        unsafe_allow_html=True,
    )
    st.title(
        "When do banks' shared credit models make a banking system fragile, and how much of that risk do "
        "capital rules contain?"
    )
    st.markdown(
        f"<p class='fo-lede'>A reproducible, public-data model of the Swiss banking system: {f['banks']} "
        "banks with page-referenced disclosures, an observed map of who builds their rating models, a solved "
        "theory model and a systemic engine with interbank clearing, fire sales, deposit runs, house prices "
        "and the Swiss capital floors.</p>" + mechanism.SVG,
        unsafe_allow_html=True,
    )
    st.subheader("What the evidence shows so far")
    rows = S.r2a_rows().iloc[0]
    cont = S.pd_containment()
    cont = cont[(cont["alpha"] == 1.0) & (cont["theta"] == 0.2)].groupby("parent")["removed_both"]
    lo, hi = cont.min() * 100, cont.max() * 100
    left, right = st.columns(2, gap="large")
    with left:
        finding(
            "Model sharing is observable.",
            f"{n_rsn} of {len(sh)} sample banks state the same external rating-model provider in their "
            "public reports (Data layer).",
        )
        finding(
            "The fragile region exists in theory but is narrow:",
            "small accuracy gains, high error correlation, convex failure costs, small borrower pools "
            "(Theory lab).",
        )
    with right:
        finding(
            "No excess loss comovement detected yet.",
            f"2016–2024: Δ = {rows['delta']:.3f}, p = {rows['p_one_sided']:.2f} (a low-loss decade; limited "
            "power).",
        )
        finding(
            "Swiss floors contain most of a hidden capital gap in the base scenario",
            f"({lo['main']:.0f}–{hi['main']:.0f}% removed) and far less in the stress corner "
            f"({lo['stress_corner']:.0f}–{hi['stress_corner']:.0f}%) (θ 0.2, full adoption; Results).",
        )
    caveat(
        "<b>Exploratory.</b> All results are exploratory pilots, not confirmatory tests. ρ and θ are latent "
        "mechanism parameters, never measurements of Swiss banks. Nothing here is a forecast about a real "
        "bank; banks appear only under anonymous labels. Not affiliated with or endorsed by any university "
        "or authority."
    )
    st.subheader("Where to go next")
    st.markdown(
        "- **Data layer:** the 30 banks and who builds their rating models.\n"
        "- **Theory lab:** solve the two-bank adoption game for any parameters.\n"
        "- **Live engine:** run the full systemic engine and test the research question yourself.\n"
        "- **Results:** committed pilot results with their bands and caveats.\n"
        "- **Reproducibility:** where every number comes from."
    )
    st.subheader("The project in numbers")
    c = st.columns(5)
    c[0].metric("Swiss banks modelled", f["banks"])
    c[1].metric("PDF-checked data cells", f"{f['checked_pass']}")
    c[2].metric("Decision records (ADRs)", f["adrs"])
    c[3].metric("Test functions", f["test_functions"])
    c[4].metric("Reproducible result runs", f["result_runs"])


def data_layer() -> None:
    st.title("Data layer: 30 Swiss banks from public reports")
    note(
        "Annual reports + Pillar 3 disclosures at 31.12.2025. Every cell carries document, PDF page and the "
        "verbatim cell text; banks are shown under anonymous labels."
    )
    b = banks()
    cells = S.verified_cells()
    c = st.columns(4)
    c[0].metric("Banks", len(b))
    c[1].metric("Total assets covered", f"CHF {b['total_assets'].sum() / 1e6:,.2f} tn")
    c[2].metric("Cells passing the page check", f"{cells.get('pass', 0) + cells.get('pass-manual', 0)}")
    c[3].metric("Banks on IRB models", int((b["approach"] == "IRB").sum()))
    chart(F.banks_scatter(b))
    st.subheader("Rating-model sharing map")
    sh = sharing()
    chart(F.sharing_bar(sh))
    note(
        S.ai_mentions(sh)
        + " Sharing a model is a fact about disclosure, not a finding about risk (ADR-0087)."
    )
    with st.expander("Table view"):
        st.dataframe(
            b.drop(columns=["bank_id"]).assign(
                total_assets=lambda d: d["total_assets"].round(0),
                cet1_ratio=lambda d: (d["cet1_ratio"] * 100).round(1),
                mortgage_share=lambda d: (d["mortgage_share"] * 100).round(0),
            ),
            hide_index=True,
            width="stretch",
        )


def theory() -> None:
    st.title("Theory lab: the two-bank adoption game")
    st.markdown(
        "Two banks each choose an in-house model or a shared, more accurate one. The game is solved "
        "exactly on every cell; **EXT** is how much worse the private equilibrium is than the planner's "
        "choice. **P2** cells: full adoption is an equilibrium *and* systemically dominated."
    )
    c = st.columns(3)
    # defaults: the theory note Figure 1 panel (gamma 3, m 500), every other key at the scan base (ADR-0015)
    gamma = c[0].select_slider("Convexity of failure costs γ", [0.5, 1.0, 2.0, 3.0], value=3.0)
    m = c[1].select_slider("Borrowers per bank m", [500, 2000, 8000, 32000], value=500)
    phi = c[2].select_slider("Failure cost φ", [0.5, 2.0, 5.0], value=T.base()["failure_cost"])
    p = theory_panel(gamma, m, phi)
    chart(F.theory_heatmap(p, f"Externality of private adoption (γ {gamma:g}, m {m:,}, φ {phi:g})"))
    k = st.columns(3)
    k[0].metric("P2 cells", f"{int(p['in_p2'].sum())} of {len(p)}")
    k[1].metric("Volatility-benchmark cells", f"{int(p['in_vol'].sum())} of {len(p)}")
    k[2].metric("Largest EXT", f"{p['ext'].max():.4f}")
    note(
        "Defaults: the theory note's Figure 1 panel, other parameters at the scan base. Try γ ≤ 1: no P2 "
        "cell appears (Prop. 1, no wedge without convex failure costs). Raise m: the region "
        "shrinks, because borrower-level common errors average out (Prop. 3). Parameters: "
        "`experiments/configs/theory/two_bank.yaml`, all uncalibrated mechanism parameters."
    )


def live() -> None:
    st.title("Live engine: run the systemic model yourself")
    caveat(f"**{L.LABEL}** {L.setting_label()} Aggregate outcomes only; no bank is shown.")
    c = st.columns(6)
    shock = c[0].selectbox("Shock", L.SHOCK_TYPES)
    sev = c[1].slider("Severity", 0.5, 2.0, 1.4, 0.05, help=L.severity_label())
    alpha = c[2].slider("Adoption α", 0.0, 1.0, 0.7, 0.1)
    rho = c[3].slider("Shared-error correlation ρ_A", 0.0, 1.0, 0.8, 0.1)
    theta = c[4].slider("Model-level error θ", 0.0, 0.5, 0.2, 0.05)
    seeds = c[5].slider("Seeds", 10, 100, 30, 10)
    sc = L.Scenario(shock=shock, severity=sev, alpha=alpha, rho_A=rho, theta=theta, n_seeds=seeds)
    runs = live_runs(sc)
    s = L.summary(runs)
    k = st.columns(4)
    k[0].metric("Mean systemic loss", f"CHF {s['mean_L_sys'] / 1000:,.1f} bn")
    k[1].metric("95th percentile", f"CHF {s['p95_L_sys'] / 1000:,.1f} bn")
    k[2].metric("Failed banks (mean of 30)", f"{s['mean_failed']:.1f}")
    amp = s["amplification"]
    k[3].metric(
        "Amplification L_sys / direct loss",
        "suppressed" if runs["suppressed"].iloc[0] else f"{amp:.2f}×",
        help="Suppressed when a run has 1-2 failed banks (re-identification rule, ADR-0045 pt 10).",
    )
    left, right = st.columns(2)
    with left:
        chart(F.worlds_dots(live_worlds(sc)))
    with right:
        chart(F.loss_components(runs))
    st.subheader("The research question: does adoption make the system more fragile?")
    curve_sc = replace(sc, n_seeds=min(sc.n_seeds, CURVE_SEEDS))  # sweeps: at most CURVE_SEEDS seeds each
    note(f"Sweeps over severity use the first {curve_sc.n_seeds} seeds, paired across α.")
    if alpha == 0.0:
        note("Set adoption α above 0 to see the paired adoption effect.")
    else:
        effect = live_effect(curve_sc, SEVERITIES)
        chart(F.adoption_effect(effect, L.severity_label()))
        st.markdown(L.effect_reading(effect))
    curve = live_curve(curve_sc, SEVERITIES)
    left, right = st.columns(2)
    with left:
        chart(
            F.severity_lines(
                curve,
                "mean_L_sys",
                "Mean L_sys, CHF bn",
                "Systemic loss vs severity",
                L.severity_label(),
                1000,
            )
        )
    with right:
        chart(
            F.severity_lines(
                curve, "mean_failed", "Failed banks (of 30)", "Failures vs severity", L.severity_label()
            )
        )
    note(
        "Losses are amplified once capital is breached (amplification above 1×), and failures jump within a "
        "narrow band of shock severity."
    )


def results() -> None:
    st.title("Results (committed, reproducible)")
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
        [
            "PD-bias channel & floors",
            "Loss comovement (empirics)",
            "Engine pilot",
            "Equilibrium vs planner",
            "Channel attribution (Shapley)",
            "Policies",
        ]
    )
    with tab1:
        st.markdown(
            "When rating models misstate default probabilities (model-level error θ), the capital banks "
            "report "
            "can fall short of what the true risk requires. How large is that unheld requirement, how "
            "does it "
            "change when banks move to one shared model, and how much do the Swiss sectoral and output "
            "floors "
            "contain?"
        )
        gap = S.pd_gap()
        c = st.columns(2)
        theta = c[0].selectbox("θ (model-level error, latent)", sorted(set(gap["theta"]) - {0.0}), index=1)
        prov = c[1].selectbox("Number of providers", sorted(gap["providers"].unique()))
        chart(F.pd_gap_lines(gap, theta, prov))
        st.markdown(S.pd_gap_reading(gap, theta, prov))
        chart(F.containment_bars(S.pd_containment(), theta, 1.0))
        note(S.provenance("pd_pilot_v3").line())
        caveat(S.report_caveat("pd_pilot_v3"))
    with tab2:
        st.markdown(
            "Banks that state the same rating-model provider form the *shared-model group*. If shared "
            "errors matter, their credit-loss rates should co-move more than other banks', after year "
            "effects and regional unemployment."
        )
        rows = S.r2a_rows()
        chart(F.r2a_forest(rows))
        st.dataframe(rows.round(3), hide_index=True, width="stretch")
        note(
            S.provenance("r2a_v1").line() + " · permutation test, design fixed before the data (ADR-0088, "
            "ADR-0090). A null at this power is not evidence of no effect."
        )
    with tab3:
        curves = S.pilot_curves()
        c = st.columns(2)
        shock = c[0].selectbox("Shock type", sorted(curves["shock.type"].unique()))
        theta_p = c[1].selectbox("θ", sorted(curves["theta"].unique()), index=1)
        chart(F.pilot_lines(curves, shock, theta_p))
        if shock in ("combined", "liquidity"):
            caveat(
                "Label: "
                + "; ".join(S.run_caveats("pilot_v1")[:1])
                + " — see `docs/results/pilot_v1/CAVEATS.md`."
            )
        note(S.provenance("pilot_v1").line() + " · band = range over reconstructed interbank networks.")
    with tab4:
        equilibrium_tab()
    with tab5:
        shapley_tab()
    with tab6:
        policy_tab()


def policy_tab() -> None:
    st.markdown(
        "Two policies a supervisor could set against a shared model: an **adoption cap** (no provider scores "
        "more than a share c of the sample banks' assets; adoption stops at the first bank that would breach "
        "it) and a **fallback** (each adopter keeps a share s of every book on its own in-house model). Each "
        "level runs against no policy on the same seeds and networks."
    )
    caveat(
        "Scope: exploratory, never a P3 decision. These rows have no P2 region (private adoption already "
        "matches the planner), so the run measures what each policy costs where there is no wedge. Levels "
        "are unsourced sweeps (gap register G164)."
    )
    band, summary = S.policy_band(), S.policy_summary()
    rows = list(dict.fromkeys(band["row"]))
    c = st.columns(2)
    row = c[0].selectbox("Scenario", rows, key="policy_row", format_func=S.row_title)
    names = {"L_sys": "Systemic loss", "F_n": "Failed banks"}
    outcome = c[1].selectbox("Outcome", list(names), key="policy_outcome", format_func=names.__getitem__)
    chart(F.policy_dots(band, row, outcome))
    st.markdown("**Systemic loss.** " + S.policy_reading(band, summary, row))
    note(S.provenance("policies_v1").line() + " · band = range over networks; 95% paired bootstrap.")


def equilibrium_tab() -> None:
    st.markdown(
        "Each sample bank chooses its own model or the shared one, given the others' choices and its own "
        "expected cost; best responses are iterated to an equilibrium. A planner picks the adoption share "
        "that minimises expected systemic loss W. **EXT**, the gap between the two, is the engine's version "
        "of the theory's EXT."
    )
    caveat(
        "Scope: exploratory, never a P2 decision. Only the rows of this run (PD-bias channel off); the "
        "planner searches adoption by bank size only. ρ_A and θ are latent. A null here is not a statement "
        "that adoption is safe."
    )
    band, planner = S.equilibrium_band(), S.equilibrium_planner()
    rows = list(dict.fromkeys(band["row"]))
    row = st.selectbox("Scenario", rows, index=rows.index("corner_theta02"), format_func=S.row_title)
    b = band[band["row"] == row]
    lo, hi = b["alpha_priv_min"].min(), b["alpha_priv_max"].max()
    chart(F.planner_curve(planner, row, float(lo) if lo == hi else None))
    st.markdown(S.equilibrium_reading(band))
    st.dataframe(b, hide_index=True, width="stretch")
    note(S.provenance("equilibrium_v1").line() + " · W on seed half B; band = range over networks.")


def shapley_tab() -> None:
    st.markdown(
        "All 2⁵ = 32 on/off combinations of five players (shared-error correlation ρ_A, interbank clearing, "
        "fire sales, house-price feedback, deposit run) run on the same seeds and networks; the exact "
        "Shapley value splits the loss the channels add (all on minus all off). Shares are of that added "
        "loss, not of total systemic loss."
    )
    band, coal = S.shapley_band(), S.shapley_coalitions()
    rows = list(dict.fromkeys(band["row"]))
    c = st.columns(2)
    row = c[0].selectbox("Scenario", rows, index=rows.index("corner_theta02_a1"), format_func=S.row_title)
    names = {"L_sys": "Systemic loss", "F_n": "Failed banks"}
    outcome = c[1].selectbox("Outcome", list(names), format_func=names.__getitem__)
    chart(F.shapley_forest(band, row, outcome))
    st.markdown("**Systemic loss.** " + S.shapley_reading(band, coal, row))
    inter = S.interaction(coal, row)["interaction"] != 0
    chart(F.coalition_dots(coal, row, highlight=inter))
    if inter:
        st.markdown(S.interaction_reading(coal, row))
    ab = S.ablation_band()
    chart(F.ablation_dots(ab, band, row))
    st.markdown("**One channel at a time, systemic loss.** " + S.ablation_reading(ab, row))
    if outcome != "L_sys":
        note("The ablation chart and its reading show systemic loss whatever the outcome chosen above.")
    if row.startswith("corner"):
        caveat(
            "Label: the stress-corner magnitudes rest on fire-sale and run parameters without a source yet "
            "(gap register G64, G65)."
        )
    note(S.provenance("shapley_v1").line() + " · band = range over networks; 95% bootstrap over seeds.")
    note(S.provenance("ablation_v1").line() + " · leave-one-out and add-one from the same seeds (ADR-0099).")


def reproducibility() -> None:
    st.title("Reproducibility and rigour")
    f = facts()
    st.markdown(
        "- **Every number comes from code**, with a manifest: git commit, config hash, seeds, data hashes.\n"
        "- **Decisions before results:** each result-relevant choice is an ADR, written before the run it "
        f"affects ({f['adrs']} so far); pilot seeds are never reused in a confirmatory run.\n"
        f"- **Known unknowns are tracked:** {f['gaps_total']} gap-register entries, {f['gaps_closed']} "
        f"closed.\n"
        "- **Engine invariants are tested** (no shock → no failure; clearing fixed point; neutrality in "
        "ρ when "
        "α = 0; bit-identical reruns)."
    )
    runs = []
    for p in sorted(S.RESULTS.iterdir()):
        if (p / "manifest.json").exists():
            pv = S.provenance(p.name)
            runs.append({"run": pv.run_id, "git": pv.git, "seeds": pv.seeds, "size": pv.detail})
    st.dataframe(pd.DataFrame(runs), hide_index=True, width="stretch")
    st.code(
        "make setup && make check   # environment + full test suite\n"
        "make demo                  # this dashboard\n"
        "make showcase              # static HTML report: docs/showcase/index.html",
        language="bash",
    )
    st.subheader("Planned, not built yet")
    note(
        "Shown so nobody mistakes them for results: policies in rows with a P2 region (if the engine has "
        "one), a run of the capital "
        "add-on, the 2023 counterfactual 'Time Machine', a Decision Passport screen (the schema, "
        "validator and FINMA field map are built: `docs/passport_finma_mapping.md`), the "
        "Flight Simulator teaching game. Open research questions sized as theses: "
        "`docs/research/OPEN_QUESTIONS.md`."
    )
