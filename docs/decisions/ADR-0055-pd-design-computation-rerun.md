# ADR-0055 PD-bias design computation re-run under ADR-0053 (C1 reading R-a with a one-year target, C2 Table II rows, Basel III constants)
Date: 2026-10-06. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Re-reports the "Computation" tables of ADR-0052 with the corrections of ADR-0053; the ADR-0052 tables stay where they
are (history, not deleted) and are superseded by the tables below. No engine run, no P2 quantity.

## Decision
1. `scripts/pd_bias_design.py` now evaluates the closed forms of `financeos.credit.pdbias` (one implementation for the
   design script and the engine; `tests/test_credit_pdbias.py` checks them against independent quadrature) with the
   CHECKED constants of ADR-0053 pt 1 (Swiss Basel III final: scaling 1.0, PD floor 0.0005, M 2.5; Basel II 1.06 /
   0.0003 only as a comparison column).
2. C1 (Rajan, Seru & Vig): reading R-a only (55% of actual defaults; R-b dropped, ADR-0053 pt 4); the 24-month
   default rate 13.9% is converted to one year, DR_1y = 1 - (1 - 0.139)^(1/2) = 0.0721, keeping the ratio 0.45; the
   rule of ADR-0052 pt 15 is otherwise unchanged (mortgage segment, b = 0, y at q in {0.8413, 0.99, 0.999}).
3. C2 (Behn, Haselmann & Vig): the five Table II pairs replace the range readings; the row values of
   `systematic_shift` are their extremes, 0.135 and 0.498 (ADR-0053 pt 4). The pool-level capital check is reported
   per pair; the 76% of Table V (four PD buckets) is not reproduced until the bucket values are read (G121).
4. Use: Theta_RSV (below) replaces [0.0176, 0.4886]; the primary values 0 and 0.2 stay; the PD pilot's third theta is
   the q = 0.999 root (ADR-0056 pt 3). No base value changes.

## Computation
Command `uv run python scripts/pd_bias_design.py` at git 00e8704 (clean tree), config `experiments/configs/base.yaml`,
sigma_H 0.8, sigma_A 0.5, beta_spread 0.1, deterministic; tables copied verbatim from the output.


#### C3 PD error from the coefficient draw b alone (theta 0.2, sigma_H)

| segment | PD^true(b=0) | b = -2 | b = -1 | b = 0 | b = 1 | b = 2 | in-house mean, b only | in-house mean, b and y |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mortgage | 0.003834 | +2.23e-01 | +4.08e-02 | +0.00e+00 | +4.08e-02 | +2.23e-01 | +5.29e-02 | +0.3703 |
| corporate | 0.009704 | +1.96e-01 | +3.78e-02 | +0.00e+00 | +3.78e-02 | +1.96e-01 | +4.64e-02 | +0.2835 |

Entries: PD^rep / PD^true - 1 (y = 0); in-house means: E[PD^rep] / E[PD^true] - 1 over independent draws.

#### Level draw alone at theta 0.2 (b = 0): PD^rep(y_q) / PD^true - 1

| segment | sigma | y = -Phi^-1(0.99) | y = -1 | y = 1 | y = Phi^-1(0.99) |
| --- | --- | --- | --- | --- | --- |
| mortgage | 0.8 | +4.4613 | +1.1757 | -0.5733 | -0.8774 |
| mortgage | 0.5 | +2.2006 | +0.6839 | -0.4252 | -0.7381 |
| corporate | 0.8 | +3.4853 | +0.9953 | -0.5334 | -0.8486 |
| corporate | 0.5 | +1.7855 | +0.5847 | -0.3883 | -0.6966 |

#### C1 Rajan, Seru & Vig: theta roots (mortgage, b = 0, factor M_RSV with true one-year default share 0.0721 = 1 - (1 - 0.139)^(1/2), target ratio 0.45)

| reading | sigma | q = 0.8413 | q = 0.99 | q = 0.999 |
| --- | --- | --- | --- | --- |
| R-a (55% of actual) | 0.8 | 0.3447 | 0.0652 | 0.0370 |
| R-a (55% of actual) | 0.5 | 0.8054 | 0.1565 | 0.0890 |

M_RSV at theta 0.2, sigma_H: 3.2004 (base combined scenario factor: 3.0902, ADR-0038 pt 14).
Theta_RSV (sigma_H, reading R-a, all quantiles): [0.0370, 0.3447]; each root a mild upper bound (the 55% is gross of the macro surprise, ADR-0053 pt 4).
Root at q = 0.999 (the severity convention of ADR-0038 pt 14), sigma_H: 0.0370.

#### C2 Behn, Haselmann & Vig Table II (IRB loans): systematic-shift rows and pool-level IRB capital check (corporate)

| year | IRB PD | actual DR | g_sys = (DR - PD) / DR | K(DR) / K(PD) - 1, Basel III CH | K(DR) / K(PD) - 1, Basel II |
| --- | --- | --- | --- | --- | --- |
| 2008 | 0.0153 | 0.0305 | 0.4984 | 0.2146 | 0.2146 |
| 2009 | 0.0193 | 0.0289 | 0.3322 | 0.1179 | 0.1179 |
| 2010 | 0.0199 | 0.0230 | 0.1348 | 0.0410 | 0.0410 |
| 2011 | 0.0174 | 0.0251 | 0.3068 | 0.1079 | 0.1079 |
| 2012 | 0.0160 | 0.0213 | 0.2488 | 0.0856 | 0.0856 |

Row values g_sys: 0.1348 and 0.4984. Behn's capital gap (Table V, four PD buckets, not reproduced here: bucket values not read, G121): 0.76.

### Reading (design statements, not results about any bank)
1. C3 and the level-draw table are unchanged against ADR-0052 (they do not depend on the corrected readings): the
   coefficient draw alone overstates the pool PD (even in b); the level draw makes the error two-sided, and the
   symmetric law overstates PDs on average (+37% mortgage, +28% corporate in-house mean at theta 0.2).
2. C1: with the one-year target the source's default level sits at M_RSV = 3.20 at theta 0.2 (was 4.03 with the
   24-month rate), close to the base combined factor 3.09, so the moment is taken near the scenario's severity.
   Theta_RSV at sigma_H is [0.0370, 0.3447]; the root at the severity convention q = 0.999 is 0.0370. The primary
   0.2 lies inside the interval; every root stays a mild upper bound (gross of the macro surprise).
3. C2: g_sys rows 0.1348 and 0.4984 (rounded 0.135 / 0.498 in base.yaml / assumptions.yml). The pool-level capital
   gap at the Table II pairs is 4.1%-21.5% (Basel III and Basel II give the same ratios: the scaling factor cancels
   and every PD is above both floors), far below Behn et al.'s 76% on four PD buckets (G121).

## Consequences
- ADR-0052 "Computation" superseded by this ADR (kept for history). Theta_RSV in STATUS and products updated.
