"""Plotly figure builders for the dashboard and the static showcase (ADR-0091).

Each builder takes a table from `showcase.sources`, `showcase.live` or `showcase.theory_lab` and draws it; no
builder computes or types a number. Palette: the validated default categorical order (blue, orange, aqua; at
most
three series per chart), one sequential blue ramp, text in neutral inks; one y-axis per chart.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go

from financeos.showcase.theme import AQUA, BLUE, GRID, INK, INK_2, LINE, ORANGE, SEQ_BLUE, SERIES
from financeos.showcase.theme import CHART_FONT as FONT

__all__ = ["AQUA", "BLUE", "ORANGE", "SEQ_BLUE", "SERIES"]


def _layout(fig: go.Figure, title: str, x: str, y: str, height: int = 420, **kw: Any) -> go.Figure:
    fig.update_layout(
        title={
            "text": title,
            "x": 0.01,
            "xanchor": "left",
            "xref": "container",
            "y": 0.98,
            "yref": "container",
            "yanchor": "top",
            "font": {"size": 16, "color": INK, "family": FONT},
        },
        font={"family": FONT, "size": 13, "color": INK_2},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        margin={"l": 64, "r": 24, "t": 92, "b": 56},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "font": {"color": INK},
        },
        hoverlabel={"bgcolor": "#ffffff", "bordercolor": GRID, "font": {"color": INK, "family": FONT}},
        **kw,
    )
    fig.update_xaxes(
        title=x,
        gridcolor=GRID,
        zeroline=False,
        linecolor=LINE,
        ticks="outside",
        tickcolor=LINE,
        automargin=True,
    )
    fig.update_yaxes(title=y, gridcolor=GRID, zeroline=False, linecolor=LINE, automargin=True)
    return fig


def _rgba(hex_color: str, a: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{a})"


# --- data layer ---------------------------------------------------------------------------------------


def banks_scatter(banks: pd.DataFrame) -> go.Figure:
    """Reported size vs CET1 ratio of the sample banks (anonymous labels), coloured by capital approach."""
    fig = go.Figure()
    for color, approach in zip(SERIES, ("Standardised", "IRB", "Not disclosed"), strict=True):
        d = banks[banks["approach"] == approach]
        if d.empty:
            continue
        fig.add_trace(
            go.Scatter(
                x=d["total_assets"] / 1000,
                y=d["cet1_ratio"] * 100,
                mode="markers",
                name=f"{approach} ({len(d)})",
                marker={"size": 11, "color": color, "line": {"color": "#ffffff", "width": 2}},
                customdata=d[["label", "group", "mortgage_share"]].assign(
                    mortgage_share=d["mortgage_share"] * 100
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b> · %{customdata[1]}<br>total assets CHF %{x:,.1f} bn"
                    "<br>CET1 ratio %{y:.1f}%<br>mortgages %{customdata[2]:.0f}% of assets<extra></extra>"
                ),
            )
        )
    _layout(
        fig,
        "30 Swiss banks: size and capital (reported, 31.12.2025)",
        "Total assets, CHF bn (log scale)",
        "CET1 ratio, % of RWA",
    )
    fig.update_xaxes(type="log")
    return fig


def sharing_bar(sharing: pd.DataFrame) -> go.Figure:
    """How many sample banks state each kind of rating-model provider (annual reports + Pillar 3,
    ADR-0087)."""
    counts = sharing["category"].value_counts().sort_values()
    assets = sharing.groupby("category")["total_assets"].sum().reindex(counts.index)
    share = assets / sharing["total_assets"].sum() * 100
    fig = go.Figure(
        go.Bar(
            x=counts.to_numpy(),
            y=counts.index,
            orientation="h",
            marker={"color": BLUE, "cornerradius": 4},
            text=[f"{c} · {s:.0f}% of assets" for c, s in zip(counts, share, strict=True)],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x} banks<extra></extra>",
        )
    )
    _layout(
        fig,
        "Who builds the banks' credit-rating models? (stated in public reports)",
        "Number of banks",
        "",
        height=340,
        showlegend=False,
    )
    fig.update_xaxes(range=[0, counts.max() * 1.9])
    return fig


# --- theory ---------------------------------------------------------------------------------------------


def theory_heatmap(
    panel: pd.DataFrame, title: str, zmax: float | None = None, compact: bool = False
) -> go.Figure:
    """EXT over (accuracy gain, rho_A); P2 cells ringed in orange. zmax: shared colour scale across panels
    (default: this panel's largest EXT, at least 0.01 so an all-zero panel stays at the light end)."""
    piv = panel.pivot(index="rho_A", columns="accuracy_gain", values="ext")
    top = max(float(panel["ext"].max()), 0.01) if zmax is None else zmax
    fig = go.Figure(
        go.Heatmap(
            z=piv.to_numpy(),
            x=piv.columns,
            y=piv.index,
            colorscale=SEQ_BLUE,
            zmin=0,
            zmax=top,
            colorbar={"title": {"text": "EXT", "side": "right"}, "thickness": 12, "outlinewidth": 0},
            hovertemplate="accuracy gain %{x}<br>rho_A %{y}<br>EXT %{z:.4f}<extra></extra>",
            xgap=1,
            ygap=1,
        )
    )
    p2 = panel[panel["in_p2"]]
    fig.add_trace(
        go.Scatter(
            x=p2["accuracy_gain"],
            y=p2["rho_A"],
            mode="markers",
            name=f"P2 cells ({len(p2)} of {len(panel)})",
            marker={"symbol": "square-open", "size": 14, "color": ORANGE, "line": {"width": 3}},
            hovertemplate="P2: full adoption is an equilibrium and systemically dominated<extra></extra>",
        )
    )
    if compact:
        _layout(fig, title, "Accuracy gain σ_H − σ_A", "ρ_A (latent)", height=420)
        fig.update_layout(margin={"l": 52, "r": 8})
    else:
        _layout(
            fig,
            title,
            "Accuracy gain of the shared model (σ_H − σ_A)",
            "Error correlation among adopters ρ_A (latent)",
            height=460,
        )
    return fig


# --- engine pilot -----------------------------------------------------------------------------------------


def pilot_lines(curves: pd.DataFrame, shock: str, theta: float) -> go.Figure:
    """pilot_v1: band over networks of mean L_sys against rho_A, one line per adoption share alpha."""
    d = curves[(curves["shock.type"] == shock) & (curves["theta"] == theta)]
    fig = go.Figure()
    for color, (alpha, g) in zip(SERIES, d.groupby("alpha"), strict=False):
        g = g.sort_values("rho_A")
        x = list(g["rho_A"])
        fig.add_trace(
            go.Scatter(
                x=x + x[::-1],
                y=list(g["ci_high"] / 1000) + list(g["ci_low"] / 1000)[::-1],
                fill="toself",
                fillcolor=_rgba(color, 0.12),
                line={"width": 0},
                mode="lines",
                hoverinfo="skip",
                showlegend=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=(g["min"] + g["max"]) / 2000,
                mode="lines+markers",
                name=f"alpha {alpha:g}",
                line={"color": color, "width": 2},
                marker={"size": 8},
                hovertemplate=f"alpha {alpha:g}<br>rho_A %{{x}}<br>mean L_sys CHF %{{y:,.2f}} bn"
                "<extra></extra>",
            )
        )
    _layout(
        fig,
        f"Engine pilot: systemic loss vs shared-error correlation ({shock} shock, theta {theta:g})",
        "rho_A (latent)",
        "Mean systemic loss L_sys, CHF bn",
    )
    return fig


# --- live engine ------------------------------------------------------------------------------------------


def worlds_dots(worlds: pd.DataFrame) -> go.Figure:
    """Mean and 95th percentile of L_sys per adoption world (dot plot: the axis need not start at zero)."""
    d = worlds.iloc[::-1]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=d["mean_L_sys"] / 1000,
            y=d["world"],
            mode="markers",
            name="mean over seeds",
            marker={"size": 14, "color": BLUE, "line": {"color": "#ffffff", "width": 2}},
            hovertemplate="%{y}<br>mean L_sys CHF %{x:,.2f} bn<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=d["p95_L_sys"] / 1000,
            y=d["world"],
            mode="markers",
            name="95th percentile",
            marker={
                "symbol": "diamond",
                "size": 12,
                "color": ORANGE,
                "line": {"color": "#ffffff", "width": 2},
            },
            hovertemplate="%{y}<br>p95 L_sys CHF %{x:,.2f} bn<extra></extra>",
        )
    )
    _layout(fig, "Adoption worlds: same shock, seeds and θ", "Systemic loss L_sys, CHF bn", "", height=320)
    fig.update_layout(margin={"l": 270})
    return fig


