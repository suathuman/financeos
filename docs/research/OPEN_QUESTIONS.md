# Open research questions (thesis / paper sized)

Each question lists what already exists in the repository, the method it calls for and the gap it closes. Question 2 has a first, null answer
(below); none is closed; where a design ADR exists, its estimand is fixed before any data are analysed.

| # | Question | What exists | Method | Size | Gap / ADR |
| --- | --- | --- | --- | --- | --- |
| 1 | How widespread is rating-model sharing in Swiss banking, and how has it changed since 2015? | 2025 map for 30 banks with quotes | Text extraction from all public annual reports; panel of membership | BSc / MSc thesis | G153, ADR-0087 R1 |
| 2 | Do credit losses of banks that share a rating model move together more than those of other banks? | First answer for 2016-2024 (`docs/results/r2a_v1/`): no excess comovement detected (p 0.60) in a low-loss decade; loss panel and canton controls committed | Membership history per year, longer panel (2008-), loss events, other outcome measures | MSc thesis / paper | G153, G154, ADR-0088, ADR-0090 |
| 3 | Are PD errors (CR9 default rate - PD) more correlated within pooled-model IRB banks in the EU? | Design; EBA Pillar 3 Data Hub (from 2025) | CR9 panel, country x year x class effects | MSc / PhD chapter | G154, ADR-0088 Arm B |
| 4 | How much of a shared-model effect do the Swiss sectoral and output floors contain, by channel? | Engine with floors in both views; Q-C rows; pilots v2 / v3 | Paired diagnostic rows, containment shares | MSc thesis / policy paper | G131, ADR-0059, ADR-0060 |
| 5 | Which exposures does the sectoral mortgage floor really cover? | ZKB per-class split (CMS2 - CR6); other banks not identified | Disclosure analysis, bounds | BSc thesis | G134, ADR-0085 |
| 6 | Who is constrained by the Basel III final output floor during its phase-in, and by how much? | CMS2 c / d per IRB bank; KM1 for 30 banks | Bank-level floor arithmetic by phase-in year [VERIFY: Swiss phase-in dates] | BSc thesis | data layer, ADR-0057 |
| 7 | How sensitive are systemic-loss estimates to the unknown Swiss interbank network? | Ensemble of reconstructed networks, bands over networks | Network reconstruction methods compared | MSc thesis | ADR-0041 |
| 8 | Does model-provider diversity or a capital add-on contain shared-model risk better? | Policy rows in the config schema; theory model (P2) | Simulation on the observed membership | MSc / PhD chapter | ADR-0059 Q3, G155 |
| 9 | Do the Swiss results carry over to a system without a sectoral mortgage floor? | Reusable Pillar 3 layer | EU comparison sample | PhD chapter | G132 |
