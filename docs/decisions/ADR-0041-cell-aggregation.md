# ADR-0041 Cell aggregation: per-network statistics, band, tail measures, Monte Carlo error, paired contrasts
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 7 (Tail row amended) and 8, 8.1 (added). Code: `financeos.metrics.outcomes`.
Related: ADR-0008 (P2 rule), ADR-0029 pts 8 and 11 (run outputs, band), ADR-0033 pt 4 and ADR-0035 pt 8 (common
random numbers), ADR-0043 (P2 inference). Written before any cell result exists; no choice was made by looking
at P2 (no pilot has been run).

## Context
Spec 7 lists the outcome vector per run and "Tail = p95, p99 of L_sys over seeds x network draws"; spec 8 defines
DeltaL(rho, s) = L_sys(rho, s) - L_sys(0, s) and SAR = DeltaL / L_sys(0, s) "only if L_sys(0, s) > epsilon";
docs/05 section 4 asks for common random numbers, paired differences, bootstrap 95% CIs over seeds, and network
uncertainty "as a separate band (never pooled silently)". Open: (a) Tail pools seeds and networks, which
contradicts the band rule; (b) the quantile definition with a finite number of seeds; (c) whether an expected
shortfall is reported and at which level; (d) how standard errors and CIs are computed; (e) what DeltaL means
between adoption profiles and how pairing is guaranteed; (f) epsilon of SAR; (g) TTF = inf in averages.

## Decision
1. **Cell.** A cell = one validated config run for each seed of a seed list over each network of its band
   (`band_for_config`). `metrics.outcomes.run_cell` produces a seeds x networks table per scalar outcome
   (`RunResult.outcomes()`, plus `any_failure` = 1[F_n > 0], plus optional per-run index metrics), with the
   network digests, the state digest and a manifest (git, config, seeds, networks). No per-bank value is stored
   (Hard Rule 6, G52): the cell output carries no node label.
2. **Per network, band = extremes (amends spec 7 Tail).** Every statistic is computed over seeds per network.
   The band reports min and max of the point estimates over networks with the networks at the ends (first in
   band order on ties, as `run_band`), and the lowest lower CI bound and highest upper CI bound with their
   networks. No average over networks: the band is 3 designed benchmarks (maxent, ACvP, greedy) plus
   `network.draws` random draws, so a pooled quantile "over seeds x network draws" would weight the benchmarks
   by an arbitrary 3 / (3 + draws). This is the reading of ADR-0029 pt 11 and docs/05 section 4.
3. **Tail measures.** VaR_q = lower empirical quantile inf{l : F_n(l) >= q} = L_(k), k = ceil(n q) (computed with
   exact rational arithmetic on the decimal level, so 0.95 x 200 = 190 exactly). ES_q = (1 / (1 - q)) x integral
   of the empirical quantile function from q to 1 (Acerbi-Tasche form [VERIFY citation]; equals the mean of the
   worst n(1 - q) runs when n q is an integer, ES_0 = mean, ES_q >= VaR_q, no atom problem). Levels: q in
   {0.95, 0.99} (spec 7's p95, p99); ES is added at the same levels (spec gives no ES level) because it is the
   coherent tail measure a referee will ask for, and choosing the same levels adds no new number. The W of spec
   3 uses Q_0.99 = VaR_0.99 of this definition. With n (1 - q) < 1 (e.g. 20 pilot seeds at 0.99) VaR_q is the
   sample maximum; reported with n, flagged in G100.
4. **Monte Carlo error.** Mean: SE = sd (ddof 1) / sqrt(n). Other statistics: SE = sd of the bootstrap
   distribution. CI: 95% percentile bootstrap over seeds (docs/05 section 4), B resamples of the seed index (with
   replacement); network k of the band uses the generator SeedSequence(seed, spawn_key=(k,)), so results do not
   depend on the order in which networks are processed beyond their position. B and the bootstrap seed are
   required arguments (no default), recorded by the caller (experiment manifest). n = 1 gives SE and CI NaN.
5. **Paired contrasts (DeltaL generalised).** DeltaL(x; x_ref) = E[L_sys(x)] - E[L_sys(x_ref)] for two cells that
   differ in the adoption profile or technology; spec 8's rho version is x_ref = (rho_A = 0). Pairing is checked,
   not assumed: same seeds in the same order, same network names and digests, same t = 0 state digest; else an
   error. The bootstrap uses the same seed indices for both cells; the mean contrast's SE is sd(x - x_ref) /
   sqrt(n). Any statistic can be contrasted (e.g. VaR_0.99 for H1). Since the draws depend only on the seed
   (ADR-0033 pt 4, ADR-0035 pt 8) and the engine is deterministic, identical cells and the ADR-0007 neutral
   pairs give contrasts of exactly 0 (tested, with SE and CI 0).
6. **SAR.** Ratio of means, DeltaL / E[L_sys(x_ref)], per network, bootstrap CI from the same paired resamples
   (resamples with a reference mean <= epsilon are dropped from the CI and counted). epsilon = 1e-9 x sum of t = 0
   total assets of all nodes: a numerical zero (same order as the state tolerance `STATE_RTOL`), not a
   materiality threshold. A materiality threshold would be an unsourced number that decides where SAR is shown;
   instead SAR is never shown without DeltaL and the reference mean.
7. **TTF.** Summarised as the failure share (mean of `any_failure`, an ordinary mean with SE/CI) and the mean TTF
   over runs with a failure (n reported; undefined if none; bootstrap over all seeds, resamples without a
   failure dropped and counted). inf is never averaged, capped or imputed. Means of other outcomes refuse
   non-finite values (a NaN is a bug, not a run to drop: prereg "runs that fail invariants are reported").
8. **Default outcome list.** `summarize_cell` reports the mean of the spec 7 vector (L_sys, F_n, F_a, dCredit,
   LiqShort), TTF as in pt 7, and VaR/ES at both levels for L_sys; any other outcome on request.

## Why
Pts 2 and 5 are the two places where an aggregation could silently move a result: pooling networks and comparing
unpaired cells. Both are made impossible by construction. Pts 3 and 6 choose definitions with no free parameter.

## Consequences
Spec 7's Tail row and spec 8 amended (8.1 added). G100 opened (tail with few seeds). The experiment CLI (pilot
task) must record B and the bootstrap seed in `manifest.json` and must build one band per network seed shared by
all cells it wants to compare.