def severity_lines(
    curve: pd.DataFrame, value: str, ylabel: str, title: str, xlabel: str, scale: float = 1.0
) -> go.Figure:
    fig = go.Figure()
    for color, (alpha, g) in zip(SERIES, curve.groupby("alpha"), strict=False):
        fig.add_trace(
            go.Scatter(
                x=g["severity"],
                y=g[value] / scale,
                mode="lines+markers",
                name=f"alpha {alpha:g}",
                line={"color": color, "width": 2},
                marker={"size": 8},
                hovertemplate=f"alpha {alpha:g}<br>severity %{{x}}<br>%{{y:,.2f}}<extra></extra>",
            )
        )
    _layout(fig, title, f"Shock severity ({xlabel})", ylabel, height=380)
    return fig


def adoption_effect(effect: pd.DataFrame, xlabel: str) -> go.Figure:
    """Paired adoption effect L_sys(alpha) - L_sys(0) against severity, 95% band over seeds, zero line."""
    x = list(effect["severity"])
    alpha = float(effect["alpha"].iloc[0])
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x + x[::-1],
            y=list(effect["diff_hi"] / 1000) + list(effect["diff_lo"] / 1000)[::-1],
            fill="toself",
            mode="lines",
            fillcolor=_rgba(BLUE, 0.15),
            line={"width": 0},
            hoverinfo="skip",
            name="95% interval over seeds",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=effect["diff_mean"] / 1000,
            mode="lines+markers",
            name="mean paired difference",
            line={"color": BLUE, "width": 2},
            marker={"size": 8},
            customdata=effect["diff_pct"],
            hovertemplate=("severity %{x}<br>ΔL_sys CHF %{y:,.2f} bn (%{customdata:+.2f}%)<extra></extra>"),
        )
    )
    fig.add_hline(y=0, line={"color": INK_2, "width": 1, "dash": "dot"})
    _layout(
        fig,
        f"Effect of adoption (α {alpha:g} vs 0) on systemic loss, same seeds",
        f"Shock severity ({xlabel})",
        "ΔL_sys, CHF bn",
        height=380,
    )
    return fig


