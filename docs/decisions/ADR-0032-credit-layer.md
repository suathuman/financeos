# ADR-0032 `credit.decisions`: loan books, large-pool loss law, scenario factor, timing, config keys
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 2, 2.1, 6.1, 12. Code: `financeos.credit.decisions`.
Related: ADR-0017 (model-level error), ADR-0019 (two-bank theta), ADR-0029 (shock input), ADR-0030 (nullable keys).
Written before any engine result with the credit layer exists; no choice below was made by looking at P2.

## Context
Build plan M3 asks for the credit decision layer of spec 2 as the engine's shock input (ADR-0029 pt 2). The
spec gives the error law, the rank rule and the default rule, but leaves open: which balance-sheet lines are
the scored portfolios, how the shock types (`rate`, `housing`) become a macro factor, when losses are booked,
what LGD is, how segments are treated, and which parameters exist in the config. ADR-0017 pt 5 fixes the
large-pool limit (no granularity channel).

## Decision
1. **Book = reported loan books.** Spec 6 step 2 says approvals at t = 0 reconcile to the data, so the t = 0
   approved portfolios are the reported books: segment `mortgage` = `mortgages`, segment `corporate` =
   `corporate_loans` (amounts due from customers, all non-mortgage customer loans, a proxy, 03 section 7).
   Consumer loans are inside that line; there is no separate consumer segment (the bank table has none).
   The rank rule with approval share a_s fixes *which* borrowers were financed, never how much: loss = loss
   rate x book. No book value or equity changes at t = 0 (no reported number is altered).
2. **Loss rate in the large-pool limit, closed form.** Given the factor M_s and the node's model draw b, the
   loss rate is deterministic (ADR-0019 pt 3); the spec 2.1 formula writes the theory note's equation (4)
   with the x-integral done exactly: default index and approval index are bivariate normal given (M, b, z),
   so E[D A | M, b, z] is one bivariate normal probability, computed with Owen's T (`scipy.special.owens_t`;
   exact formulas at h = 0 or k = 0). The rank cut-off is found by bisection on the mixture CDF (the same
   equation as `theory.two_bank_theta.rank_cutoff`). This is a second, independent code path for the same
   law: tests compare it with `two_bank_theta.loss_curve` (quadrature over x) to 1e-9.
3. **Segments.** Each segment has its own approval share, macro loading beta_s, default threshold d_s, LGD_s
   and factor loadings. sigma_A, sigma_H, rho_A, theta and beta_spread are the same for both segments (one
   technology per bank). The model draws b are separate per segment [ASSUMPTION]: a mortgage and a corporate
   scoring model are different models. One shared draw for both segments would make a bank's two segment
   losses comonotone and is the more amplifying choice; it is recorded as a robustness row (G80).
4. **Scenario factor.** The spec's shock list ("rate +200bp -> PD and debt-service; housing -15%") has no
   sourced mapping to the default model. The mapping is linear and additive in the latent factor:
   M_s = macro_per_bp_s x size_bp (types `rate`, `combined`) + macro_per_housing_drop_s x housing_drop
   (types `housing`, `combined`) + macro_sd x epsilon [ASSUMPTION, G77]. So the config's shock magnitudes and
   the robustness sweep over them (G42) act through the credit layer, and the unknown part is one explicit
   loading per segment and shock dimension. Loadings are >= 0, so a larger shock never lowers a loss rate
   (LR is increasing in M, theory note section 7.1). `liquidity`: no credit loss (ADR-0029 pt 2). epsilon
   is common to both segments (one macro state). macro_sd = 0 is the fixed scenario of the theory base and
   of a supervisory stress scenario; it is a modelling choice, not a calibrated number.
5. **What is booked, and when.** The scenario loss is all defaults among the approved borrowers in the
   scenario (spec 2: "Loss for bank i in segment s: LGD_s x sum over approved defaults x exposure"),
   including the part expected without a shock. This follows the spec text and nests the theory exactly
   (the toy's loss rate is total, not excess). A provision-netted variant (loss in excess of the
   zero-magnitude scenario, the part assumed provisioned or priced) is less amplifying and needs a
   statement on what the reported book already provisions; it is a robustness row (G78). Timing: the loss
   is booked in equal parts at steps 1..`credit.loss_steps` (base 1: the scenario loss is recognised when the
   scenario hits) [ASSUMPTION, G78]; with every channel off the timing does not change any outcome (tested).
   LGD_s is a constant per segment until `credit.housing` links the mortgage LGD to house prices.
6. **Config keys** (spec 12; ADR-0011, ADR-0030 pattern). `credit.theta` (base 0.0, latent, reported as a
   threshold; ADR-0017 pt 4 primary values 0 and 0.2), `credit.beta_spread` (base 0.1, the ADR-0019 base,
   swept, G57), `credit.macro_sd` (base 0.0), `credit.loss_steps` (base 1, <= `time.steps`). Per segment
   `approval_share`, `macro_loading`, `default_threshold`, `lgd`, `macro_per_bp`, `macro_per_housing_drop`:
   required and nullable, null in base.yaml and assumptions.yml (no sourced value: G76, G77).
   `CreditShock.from_config` raises `CreditConfigError` (a `ValueError`) naming the gap when one is null, so
   base.yaml configs load and expand, but no engine run with the credit layer can use an invented number.
   Candidate sources are listed in G76 / G77 as [UNVERIFIED] and are not used.

## Why
Points 1, 2 and 5 keep the engine's credit layer equal to the theory's loss law, so the nesting test can
compare them draw by draw. Points 3 and 4 choose the less amplifying option where one exists (separate
segment draws) and otherwise the option with the fewest new unknowns, each named in the config.

## Consequences
- The engine has one loss law for theory and engine; P2 from the engine can come only from theta > 0 (the
  shared model draw) or from the amplification channels, never from granularity (ADR-0017 pt 5).
- At theta = 0 the large-pool engine has no rho channel at all (Prop. 3): rho_A sweeps must be read with
  their theta. The pilot grid has no theta dimension yet (G82).
- Gaps opened: G76 (segment parameters), G77 (factor loadings), G78 (baseline and timing), G80 (segment
  draws). No result exists, so nothing is re-run.

## Follow-up 2026-10-04 (ADR-0040)
Point 5's constant LGD holds with `channels.housing` off. With the channel on, `engine.run` rescales each step's
scheduled mortgage loss by LGD(HPI_t) / LGD_s (spec 5.3.1); LGD_s = `credit.mortgage.lgd` is the LGD at t = 0
prices. The credit layer's realization and draws are unchanged.
