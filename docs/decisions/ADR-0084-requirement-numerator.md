# ADR-0084 Requirement view numerator: disclosed regulatory capital, moved by losses (G136)
Date: 2026-10-08. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse any point.
Local session (no credit). Written with the spec change (2.2.5a) and the tests, before any run with it. Amends
ADR-0058 pt 3. The choice is made for data fidelity; it changes no failure, run or loss.

## Context
ADR-0058 compared the disclosed going-concern requirement r_i (a share of regulatory capital) with model book net
worth. Book equity and regulatory capital differ by deductions, AT1 and Tier 2: at one standardised bank book equity
/ RWA is 0.143 against r_i 0.1526 while its disclosed total capital ratio is 17.79%, so `pd_pilot_v2` showed an r_i
breach of about 10.8 bn CHF in both views that is a proxy artefact (G136). `regulatory_capital_2025.yaml` (KM1 rows
1-3 for all 30 banks, going-concern capital of the systemically important banks; every cell page-checked) gives the
numerator the requirement is defined on.

## Decision
1. **Field `regulatory_capital`** (bank table, observed): going-concern eligible capital where printed (the banks
   whose r_i is a going-concern requirement: three of the four systemically important banks), else KM1 row 3 total
   capital. Build check: KM1 row 3 / row 4 equals row 7 within 0.06 pp, else the build fails (all 30 pass).
2. **Numerator** K_i(t) = NW_i(t) + (KREG_i - E_i): the offset is held at the data, so K_i(0) / RWA_i is the bank's
   disclosed ratio and a loss lowers K one for one. Conservative: no loss is absorbed by Tier 2 first. Banks
   without KREG keep NW (none in v1 or v2).
3. **Config** `pd_bias.requirement_numerator`: `regulatory_capital` (main, base.yaml, assumptions.yml) or
   `book_equity` (the `pd_pilot_v2` definition; `pd_pilot_v2.yaml` pins it so that config reproduces its results).
   Allowed in diagnostic rows (a Q-C pair: "requirement measured on book equity").
4. **Unchanged**: the failure rule (f_E on NW), the run trigger, every loss, the regulatory / economic RWA, the 8%
   breach flags and `HB_min_undetected`'s 8% part (still on NW, as the failure rule).

## Result at the data (test, before any run)
With regulatory capital no sample bank is below its r_i at t = 0 (book equity: one bank); the requirement-view
outcomes of a run differ from `pd_pilot_v2` only through the numerator; losses are identical (tested).

## Consequences
- G136 closed. The v1 bank table gains one column; every column that existed before is unchanged (tested against
  the pinned digest with the new column removed).
