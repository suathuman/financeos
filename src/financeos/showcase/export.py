# ruff: noqa: E501  (HTML and CSS template text)
"""Static showcase: one self-contained HTML file with every demo figure (ADR-0091).

    uv run python -m financeos.showcase export [--out docs/showcase/index.html] [--seeds 50]

Opens in any browser without Python (plotly.js inlined). Figures come from committed result tables, the bank data
layer, the two-bank theory (recomputed) and a fixed set of live engine scenarios (seed block `demo_live`,
labelled exploratory). A `manifest.json` next to the HTML records git commit, seeds, scenario inputs and the
sha256 of every source table.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
from plotly.offline import get_plotlyjs

from financeos.showcase import figures as F
from financeos.showcase import live as L
from financeos.showcase import mechanism
from financeos.showcase import sources as S
from financeos.showcase import theme
from financeos.showcase import theory_lab as T

DEFAULT_OUT = S.ROOT / "docs" / "showcase" / "index.html"
SEVERITIES = (0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
# Panels of the theory note figure (ADR-0015: gamma x m, every other key at the scan base, phi 0.5) plus gamma 1
# for Prop. 1; fixed before looking at the panels' P2 counts in this page.
THEORY_PANELS = ((1.0, 500, 0.5), (2.0, 500, 0.5), (3.0, 500, 0.5), (3.0, 8000, 0.5))
SOURCE_FILES = ("pd_pilot_v3/q1_gap_main.csv", "pd_pilot_v3/qc_containment.csv", "r2a_v1/rows.csv",
                "pilot_v1/figures/main_Lsys_vs_rho_gain0.1.csv", "equilibrium_v1/band.csv",
                "equilibrium_v1/planner.csv", "shapley_v1/band.csv", "shapley_v1/coalition_band.csv",
                "shapley_v1/summary.csv", "policies_v1/band.csv", "policies_v1/summary.csv", "ablation_v1/band.csv",
                "ablation_v1/summary.csv")
EQ_ROWS = ("main_theta02", "corner_theta02")  # theta 0.2: the rows where the shared error can matter
SHAPLEY_ROWS = ("main_theta02_a1", "corner_theta02_a1")


def _git() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=S.ROOT, capture_output=True, text=True,
                             check=True)
        # tracked changes only, the generated page itself excluded (it is rewritten by this run)
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "--", ".",
                                ":(exclude)docs/showcase"], cwd=S.ROOT, capture_output=True, text=True,
                               check=True).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


INPUTS = (
    "experiments/configs/pd_pilot_v3.yaml",
    "experiments/configs/theory/two_bank.yaml",
    "data/external/banks/2025",
    "data/external/banks/snb_list_2025.yaml",
    "data/external/snb/2026-10-03",
)


def _code_tree() -> str:
    """Git tree id of src/financeos: content-addressed, so it survives a squash merge (unlike the commit id)."""
    try:
        return subprocess.run(["git", "rev-parse", "--short=12", "HEAD:src/financeos"], cwd=S.ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def input_hashes() -> dict[str, str]:
    """sha256 of every input file the page reads besides the result tables (configs, bank and SNB data)."""
    out = {}
    for rel in INPUTS:
        path = S.ROOT / rel
        files = sorted(f for f in path.rglob("*") if f.is_file()) if path.is_dir() else [path]
        h = hashlib.sha256()
        for f in files:
            h.update(f.relative_to(S.ROOT).as_posix().encode() + b"\0" + f.read_bytes())
        out[rel] = h.hexdigest()
    return out


def _div(fig: go.Figure) -> str:
    """Chart HTML with the title moved out of the canvas into a heading, so it wraps on narrow screens."""
    title = fig.layout.title.text or ""
    fig = go.Figure(fig).update_layout(title=None, margin={"t": 48})
    chart = fig.to_html(full_html=False, include_plotlyjs=False,
                        config={"displaylogo": False, "responsive": True})
    return f"<h4 class='ct'>{html.escape(title)}</h4>{chart}"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(seeds: int = 50) -> tuple[str, dict[str, Any]]:
    """Return (html, manifest). Deterministic for a given repository state and seed count."""
    t0 = time.time()
    e = html.escape
    facts = S.repo_facts()
    banks = S.bank_overview()
    sharing = S.model_sharing()
    rows = S.r2a_rows()
    gap = S.pd_gap()
    cont = S.pd_containment()
    c = cont[(cont["alpha"] == 1.0) & (cont["theta"] == 0.2)].groupby("parent")["removed_both"]
    lo, hi = c.min() * 100, c.max() * 100
    n_rsn = int((sharing["category"] == S.SHARED).sum())
    main = rows.iloc[0]

    base = L.Scenario(severity=1.4, n_seeds=seeds)
    runs = L.run_scenario(base)
    summ = L.summary(runs)
    worlds = L.worlds(base)
    curve = L.severity_curve(base, SEVERITIES)
    effect = L.paired_effect(base, SEVERITIES)
    sev_label = L.severity_label()
    n_networks = sum(1 for k in S.manifest("pd_pilot_v3")["networks"])
    g_cells, r_cells = T.grid()
    n_cells = len(g_cells) * len(r_cells)

    panels = [(g, m, phi, T.panel(g, m, phi)) for g, m, phi in THEORY_PANELS]
    zmax = max(max(float(p["ext"].max()) for *_, p in panels), 0.01)
    curves = S.pilot_curves()
    pc = curves[(curves["shock.type"] == "combined") & (curves["theta"] == 0.2)]
    mid = (pc["min"] + pc["max"]) / 2
    pilot_spread = (mid.max() - mid.min()) / mid.min() * 100

    def fig(chart: go.Figure, note: str = "") -> str:
        return f"<figure class='fig'>{_div(chart)}{f'<figcaption>{note}</figcaption>' if note else ''}</figure>"

    def theory_block() -> str:
        out = []
        for g, m, phi, p in panels:
            out.append(fig(F.theory_heatmap(p, f'γ {g:g}, m {m:,}, φ {phi:g}', zmax, compact=True),
                           f"P2 cells: <b>{int(p['in_p2'].sum())} of {len(p)}</b>. Largest EXT {p['ext'].max():.4f}."))
        return "\n".join(out)

    eq_band, planner = S.equilibrium_band(), S.equilibrium_planner()
    sh_band, sh_coal = S.shapley_band(), S.shapley_coalitions()
    ab_band = S.ablation_band()

    def alpha_priv(row: str) -> float | None:
        b = eq_band[eq_band["row"] == row]
        lo, hi = b["alpha_priv_min"].min(), b["alpha_priv_max"].max()
        return float(lo) if lo == hi else None

    corner_add = sh_band[(sh_band["row"] == SHAPLEY_ROWS[1]) & (sh_band["outcome"] == "L_sys")].set_index("player")
    run_fs = corner_add.loc[["run", "firesale"], "share_min"].sum() * 100
    inter = S.interaction(sh_coal, SHAPLEY_ROWS[1])
    inter_pct = inter["interaction"] / inter["both"] * 100
    cov = S.shapley_ci_covers_zero()
    cov = cov[(cov["row"] == SHAPLEY_ROWS[1]) & (cov["outcome"] == "L_sys")].set_index("player")
    ai_all = int(cov.loc["ai_correlation", "covers"]) == int(cov.loc["ai_correlation", "networks"])
    all_adopt = bool((eq_band["alpha_priv_min"] == 1.0).all() and (eq_band["alpha_star_max"] == 1.0).all())
    ai_ci = corner_add.loc["ai_correlation", ["ci_lo", "ci_hi"]]
    po_band, po_sum = S.policy_band(), S.policy_summary()
    top_share = S.largest_bank_share()
    po_ls = po_band[po_band["outcome"] == "L_sys"]
    po_zero = str(po_ls.loc[po_ls["adopters"] == 0, "level"].iloc[0])
    po_n_levels, po_n_rows = po_ls["level"].nunique(), po_ls["row"].nunique()
    po_all_up = bool((po_ls["ci_above_zero"] == po_ls["networks"]).all())
    po_line = (
        "<p><b>Where private adoption is already efficient, the policies only cost:</b> all "
        f"{po_n_levels} policy levels (adoption caps, partial fallback to in-house models) raise mean systemic "
        f"loss on every network, in each of the {po_n_rows} scenarios run. Whether the engine has scenarios "
        "where a policy could help is open.</p>"
        if po_all_up
        else ""
    )
    po_check = S.policy_planner_check(po_band, SHAPLEY_ROWS[1], EQ_ROWS[1]) or ("n/a", "n/a")
    pv = {r: S.provenance(r) for r in ("pd_pilot_v3", "r2a_v1", "pilot_v1", "equilibrium_v1", "shapley_v1",
                                       "policies_v1", "ablation_v1")}
    git = _git()
    cells = S.verified_cells()
    sections = [
        ("mechanism", "The mechanism"),
        ("data", "Data layer"),
        ("theory", "Theory: the two-bank adoption game"),
        ("engine", "The systemic engine, live"),
        ("floors", "Hidden capital and the Swiss floors"),
        ("comovement", "Do shared-model banks' losses co-move?"),
        ("pilot", "Engine pilot"),
        ("equilibrium", "Does private adoption match the planner?"),
        ("channels", "Which channel carries the loss?"),
        ("policies", "What do the policies cost?"),
        ("reproducibility", "Reproducibility and what comes next"),
    ]
    num = {k: i + 1 for i, (k, _) in enumerate(sections)}

    def head(key: str) -> str:
        title = dict(sections)[key]
        return f"<div class='rail'><span class='no'>{num[key]}</span><h2 id='{key}'>{e(title)}</h2></div>"

    contents = "".join(f"<li><a href='#{k}'>{e(t)}</a></li>" for k, t in sections)
    body = f"""
