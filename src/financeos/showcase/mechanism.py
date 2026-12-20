"""The mechanism drawn in five stages (ADR-0093): shared by the static page and the dashboard.

Shapes only: no number is drawn. Colours come from the CSS custom properties of `theme.css_variables()`.
"""

# ruff: noqa: E501
from __future__ import annotations

_STAGES = (
    ("A shared model", "smaller error σ, common error ρ",
     "<circle cx='60' cy='14' r='9' class='a'/>"
     + "".join(f"<line x1='60' y1='23' x2='{x}' y2='56' class='l'/><rect x='{x - 8}' y='56' width='16' height='16' rx='2' class='b'/>"
               for x in (18, 46, 74, 102))),
    ("The same borrowers <span class='nw'>mis-scored</span>", "every adopter errs on the same names",
     "".join(f"<circle cx='{14 + 18 * i}' cy='{16 + 22 * j}' r='5' class='{'h' if (i, j) in ((2, 1), (3, 1), (3, 2)) else 'd'}'/>"
             for i in range(6) for j in range(3))),
    ("Losses arrive together", "credit losses hit adopters at once",
     "".join(f"<rect x='{10 + 27 * k}' y='12' width='18' height='60' rx='2' class='d'/>"
             f"<rect x='{10 + 27 * k}' y='12' width='18' height='{22 + (k % 2) * 4}' rx='2' class='h'/>" for k in range(4))),
    ("Amplified through the system", "clearing, fire sales, runs, house prices",
     "".join(f"<line x1='{a}' y1='{b}' x2='{c}' y2='{d}' class='l'/>" for a, b, c, d in
             ((20, 20, 60, 44), (60, 44, 100, 18), (60, 44, 34, 68), (60, 44, 92, 66), (20, 20, 34, 68), (100, 18, 92, 66)))
     + "".join(f"<circle cx='{x}' cy='{y}' r='8' class='{c}'/>" for x, y, c in
               ((20, 20, 'b'), (100, 18, 'b'), (60, 44, 'h'), (34, 68, 'b'), (92, 66, 'h')))),
    ("Systemic loss", "convex in the shock once capital breaks",
     "<line x1='10' y1='72' x2='112' y2='72' class='l'/><line x1='10' y1='72' x2='10' y2='6' class='l'/>"
     "<path d='M12 70 C 50 69, 70 62, 84 46 S 104 12, 110 8' class='c'/>"),
)
SVG = (
    "<figure class='mechanism' aria-label='The mechanism in five stages'><ol>"
    + "".join(
        f"<li style='--i:{i}'><svg viewBox='0 0 120 80' role='img' aria-hidden='true'>{svg}</svg>"
        f"<b>{title}</b><span>{sub}</span></li>"
        for i, (title, sub, svg) in enumerate(_STAGES)
    )
    + "</ol></figure>"
)

CSS = """
.mechanism{margin:40px 0 8px}
.mechanism ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(5,1fr);gap:0}
.mechanism li{position:relative;padding:0 18px 0 0;display:flex;flex-direction:column;gap:4px}
.mechanism li+li{padding-left:22px}
.mechanism li+li::before{content:'';position:absolute;left:-2px;top:44px;width:14px;height:14px;
  border-top:2px solid var(--ink2);border-right:2px solid var(--ink2);transform:rotate(45deg) translateY(-7px)}
.mechanism svg{width:100%;max-width:150px;height:auto;margin-bottom:10px;overflow:visible}
.mechanism b{font-size:1rem;line-height:1.3}
.mechanism li>span{font-size:.92rem;color:var(--ink2);line-height:1.4}
.mechanism .nw{white-space:nowrap}
.mechanism .a{fill:var(--accent)}
.mechanism .b{fill:#fff;stroke:var(--ink);stroke-width:2}
.mechanism .d{fill:var(--line)}
.mechanism .h{fill:var(--orange)}
.mechanism .l{stroke:var(--ink2);stroke-width:1.5}
.mechanism .c{fill:none;stroke:var(--orange);stroke-width:3;stroke-linecap:round}
@media (prefers-reduced-motion:no-preference){
  .mechanism li{animation:reveal .5s ease-out both;animation-delay:calc(var(--i) * .14s + .15s)}
  @keyframes reveal{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
}

@media (max-width:980px){
  .mechanism ol{grid-template-columns:1fr;gap:14px}
  .mechanism li,.mechanism li+li{display:grid;grid-template-columns:96px 1fr;grid-template-rows:auto 1fr;column-gap:16px;padding:0}
  .mechanism li+li::before{display:none}
  .mechanism svg{grid-row:1 / span 2;margin:0}
}
@media print{.mechanism li{animation:none}}
"""
