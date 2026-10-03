# ADR-0007 Neutrality invariants and the definition of accuracy gain
Date: 2026-10-03. Status: ACCEPTED (bootstrap audit; Suat to review).

Context: CLAUDE.md section 6 stated "rho = 0 and alpha = 0 give identical outcomes in distribution".
That is false whenever sigma_A < sigma_H: with rho_A = 0 adopters still have smaller, independent
errors, so outcomes differ from alpha = 0. Configs also used `accuracy_gain` without a definition.

Decision:
1. Replace the invariant by two correct ones: (a) alpha = 0 -> outcomes independent of rho_A;
   (b) sigma_A = sigma_H and rho_A = 0 -> outcomes independent of alpha. Both hold bit-identically
   under common random numbers in `theory.one_factor` (tests/test_one_factor.py).
2. accuracy_gain g := sigma_H - sigma_A (additive, in error-scale units), sigma_H fixed by config.
3. "All channels off -> L_sys = sum of direct losses" holds only with deadweight default costs off;
   default costs become a switchable component of L_sys.

Consequences: rq2/pilot grids are read as (sigma_H, g); the mapping g -> AUC/Gini (G23) is reported
as an interval. No results exist yet, so nothing is re-run.