<header class='masthead'><div class='wrap'>
  <span class='mark'>FinanceOS <span>(working title)</span></span>
  <span class='status'>Research prototype on public data. All results are exploratory.</span>
</div></header>
<header class='hero'><div class='wrap'>
  <h1>When do banks' shared credit models make a banking system fragile, and how much of that risk do capital
  rules contain?</h1>
  <p class='lede'>A reproducible, public-data model of the Swiss banking system: {facts['banks']} banks with
  page-referenced disclosures, an observed map of who builds their rating models, a solved theory model and a
  systemic engine with interbank clearing, fire sales, deposit runs, house prices and the Swiss capital floors.</p>
  {mechanism.SVG}
</div></header>
<main class='wrap'>
<section class='evidence' aria-labelledby='evidence'>
  <h2 id='evidence'>What the evidence shows so far</h2>
  <div class='findings'>
    <p><b>Model sharing is observable.</b> {n_rsn} of {len(sharing)} sample banks state the same external
    rating-model provider in their public reports.</p>
    <p><b>No excess loss comovement detected yet.</b> 2016–2024: Δ = {main['delta']:.3f}, p = {main['p_one_sided']:.2f}
    (a low-loss decade; limited power).</p>
    <p><b>The fragile region exists in theory but is narrow:</b> small accuracy gains, high error correlation,
    convex failure costs, small borrower pools.</p>
    <p><b>Swiss floors contain most of a hidden capital gap in the base scenario</b>
    ({lo['main']:.0f}–{hi['main']:.0f}% removed) and <b>far less in the stress corner</b>
    ({lo['stress_corner']:.0f}–{hi['stress_corner']:.0f}%) (θ 0.2, full adoption).</p>
    <p><b>In the engine, private adoption matches the planner</b> in every row of the first equilibrium run{': every sample bank adopts, as the planner would choose' if all_adopt else ''}
    (EXT = 0 by identity in {int(eq_band['ext_identity'].sum())} of {int(eq_band['converged'].sum())}
    equilibria; PD-bias channel off).</p>
    <p><b>In the stress corner, deposit runs and fire sales carry the loss the channels add</b> (at least
    {run_fs:.0f}% together; with the other channels off, {inter_pct:.0f}% of what the two add arises only from
    their interaction).{" The shared-error correlation's share is not distinguishable from zero on any network." if ai_all else ""}</p>
    {po_line}
  </div>
  <p class='caveat'><b>Exploratory.</b> All results are exploratory pilots, not confirmatory tests. ρ and θ are
  latent mechanism parameters, never measurements of Swiss banks. Nothing here is a forecast about a real bank;
  banks appear only under anonymous labels.</p>
  <nav class='contents' aria-label='Contents'><ol>{contents}</ol></nav>
