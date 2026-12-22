# 05 — Validation and experiments

## 1. Test layers
Unit tests per function; property tests (Hypothesis) for invariants (CLAUDE.md section 6); regression
tests on frozen small configs (golden files); nesting test (engine with extra channels off reproduces
theory toy qualitatively); performance test (runtime budget).

## 2. Calibration (what "calibrated" means here)
- Observable reconciliation only: bank-table totals vs SNB aggregates within a pre-set tolerance
  (default 5%, justified in assumptions.yml). This is not validation of systemic-loss predictions.
- Shock sizes from SNB FSR 2026 scenarios where available; otherwise documented ranges.
- Housing elasticity, fire-sale depth, deposit outflow speeds: literature ranges + sensitivity bands.
- sigma_A, sigma_H: expressed as AUC/Gini equivalents of credit scorecards to make them interpretable;
  ranges from published scorecard performance [VERIFY sources]. rho_A: swept 0..1; mapped to provider
  overlap classes only as intervals.

## 3. Experiment configs
| Config | Purpose | Size |
| --- | --- | --- |
| `pilot_grid.yaml` | Timing + first curves + primary-cell candidates (ADR-0045) | 720 cells x 20 seeds x 23 networks (331,200 runs; about 3% of rq2 as written) |
| `pilot_ai_unsourced.yaml` | AI-signal channel with a labelled unsourced tau_AI sweep (ADR-0046) | 432 cells, same seeds and band |
| `rq2_confirmatory.yaml` | Pre-registered main grid | rho 11 x alpha 11 x accuracy gain 5 x shock 4 x network draws 20 x seeds 200 (adjust after pilot timing) |
| `policies.yaml` | RQ3 | 5 policies x P2 region cells |
| `ablations.yaml` | Channel on/off | 2^5 per selected cell |
| `ablation_v1.yaml` | Exploratory ablations (ADR-0099): leave-one-out and add-one, shapley_v1 rows and seeds | 6 rows x 12 coalitions x 23 networks x 200 seeds |
| `robustness.yaml` | Alt. contagion spec (DebtRank), failure thresholds, fire-sale forms, T, N | per main result |

## 4. Statistics
Common random numbers across cells; paired differences; bootstrap 95% CIs over seeds; network
uncertainty reported as a separate band (never pooled silently); multiple-comparison note for grids.
Implemented in `metrics.outcomes` (ADR-0041: statistics per network, band = extremes with the networks at the
ends, pairing checked) and `metrics.inference` (ADR-0043: the P2 rule of ADR-0008 / the pre-registration).

Size of the P2 test on engine nulls: `make size-check` (ADR-0047, G99): ADR-0007 neutral technology, independent
seeds per alpha from a registered pool, per-network and decision-level rejection rates, power on a planted gap.
Results in `docs/results/g99_size_v1/`.

## 5. Ablations (answer "what drives the result?")
Turn off one at a time: AI correlation (rho = 0), housing, fire sale, clearing, run, AI-signal channel.
Expectation to test (not assume): EXT shrinks toward 0 when convex channels (fire sale, clearing) are off.
Implemented as differences of the channel game (spec 8.3 "Ablations", ADR-0099, run `ablation_v1`): leave-one-out
and add-one per channel next to the Shapley value. The AI-signal channel is off in the base and is not ablated
(its effect is the unsourced sweep `pilot_ai_unsourced`); the EXT expectation is not testable while EXT = 0
(`equilibrium_v1`, ADR-0095).

## 6. Historical diagnostic (CS 2023)
Write targets first: event window, observable milestones (deposit outflow phases, share-price path,
liquidity assistance dates) from public documents [VERIFY]. Model passes if it reproduces the agreed
qualitative moments under a calibrated outflow shock; it is never "required to reproduce the crisis".
Then run AI-adoption counterfactuals, labelled as counterfactual simulations.
Frozen 2026-12-22 (ADR-0101): `docs/cs2023_diagnostic_targets.md`.

## 7. Pre-registration
`docs/preregistration.md`: hypotheses P1-P4/H1-H4, decision rules, grid, outcome definitions,
exclusions. Frozen (date + SHA256) before `rq2_confirmatory`. Exploratory analyses labelled as such.

## 8. Figures (paper)
F1 mechanism diagram; F2 toy heatmap (accuracy gain x alpha, equilibrium vs optimum); F3 engine heatmap
with network bands; F4 rho-outcome curves by shock; F5 Shapley attribution; F6 policy frontier
(systemic-loss reduction vs accuracy/credit cost); F7 ablation bars; F8 TTF with/without AI-signal channel.

## 9. Hostile-referee questions (answer in STATUS after every milestone)
1. Is P2 just the convexity assumption in disguise? (Show which convexity source; vary gamma; show
   EXT = 0 when convexity removed.)
2. Why should banks share the same borrower-level error? (Provider/model/data overlap; Kikuchi-type
   coupling; FSB/BoE statements.)
3. Is rho plausible? (Interval mapping; results across full range; no point claim.)
4. Network reconstruction drives everything? (Ensemble bands, both benchmarks.)
5. Why not herding? (Technical common source vs behavioural imitation; separate parameters.)
6. Accuracy benefit counted fairly? (Private losses fall with sigma; shown in P1 panel.)
7. Swiss specificity? (Mortgage-heavy cantonal banks; SNB scenarios; limits stated.)
8. Policy cost? (Accuracy and credit-supply columns for every policy.)
9. Reproducibility? (One command from clean clone.)