def loss_components(runs: pd.DataFrame) -> go.Figure:
    """Mean L_sys split into who bears it (spec 7)."""
    parts = {
        "Bank shareholders": "shareholders_banks",
        "Rest-of-system shareholders": "shareholders_rest",
        "External creditors": "external_creditors",
        "Senior creditors": "senior",
        "Default costs (deadweight)": "deadweight",
    }
    if bool(runs["suppressed"].iloc[0]) if "suppressed" in runs else False:
        fig = go.Figure()
        fig.add_annotation(
            text="Suppressed: a run has 1-2 failed banks, so the split could identify a bank<br>"
            "(re-identification rule, ADR-0045 pt 10). Change the severity.",
            showarrow=False,
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            font={"color": INK_2},
        )
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        _layout(fig, "Who bears the loss", "", "", height=320, showlegend=False)
        return fig
    vals = {k: float(runs[v].mean()) / 1000 for k, v in parts.items()}
    fig = go.Figure(
        go.Bar(
            x=list(vals.values()),
            y=list(vals.keys()),
            orientation="h",
            marker={"color": BLUE, "cornerradius": 4},
            text=[f"{v:,.1f}" for v in vals.values()],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: CHF %{x:,.2f} bn<extra></extra>",
        )
    )
    _layout(fig, "Who bears the loss (mean over seeds)", "CHF bn", "", height=320, showlegend=False)
    return fig