</section>

<section>{head('mechanism')}<div class='col'>
  <p>A shared credit model is <b>more accurate</b> for each bank (smaller scoring error σ) but its errors are
  <b>common</b> to all its users (correlation ρ). Each bank's choice is privately rational; the system can still
  become more fragile, because banks misjudge the <i>same</i> borrowers at the <i>same</i> time. The Swiss sectoral
  and output floors act as a brake on the capital side.</p>
</div></section>

<section>{head('data')}<div class='col'>
  <p>Annual reports and Pillar 3 disclosures at 31.12.2025 for {facts['banks']} Swiss banks. Every value carries
  document, PDF page and the verbatim cell text, re-checked by script ({cells.get('pass', 0)} automatic passes,
  {cells.get('pass-manual', 0)} manual, {cells.get('structural-zero', 0)} structural zeros).</p>
  {fig(F.banks_scatter(banks))}
  {fig(F.sharing_bar(sharing), e(S.ai_mentions(sharing)) + ' Sharing a model is a fact about disclosure, not a finding about risk.')}
</div></section>

<section>{head('theory')}<div class='col'>
  <p>Two banks choose an in-house or a shared, more accurate model; the game and the planner problem are solved
  exactly on {n_cells} parameter cells. <b>EXT</b> is the welfare loss of the private equilibrium versus the
  planner. <b>P2</b> (orange squares) means full adoption is an equilibrium <i>and</i> systemically dominated.
  Linear failure costs (γ 1) give no P2 cell (Prop. 1); convex costs (γ 2, 3) open a narrow corner; a large pool
  (m 8,000) closes it again (Prop. 3). Panels as in the theory note figure, other parameters at the scan base.</p>
  <div class='grid2'>{theory_block()}</div>
