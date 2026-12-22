# DESIGN.md — Pre-registration: which e-mail campaign should the retailer send?

**Status:** Fixed before any results were examined. `scripts/analyze.py` and
`scripts/make_memo.py` implement exactly the metrics, guardrail, decision rule, and
segment analysis specified here. Every number in `MEMO.md` is generated from
`reports/*.csv`; nothing in the memo is hand-typed.

## 1. Question

Which e-mail campaign should the retailer send — **Men's E-Mail**, **Women's E-Mail**,
or **none** — and to which segments?

## 2. Data and design

- **Source:** Kevin Hillstrom's MineThatData E-Mail Analytics and Data Mining Challenge
  dataset (2008), retrieved by `scripts/download.py` and checksum-verified
  (MD5 `0af45f3c7ee495ed5654b398b1aab809`, 64,000 rows) before use. The raw file is
  stored under `data/raw/` and is not committed to git.
- **Design:** 64,000 customers who had purchased in the prior 12 months, randomised
  1:1:1 into three arms for a single campaign, with outcomes measured over the
  following two weeks:

  | Arm key | Raw `segment` label | Treatment |
  |---|---|---|
  | `mens` | Men's E-Mail | Promotional e-mail featuring men's merchandise |
  | `womens` | Women's E-Mail | Promotional e-mail featuring women's merchandise |
  | `control` | No E-Mail | No e-mail (control) |

- **Analysis population:** intention-to-treat — every randomised customer, in the arm
  assigned, whether or not they visited. **No records are dropped.**
- **Pre-treatment covariates available:** `recency` (months since last purchase),
  `history` / `history_segment` (prior-12-month spend), `mens` / `womens` (prior
  men's/women's merchandise purchase flags), `newbie` (new-customer flag),
  `zip_code` (Urban / Surburban / Rural — source spelling), `channel`
  (Phone / Web / Multichannel).

## 3. Metrics

| Metric | Definition | Role |
|---|---|---|
| `spend_per_customer` | Mean of `spend` over all randomised customers in the arm (non-buyers contribute 0) | **Primary** |
| `conversion_rate` | Mean of `conversion` (purchased within 2 weeks) | Secondary |
| `visit_rate` | Mean of `visit` (visited the site within 2 weeks) | **Guardrail** — an engagement proxy; the dataset has no unsubscribe metric |

All effects are reported as **treatment arm minus control** differences with two-sided
95% confidence intervals and p-values:

- `spend_per_customer`: Welch two-sample t interval/test (spend is zero-inflated and
  the arm variances differ).
- `visit_rate`, `conversion_rate`: Newcombe hybrid-score interval for the difference
  of proportions; p-value from the pooled two-proportion z-test. (Newcombe is used
  because conversion is rare, ~1%, where Wald intervals behave poorly.)

## 4. Decision rule (fixed; implemented verbatim in `make_memo.decide()`)

`decide()` considers the arms in the fixed priority order **mens first, then
womens**, within each tier:

1. **`ship_spend`** — if an arm's `spend_per_customer` 95% CI lower bound is
   greater than zero (`ci_low > 0`) **and** its `visit_rate` 95% CI upper bound
   is greater than or equal to zero (`ci_high >= 0`): ship that arm, and state
   the expected impact per 10,000 customers.
2. **Else `ship_conversion`** — if an arm's `conversion_rate` 95% CI lower bound
   is greater than zero (`ci_low > 0`) **and** its `visit_rate` 95% CI upper
   bound is greater than or equal to zero (`ci_high >= 0`): ship that arm *as an
   engagement play only* — spend is not promised and must be monitored.
3. **Else `no_ship`** — do not ship either arm. The experiment is inconclusive
   at this sample size; the memo states what effect sizes would have been
   detectable and what would change the decision.

A significant visit-rate decline (`ci_high < 0`) blocks any ship recommendation
for that arm, regardless of spend or conversion.

**Output schema contract:** `reports/primary_results.csv` has exactly the
columns `metric, arm, diff, ci_low, ci_high, p_value, n_arm, n_control`, one row
per (metric × mens/womens) — 6 rows — with `arm` ∈ {`mens`, `womens`},
`metric` ∈ {`spend_per_customer`, `conversion_rate`, `visit_rate`}, a two-sided
95% CI, and the two-sided test p-value.

## 5. Segment analysis (exploratory heterogeneity)

Originally pre-registered segmentations — these three only (all pre-treatment),
each compared against control *within* the segment, for both treatment arms:

- `history_segment` (the 7 prior-spend bands)
- `channel` (Phone / Web / Multichannel)
- `newbie` (0/1)

Segment tests are run for `spend_per_customer`, `conversion_rate`, and `visit_rate`:
12 segment groups × 2 arms × 3 metrics = 72 comparisons. The **Holm family is
every comparison in `reports/segment_results.csv`**; only comparisons with
Holm-adjusted p < 0.05 are reported in the memo as surviving segment effects, and
even then they are exploratory (no interaction claim is made from within-segment
significance alone). If none survives, the memo must say so.

> **Correction note (2026-12-22).** An earlier build of this file listed four
> additional segmentations (`mens`, `womens`, `zip_code`, `recency_band`) that
> were **not** in the originally pre-registered set above. That build's segment
> results are superseded: the additional segmentations were removed,
> `analyze.py` was re-run on the original three-segment family, and no finding
> from the expanded set is relied upon anywhere. The primary decision rule
> (§4) is unchanged and was never segment-driven.

## 6. Power / minimum detectable effects (`reports/power.csv`)

For each arm at its observed sample size, the memo reports the approximate minimum
detectable effect at α = 0.05 (two-sided), power = 0.80, using the observed
standard errors: `MDE = (z_{0.975} + z_{0.80}) × SE(difference)`. This is a
design-precision statement, not post-hoc observed power. Halving an effect size
requires roughly 4× the customers — the memo states this scaling explicitly rather
than recommending an underpowered rerun.

## 7. Data-quality checks (`reports/quality.csv`)

Reported, never silently cleaned: row count; total missing cells; exact-duplicate
rows (identical on all columns — retained, since the dataset is an
experiment and dropping would break randomisation; with no customer ID,
identical rows may also be distinct customers);
per-arm counts. `analyze.py` additionally asserts the expected schema, arm labels,
64,000 rows, and logical consistency (conversion/spend only where recorded) and
fails loudly otherwise.

## 8. Limitations (stated in the memo, not buried)

- **Spend is revenue, not profit.** No margins, prices, or campaign costs are in the
  data; no cost-per-e-mail or ROI claim is made.
- **One-shot, two-week window.** No long-term retention, repeat purchase, fatigue,
  or pull-forward of purchases can be assessed.
- **2008, single US retailer.** Generalisation to other retailers, eras, or channels
  is untested.
- **Visit rate is only an engagement proxy.** There is no unsubscribe/complaint
  metric, so list-health harm beyond "fewer visits" is unobservable here.
- **Duplicate rows exist** (no customer key); they are retained and counted in
  `quality.csv`.