# --- PD-bias channel --------------------------------------------------------------------------------------


def pd_gap_lines(gap: pd.DataFrame, theta: float, providers: int) -> go.Figure:
    d = gap[(gap["theta"] == theta) & (gap["providers"] == providers)].sort_values("PC")
    fig = go.Figure()
    for color, key, name in (
        (ORANGE, "econ", "Without floors (economic)"),
        (BLUE, "reg", "With Swiss floors (regulatory)"),
    ):
        x = list(d["PC"])
        fig.add_trace(
            go.Scatter(
                x=x + x[::-1],
                y=list(d[f"{key}_hi"]) + list(d[f"{key}_lo"])[::-1],
                fill="toself",
                mode="lines",
                fillcolor=_rgba(color, 0.12),
                line={"width": 0},
                hoverinfo="skip",
                showlegend=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=d[key],
                mode="lines+markers",
                name=name,
                line={"color": color, "width": 2},
                marker={"size": 8},
                customdata=d["alpha"],
                hovertemplate=(
                    f"{name}<br>provider concentration %{{x:.3f}} (alpha %{{customdata}})"
                    "<br>unheld requirement CHF %{y:,.1f} mn<extra></extra>"
                ),
            )
        )
    _layout(
        fig,
        f"Capital the reported view does not hold (theta {theta:g}, {providers} provider(s))",
        "Provider concentration PC (Herfindahl of model use)",
        "Mean upward requirement gap, CHF mn",
    )
    return fig


def containment_bars(cont: pd.DataFrame, theta: float, alpha: float) -> go.Figure:
    d = cont[(cont["theta"] == theta) & (cont["alpha"] == alpha)]
    names = {"main": "Base scenario", "stress_q9999": "Severe (99.99%)", "stress_corner": "Stress corner"}
    fig = go.Figure()
    for color, (prov, g) in zip(SERIES, d.groupby("providers"), strict=False):
        g = g.set_index("parent").reindex(list(names))
        fig.add_trace(
            go.Bar(
                x=[names[p] for p in g.index],
                y=g["removed_both"] * 100,
                name=f"{prov} provider(s)",
                marker={"color": color, "cornerradius": 4},
                hovertemplate="%{x}<br>%{y:.1f}% of the floor-free gap removed<extra></extra>",
            )
        )
    _layout(
        fig,
        f"How much of the hidden requirement the Swiss floors contain (theta {theta:g}, alpha {alpha:g})",
        "",
        "Share removed by both floors, %",
        height=400,
        barmode="group",
        bargap=0.3,
        bargroupgap=0.08,
    )
    return fig


# --- empirics ----------------------------------------------------------------------------------------------


def r2a_forest(rows: pd.DataFrame) -> go.Figure:
    d = rows.iloc[::-1]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=d["null_q95"],
            y=d["row"],
            mode="markers",
            name="permutation null 5-95%",
            showlegend=True,
            marker={"size": 1, "color": "#bdbdbd"},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": [0] * len(d),
                "arrayminus": (d["null_q95"] - d["null_q05"]).tolist(),
                "color": "#bdbdbd",
                "thickness": 8,
                "width": 0,
            },
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=d["delta"],
            y=d["row"],
            mode="markers",
            name="observed Delta",
            marker={"size": 12, "color": BLUE, "line": {"color": "#ffffff", "width": 2}},
            customdata=d["p_one_sided"],
            hovertemplate="%{y}<br>Delta %{x:.3f}<br>p = %{customdata:.3f}<extra></extra>",
        )
    )
    fig.add_vline(x=0, line={"color": INK_2, "width": 1, "dash": "dot"})
    _layout(
        fig,
        "Do banks on the shared rating model have co-moving credit losses? (2016-2024)",
        "Delta (excess loss correlation)",
        "",
        height=420,
    )
    fig.update_layout(margin={"l": 330})
    return fig


# --- equilibrium and channel attribution (ADR-0095, ADR-0096) ------------------------------------------