</div></section>

<section>{head('engine')}<div class='col'>
  <p class='caveat'><b>{e(L.LABEL)}</b> {e(L.setting_label())} Combined shock at severity {base.severity:g}
  ({e(sev_label)}), α {base.alpha:g}, ρ_A {base.rho_A:g}, θ {base.theta:g}, {seeds} seeds from {L.SEED_START}.
  Aggregate outcomes only.</p>
  <dl class='stats'>
    <div><dt>Mean systemic loss</dt><dd>CHF {summ['mean_L_sys'] / 1000:,.1f} bn</dd></div>
    <div><dt>95th percentile</dt><dd>CHF {summ['p95_L_sys'] / 1000:,.1f} bn</dd></div>
    <div><dt>Failed banks, mean of 30</dt><dd>{summ['mean_failed']:.1f}</dd></div>
    <div><dt>Amplification over direct credit loss</dt><dd>{summ['amplification']:.2f}×</dd></div>
  </dl>
  {fig(F.worlds_dots(worlds))}
  {fig(F.loss_components(runs))}
  <h3>The research question: does adoption make the system more fragile?</h3>
  {fig(F.adoption_effect(effect, sev_label), e(L.effect_reading(effect)))}
  <div class='grid2'>{fig(F.severity_lines(curve, 'mean_L_sys', 'Mean L_sys, CHF bn', 'Systemic loss vs severity', '1 = base', 1000))}
  {fig(F.severity_lines(curve, 'mean_failed', 'Failed banks (of 30)', 'Failures vs severity', '1 = base'))}</div>
  <p class='source'>Shock severity: {e(sev_label)}.</p>
  <p>Losses are amplified once capital is breached, and failures jump within a narrow band of shock severity.</p>
</div></section>

<section>{head('floors')}<div class='col'>
  <p>When rating models misstate default probabilities (model-level error θ), the capital banks report can fall
  short of what the true risk requires. The engine measures that unheld requirement with and without the Swiss
  sectoral and output floors, and how it changes as banks move to one shared model.</p>
  {fig(F.pd_gap_lines(gap, 0.2, 1), e(S.pd_gap_reading(gap, 0.2, 1)))}
  {fig(F.containment_bars(cont, 0.2, 1.0))}
  <p class='caveat'><b>Caveat.</b> {e(S.report_caveat('pd_pilot_v3').replace('**', '').removeprefix('Caveat. '))}</p>
  <p class='source'>{e(pv['pd_pilot_v3'].line())}. Band = range over {n_networks} reconstructed interbank networks
  with extreme bootstrap CI bounds.</p>
</div></section>

<section>{head('comovement')}<div class='col'>
  <p>Banks stating the same rating-model provider form the shared-model group. If shared errors matter, their
  credit-loss rates should co-move more than other banks', after year effects and regional unemployment. The test
  design was fixed before the data were analysed.</p>
  {fig(F.r2a_forest(rows))}
  <p class='source'>{e(pv['r2a_v1'].line())}. A null at this power is not evidence of no effect.</p>
