# ADR-0088 R2 design: does sharing a rating model make credit outcomes move together? Estimands before any data
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8; scope ADR-0087). Suat can
reverse any point. Written before any panel is assembled or any loss series is read; the test, the controls and the
reporting rule are fixed here. A null result is reported with the same weight as a positive one.

## Context
R1 (`model_network_2025.yaml`) shows that 13 of 30 sample banks state one shared rating-system / PD-data provider.
Those banks are on the standardised approach, so they publish no CR9 PD back-testing; the IRB banks that publish CR9
use own models. The question "do shared-model banks make correlated errors?" therefore needs two arms with
different data, each with a different identification problem.

## Decision
1. **Arm A (Switzerland, outcomes).** Panel of banks b and years t (2015-2025 where reports exist): credit-loss rate
   y_bt = credit-risk-related value adjustments and losses (income statement) / loans to customers at t-1, read from
   the annual reports like the 2025 extracts (page, cell, check). Membership m_b = states the shared provider (R1,
   per year where the report says so; never inferred). Estimand: the excess correlation of y within the
   shared-model group over the correlation between groups, after removing year effects and canton-level economic
   conditions (canton x year controls from public statistics [VERIFY: source and availability]):
   Delta = mean pairwise corr(resid y_b, resid y_c | m_b = m_c = 1) - mean corr(... | m_b != m_c).
   Inference: permutation of membership across banks within category (cantonal / regional), 9,999 draws, one-sided
   p for Delta > 0 reported with Delta and its permutation distribution. Threat recorded, not assumed away: the
   shared group is mostly cantonal banks, so common regional exposure can masquerade as model sharing; the canton x
   year controls and the within-category permutation address it only partly, and the result is stated as "comovement
   consistent / not consistent with model sharing", not as a causal effect.
2. **Arm B (IRB banks, model errors).** Panel of CR9 cells (bank, exposure class, year): e = observed default rate -
   average PD (and the probit-scale difference). Groups: banks stating a pooled rating system (e.g. German Landesbanken
   with a common rating provider [VERIFY each bank's statement and CR9 availability]) vs other IRB banks of the same
   country and classes. Estimand as in Arm A on e, with country x year x class effects. Data: banks' Pillar 3 PDFs for
   past years, the EBA Pillar 3 Data Hub from 2025 [VERIFY: CR9 in the hub, coverage]. Before collection: a feasibility
   note (how many pooled and non-pooled banks publish CR9 for how many years); if fewer than 3 banks per group or 5
   years, Arm B is reported as infeasible and not run.
3. **Use in the engine (R3).** Neither arm identifies rho_A directly. A positive Delta gives an empirical range for
   the outcome comovement the engine must reproduce for the shared group (a moment to match, ADR before use); a null
   bounds it. The engine's rho_A stays a mechanism parameter with the estimated moment as a check (Hard Rule 3).
4. **Power, stated in advance.** Arm A: about 13 shared and 17 other banks x 11 years; with year effects removed, a
   correlation difference below about 0.15 is unlikely to be detected [ASSUMPTION: rough rule; a simulation power
   check on synthetic panels of this size is part of the implementation before real data are analysed].
5. **Reporting.** Hard Rule 6: no bank or provider is named in a result; group statistics only (at least 3 banks).
   Code, data cells and the permutation seed recorded (Hard Rule 2).

## Consequences
- G154 refined: Arm A data task (historical loss rates, 30 banks, 2015-2025), canton controls source, Arm B
  feasibility note. Synthetic power check before any real-data estimate.
