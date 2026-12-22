# Memo: which e-mail campaign should the retailer send?

**Question:** Which e-mail campaign should the retailer send — Men's, Women's, or none — and to which segments?

**Design:** 64,000 customers randomised into No E-Mail, Men's E-Mail, Women's E-Mail. Primary metric pre-registered as spend per customer; guardrail visit rate; decision rule and segment analysis fixed in `DESIGN.md` before results were examined.

**Data quality:** 64,000 rows; missing values 0; duplicate rows 6562 (identical rows on all columns — retained, since the dataset is an experiment and dropping would break randomisation); arms — control 21,306, men 21,307, women 21,387. No records dropped.

## Primary result (spend per customer vs control)
- Men's E-Mail: €0.77 (95% CI [€0.49, €1.05], p<0.0001)
- Women's E-Mail: €0.42 (95% CI [€0.17, €0.68], p=0.0011)

## Segment result
32 segment comparisons survive Holm correction at 0.05. Largest effects:

- `newbie=1`, Men's E-Mail: spend_per_customer difference €0.96 (95% CI [€0.59, €1.33], Holm p=1.52e-05)
- `channel=Web`, Men's E-Mail: spend_per_customer difference €0.85 (95% CI [€0.40, €1.30], Holm p=0.0106)
- `newbie=1`, Women's E-Mail: spend_per_customer difference €0.73 (95% CI [€0.40, €1.06], Holm p=0.000704)

## Decision
**Ship Men's E-Mail.** The 95% CI on spend-per-customer vs control is [€0.49, €1.05] (point estimate €0.77), excluding zero, and the visit-rate guardrail does not decline significantly. Expected impact: about €7,698.27 per 10,000 customers.

## CUPED check

Covariate-adjusted estimates (theta estimated on control; fixed-horizon CIs):

- Men's E-Mail: theta=0.001 on `history` (control-estimated), variance reduction 0.0%; raw diff €0.77 (95% CI [€0.49, €1.05]) -> CUPED diff €0.77 (95% CI [€0.48, €1.05]).
- Women's E-Mail: theta=0.001 on `history` (control-estimated), variance reduction 0.0%; raw diff €0.42 (95% CI [€0.17, €0.68]) -> CUPED diff €0.42 (95% CI [€0.17, €0.68]).

## Sequential check

Pocock constant bounds (overall alpha = 0.05, information fractions [0.25, 0.5, 0.75, 1.0], bound c=2.361; method documented in `experiment_audit.sequential`). The fixed-horizon decision above is unchanged:

- Men's E-Mail: would first have crossed at look 2.
- Women's E-Mail: would first have crossed at look 2.

## Uplift by segment (exploratory)

3 of 24 segment uplift estimates survive Holm correction. Largest Holm-significant effects:

- Most positive: newbie · 1, Men's E-Mail: uplift €0.96 (95% CI [€0.59, €1.33], Holm p=7.03e-06)
- Most negative: newbie · 1, Women's E-Mail: uplift €0.73 (95% CI [€0.40, €1.06], Holm p=0.000347)

## What would change the decision
At the observed per-arm sample size, the experiment can detect a spend per customer effect of about €0.41 and a conversion rate effect of about +0.26 pp (α=0.05, power=0.80). An effect half that size would need roughly 4× the customers. A guardrail failure (significant visit rate decline) would also block any ship recommendation.

## What this cannot tell you
- No margins or costs: spend is revenue, not profit.
- No long-term retention or repeat-purchase outcome — one-shot experiment only.
- 2008, single US retailer — generalisation is untested.
- Visit rate is an engagement proxy; the dataset has no unsubscribe metric.