def _note_only(title: str, text: str, height: int = 300) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=text, showarrow=False, x=0.5, y=0.5, xref="paper", yref="paper",
                       font={"color": INK_2})
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _layout(fig, title, "", "", height=height, showlegend=False)


def shapley_forest(band: pd.DataFrame, row: str, outcome: str = "L_sys") -> go.Figure:
    """Shapley value per channel (spec 8.3): dot = midpoint of the range over networks, thick bar = that
    range, thin whisker = extreme 95% bootstrap bounds; players zero on every seed are marked as such."""
    from financeos.showcase.sources import PLAYER_LABEL, SHAPLEY_PLAYERS, row_title

    d = band[(band["row"] == row) & (band["outcome"] == outcome)].set_index("player")
    unit, scale = ("CHF bn", 1000.0) if outcome == "L_sys" else ("failed banks", 1.0)
    is_loss = outcome == "L_sys"
    what, adds = ("the systemic loss", "the loss") if is_loss else ("bank failures", "the failures")
    title = f"Which channel adds {what}? {row_title(row)}"
    tot = d.loc["total"]
    if max(abs(tot["phi_min"]), abs(tot["phi_max"])) == 0:
        return _note_only(title, "No bank fails in any of the 32 channel combinations of this row:<br>"
                          "there is nothing to attribute.")
    order = [p for p in SHAPLEY_PLAYERS][::-1]
    d = d.loc[order]
    null = d["null_identity"].astype(int) == d["networks"].astype(int)
    live = d[~null]
    y = [PLAYER_LABEL[p] for p in live.index]
    mid = (live["phi_min"] + live["phi_max"]) / 2 / scale
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=mid, y=y, mode="markers", name="95% CI, extreme bounds over networks", showlegend=True,
        marker={"size": 10, "symbol": "line-ew", "color": "#9e9e9e",
                "line": {"width": 1.5, "color": "#9e9e9e"}},
        error_x={"type": "data", "symmetric": False, "array": (live["ci_hi"] / scale - mid).tolist(),
                 "arrayminus": (mid - live["ci_lo"] / scale).tolist(), "color": "#9e9e9e", "thickness": 1.5,
                 "width": 6},
        hoverinfo="skip",
    ))
    share = [
        f"{a * 100:.1f}%" if abs(a - b) < 5e-4 else f"{a * 100:.1f}–{b * 100:.1f}%"
        for a, b in zip(live["share_min"], live["share_max"], strict=True)
    ]
    fig.add_trace(go.Scatter(
        x=mid, y=y, mode="markers+text", name="Shapley value, range over networks",
        text=share, textposition="top center", textfont={"color": INK, "size": 12}, cliponaxis=False,
        marker={"size": 12, "color": BLUE, "line": {"color": "#ffffff", "width": 2}},
        error_x={"type": "data", "symmetric": False, "array": (live["phi_max"] / scale - mid).tolist(),
                 "arrayminus": (mid - live["phi_min"] / scale).tolist(), "color": BLUE, "thickness": 6,
                 "width": 0},
        customdata=list(zip(live["phi_min"] / scale, live["phi_max"] / scale, live["ci_lo"] / scale,
                            live["ci_hi"] / scale, share, strict=True)),
        hovertemplate=("%{y}<br>Shapley value %{customdata[0]:,.2f} .. %{customdata[1]:,.2f} " + unit
                       + "<br>95% CI %{customdata[2]:,.2f} .. %{customdata[3]:,.2f}"
                       + "<br>share of the added loss %{customdata[4]}<extra></extra>"),
    ))
    if null.any():
        fig.add_trace(go.Scatter(
            x=[0.0] * int(null.sum()), y=[PLAYER_LABEL[p] for p in d.index[null]], mode="markers",
            name="zero by identity on every seed",
            marker={"size": 11, "symbol": "circle-open", "color": INK_2, "line": {"width": 2}},
            hovertemplate="%{y}: zero on every seed (identity, not an estimate)<extra></extra>",
        ))
    fig.add_vline(x=0, line={"color": INK_2, "width": 1, "dash": "dot"})
    fig.update_yaxes(categoryorder="array", categoryarray=[PLAYER_LABEL[p] for p in order])
    _layout(fig, title, f"Shapley value, {unit} (sums to {adds} the channels add)", "", height=380)
    fig.update_layout(margin={"l": 250})
    return fig