</div></section>

<section>{head('pilot')}<div class='col'>
  {fig(F.pilot_lines(curves, 'combined', 0.2))}
  <p class='caveat'><b>Label.</b> {e('; '.join(S.run_caveats('pilot_v1')[:1]))}: the combined shock of this run
  includes a funding shock without a source (later runs use a sourced value; <code>docs/results/pilot_v1/CAVEATS.md</code>).</p>
  <p>Across every adoption share and error correlation the mean systemic loss varies by only
  {pilot_spread:.2f}% (note the narrow axis): the pilot report finds no bank failing from credit losses at the base
  calibration, so the engine has no convexity for correlated errors to act on. The severity sweep above shows
  where it does.</p>
  <p class='source'>{e(pv['pilot_v1'].line())}. Band = range over reconstructed interbank networks.</p>
</div></section>

<section>{head('equilibrium')}<div class='col'>
  <p>Each of the {facts['banks']} banks chooses its own model or the shared one, given everyone else's choice
  and its own expected cost; best responses are iterated to an equilibrium from "nobody adopts" and from "all
  adopt". A planner picks the adoption share that minimises expected systemic loss W. <b>EXT</b>, the welfare
  gap between the two, is the engine counterpart of the theory's EXT.</p>
  <p class='caveat'><b>Scope.</b> Exploratory, never a P2 decision. Only the rows of this run (PD-bias channel
  off, θ 0 and 0.2, failure costing the owners nothing or their equity); the planner searches adoption by bank size only. ρ_A and θ are latent
  mechanism parameters. A null here is not a statement that adoption is safe.</p>
  <div class='grid2'>{''.join(fig(F.planner_curve(planner, r, alpha_priv(r))) for r in EQ_ROWS)}</div>
  <p>{e(S.equilibrium_reading(eq_band))}</p>
  <p class='source'>{e(pv['equilibrium_v1'].line())}. W on seed half B, the half EXT is measured on; band = range
  over reconstructed interbank networks.</p>
</div></section>

<section>{head('channels')}<div class='col'>
  <p>Which amplification channel adds the loss? Every one of the 2<sup>5</sup> = 32 on/off combinations of five
  players (shared-error correlation ρ_A, interbank clearing, fire sales, house-price feedback, deposit run) is
  run on the same seeds and networks, and the exact Shapley value splits the loss the channels add (all on minus
  all off) between them. Shares are of that added loss, not of total systemic loss.</p>
  {fig(F.shapley_forest(sh_band, SHAPLEY_ROWS[0]), e(S.shapley_reading(sh_band, sh_coal, SHAPLEY_ROWS[0])))}
  {fig(F.shapley_forest(sh_band, SHAPLEY_ROWS[1]), e(S.shapley_reading(sh_band, sh_coal, SHAPLEY_ROWS[1])))}
  <p>Shapley splits an interaction equally between its players, so the combinations themselves are shown
  below. {e(S.interaction_reading(sh_coal, SHAPLEY_ROWS[1]))}</p>
  {fig(F.coalition_dots(sh_coal, SHAPLEY_ROWS[1]))}
  <p>The same game read one channel at a time: what switching a channel off from the full model removes, what
  it adds on its own, and its Shapley value (which need not lie between the two).</p>
  {fig(F.ablation_dots(ab_band, sh_band, SHAPLEY_ROWS[1]), e(S.ablation_reading(ab_band, SHAPLEY_ROWS[1])))}
  <p class='source'>{e(pv['ablation_v1'].line())}; same seeds and networks as the Shapley run, every
  combination checked against it.</p>
  <p class='caveat'><b>Label.</b> The stress-corner magnitudes rest on fire-sale and run parameters without a
  source yet (gap register G64, G65). The ρ_A interval in the corner spans CHF {ai_ci['ci_lo'] / 1000:,.1f} to
  {ai_ci['ci_hi'] / 1000:,.1f} bn over networks{" and covers zero on every network" if ai_all else ""}.</p>
  <p class='source'>{e(pv['shapley_v1'].line())}. Band = range over reconstructed interbank networks; intervals
  are 95% percentile bootstrap over seeds.</p>
</div></section>

