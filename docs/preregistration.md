# Pre-registration (DRAFT — freeze before rq2_confirmatory)
Frozen: NO · Date: — · SHA256: —
Hypotheses: P1-P4, H1, H2, H4 as in docs/01_SCIENCE_SPEC.md section 9 (copy text verbatim on freeze).
Primary outcome: W(alpha) = E[L_sys] (kappa = 0, ADR-0008). Secondary: W with kappa in {0.5, 1},
L_sys p99, F_a, dCredit, TTF.
Primary cells: <= 4 (accuracy_gain, rho_A, shock) cells — fill from the pilot before freezing.
Inference (ADR-0008): seed split / cross-fitting for alpha*; one-sided paired bootstrap; Holm across
primary cells, FWER 0.05; supported if rejected in >= 80% of network draws for >= 1 primary cell.
Grid: experiments/configs/rq2_confirmatory.yaml (hash on freeze). Pilot seeds never reused.
Exclusions: runs that fail invariants are reported, not dropped.