def ablation_dots(ablation: pd.DataFrame, shapley: pd.DataFrame, row: str) -> go.Figure:
    """F7 (ADR-0099): per channel, what switching it off from the full model removes (leave-one-out), what it
    adds alone (add-one) and its Shapley value, each as the range over networks of the mean L_sys, CHF bn.
    Channels that do nothing in the row are listed in the subtitle, not drawn; a value that is zero on every
    seed is an open marker (identity, not an estimate). The three series sit side by side in each row."""
    from financeos.showcase.sources import PLAYER_LABEL, SHAPLEY_PLAYERS, row_title

    a = ablation[(ablation["row"] == row) & (ablation["outcome"] == "L_sys")]
    s = shapley[(shapley["row"] == row) & (shapley["outcome"] == "L_sys")].set_index("player")
    title = f"Switch one channel off, or on alone: {row_title(row)}"
    nulls = a["null_identity"].astype(int) == a["networks"].astype(int)
    dead = [p for p in SHAPLEY_PLAYERS if nulls[a["player"] == p].all()]
    live = [p for p in SHAPLEY_PLAYERS if p not in dead][::-1]
    if not live:
        return _note_only(title, "No channel changes the systemic loss in this scenario.")
    labels = [PLAYER_LABEL[p] for p in live]
    fig = go.Figure()
    series = (("loo", "removed when switched off (leave-one-out)", BLUE, "circle", 0.22),
              ("add", "added alone (add-one)", AQUA, "diamond", 0.0),
              ("phi", "Shapley value", ORANGE, "square", -0.22))
    for kind, name, color, symbol, dy in series:
        lo, hi, txt, sym = [], [], [], []
        for p in live:
            if kind == "phi":
                r = s.loc[p]
                zero = int(r["null_identity"]) == int(r["networks"])
                lo.append(0.0 if zero else r["phi_min"] / 1000)
                hi.append(0.0 if zero else r["phi_max"] / 1000)
            else:
                r = a[(a["player"] == p) & (a["ablation"] == kind)].iloc[0]
                zero = int(r["null_identity"]) == int(r["networks"])
                lo.append(0.0 if zero else r["mean_min"] / 1000)
                hi.append(0.0 if zero else r["mean_max"] / 1000)
            txt.append("(zero on every seed: identity, not an estimate)" if zero else "")
            sym.append(symbol + "-open" if zero else symbol)
        mid = [(u + v) / 2 for u, v in zip(lo, hi, strict=True)]
        fig.add_trace(go.Scatter(
            x=mid, y=[k + dy for k in range(len(live))], mode="markers", name=name, orientation="h",
            marker={"size": 11, "symbol": sym, "color": color, "line": {"color": color, "width": 2}},
            error_x={"type": "data", "symmetric": False,
                     "array": [v - m for v, m in zip(hi, mid, strict=True)],
                     "arrayminus": [m - u for u, m in zip(lo, mid, strict=True)], "color": color,
                     "thickness": 4, "width": 0},
            customdata=list(zip(labels, lo, hi, txt, strict=True)),
            hovertemplate=("%{customdata[0]}<br>" + name + "<br>CHF %{customdata[1]:,.2f} .. "
                           "%{customdata[2]:,.2f} bn %{customdata[3]}<extra></extra>"),
        ))
    fig.add_vline(x=0, line={"color": INK_2, "width": 1, "dash": "dot"})
    fig.update_yaxes(tickmode="array", tickvals=list(range(len(live))), ticktext=labels,
                     range=[-0.6, len(live) - 0.4], zeroline=False)
    sub = ("Doing nothing here: " + ", ".join(PLAYER_LABEL[p] for p in dead)) if dead else ""
    _layout(fig, title + (f"<br><sup>{sub}</sup>" if sub else ""), "Mean systemic loss L_sys, CHF bn", "",
            height=170 + 70 * len(live))
    fig.update_layout(margin={"l": 250})
    return fig


