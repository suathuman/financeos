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
from financeos.showcase import sources as S
from financeos.showcase import theory_lab as T

DEFAULT_OUT = S.ROOT / "docs" / "showcase" / "index.html"
SEVERITIES = (0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
# Panels of the theory note figure (ADR-0015: gamma x m, every other key at the scan base, phi 0.5) plus gamma 1
# for Prop. 1; fixed before looking at the panels' P2 counts in this page.
THEORY_PANELS = ((1.0, 500, 0.5), (2.0, 500, 0.5), (3.0, 500, 0.5), (3.0, 8000, 0.5))
SOURCE_FILES = ("pd_pilot_v3/q1_gap_main.csv", "pd_pilot_v3/qc_containment.csv", "r2a_v1/rows.csv",
                "pilot_v1/figures/main_Lsys_vs_rho_gain0.1.csv")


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

    def theory_block() -> str:
        out = []
        for g, m, phi, p in panels:
            out.append(f"<div class='card'>{_div(F.theory_heatmap(p, f'γ {g:g} · m {m:,} · φ {phi:g}', zmax, compact=True))}"
                       f"<p class='small'>P2 cells: <b>{int(p['in_p2'].sum())} of {len(p)}</b> · largest EXT "
                       f"{p['ext'].max():.4f}</p></div>")
        return "\n".join(out)

    pv = {r: S.provenance(r) for r in ("pd_pilot_v3", "r2a_v1", "pilot_v1")}
    git = _git()
    cells = S.verified_cells()
    body = f"""
<header class='hero'>
  <div class='wrap'>
    <p class='eyebrow'>FinanceOS · working title · research prototype</p>
    <h1>When do banks' shared credit models make a banking system fragile — and how much of that risk do
    capital rules contain?</h1>
    <p class='lede'>A reproducible, public-data model of the Swiss banking system: {facts['banks']} banks with
    page-referenced disclosures, an observed map of who builds their rating models, a solved theory model and a
    systemic engine with interbank clearing, fire sales, deposit runs, house prices and the Swiss capital floors.</p>
    <div class='kpis'>
      <div><b>{facts['banks']}</b><span>Swiss banks modelled</span></div>
      <div><b>{facts['checked_pass']}</b><span>data cells passing the PDF page check</span></div>
      <div><b>{facts['adrs']}</b><span>decision records (ADRs)</span></div>
      <div><b>{facts['test_functions']}</b><span>test functions</span></div>
      <div><b>{facts['result_runs']}</b><span>result runs with manifests</span></div>
    </div>
  </div>
</header>
<main class='wrap'>
<section>
  <h2>1 · The mechanism</h2>
  <div class='flow'><span>Shared model<br><b>σ ↓ · ρ ↑</b></span><b class='st'><i>→</i><span>Same borrowers<br>mis-scored</span></b>
  <b class='st'><i>→</i><span>Simultaneous<br>credit losses</span></b><b class='st'><i>→</i><span>Clearing · fire sales<br>runs · house prices</span></b>
  <b class='st'><i>→</i><span class='hot'>Systemic<br>loss</span></b></div>
  <p>A shared credit model is <b>more accurate</b> for each bank (smaller scoring error σ) but its errors are
  <b>common</b> to all its users (correlation ρ). Each bank's choice is privately rational; the system can still
  become more fragile, because banks misjudge the <i>same</i> borrowers at the <i>same</i> time. The Swiss sectoral
  and output floors act as a brake on the capital side.</p>
  <h3>What the evidence shows so far</h3>
  <ul class='findings'>
    <li><b>Model sharing is observable.</b> {n_rsn} of {len(sharing)} sample banks state the same external
    rating-model provider in their public reports.</li>
    <li><b>No excess loss comovement detected yet.</b> 2016–2024: Δ = {main['delta']:.3f}, p = {main['p_one_sided']:.2f}
    (a low-loss decade; limited power).</li>
    <li><b>The fragile region exists in theory but is narrow:</b> small accuracy gains, high error correlation,
    convex failure costs, small borrower pools.</li>
    <li><b>Swiss floors contain most of a hidden capital gap in the base scenario</b>
    ({lo['main']:.0f}–{hi['main']:.0f}% removed) and <b>far less in the stress corner</b>
    ({lo['stress_corner']:.0f}–{hi['stress_corner']:.0f}%) (θ 0.2, full adoption).</li>
  </ul>
  <p class='caveat'>All results are exploratory pilots, not confirmatory tests. ρ and θ are latent mechanism
  parameters, never measurements of Swiss banks. Nothing here is a forecast about a real bank; banks appear only
  under anonymous labels.</p>
</section>

<section>
  <h2>2 · Data layer: 30 Swiss banks from public reports</h2>
  <p>Annual reports and Pillar 3 disclosures at 31.12.2025. Every value carries document, PDF page and the verbatim
  cell text, re-checked by script ({cells.get('pass', 0)} automatic passes, {cells.get('pass-manual', 0)} manual,
  {cells.get('structural-zero', 0)} structural zeros).</p>
  <div class='card'>{_div(F.banks_scatter(banks))}</div>
  <div class='card'>{_div(F.sharing_bar(sharing))}</div>
  <p class='small'>{e(S.ai_mentions(sharing))} Sharing a model is a fact about disclosure, not a finding about
  risk.</p>
</section>

<section>
  <h2>3 · Theory: the two-bank adoption game</h2>
  <p>Two banks choose an in-house or a shared, more accurate model; the game and the planner problem are solved
  exactly on {n_cells} parameter cells. <b>EXT</b> = welfare loss of the private equilibrium versus the planner.
  <b>P2</b> (orange squares) = full adoption is an equilibrium <i>and</i> systemically dominated. From left:
  linear failure costs (γ 1) give no P2 cell (Prop. 1); convex costs (γ 2, 3) open a narrow corner; a large pool
  (m 8,000) closes it again (Prop. 3). Panels as in the theory note figure, other parameters at the scan base.</p>
  <div class='grid4'>{theory_block()}</div>
</section>

<section>
  <h2>4 · The systemic engine, live</h2>
  <p class='caveat'>{e(L.LABEL)} {e(L.setting_label())} Combined shock at severity {base.severity:g}
  ({e(sev_label)}), α {base.alpha:g},
  ρ_A {base.rho_A:g}, θ {base.theta:g}, {seeds} seeds from {L.SEED_START}. Aggregate outcomes only.</p>
  <div class='kpis dark'>
    <div><b>CHF {summ['mean_L_sys'] / 1000:,.1f} bn</b><span>mean systemic loss</span></div>
    <div><b>CHF {summ['p95_L_sys'] / 1000:,.1f} bn</b><span>95th percentile</span></div>
    <div><b>{summ['mean_failed']:.1f}</b><span>failed banks (mean, of 30)</span></div>
    <div><b>{summ['amplification']:.2f}×</b><span>amplification over direct credit loss</span></div>
  </div>
  <div class='grid2'><div class='card'>{_div(F.worlds_dots(worlds))}</div>
  <div class='card'>{_div(F.loss_components(runs))}</div></div>
  <h3>The research question: does adoption make the system more fragile?</h3>
  <div class='card'>{_div(F.adoption_effect(effect, sev_label))}</div>
  <p>{e(L.effect_reading(effect))}</p>
  <div class='grid2'><div class='card'>{_div(F.severity_lines(curve, 'mean_L_sys', 'Mean L_sys, CHF bn',
                                                                'Systemic loss vs severity', sev_label, 1000))}</div>
  <div class='card'>{_div(F.severity_lines(curve, 'mean_failed', 'Failed banks (of 30)', 'Failures vs severity',
                                           sev_label))}</div>
  </div>
  <p>Losses are amplified once capital is breached, and failures jump within a narrow band of shock severity.</p>
</section>

<section>
  <h2>5 · Results: hidden capital and the Swiss floors</h2>
  <p>When rating models misstate default probabilities (model-level error θ), the capital banks report can fall
  short of what the true risk requires. The engine measures that unheld requirement with and without the Swiss
  sectoral and output floors, and how it changes as banks move to one shared model.</p>
  <div class='card'>{_div(F.pd_gap_lines(gap, 0.2, 1))}</div>
  <p>{e(S.pd_gap_reading(gap, 0.2, 1))}</p>
  <div class='card'>{_div(F.containment_bars(cont, 0.2, 1.0))}</div>
  <p class='caveat'>{e(S.report_caveat('pd_pilot_v3').replace('**', ''))}</p>
  <p class='small'>{e(pv['pd_pilot_v3'].line())}. Band = range over {n_networks} reconstructed interbank networks with extreme
  bootstrap CI bounds.</p>
</section>

<section>
  <h2>6 · Results: do shared-model banks' losses co-move?</h2>
  <p>Banks stating the same rating-model provider form the shared-model group. If shared errors matter, their
  credit-loss rates should co-move more than other banks', after year effects and regional unemployment. The test
  design was fixed before the data were analysed.</p>
  <div class='card'>{_div(F.r2a_forest(rows))}</div>
  <p class='small'>{e(pv['r2a_v1'].line())}. A null at this power is not evidence of no effect.</p>
</section>

<section>
  <h2>7 · Results: engine pilot</h2>
  <div class='card'>{_div(F.pilot_lines(curves, 'combined', 0.2))}</div>
  <p class='caveat'>Label: {e('; '.join(S.run_caveats('pilot_v1')[:1]))} — the combined shock of this run
  includes a funding shock without a source (later runs use a sourced value; <code>docs/results/pilot_v1/CAVEATS.md</code>).</p>
  <p>Across every adoption share and error correlation the mean systemic loss varies by only
  {pilot_spread:.2f}% (note the narrow axis): the pilot report finds no bank failing from credit losses at the base
  calibration, so the engine has no convexity for correlated errors to act on. The severity sweep above shows where it does.</p>
  <p class='small'>{e(pv['pilot_v1'].line())}. Band = range over reconstructed interbank networks.</p>
</section>

<section>
  <h2>8 · Reproducibility and what comes next</h2>
  <ul class='findings'>
    <li><b>Every number comes from code</b> with a manifest (git commit, config hash, seeds, data hashes).</li>
    <li><b>Decisions before results:</b> {facts['adrs']} decision records; pilot seeds never reused in a
    confirmatory run.</li>
    <li><b>Known unknowns tracked:</b> {facts['gaps_total']} gap-register entries, {facts['gaps_closed']} closed.</li>
    <li><b>Planned, not built yet:</b> Shapley attribution by channel, policy frontier, 2023 counterfactual, AI
    Decision Passport, teaching simulator. Open thesis-sized questions: <code>docs/research/OPEN_QUESTIONS.md</code>.
    </li>
  </ul>
  <pre>make setup &amp;&amp; make check   # environment + full test suite
make demo                  # interactive dashboard
make showcase              # this page</pre>
</section>
</main>
<footer class='wrap small'>Generated by <code>python -m financeos.showcase export</code> at git <code>{e(git)}</code> (code tree
<code>src/financeos@{e(_code_tree())}</code>)
· {time.strftime('%Y-%m-%d')} · Research prototype on public data; not affiliated with or endorsed by any university or
authority. Code Apache-2.0, text CC-BY-4.0.</footer>
"""
    doc = f"""<!DOCTYPE html>
<html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>
<title>FinanceOS — shared credit models and systemic risk (research prototype)</title>
<style>{CSS}</style><script>{get_plotlyjs()}</script></head><body>{body}<script>{PRINT_JS}</script></body></html>"""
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
})();
"""

CSS = """
:root{--ink:#191919;--ink2:#555;--blue:#257de0;--orange:#f47230;--bg:#fafaf8;--line:#e6e6e6}
*{box-sizing:border-box}body{margin:0;font-family:Inter,-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;
color:var(--ink);background:var(--bg);line-height:1.6;font-size:16px}
.wrap{max-width:1180px;margin:0 auto;padding:0 28px}
.hero{background:linear-gradient(135deg,#0f2747 0%,#174f91 60%,#257de0 100%);color:#fff;padding:64px 0 48px}
.hero h1{font-size:2.3rem;line-height:1.2;margin:.3rem 0 1rem;max-width:960px;font-weight:700;letter-spacing:-.01em}
.eyebrow{text-transform:uppercase;letter-spacing:.12em;font-size:.78rem;opacity:.8;margin:0}
.lede{font-size:1.1rem;max-width:880px;opacity:.92}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin-top:28px}
.kpis div{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.22);border-radius:12px;padding:14px 16px}
.kpis b{display:block;font-size:1.7rem;line-height:1.2}.kpis span{font-size:.85rem;opacity:.85}
.kpis.dark{margin-bottom:16px}.kpis.dark div{background:#fff;border:1px solid var(--line)}.kpis.dark span{color:var(--ink2);opacity:1}
section{padding:40px 0 16px;border-bottom:1px solid var(--line)}
h2{font-size:1.55rem;margin:0 0 .6rem;letter-spacing:-.01em}h3{margin:1.4rem 0 .4rem}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:10px 12px;margin:16px 0;
box-shadow:0 1px 2px rgba(0,0,0,.03)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.grid4{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
.grid2 .card,.grid3 .card,.grid4 .card{margin:0}
@media(max-width:900px){.grid2,.grid3,.grid4{grid-template-columns:1fr}.hero h1{font-size:1.7rem}}
.flow{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:14px 0 18px}
.flow span{border:1.5px solid var(--blue);background:#eef4fc;border-radius:10px;padding:8px 12px;font-size:.88rem;
text-align:center;line-height:1.3}.flow span.hot{border-color:var(--orange);background:#fde7dc}
.flow i{font-style:normal;color:var(--ink2);font-size:1.2rem}
.flow .st{display:inline-flex;align-items:center;gap:8px;font-weight:normal;white-space:nowrap}
.findings li{margin:.35rem 0}.small{color:var(--ink2);font-size:.85rem}
.caveat{border-left:3px solid #f2a600;background:#fffaf0;padding:10px 14px;color:#444;font-size:.9rem;border-radius:0 8px 8px 0}
pre{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px;font-size:.85rem;overflow:auto}
code{background:#f0f0ee;padding:1px 5px;border-radius:4px;font-size:.88em}
footer{padding:28px 28px 60px}
@media print{
  @page{size:A4;margin:12mm}
  body{background:#fff;font-size:11pt}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .hero{padding:28px 0 22px}.hero h1{font-size:20pt}
  section{padding:18px 0 8px;break-inside:auto}
  h2,h3,.ct{break-after:avoid}
  .card,.kpis div,.flow,pre,.caveat{break-inside:avoid}
  .card{box-shadow:none}
  .grid2,.grid3,.grid4{grid-template-columns:1fr}
  p,li{orphans:3;widows:3}
  footer{break-before:avoid;break-inside:avoid;padding:6px 0 0;font-size:8pt}
  section{padding:12px 0 4px}
  section>p{break-inside:avoid}
  .kpis b{font-size:1.25rem;white-space:nowrap}
  h2+p,h2+.lede,.ct{break-after:avoid}
  .modebar-container{display:none!important}
}
.ct{margin:6px 4px 0;font-size:1rem;font-weight:600;color:var(--ink);line-height:1.35}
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
