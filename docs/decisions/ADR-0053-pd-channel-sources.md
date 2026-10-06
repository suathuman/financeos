# ADR-0053 PD-bias channel: verified constants, IRB coverage, readings, provisions, capital response (G118-G121, G126)
Date: 2026-10-06. Status: ACCEPTED (Claude, under Suat's delegation, CLAUDE.md section 8). Suat can reverse.
Local session (no credit). Every value below was read in the primary document and spot-checked cell by cell;
sources and pages in `docs/PARAMETER_SOURCES.md` section 8; IRB coverage per bank in
`data/external/banks/2025/irb_coverage.yaml`. Written before the implementation and before any engine run with the
channel. Amends ADR-0052 pts 5, 8, 9, 10, 15 where stated; corrects ADR-0051 pt 2b and `docs/AUDIT_2026-10-06.md`.

## Decision
1. **IRB constants (G120, closed).** K = LGD [N((1 - R)^-0.5 G(PD) + (R / (1 - R))^0.5 G(0.999)) - PD] (1 - 1.5 b)^-1
   (1 + (M - 2.5) b), b = (0.11852 - 0.05478 ln PD)^2, RWA = 12.5 K EAD (BCBS 2005 explanatory note p. 11; Basel II
   2006 para 272). Corporate M = 2.5 (F-IRB, para 318); residential mortgages R = 0.15 and no maturity term (para
   328). Switzerland from 2025 applies the Basel III final text (CAO Art. 77 para 5 refers to CRE30-36): **scaling
   factor 1.0** (d424 footnote 3: the 1.06 "will no longer apply") and **PD floor 0.0005** for corporate and
   mortgage exposures (d424 paras 68, 121; CRE32.4, CRE32.58). The Basel II values (1.06, 0.0003) are kept only
   for the Behn et al. replication row. Golden test values: Basel II Annex 5 risk weights (LGD 45%, M 2.5, without
   1.06), corporate 14.44 / 29.65 / 92.32 / 114.86 / 128.44% and mortgage 4.15 / 10.69 / 56.40 / 87.94 / 111.99% at
   PD 0.03 / 0.1 / 1 / 2 / 3% (PDF p. 293 of the 2006 text; reproduced locally to 0.01 pp).
2. **IRB coverage (G118).** IRB (OV1 lines 3 and 5): three sample banks; SA-BIZ only (stated in the disclosure):
   six; one bank without entity-level OV1 / CR6 is `unknown` and treated as standardised (ADR-0052 pt 9; its KM1
   pre-floor gap shows model use, so the row `irb_source: all` is reported next to the main specification).
   Supervisory slotting (OV1 line 4) is not IRB for this channel: its risk weights come from supervisory
   categories, not model PDs. irb_share_<s> = irb_ead_<s> / book_<s> clipped to [0, 1] (ADR-0052 pt 9).
3. **Output floor (G118).** `pd_bias.output_floor` = 0.725 (CAO Art. 45a para 3 let. b), phase-in 0.60 (2025),
   0.65 (2026), 0.70 (2027) (Art. 148e) recorded as rows; the separate floor on IRB Swiss mortgage RWA (Art. 77
   para 2, 72.5% of SA-BIZ, same phase-in) is a second key `pd_bias.mortgage_floor` = 0.725. Banks applied 72.5%,
   80% (voluntary) and 60% (group level) at 31.12.2025; the data's reported RWA contain those floors. The SA risk
   weights of the two books (needed for the floor) stay null until read from the CAO annexes (G127).
4. **Readings (G121).** Rajan, Seru & Vig (2010 WP, Table VI Panel B): the 55% is **relative to actual defaults**
   (mean prediction error 7.79% on actual 13.9%: predicted = 0.45 x actual); reading R-b is dropped. Horizon: default
   within **24 months** of origination; before solving pt 15 C1 the target is converted to one year, DR_1y = 1 -
   (1 - 0.139)^(1/2) = 0.0721, keeping the ratio 0.45. The model had no macro variables, so the 55% is gross of the
   macro surprise; the authors find little difference for 2001-2004 loans with house-price growth added, so each
   root is a mild upper bound. Behn, Haselmann & Vig (JF 2022, Table II Panel B, German corporate loans of 45 IRB
   banks, 2008-2012): IRB PD vs realised one-year default rate 0.0153 / 0.0305, 0.0193 / 0.0289, 0.0199 / 0.0230,
   0.0174 / 0.0251, 0.0160 / 0.0213, so g_sys = (DR - PD) / DR = 0.498, 0.332, 0.135, 0.307, 0.249; rows of
   `systematic_shift` = **0.135 and 0.498** (replacing 0.1429 and 0.55 of ADR-0052). The "0.7 to 1.1 percentage
   points" in the paper is the IRB-vs-SA difference in average PDs, not PD vs default (the AUDIT and ADR-0051 pt 2b
   wording "0.5-1.1 pp" was wrong and is corrected). The authors attribute the gap mainly to strategic
   under-reporting ("Banks systematically underreported risk"), which confirms that `systematic_shift` is an
   AI-independent reporting row. The 76% is computed on four equal-count PD buckets (Table V), not one pool PD:
   the capital check of ADR-0052 C2 is redone that way once Table V's bucket values are read (G121 narrowed).