SHORT_PLAYER = {"ai_correlation": "ρ_A", "clearing": "Clearing", "firesale": "Fire sale",
                "housing": "Housing", "run": "Run"}


def _coalition_name(label: str) -> str:
    return "all channels off" if label == "none" else " + ".join(SHORT_PLAYER[p] for p in label.split("+"))


def coalition_dots(coalitions: pd.DataFrame, row: str, highlight: bool = True) -> go.Figure:
    """Mean L_sys of all 32 channel combinations (min .. max over networks), sorted; with `highlight` orange
    marks the combinations where fire sales and a deposit run are both on, so their interaction is visible
    (callers pass False where that interaction is zero)."""
    d = coalitions[coalitions["row"] == row].copy()
    d["mid"] = (d["L_sys_min"] + d["L_sys_max"]) / 2 / 1000
    d = d.sort_values("mid")
    d["name"] = d["coalition"].map(_coalition_name)
    both = d["coalition"].map(lambda c: highlight and "firesale" in c.split("+") and "run" in c.split("+"))
    fig = go.Figure()
    for color, mask, name in ((BLUE, ~both, "other combinations" if highlight else "channel combinations"),
                              (ORANGE, both, "fire sales and deposit run both on")):
        g = d[mask]
        if g.empty:
            continue
        fig.add_trace(go.Scatter(
            x=g["mid"], y=g["name"], mode="markers", name=f"{name} ({len(g)})",
            marker={"size": 10, "color": color, "line": {"color": "#ffffff", "width": 2}},
            error_x={"type": "data", "symmetric": False, "array": (g["L_sys_max"] / 1000 - g["mid"]).tolist(),
                     "arrayminus": (g["mid"] - g["L_sys_min"] / 1000).tolist(), "color": color,
                     "thickness": 2, "width": 0},
            customdata=list(zip(g["L_sys_min"] / 1000, g["L_sys_max"] / 1000, g["F_n_min"], g["F_n_max"],
                                strict=True)),
            hovertemplate=("%{y}<br>mean L_sys CHF %{customdata[0]:,.1f} .. %{customdata[1]:,.1f} bn"
                           "<br>failed banks %{customdata[2]:.2f} .. %{customdata[3]:.2f}<extra></extra>"),
        ))
    fig.update_yaxes(categoryorder="array", categoryarray=list(d["name"]), tickfont={"size": 11})
    from financeos.showcase.sources import row_title

    _layout(fig, f"All 32 channel combinations: {row_title(row)}", "Mean systemic loss L_sys, CHF bn", "",
            height=150 + 22 * len(d))
    fig.update_layout(margin={"l": 250})
    return fig


def planner_curve(planner: pd.DataFrame, row: str, alpha_priv: float | None = None) -> go.Figure:
    """Planner's curve W(alpha) = E[L_sys] on seed half B, band over networks; the private equilibrium share
    (if given) is marked. Dots and lines: the axis does not start at zero."""
    d = planner[planner["row"] == row].sort_values("alpha")
    x = list(d["alpha"])
    mid = (d["W_min"] + d["W_max"]) / 2000
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=x + x[::-1], y=list(d["W_max"] / 1000) + list(d["W_min"] / 1000)[::-1], fill="toself",
        fillcolor=_rgba(BLUE, 0.15), line={"width": 0}, mode="lines", hoverinfo="skip", showlegend=False,
    ))
    fig.add_trace(go.Scatter(
        x=x, y=mid, mode="lines+markers", name="W, range over networks",
        line={"color": BLUE, "width": 2}, marker={"size": 8},
        customdata=list(zip(d["W_min"] / 1000, d["W_max"] / 1000, strict=True)),
        hovertemplate="adoption share %{x:.1f}<br>W CHF %{customdata[0]:,.2f} .. %{customdata[1]:,.2f} bn"
        "<extra></extra>",
    ))
    if alpha_priv is not None:
        at = d[d["alpha"] == alpha_priv]
        fig.add_trace(go.Scatter(
            x=at["alpha"], y=(at["W_min"] + at["W_max"]) / 2000, mode="markers",
            name="private equilibrium (= planner's choice)",
            marker={"symbol": "diamond", "size": 15, "color": ORANGE,
                    "line": {"color": "#ffffff", "width": 2}},
            hovertemplate="private equilibrium: adoption share %{x:.1f}<extra></extra>",
        ))
    from financeos.showcase.sources import row_title

    _layout(fig, f"Planner's curve: {row_title(row)}", "Share of sample banks on the shared model (by size)",
            "Expected systemic loss W, CHF bn", height=360)
    return fig