<section>{head('policies')}<div class='col'>
  <p>Two policies a supervisor could set against a shared model: an <b>adoption cap</b> (no provider may score
  more than a share c of the sample banks' assets; adoption stops at the first bank that would breach it) and a
  <b>fallback</b> (every adopter keeps a share s of each book on its own in-house model). Each level is run
  against no policy on the same seeds and networks.</p>
  <p class='caveat'><b>Scope.</b> Exploratory, never a P3 decision. These rows have no P2 region: private
  adoption already matches the planner, so the run measures what each policy costs where there is no wedge.
  Policy levels are unsourced sweeps (gap register G164).</p>
  <p>The cap moves banks along the planner's curve: the largest sample bank holds {top_share:.1%} of sample
  assets, so the {e(S.policy_label(po_zero).lower())} admits no bank and equals no adoption. Its cost in the stress corner,
  {po_check[0]} over networks, can be set beside the planner's own gap between no and full adoption,
  {po_check[1]} (first equilibrium run, other seeds). The fallback was not on the planner's search path and is measured here.</p>
  {''.join(fig(F.policy_dots(po_band, r), e(S.row_title(r) + ': ' + S.policy_reading(po_band, po_sum, r)))
            for r in SHAPLEY_ROWS)}
  <p class='source'>{e(pv['policies_v1'].line())}. Band = range over reconstructed interbank networks; intervals
  are 95% paired percentile bootstrap over seeds.</p>
</div></section>

<section>{head('reproducibility')}<div class='col'>
  <p>Every number on this page comes from code with a manifest (git commit, config hash, seeds, data hashes).
  Decisions are written down before results, and pilot seeds are never reused in a confirmatory run.</p>
  <dl class='facts'>
    <div><dt>Swiss banks modelled</dt><dd>{facts['banks']}</dd></div>
    <div><dt>Data cells passing the PDF page check</dt><dd>{facts['checked_pass']}</dd></div>
    <div><dt>Decision records (ADRs)</dt><dd>{facts['adrs']}</dd></div>
    <div><dt>Test functions</dt><dd>{facts['test_functions']}</dd></div>
    <div><dt>Result runs with manifests</dt><dd>{facts['result_runs']}</dd></div>
    <div><dt>Gap-register entries, closed</dt><dd>{facts['gaps_total']}, {facts['gaps_closed']}</dd></div>
  </dl>
  <p><b>Planned, not built yet:</b> policies in rows with a P2 region, if the engine has one; a capital add-on run, 2023 counterfactual, a Decision Passport screen
  (schema, validator and FINMA field map are built: <code>docs/passport_finma_mapping.md</code>), teaching simulator. Open thesis-sized questions: <code>docs/research/OPEN_QUESTIONS.md</code>.</p>
  <pre>make setup &amp;&amp; make check   # environment + full test suite
make demo                  # interactive dashboard
make showcase              # this page
make showcase-pdf          # this page as PDF</pre>
</div></section>
</main>
<footer><div class='wrap'>Generated by <code>python -m financeos.showcase export</code> at git <code>{e(git)}</code>
(code tree <code>src/financeos@{e(_code_tree())}</code>) on {time.strftime('%Y-%m-%d')}. Research prototype on
public data; not affiliated with or endorsed by any university or authority. Code Apache-2.0, text CC-BY-4.0,
fonts SIL OFL 1.1.</div></footer>
"""
    doc = f"""<!DOCTYPE html>
<html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>
<title>FinanceOS — shared credit models and systemic risk (research prototype)</title>
<style>{theme.font_face_css()}
{theme.css_variables()}
{mechanism.CSS}
{CSS}</style><script>{get_plotlyjs()}</script></head><body>{body}<script>{PRINT_JS}</script></body></html>"""
    manifest = {
        "generator": "financeos.showcase.export", "git": git, "seeds": {"start": L.SEED_START, "count": seeds},
        "live_scenario": asdict(base), "severities": list(SEVERITIES), "theory_panels": list(THEORY_PANELS),
        "code_tree": _code_tree(), "sources": {f: _sha(S.RESULTS / f) for f in SOURCE_FILES},
        "inputs": input_hashes(), "facts": facts, "wall_seconds": round(time.time() - t0, 1),
    }
    return doc, manifest


# Printing: charts are redrawn at a smaller height (Plotly fixes heights in px, CSS cannot shrink them).
PRINT_JS = """
(function(){
  var done=false;
  function shrink(){ if(done) return; done=true;
    document.querySelectorAll('.js-plotly-plot').forEach(function(d){
      var h=(d.layout&&d.layout.height)||d.offsetHeight, n=Math.round(h*0.72); d.dataset.h=h;
      d.style.height=d.parentNode.style.height=n+'px'; Plotly.relayout(d,{height:n}); }); }
  function grow(){ if(!done) return; done=false;
    document.querySelectorAll('.js-plotly-plot').forEach(function(d){
      d.style.height=d.parentNode.style.height=d.dataset.h+'px'; Plotly.relayout(d,{height:+d.dataset.h}); }); }
  window.addEventListener('beforeprint',shrink); window.addEventListener('afterprint',grow);
  if(location.search.indexOf('print')>=0){ shrink(); }
  if(document.fonts){ document.fonts.ready.then(function(){
    // redraw once the embedded fonts are in: text is re-measured, so labels and legends are not clipped
    document.querySelectorAll('.js-plotly-plot').forEach(function(d){
      var data=d.data, layout=d.layout, ctx=d._context; Plotly.purge(d); Plotly.newPlot(d, data, layout, ctx); }); }); }
})();
"""

CSS = """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;font-family:var(--sans);font-size:17px;line-height:1.6;color:var(--ink);background:var(--paper);
  font-variant-numeric:lining-nums tabular-nums}
