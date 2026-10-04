# ADR-0020 ACvP-prior sparse benchmark (main sparse benchmark) and the band rule
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Implements the ADR-0016 amendment (build plan M2 reconstruction follow-up); spec `docs/03_DATA_SPEC.md`
sections 5.2a and 5.4. Parameters below were fixed in this ADR before any engine result exists.

## Context
The ADR-0016 amendment (local read of Anand, Craig & von Peter, Deutsche Bundesbank Discussion Paper
02/2014, sections 2-3 and Appendix A, Algorithm 1; published in Quantitative Finance 15(4), 2015) found
that our greedy `minimum_density` favours large-large pairs, whereas ACvP's link-selection prior favours
pairs of very different size. It asked for a variant with the ACvP prior and exact marginals as the main
sparse benchmark. This cloud session cannot open the paper (G39); every statement about the paper below
rests on the ADR-0016 amendment, which gives the algorithm's structure but no parameter values and no page
numbers. Page numbers and published parameter values are [VERIFY] (G58).

## Decision
1. **Stage 1 = ACvP Algorithm 1 as summarised in the ADR-0016 amendment** (source: DP 02/2014, Appendix A,
   Algorithm 1; page [VERIFY], G58). Repeat: propose a pair (i, j), i != j, with unallocated assets
   AD_i > 0 and unallocated liabilities LD_j > 0, with probability proportional to
   Q_ij = max(AD_i / LD_j, LD_j / AD_i); book lambda x min(AD_i, LD_j); with probability epsilon also
   delete one uniformly drawn existing link; accept the proposal if V does not fall, else with probability
   exp(theta (V' - V)) (Metropolis); stop when stop_share of the volume is allocated.
   V(X) = -c x links - sum_i alpha (AD_i / T)^2 - sum_j delta (LD_j / T)^2.
   - Q is evaluated on the *current* unallocated volumes, not on the original marginals [VERIFY, G58].
   - Deviations are shares of the total volume T, so V and c are scale-free [ASSUMPTION; the paper's
     scaling is not recorded in ADR-0016].
2. **Stage 2 (ours) = exact completion.** The residual is placed by the largest-first fill of ADR-0016
   point 2 starting from the stage-1 matrix, with the diagonal repair of point 3. Marginals are exact, as
   ADR-0016 point 1 and the engine invariant require. The repair bound holds for any partial start: with
   residual r left on node k only, the mass outside row and column k is T - a_k - l_k + r >= r.
3. **Base parameters (`ACVP_BASE`), fixed now:**

   | parameter | value | source / reason |
   | --- | --- | --- |
   | lambda (loading) | 1 | ACvP base loading min(AD, LD) (ADR-0016 amendment; page [VERIFY]) |
   | stop_share | 0.999 | ACvP stop rule, 99.9% of the volume (ADR-0016 amendment; page [VERIFY]) |
   | c (link cost) | 0 | exact-marginal limit of ADR-0016 point 1: misfit infinitely costly relative to links |
   | theta | infinity | zero temperature; with c = 0 and epsilon = 0 no proposal lowers V, so irrelevant |
   | epsilon (delete) | 0 | deletions trade link cost against fit; that trade-off is absent at c = 0 |
   | alpha, delta | 1, 1 | [ASSUMPTION] equal weights; do not move the result when c = 0 and epsilon = 0 |
   | trials | 100 | [ASSUMPTION] independent runs from one seeded generator; fewest links wins (ties: first) |

   Consequence, stated plainly: in the base set the Metropolis step and the deletions are implemented but
   inactive; the benchmark is a seeded sequential fill with the ACvP prior and full loading, completed
   exactly. The only feature it takes from ACvP that our greedy lacks is the prior, which is the
   difference the ADR-0016 amendment identified. Positive c, finite theta and epsilon > 0 would add
   unobserved, result-moving parameters, which ADR-0016 point 1 rejected; they are used only if G58
   finds published values, and then as a sensitivity row ("acvp_published"), not by replacing the base.
4. **General implementation tested.** `ACvPParams` takes any c >= 0, alpha, delta > 0, theta in (0, inf],
   epsilon in [0, 1), lambda in (0, 1], stop_share in (0, 1], trials >= 1. Tests run a general set
   (c = 1e-4, delta = 2, theta = 50, epsilon = 0.05, lambda = 0.9, `ACVP_TEST`); these are test values
   only, never used for results. Found while testing: lambda < 1 with Q on current volumes concentrates
   proposals on vanishing residuals (the ratio grows as a residual shrinks), so run time explodes
   (lambda = 0.5 on 8-node examples took thousands of proposals per run); one more reason for lambda = 1.
   A chain that cannot reach stop_share within `max_steps` (e.g. c > 0 with theta = inf) raises an
   error; it is never truncated silently.
5. **Stage-2 share is reported.** The prior exhausts small nodes first and tends to leave the largest node
   owing itself, so stage 1 often stops on the diagonal before 99.9%. `acvp_sparse_details` reports the
   stop reason ("volume" or "diagonal") and the share of the volume placed by stage 2. The diagonal repair
   is the deterministic counterpart of ACvP's own escape from such a state (delete link i -> j, then
   re-book i -> k and k -> j): it reroutes through the largest existing link, which moves the most volume
   per added link and so adds the fewest links. On the 2025 table (`scripts/reconstruct_interbank_example.py
   --draws 5 --seed 0`, creditor_exact marginals) stage 1 stops on the diagonal and stage 2 places 0.178
   of the volume; the largest node holds 0.987 of the volume in claims plus liabilities (see G59).
6. **Band rule.** The band is the range over maxent (dense), ACvP-prior (main sparse), greedy (second
   sparse) and the K ensemble draws (`band_networks`, fixed order). Whether a benchmark is an extreme is
   reported, not assumed (ADR-0016 point 7). The ensemble's lower link target stays the greedy link count
   (ADR-0016 point 4, unchanged so existing draws are reproducible); `config.network.method = acvp` is a
   robustness row with the ACvP benchmark only.
7. **Density is reported side by side.** On the 2025 table (same command): ACvP 35 links, greedy 35 links
   (density 0.114 each), 24 links shared; exposure-weighted size gap 1.865 (ACvP) vs 1.780 (greedy), i.e.
   the ACvP network links more dissimilar sizes. On random test marginals the link counts often differ
   (regression case in `tests/test_network.py`: 25 vs 26). Equal link counts on the real table are
   expected: with lambda = 1 both fills exhaust one side per link, so both sit near (non-zero marginals - 1).

## Why
- Exact marginals keep the engine invariant and avoid an unobserved penalty weight (ADR-0016 point 1).
- Fixing c = 0 / epsilon = 0 rather than guessing published values keeps the benchmark free of invented
  numbers; the only [ASSUMPTION]s left (scaling, weights, trials) do not move the base result except trials.
- Keeping the greedy as a second sparse benchmark keeps the band at least as wide as before.

## Consequences
New: `ACvPParams`, `ACVP_BASE`, `ACvPResult`, `acvp_sparse`, `acvp_sparse_details`, `band_networks`;
`_sparse_fill(start=...)`. Config `network.method` accepts `acvp`. G58 opened (pages, parameter values,
Q on current vs initial volumes, how ACvP handle the diagonal state). G59 opened (dominant node).

## G58 verification (local, 2026-10-04; paper opened: Deutsche Bundesbank DP 02/2014, PDF as used for the ADR-0016 amendment)
Printed page numbers of the DP:
- p. 4: objective (3), V(X) = -c sum 1[X_ij > 0] - sum_i (alpha_i AD_i^2 + delta_i LD_i^2), with
  **bank-specific** weights alpha_i, delta_i; robust beliefs and the logit form (4).
- p. 5: prior (5), Q_ij proportional to max(AD_i / LD_j, LD_j / AD_i); loading min{AD_i, LD_j}; acceptance
  if V rises, footnote 2: otherwise accepted with probability exp[theta (V(X + X_ij) - V(X))]; small
  deletion probability (footnote 3, ergodicity); lambda x min{AD_i, LD_j} with lambda < 1 for less sparse
  solutions; MD "with lambda = 1" in the Figure 1 example.
- pp. 13-15: Appendix A and Algorithm 1 (p. 15): deletion with probability epsilon, uniform over existing
  links; Q is recomputed from the **current** AD^(tau), LD^(tau) after every step (step (P)), so point 1's
  "current volumes" reading is confirmed. The loop condition is printed as V(X) < 0.999 x sum_i AD_i^(0)
  (comparing V with a volume; read, as in the text on p. 5, as "until 99.9% of the volume is allocated").
- **No numerical values** for c, alpha_i, delta_i, theta or epsilon are given in the DP (text searched).
  So no `acvp_published` row can be built; the base set above stays, and its [ASSUMPTION] labels stay.
- The DP does not describe the state where only a node owing itself is left; stage 2 (point 2) remains
  our own rule and is reported (stage-2 share).
G58 closed by this section.
