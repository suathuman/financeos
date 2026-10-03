# ADR-0009 Positioning after reading the closest related work
Date: 2026-10-03. Status: ACCEPTED (Claude, under delegation). Closes G38.

What we found (full PDF of Sahoo & Sahoo 2026 read; Wagner 2010/2011 and Ibragimov et al. 2011
verified via Crossref):
- Sahoo & Sahoo use the same error decomposition (e_i = sqrt(rho) eta + sqrt(1-rho) nu_i), argue that
  private choice minimises error variance only while social loss also depends on rho*sigma^2, give a
  threshold (rho1/rho0 > sigma0^2/sigma1^2), an interior social optimum vs a private corner, and
  recommend a fallback-capacity requirement and reference-portfolio supervision (against capital add-ons).
- The general result "private optimisation + convex failure cost -> too much homogeneity" is older
  (Wagner 2010, 2011; Ibragimov, Jaffee & Walden 2011).
- Their outcome is aggregate credit-supply volatility. They state explicitly that their social loss
  counts only the volatility cost of correlation, not the stabilising effect of fewer defaults, and that
  whether the net effect is stabilising "is an empirical question that this framework poses but does
  not answer". No balance sheets, failures, interbank clearing, fire sales, or calibration.

Decision.
1. P2 is NOT presented as a new theoretical insight. The theory note credits Wagner, Ibragimov et al.,
   Kleinberg & Raghavan and Sahoo & Sahoo for the externality logic.
2. Our contribution is stated as answering the open quantitative question: does the private-vs-social
   wedge survive once (a) the accuracy benefit is counted in realised default losses, and (b) losses
   pass through balance sheets, interbank clearing, fire sales and housing feedback, calibrated to the
   Swiss system? And how large is EXT in CHF with network uncertainty bands? A null or boundary result
   is a valid answer.
3. P3 explicitly tests their policy claim: fallback capacity vs adoption cap vs concentration capital
   add-on, with accuracy and credit-supply costs.
4. Bommasani et al. (2022) and Sahoo & Sahoo both say provider concentration does not imply decision
   convergence. Consequence for ADR-0003/RQ1: provider-share indices (PC, DC) are never mapped to rho
   as if they measured it; rho intervals from provider evidence must include values near 0.
5. The contribution sentence in docs/10 is replaced (below). Hard Rule 4 still applies.

New contribution sentence (verbatim until results exist):
"Building on the diversity-diversification literature (Wagner, 2010, 2011; Ibragimov, Jaffee and
Walden, 2011), algorithmic monoculture (Kleinberg and Raghavan, 2021) and recent work that states the
correlation-versus-accuracy threshold for credit supply (Sahoo and Sahoo, 2026), we ask whether the
private-social wedge survives when the accuracy benefit is counted in realised default losses and losses
propagate through bank balance sheets and interbank contagion (Eisenberg and Noe, 2001; Battiston et
al., 2012), calibrated to public Swiss data, and we quantify it with network-uncertainty bands."
