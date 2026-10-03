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
