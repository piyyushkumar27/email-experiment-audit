# Memo: does moving the first gate from level 30 to level 40 improve retention?

**Question:** Does moving the first progression gate from level 30 to level 40 improve retention?

**Design:** 90,189 players randomised into gate_30 (control), gate_40 (treatment). Primary metric pre-registered as 7-day retention; guardrail 1-day retention; decision rule and segment analysis fixed in `DESIGN.md` before results were examined.

**Data quality:** 90,189 rows; missing values 0; duplicate rows 0 (identical rows on all columns — retained, since the dataset is an experiment and dropping would break randomisation); arms — control 44,700, treatment 45,489. No records dropped.

## Primary result (7-day retention vs control)
- gate_40 (treatment): -0.82 pp (95% CI [-1.33 pp, -0.31 pp], p=0.0016)

## Segment result
3 segment comparisons survive Holm correction at 0.05. Largest effects:

- `sum_gamerounds_band=Q3`, gate_40 (treatment): sum_gamerounds difference -0.57 (95% CI [-0.83, -0.31], Holm p=0.000177)
- `sum_gamerounds_band=Q4`, gate_40 (treatment): retention_7 difference -2.50 pp (95% CI [-3.80 pp, -1.20 pp], Holm p=0.0018)
- `sum_gamerounds_band=Q3`, gate_40 (treatment): retention_7 difference -1.55 pp (95% CI [-2.46 pp, -0.65 pp], Holm p=0.00765)

## Decision
**Do not ship any arm.** gate_40 (treatment) significantly reduces 7-day retention: -0.82 pp (95% CI [-1.33 pp, -0.31 pp]), excluding zero on the downside. Do not ship — the primary metric moves the wrong way.

## CUPED check

Not applied: no pre-period covariate configured for this dataset, so raw fixed-horizon estimates are reported.

## Sequential check

Pocock constant bounds (overall alpha = 0.05, information fractions [0.25, 0.5, 0.75, 1.0], bound c=2.361; method documented in `experiment_audit.sequential`). The fixed-horizon decision above is unchanged:

- gate_40 (treatment): would first have crossed at look 2.

## Uplift by segment (exploratory)

2 of 4 segment uplift estimates survive Holm correction. Largest Holm-significant effects:

- Most positive: sum_gamerounds_band · Q3, gate_40 (treatment): uplift -1.55 pp (95% CI [-2.53 pp, -0.58 pp], Holm p=0.00711)
- Most negative: sum_gamerounds_band · Q4, gate_40 (treatment): uplift -2.50 pp (95% CI [-4.45 pp, -0.55 pp], Holm p=0.0357)

## What would change the decision
At the observed per-arm sample size, the experiment can detect a 7-day retention effect of about +0.73 pp and a game rounds in first 14 days effect of about +3.66 (α=0.05, power=0.80). An effect half that size would need roughly 4× the customers. A guardrail failure (significant 1-day retention decline) would also block any ship recommendation.

## What this cannot tell you
- Retention is measured only at day 1 and day 7; no revenue, advertising, or long-term retention data.
- The gamerounds segment is defined from in-experiment engagement (post-treatment) — exploratory only.
- Assignment ratio is checked in quality.csv (SRM); a material imbalance would require investigating assignment/logging before shipping.
