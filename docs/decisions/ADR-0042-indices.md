# ADR-0042 Indices PC, DC, MC, ASCM, ABRI: operational definitions
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` section 8.2 (added). Code: `financeos.metrics.indices`. Related: ADR-0003 (rho
latent), ADR-0007 (neutralities), ADR-0009 pt 4 (provider share is not rho), ADR-0033 (adoption, providers, rest
nodes), ADR-0035 (AI-signal channel), ADR-0041 (aggregation).

## Context
Spec 8 gives one line per index: PC = HHI of provider shares (asset-weighted); DC = data-source concentration;
MC = mean pairwise correlation of decisions on a common synthetic applicant set; ASCM = weighted composite,
weights a sensitivity dimension, components always shown; ABRI = asset share of banks reacting within window w to
a common signal x reaction speed. Open: which banks and weights, what an in-house bank is in an HHI of
"providers", where DC's input comes from, which decisions and which applicants MC uses, the window and the speed
of ABRI. None of these has a source; every choice below adds no economic parameter or adds it as a required
argument.

## Decision
1. **Population and weights.** Sample banks only, weighted by t = 0 book total assets (as F_a). Rest-of-system
   nodes are aggregates of many banks without a technology decision (ADR-0033 pt 3); counting one as a single
   source would overstate concentration, counting it as atomistic would add an unobserved assumption about its
   constituents [ASSUMPTION, G104 row].
2. **PC.** HHI over model sources: each provider g (its adopters together) and each in-house bank (its own
   model) is a source; PC = sum of squared asset shares. So PC = 1 with one provider for all, and at alpha = 0
   it is the size HHI of the sample. Treating the in-house banks as one "source" would call independent models
   concentrated, the opposite of their meaning. Components returned: provider shares (by provider index, no
   vendor name exists in the engine), in-house share, adopter share, number of sources. PC is structural: it is
   not subject to the ADR-0007 neutralities and moves with alpha when the technologies coincide; this is the
   point of ADR-0009 pt 4 and is shown in a test (PC changes, MC and L_sys do not).
3. **DC.** Same HHI form over data sources d with bank weights w_id >= 0, rows summing to 1 (a bank may use
   several sources). The engine has no data-source assignment: spec 2's `overlap_data` is a term of the RQ1
   mapping, not an engine input. DC is therefore a function of an explicit assignment (RQ1 / Passport) and is
   undefined for engine cells (G101). No assignment is invented.
4. **MC.** Decisions = approve / reject by the rank rule of spec 2.1. A common synthetic applicant set is drawn
   once from a caller-given seed: x_j ~ N(0, 1), z_j = +/-1 (probability 1/2), U_ij ~ N(0, 1) for every node,
   then C_gj ~ N(0, 1) for every provider (C last, so the provider count does not shift U; as ADR-0035 pt 8).
   Bank i's estimate xhat_ij = x_j + sigma_i (sqrt(theta) b_is z_j + sqrt(1 - theta) (sqrt(rho_i) C_{g(i)j} +
   sqrt(1 - rho_i) U_ij)) with its technology and its realized model draw b_is of the run (so MC is a run-level
   value and varies with the seed through b); it approves xhat_ij <= tau_is with the large-pool cut-off of 2.1
   (`credit.decisions.rank_cutoff`, approval share a_s), so the decisions are the engine's rule, not a new one.
   MC = mean over pairs of sample banks of the Pearson correlation of the 0/1 decision vectors (the phi
   coefficient), unweighted ("mean pairwise", spec 8), per segment. One formula for every bank (H = rho 0) keeps
   the ADR-0007 neutralities exact (tested). At theta = 0 MC equals the closed form (Phi2(tau_i, tau_k; r) - a^2)
   / (a (1 - a)) with r the estimates' correlation within Monte Carlo error (tested). m and the seed are required
   arguments (G103). MC is a property of the simulated technologies, never a measured decision correlation of
   Swiss banks (Hard Rule 3).
5. **ASCM.** sum_c w_c component_c with caller-given weights (>= 0, sum 1 within 1e-12), no default weights; a
   component with positive weight must be defined (so DC enters only with weight 0 for engine cells). The result
   always carries every component and the weights; it has no float conversion, so it cannot be shown as a bare
   score.
6. **ABRI.** Onset tau = first step at which the readers see S_{t-1} > 0 (the AI channel's common signal,
   ADR-0035 pt 1). A sample bank reacts "within the window" if its first reaction t_i is in [tau, tau + w - 1];
   delay d_i = t_i - tau; speed 1 / (1 + d_i) (1 at the onset step) [ASSUMPTION: the simplest bounded speed
   with no parameter; G102]. ABRI = sum_i a_i / (1 + d_i) / sum a_i = (asset share within w) x (asset-weighted
   mean speed). w >= 1 is a required argument (no source, G102). Banks failed before the onset stay in the
   denominator (as F_a). No onset or channel off: ABRI = 0. The window is truncated at the horizon; an early stop
   is a fixed point (S and reactions repeat), so the steps run suffice.
7. **No risk score, no bank names.** Index results carry counts and shares only, never node labels (Hard Rule 6,
   G52).

## Why
Each definition is the most literal reading of spec 8 that is computable from the engine's own objects; the free
choices (m, seed, w, ASCM weights) are required arguments so that they are recorded and swept, not hidden.

## Consequences
Spec 8.2 added. Gaps: G101 (DC input), G102 (ABRI window and speed form), G103 (MC applicant set and its reading),
G104 (index population: rest nodes excluded, in-house banks as own sources).