def policy_dots(band: pd.DataFrame, row: str, outcome: str = "L_sys") -> go.Figure:
    """Change in mean systemic loss against no policy, per policy level (ADR-0097): dot = midpoint of the
    range over networks, thick bar = that range, thin whisker = extreme 95% paired-bootstrap bounds. Cap
    levels blue, fallback levels orange; each label carries the realised number of adopting banks."""
    from financeos.showcase.sources import policy_label, row_title

    d = band[(band["row"] == row) & (band["outcome"] == outcome)]
    unit, scale = ("CHF bn", 1000.0) if outcome == "L_sys" else ("failed banks", 1.0)
    what = "systemic loss" if outcome == "L_sys" else "failed banks"
    title = f"What each policy does to {what}. {row_title(row)}"
    if (d[["change_min", "change_max", "reference_max"]] == 0).all().all():
        return _note_only(title, "No bank fails with or without any policy in this row:<br>"
                          "there is no change to show.")
    fig = go.Figure()
    order: list[str] = []
    for kind, colour, name in (("cap", BLUE, "Adoption cap"), ("split", ORANGE, "Fallback (book split)")):
        g = d[d["level"].str.startswith(kind + "_")]
        if g.empty:
            continue
        y = [f"{policy_label(lv, short=True)} ({int(round(a))} adopt)"
             for lv, a in zip(g["level"], g["adopters"], strict=True)]
        order += y
        mid = (g["change_min"] + g["change_max"]) / 2 / scale
        fig.add_trace(go.Scatter(
            x=mid, y=y, mode="markers", showlegend=False, hoverinfo="skip",
            marker={"size": 10, "symbol": "line-ew", "color": "#9e9e9e"},
            error_x={"type": "data", "symmetric": False, "array": (g["ci_hi"] / scale - mid).tolist(),
                     "arrayminus": (mid - g["ci_lo"] / scale).tolist(), "color": "#9e9e9e", "thickness": 1.5,
                     "width": 6},
        ))
        fig.add_trace(go.Scatter(
            x=mid, y=y, mode="markers+text", name=name,
            text=[f"{a:+,.2f}" if f"{a:+,.2f}" == f"{b:+,.2f}" else f"{a:+,.2f} to {b:+,.2f}"
                  for a, b in zip(g["change_min"] / scale, g["change_max"] / scale, strict=True)],
            textposition="top center", textfont={"color": INK, "size": 12}, cliponaxis=False,
            marker={"size": 12, "color": colour, "line": {"color": "#ffffff", "width": 2}},
            error_x={"type": "data", "symmetric": False, "array": (g["change_max"] / scale - mid).tolist(),
                     "arrayminus": (mid - g["change_min"] / scale).tolist(), "color": colour, "thickness": 6,
                     "width": 0},
            customdata=list(zip(g["change_min"] / scale, g["change_max"] / scale, g["ci_lo"] / scale,
                                g["ci_hi"] / scale, strict=True)),
            hovertemplate=("%{y}<br>change %{customdata[0]:,.2f} .. %{customdata[1]:,.2f} " + unit
                           + " over networks<br>95% CI %{customdata[2]:,.2f} .. %{customdata[3]:,.2f}"
                           + "<extra></extra>"),
        ))
    fig.add_vline(x=0, line={"color": INK_2, "width": 1, "dash": "dot"})
    fig.update_yaxes(categoryorder="array", categoryarray=order[::-1])
    _layout(fig, title,
            f"Change against no policy, {unit} (right of 0 = more {what})", "", height=400)
    fig.update_layout(margin={"l": 170})
    return fig