a{color:var(--accent);text-underline-offset:2px}
a:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:2px}
.wrap{max-width:1180px;margin:0 auto;padding:0 32px}
h1,h2{font-family:var(--serif);font-weight:600;letter-spacing:-.01em;color:var(--ink)}
h1{font-size:clamp(2rem,1.2rem + 2.6vw,3.15rem);line-height:1.12;max-width:26ch;margin:0 0 22px}
.nw{white-space:nowrap}
h2{font-size:1.75rem;line-height:1.2;margin:0}
h3{font-size:1.15rem;line-height:1.35;margin:36px 0 8px}
p{margin:0 0 16px}
code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.85em}
code{background:var(--ground);padding:1px 5px;border-radius:3px}
pre{background:var(--ground);border:1px solid var(--line);border-radius:6px;padding:14px 16px;overflow:auto;line-height:1.5}

.masthead{border-bottom:1px solid var(--line)}
.masthead .wrap{display:flex;justify-content:space-between;align-items:baseline;gap:16px;flex-wrap:wrap;padding-top:14px;padding-bottom:14px}
.mark{font-family:var(--serif);font-weight:700;font-size:1.15rem}.mark span{font-weight:400;color:var(--ink2)}
.status{font-size:.9rem;color:var(--caution)}

.hero{padding:56px 0 8px}
.lede{font-size:1.2rem;line-height:1.55;color:var(--ink2);max-width:64ch}

main{padding-bottom:40px}
.evidence{border-top:1px solid var(--line);margin-top:40px;padding:40px 0 8px}
.evidence h2{font-size:1.35rem;margin-bottom:18px}
.findings{display:grid;grid-template-columns:1fr 1fr;gap:4px 48px;max-width:1000px}
.findings p{border-top:2px solid var(--ink);padding-top:12px}
.caveat{background:var(--caution-bg);border-left:3px solid var(--caution);padding:10px 14px;font-size:.95rem;
  color:var(--ink);border-radius:0 4px 4px 0;max-width:80ch}
.caveat b{color:var(--caution)}
.contents ol{columns:2;column-gap:48px;padding-left:1.4em;margin:28px 0 0;max-width:760px;color:var(--ink2)}
.contents li{break-inside:avoid;padding:2px 0}

section{display:grid;grid-template-columns:260px minmax(0,1fr);gap:48px;padding:52px 0 12px;border-top:1px solid var(--line)}
section.evidence{display:block}
.rail{position:sticky;top:20px;align-self:start}
.rail .no{display:block;font-family:var(--serif);font-size:2.6rem;line-height:1;color:var(--accent);margin-bottom:10px}
.col{min-width:0}
.col>p,.col>h3{max-width:72ch}
.fig{margin:22px 0 26px;padding-top:14px;border-top:1px solid var(--line)}
.fig figcaption{font-size:.92rem;color:var(--ink2);margin-top:6px;max-width:72ch}
.ct{font-family:var(--sans);font-size:1.02rem;font-weight:600;margin:0 0 2px;line-height:1.35}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:0 28px}
@media (max-width:980px){.grid2{grid-template-columns:1fr}}
.source{font-size:.88rem;color:var(--ink2)}
.stats,.facts{display:grid;grid-template-columns:repeat(4,1fr);gap:16px 28px;margin:22px 0 8px}
.facts{grid-template-columns:repeat(3,1fr)}
.stats div,.facts div{border-top:2px solid var(--ink);padding-top:8px}
.stats dt,.facts dt{font-size:.88rem;color:var(--ink2);line-height:1.35}
.stats dd,.facts dd{margin:4px 0 0;font-family:var(--serif);font-size:1.6rem;font-weight:600;line-height:1.15}
footer{border-top:1px solid var(--line);padding:24px 0 48px;font-size:.88rem;color:var(--ink2)}