5. **Provisions (G119, closed for the rule).** RelV-FINMA Art. 25 para 1: categories 1-2 build allowances for
   expected losses; category 3 banks mainly in interest business for inherent risks; others for latent risks;
   para 4 lit. b: on IRB books the expected loss is model-based (regulatory calculation scaled to remaining
   maturity); transition complete by FY2025 (Art. 98). Mapping: `provision_basis` = expected_loss for categories 1-2
   and for banks whose annual report states expected-loss allowances; `incurred` otherwise (inherent / latent
   risks use historical loss rates, not PDs). Per-bank values are read from each annual report's provisioning
   note in the implementation preparation (G127). The provisions use stays off in the main specification.
6. **Capital response (G126).** Evidence for capital-ratio targeting: SNB FSR 2026 p. 22 ("Swiss banks have
   maintained relatively stable capital buffers"; voluntary buffer 6% of RWA at end-2025); Behn et al. pp. 1659-
   1660 (IRB banks paid out 40.0% of profits, SA banks -6.2%); Berrospide & Edge (FEDS 2010-44, p. 12: partial
   adjustment of about 36% per year, US). No source gives a causal one-for-one fall of equity after a lower model
   RWA, and Gropp et al. (2019) find adjustment through RWA after a tightening. So: main stays `capital_response:
   none`; `constant_ratio` is relabelled **sourced upper-bound behavioural row** (full adjustment); a new row
   `partial_ratio` with adjustment share 0.36 (one year of adjustment) sits between them. Both only with
   `reference_data` (ADR-0052 pt 8).

## Why
Each constant now comes from the primary text and is pinned by golden values; the readings that anchor theta and
the systematic row are what the papers say, including a correction of an earlier wrong reading; the capital
response, the channel's route to losses, has evidence for a bounded row but not for the main specification.

## Consequences
- ADR-0052 config keys: `irb.scaling_factor` 1.0, `irb.corporate_maturity` 2.5, `irb.pd_floor` 0.0005 (rows: Basel
  II 1.06 / 0.0003); `output_floor` 0.725 and `mortgage_floor` 0.725 with phase-in rows; `systematic_shift` rows
  0.135 / 0.498; `capital_response` rows `partial_ratio` (0.36), `constant_ratio`; C1 target DR_1y = 0.0721, ratio
  0.45, reading R-a only.
- Gaps: G118 closed (coverage and floors; SA weights moved to G127), G119 closed (rule; per-bank basis in G127),
  G120 closed, G121 narrowed (Table V buckets), G126 closed (rows sourced, main unchanged). New: G127.
