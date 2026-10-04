# ADR-0016 Interbank reconstruction: minimum density and ensemble
Status: ACCEPTED 2026-10-03 (decided by Claude under Suat's delegation, CLAUDE.md section 8). Suat can
reverse any point. Implements build plan M2 task 1; spec `docs/03_DATA_SPEC.md` section 5.

Context. Bilateral interbank exposures are not observed (G09). Spec 5 asks for a sparse benchmark
(Anand, Craig & von Peter 2015, "ACvP"), the dense max-entropy benchmark and an ensemble between them.
Contagion results can move with the reconstruction, so every choice below is result-moving. The cloud
session had no access to the ACvP paper (G39); the algorithm below follows its published idea
(fewest links consistent with the marginals, heuristic link selection weighted by possible exposure,
repeated trials) as understood without re-reading the paper. Fidelity is [VERIFY] (G54).

Decision.
1. **Exact marginals.** ACvP trade sparsity against marginal fit with penalty weights [VERIFY]. We keep
   the marginals exact (infinite penalty), as every method does here: the engine invariant "reconstructed
   networks match row/column marginals" (CLAUDE.md section 6) must hold for every network, and a
   penalty weight would be one more unobserved, result-moving parameter. Conservative: the sparse
   benchmark cannot buy extra concentration by violating reported balance sheets.
2. **Deterministic core.** Largest-possible-exposure-first greedy fill (ties: lowest row-major index).
   It is the deterministic limit of ACvP's exposure-weighted selection [VERIFY]. Each booking exhausts a
   row or a column, so at most (non-zero marginals - 1) links. Random restarts (draw probability
   proportional to possible exposure, explicit seed, keep the fewest links) are optional and default to
   0, so the benchmark is reproducible without a seed. Tests check that restarts never add links.
3. **Feasibility and diagonal repair.** Feasible iff totals match and a_i <= T - l_i, l_j <= T - a_j.
   These conditions are also sufficient: when the greedy fill stops with one node owing itself, the
   repair reroutes the residual through an existing link X[i, j] -> X[i, k] + X[k, j] (row i, column j
   unchanged); the mass outside row/column k is T - a_k - l_k + r >= r, so it always finishes. Bound:
   links <= 2 x (non-zero marginals) - 2 (tested). Infeasible input raises ValueError; nothing is
   rescaled or clipped silently.
4. **Ensemble = random sparse patterns rescaled by RAS** (the option named in spec 5.3). Per draw a target
   link count between L_md (sparse benchmark) and L_me (all admissible pairs = max-entropy links) is drawn
   with stratified uniforms, so K draws cover the density range evenly (not clustered near one end).
   Patterns are random-order sparse fills (uniform pair choice); uniform rather than exposure-weighted so
   that small-small pairs can enter and the union can reach full density. The fitness model (link
   probability rising in a_i l_j) is not used: its expected-marginal weights do not hit the marginals
   exactly, which point 1 requires.
5. **Weights = maximum entropy given the pattern.** RAS on the union of patterns from the prior a_i l_j.
   The union of exact fills carries a strictly positive admissible matrix (the average of the fills),
   so RAS converges (Sinkhorn); it is the least-informative weighting once the pattern is fixed.
   `maximum_entropy` max_iter raised 10,000 -> 100,000 because RAS is slow for marginals close to the
   feasibility bound (found in an ad hoc stress run of random marginals); converged results are unchanged.
6. **Totals mismatch.** Interbank assets and liabilities of the bank table do not add up (due-to-banks
   lines likely include foreign banks and banks outside the 19 nodes [VERIFY]). `interbank_marginals` rescales
   liabilities proportionally (`reconcile_totals`) and returns the factor for provenance. This is a
   placeholder with a known bias (it shrinks every node's borrowing by the same share); alternatives
   (rest-of-world node absorbing the difference; scaling assets up instead) are open in G53 and must be
   decided before engine results.
7. **Reporting.** Spec 5.3 said "the two benchmarks are the band edges". Changed to: the band is the range
   over both benchmarks and all draws, and whether the benchmarks are the extremes is reported, not
   assumed (contagion need not be monotone in density). Conservative: never narrower than the old rule.

Consequences. All three methods share one contract (exact marginals, zero diagonal, non-negative),
tested with hypothesis property tests. The sparse benchmark is an upper bound on the true minimum
density (NP-hard). Engine wiring (`network.method`, `network.draws` in base.yaml) comes with `engine.run`
(M2 task 4); the ensemble's algorithmic limits (`tol`, `max_iter`, `max_patterns`) stay function
arguments because they change no converged output.

Amendment 2026-10-03 (local review, G54): ACvP read in the original (Anand, Craig & von Peter, Deutsche
Bundesbank DP 02/2014, sections 2-3 and Appendix A, Algorithm 1; published in Quantitative Finance 15(4),
2015). Differences from points 1-3 above:
- Link selection prior: ACvP draw pair (i, j) with probability Q_ij proportional to
  max(AD_i / LD_j, LD_j / AD_i), i.e. they favour pairs of very *different* size (large lender - small
  borrower or the reverse; their stated rationale: small banks deal with large banks). Our greedy picks the
  largest possible exposure first, which favours large-large pairs. Point 2's claim that our greedy is
  "the deterministic limit of ACvP's exposure-weighted selection" is wrong and is withdrawn.
- Loading: ACvP load min(AD_i, LD_j), optionally lambda x that (lambda < 1 gives denser networks). Same as
  ours for lambda = 1.
- Objective and acceptance: V(X) = -c * (number of links) - sum_i (alpha_i AD_i^2 + delta_i LD_i^2);
  a Metropolis step accepts a new link if V rises or with probability exp(theta (V' - V)); links are
  deleted with a small probability epsilon; the run stops when 99.9% of the volume is allocated. So ACvP
  marginals hold only approximately. Our exact marginals (point 1) remain a deliberate difference.
Consequence: our `minimum_density` is a greedy sparse benchmark in the ACvP spirit, not the ACvP
algorithm. It is reported under that name. A variant with the ACvP selection prior (exact marginals kept)
is added as the main sparse benchmark (build plan M2 task), and the greedy stays as a second sparse
benchmark in the band.

Implemented 2026-10-04: the ACvP-prior variant is ADR-0020 (main sparse benchmark); point 6 (proportional
rescaling) survives only as the `proportional` robustness method of ADR-0018 point 4b.