@media (max-width:980px){
  section{grid-template-columns:1fr;gap:12px}
  .rail{position:static;display:flex;align-items:baseline;gap:14px}
  .rail .no{font-size:1.75rem;margin:0}
  .stats{grid-template-columns:1fr 1fr}
}
@media (max-width:640px){
  .wrap{padding:0 18px}
  body{font-size:16px}
  .hero{padding-top:32px}
  .findings,.grid2{grid-template-columns:1fr}
  .contents ol{columns:1}
  .facts{grid-template-columns:1fr 1fr}
  .fig{overflow-x:auto;-webkit-overflow-scrolling:touch}
  .fig>div{min-width:560px}  /* dense charts keep their size and scroll sideways inside the figure */
}
@media print{
  @page{size:A4;margin:12mm}
  body{font-size:10.5pt}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .wrap{padding:0;max-width:none}
  .hero{padding:12px 0 0}.mechanism{margin:18px 0 0}
  .mechanism li{animation:none}
  section{grid-template-columns:1fr;gap:6px;padding:16px 0 4px;break-inside:auto}
  .rail{position:static;display:flex;align-items:baseline;gap:12px}.rail .no{font-size:1.5rem;margin:0}
  h2,h3,.ct,.rail{break-after:avoid}
  .fig,.stats,.facts,.findings p,pre,.caveat,.mechanism li{break-inside:avoid}
  .grid2{grid-template-columns:1fr}
  p,li{orphans:3;widows:3}
  .contents,.status{display:none}
  .modebar-container{display:none!important}
  footer{break-before:avoid;break-inside:avoid;padding:6px 0 0;font-size:8pt}
}
"""



CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
)
PRINT_WIDTH_PX = 760  # A4 at 96 dpi minus 12 mm margins: charts are laid out at the printed width


def find_chrome() -> str | None:
    import os
    import shutil

    env = os.environ.get("CHROME")
    for c in ((env,) if env else ()) + CHROME_CANDIDATES:
        path = c if Path(c).is_file() else shutil.which(c)
        if path:
            return str(path)
    return None


def write_pdf(html_path: Path, pdf_path: Path, chrome: str | None = None) -> Path:
    """Print the static page to PDF with headless Chrome (charts laid out at the printed width)."""
    exe = chrome or find_chrome()
    if exe is None:
        raise RuntimeError("Chrome / Chromium not found; set CHROME=/path/to/chrome")
    cmd = [exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--hide-scrollbars",
           f"--window-size={PRINT_WIDTH_PX},1100", "--virtual-time-budget=20000",
           f"--print-to-pdf={pdf_path.resolve()}", html_path.resolve().as_uri() + "?print=1"]
    subprocess.run(cmd, check=True, capture_output=True, timeout=180)
    if not pdf_path.exists() or pdf_path.stat().st_size < 10_000:
        raise RuntimeError(f"PDF not written: {pdf_path}")
    return pdf_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m financeos.showcase")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export", help="write the static HTML showcase and its manifest")
    ex.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ex.add_argument("--seeds", type=int, default=50)
    pdf = sub.add_parser("pdf", help="print the static page to PDF with headless Chrome")
    pdf.add_argument("--html", type=Path, default=DEFAULT_OUT)
    pdf.add_argument("--out", type=Path, default=DEFAULT_OUT.with_name("FinanceOS_demo.pdf"))
    args = ap.parse_args(argv)
    if args.cmd == "pdf":
        out = write_pdf(args.html, args.out)
        print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")
        return 0
    doc, manifest = build(args.seeds)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(doc, encoding="utf-8")
    (args.out.parent / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB) in {manifest['wall_seconds']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
