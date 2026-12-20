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

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
SERIES = (BLUE, ORANGE, AQUA)
INK, INK_2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ_BLUE = [[0.0, "#f4f8fd"], [0.25, "#cfe1f7"], [0.5, "#8fbbee"], [0.75, "#4d93e4"], [1.0, "#174f91"]]
FONT = "Inter, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"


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
            "font": {"size": 16, "color": INK},
        },
        font={"family": FONT, "size": 13, "color": INK_2},
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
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
        title=x, gridcolor=GRID, zeroline=False, linecolor="#bdbdbd", ticks="outside", tickcolor="#bdbdbd"
    )
    fig.update_yaxes(title=y, gridcolor=GRID, zeroline=False, linecolor="#bdbdbd")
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
        "Delta = excess pairwise loss correlation within the shared-model group",
        "",
        height=420,
    )
    fig.update_layout(margin={"l": 330})
    return fig
