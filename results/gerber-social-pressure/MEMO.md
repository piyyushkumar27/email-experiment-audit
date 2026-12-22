# Memo: which voter-mobilisation mailer should be sent?

**Question:** Which voter-mobilisation mailer, if any, should be sent?

**Design:** 344,084 voters randomised into Control (no mail), Neighbors mailer, Self mailer, Hawthorne mailer, Civic-duty mailer. Primary metric pre-registered as turnout; decision rule and segment analysis fixed in `DESIGN.md` before results were examined.

**Data quality:** 344,084 rows; missing values 0; duplicate rows 342517 (identical rows on all columns — retained, since the dataset is an experiment and dropping would break randomisation); arms — control 191,243, neighbors 38,201, self 38,218, hawthorne 38,204, civicduty 38,218. No records dropped.

## Primary result (turnout vs control)
- Neighbors mailer: +8.13 pp (95% CI [+7.60 pp, +8.66 pp], p<0.0001)
- Self mailer: +4.85 pp (95% CI [+4.33 pp, +5.37 pp], p<0.0001)
- Hawthorne mailer: +2.57 pp (95% CI [+2.06 pp, +3.09 pp], p<0.0001)
- Civic-duty mailer: +1.79 pp (95% CI [+1.28 pp, +2.30 pp], p<0.0001)

## Segment result
20 segment comparisons survive Holm correction at 0.05. Largest effects:

- `age_2006_band=65+`, Neighbors mailer: turnout_rate difference +8.73 pp (95% CI [+7.24 pp, +10.22 pp], Holm p=2.85e-30)
- `age_2006_band=45-64`, Neighbors mailer: turnout_rate difference +8.62 pp (95% CI [+7.86 pp, +9.38 pp], Holm p=7.18e-115)
- `sex=0`, Neighbors mailer: turnout_rate difference +8.17 pp (95% CI [+7.43 pp, +8.93 pp], Holm p=9.28e-108)

## Decision
**Ship Neighbors mailer.** The 95% CI on turnout vs control is [+7.60 pp, +8.66 pp] (point estimate +8.13 pp), excluding zero. Expected impact: about 813 additional turnout outcomes per 10,000 voters.

## CUPED check

Covariate-adjusted estimates (theta estimated on control; fixed-horizon CIs):

- Neighbors mailer: theta=0.004 on `age_2006` (control-estimated), variance reduction 1.7%; raw diff +8.13 pp (95% CI [+7.60 pp, +8.66 pp]) -> CUPED diff +8.12 pp (95% CI [+7.59 pp, +8.64 pp]).
- Self mailer: theta=0.004 on `age_2006` (control-estimated), variance reduction 1.7%; raw diff +4.85 pp (95% CI [+4.33 pp, +5.37 pp]) -> CUPED diff +4.86 pp (95% CI [+4.35 pp, +5.37 pp]).
- Hawthorne mailer: theta=0.004 on `age_2006` (control-estimated), variance reduction 1.6%; raw diff +2.57 pp (95% CI [+2.06 pp, +3.09 pp]) -> CUPED diff +2.62 pp (95% CI [+2.11 pp, +3.12 pp]).
- Civic-duty mailer: theta=0.004 on `age_2006` (control-estimated), variance reduction 1.6%; raw diff +1.79 pp (95% CI [+1.28 pp, +2.30 pp]) -> CUPED diff +1.85 pp (95% CI [+1.35 pp, +2.36 pp]).

## Sequential check

Pocock constant bounds (overall alpha = 0.05, information fractions [0.25, 0.5, 0.75, 1.0], bound c=2.361; method documented in `experiment_audit.sequential`). The fixed-horizon decision above is unchanged:

- Neighbors mailer: would first have crossed at look 1.
- Self mailer: would first have crossed at look 1.
- Hawthorne mailer: would first have crossed at look 1.
- Civic-duty mailer: would first have crossed at look 1.

## Uplift by segment (exploratory)

20 of 20 segment uplift estimates survive Holm correction. Largest Holm-significant effects:

- Most positive: age_2006_band · 65+, Neighbors mailer: uplift +8.73 pp (95% CI [+6.72 pp, +10.74 pp], Holm p=2.08e-16)
- Most negative: age_2006_band · 45-64, Civic-duty mailer: uplift +1.26 pp (95% CI [+0.36 pp, +2.16 pp], Holm p=0.0116)

## What would change the decision
At the observed per-arm sample size, the experiment can detect a turnout effect of about +0.75 pp (α=0.05, power=0.80). An effect half that size would need roughly 4× the customers. A guardrail failure would also block any ship recommendation.

## What this cannot tell you
- Historical single-election study (Michigan 2006 primary); generalisation to other elections and eras is untested.
- Turnout only: no cost-per-vote data, so cost-effectiveness cannot be assessed here.
- The source file codes sex as 0/1 without a codebook; segment labels therefore report the raw codes.
