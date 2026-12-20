"""Pages of the FinanceOS demo dashboard (ADR-0091); `app.py` wires them into `st.navigation`.

Reads committed artifacts only, plus labelled live engine / theory calls. Every number on screen comes from
`financeos.showcase` (files in the repository or code run at display time); nothing is typed by hand.
"""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import streamlit as st

from financeos.showcase import figures as F
from financeos.showcase import live as L
from financeos.showcase import sources as S
from financeos.showcase import theory_lab as T


def setup() -> None:
    """Page config and the shared stylesheet; called once per run by app.py (and by the tests)."""
    st.set_page_config(page_title="FinanceOS (working title)", page_icon=":material/hub:", layout="wide")
    st.markdown(
        """<style>
      .block-container {padding-top: 2rem; max-width: 1240px;}
      [data-testid="stMetricValue"] {font-size: 1.9rem;}
      .fo-note {color:#666; font-size:0.85rem;}
      .fo-flow {display:flex; flex-wrap:wrap; align-items:center; gap:.35rem; margin:.6rem 0;}
      .fo-box {border:1.5px solid #257de0; background:#eef4fc; border-radius:8px; padding:.45rem .6rem;
               font-size:.82rem; color:#191919; text-align:center; line-height:1.25;}
      .fo-hot {border-color:#f47230; background:#fde7dc;}
      .fo-arrow {color:#666; font-size:1.1rem; margin-right:.35rem;}
      .fo-step {display:inline-flex; align-items:center; white-space:nowrap;}
      .fo-caveat {border-left: 3px solid #f2a600; padding: 0.4rem 0.8rem; background:#fffaf0; color:#444;
                  font-size:0.85rem; margin: 0.5rem 0 1rem 0;}
    </style>""",
        unsafe_allow_html=True,
    )


MECHANISM = """<div class='fo-flow'>
<span class='fo-box'>Shared model<br><b>σ ↓ · ρ ↑</b></span>
<span class='fo-step'>
<span class='fo-arrow'>→</span><span class='fo-box'>Same borrowers<br>mis-scored</span></span>
<span class='fo-step'>
<span class='fo-arrow'>→</span><span class='fo-box'>Simultaneous<br>credit losses</span></span>
<span class='fo-step'>
<span class='fo-arrow'>→</span><span class='fo-box'>Clearing · fire sales<br>runs · house prices</span></span>
<span class='fo-step'>
<span class='fo-arrow'>→</span><span class='fo-box fo-hot'>Systemic<br>loss</span></span></div>
<div class='fo-note' style='margin-top:.4rem'>The brake in the model: the Swiss sectoral and output capital
floors act on the capital the banks must hold.</div>"""


def note(text: str) -> None:
    st.markdown(f"<div class='fo-note'>{text}</div>", unsafe_allow_html=True)


def caveat(text: str) -> None:
    st.markdown(f"<div class='fo-caveat'>{text}</div>", unsafe_allow_html=True)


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


def overview() -> None:
    f = facts()
    sh = sharing()
    n_rsn = int((sh["category"] == S.SHARED).sum())
    st.title("FinanceOS")
    st.markdown(
        "#### When do banks' shared credit models make a banking system fragile — "
        "and how much of that risk do capital rules contain?"
    )
    note(
        "Working title · research prototype · public data · not affiliated with or endorsed by any "
        "university "
        "or authority · nothing here is a forecast about a real bank."
    )
    c = st.columns(5)
    c[0].metric("Swiss banks modelled", f["banks"])
    c[1].metric("PDF-checked data cells", f"{f['checked_pass']}")
    c[2].metric("Decision records (ADRs)", f["adrs"])
    c[3].metric("Test functions", f["test_functions"])
    c[4].metric("Reproducible result runs", f["result_runs"])
    st.divider()
    left, right = st.columns([1.05, 1])
    with left:
        st.subheader("The mechanism")
        st.markdown(
            "A shared credit model is **more accurate** for each bank (smaller scoring error σ) but its "
            "errors "
            "are **common** to all banks that use it (correlation ρ). Each bank's choice is privately "
            "rational; "
            "the system may still end up more fragile, because banks now misjudge the *same* borrowers "
            "at the "
            "*same* time and their losses arrive together — then amplify through interbank clearing, "
            "fire sales, "
            "deposit runs and house prices."
        )
        st.markdown(MECHANISM, unsafe_allow_html=True)
    with right:
        st.subheader("What the evidence shows so far")
        rows = S.r2a_rows().iloc[0]
        cont = S.pd_containment()
        cont = cont[(cont["alpha"] == 1.0) & (cont["theta"] == 0.2)].groupby("parent")["removed_both"]
        lo, hi = cont.min() * 100, cont.max() * 100
        st.markdown(
            f"- **Model sharing is observable.** {n_rsn} of {len(sh)} sample banks state the same external "
            "rating-model provider in their public reports (data layer).\n"
            f"- **No excess loss comovement yet.** In 2016–2024 those banks' credit losses did not move "
            f"together "
            f"more than others' (Δ = {rows['delta']:.3f}, p = {rows['p_one_sided']:.2f}) — a low-loss decade "
            "with limited power.\n"
            "- **Theory: the fragile region exists but is narrow** — small accuracy gains, high error "
            "correlation, convex failure costs, small pools (Theory lab).\n"
            f"- **Swiss floors contain most of a hidden capital gap in the base scenario** "
            f"({lo['main']:.0f}–{hi['main']:.0f}% removed), **far less in the stress corner** "
            f"({lo['stress_corner']:.0f}–{hi['stress_corner']:.0f}%) (θ 0.2, full adoption; Results)."
        )
        caveat(
            "All results are exploratory pilots, not confirmatory tests. ρ and θ are latent mechanism "
            "parameters, never measurements of Swiss banks."
        )
    st.subheader("How to read this demo")
    st.markdown(
        "**Data layer** → the 30 banks and who builds their rating models · **Theory lab** → solve the "
        "two-bank adoption game live · **Live engine** → run the full systemic engine yourself · "
        "**Results** → committed pilot results with confidence bands · **Reproducibility** → where every "
        "number comes from."
    )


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
    caveat(f"{L.LABEL} {L.setting_label()} Aggregate outcomes only; no bank is shown.")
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
    tab1, tab2, tab3 = st.tabs(["PD-bias channel & floors", "Loss comovement (empirics)", "Engine pilot"])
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
        "Shown so nobody mistakes them for results: Shapley attribution of losses by channel, policy "
        "frontier "
        "(risk reduction vs credit cost), the 2023 counterfactual 'Time Machine', the AI Decision "
        "Passport, the "
        "Flight Simulator teaching game. Open research questions sized as theses: "
        "`docs/research/OPEN_QUESTIONS.md`."
    )
