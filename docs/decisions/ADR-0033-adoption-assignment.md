# ADR-0033 Adoption in the engine: assignment rules, providers, rest-of-system nodes, draw order
Date: 2026-10-04. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Spec: `docs/01_SCIENCE_SPEC.md` sections 2.1, 3. Code: `financeos.credit.decisions`.

## Context
Spec 3 lets the planner choose an adoption share alpha "with a fixed assignment rule, by size and random
draws"; the config has `adoption.alpha`, `adoption.assignment` (`by_size`, `random`) and `credit.providers`.
Open: rounding of alpha x n, what "by size" means, how adopters are split over providers, what the
rest-of-system nodes (aggregates of many banks without a decision) use, and how the ADR-0007 neutralities
are made exact in a Monte Carlo engine.

## Decision
1. **Who adopts.** alpha refers to the sample banks (node_type bank) only. Number of adopters
   k = floor(alpha x n_banks + 1/2) (half up; Python's `round` would round 2.5 down). The realized share
   k / n_banks and the adopters' labels are reported with the realization. `by_size`: the k largest sample
   banks by t = 0 book total assets, ties in table order [ASSUMPTION: larger banks adopt first; the reverse
   order is a robustness option, G79]. `random`: the first k of a uniformly random permutation of the sample
   banks drawn from the run's generator. In both rules the adopter set grows with alpha (nested sets).
2. **Providers.** Adopters are assigned to providers 0..G-1 round robin in adoption order (largest first
   under `by_size`) [ASSUMPTION, G80]: provider shares stay as equal as possible in counts. Banks of one
   provider share Bbar_g; different providers are independent. Explicit adoption profiles (needed for best
   responses) come with the M4 equilibrium task as an `assignment` option of their own, so a run's manifest
   never shows an alpha that the run did not use.
3. **Rest-of-system nodes.** A rest node aggregates the non-sample banks of one SNB category. It uses the
   in-house technology, and because its constituent banks draw independent b, its loss rate is the average
   over b: LR = E_b[LR(M_s, b; sigma_H)] (Gauss-Hermite, 80 nodes) [ASSUMPTION, G79]. So alpha changes only
   the sample banks, and rest nodes never adopt: the less amplifying choice and the one that keeps the
   planner's variable inside the sample. The alternative (a share alpha of each rest node adopts) is G79.
4. **Draw order and common random numbers.** Each run draws once, from the generator `engine.run` builds
   from the seed, always in this order and always all of it: epsilon (1); Bbar (providers x 2 segments);
   Btilde (nodes x 2 segments); a permutation of the sample banks. Nothing in the order depends on alpha,
   rho_A, sigma, theta, the assignment rule or the shock type. Hence with equal parameters the losses are
   equal bit for bit: alpha = 0 makes rho_A irrelevant (every b = Btilde exactly, sqrt(0) = 0), and
   sigma_A = sigma_H with rho_A = 0 makes alpha, the assignment and the provider split irrelevant. These are
   Hypothesis properties on full engine runs (CLAUDE.md section 6). A run with `providers` G draws G Bbar
   per segment, so changing G changes later draws; G is not a neutrality dimension.

## Why
Point 1 makes the assignment reproducible and monotone in alpha. Point 3 keeps the experiment's control
variable where the planner acts and avoids assuming adoption in parts of the system we do not observe.
Point 4 is what turns the ADR-0007 invariants from "in distribution" into exact, testable identities.

## Consequences
- G79 opened (by-size order and rest-node technology), G80 (provider split, segment draws).
- Best-response and planner computations (M4) need explicit profiles: added there, with their own ADR line.
