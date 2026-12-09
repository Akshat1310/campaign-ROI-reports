# Methodology

This page explains how the project works, step by step, in plain terms. Every analytical choice has an entry in [`decisions.md`](decisions.md) (cited below as D1, D2, …), with the reason it was made and the alternatives I rejected. Choices about methods were written down and committed **before** the results they govern were computed (the "pre-registered" sections of the log); anything added after seeing results is labelled as such.

## 1. The idea

Most retail campaigns go to chosen customers: recent, frequent or high-spending ones. Those customers would often have bought anyway, so comparing them with customers who were not messaged mixes up *who they are* with *what the message did*. Normally nobody can check how big that error is, because the true effect is unknown.

The X5 RetailHero data is a randomized experiment: a random half of 200,039 clients received an SMS. Within any group of clients, the difference between the SMS half and the control half is therefore an unbiased estimate of the SMS's true effect. That lets me do what LaLonde (1986) did for job-training programmes and Gordon et al. (2019, 2023) did for Facebook ads: build the "business as usual" data an analyst would actually have, run the usual measurement methods on it, and score them against the experimental answer. This design is called a *within-study comparison*. [`prior_work.md`](prior_work.md) lists the work this builds on.

## 2. Data and pipeline

- **Source.** X5 RetailHero (Hugging Face mirror of the 2019 hackathon data): 400,162 clients, 45.8 million purchase lines from 2018-11-21 to 2019-03-18, and the experiment table with `treatment_flg` (SMS sent) and `target` (purchased afterwards; the time window is not published). Files, sizes and SHA-256 hashes are in [`data/SNAPSHOT.md`](../data/SNAPSHOT.md); every column is described in [`data_dictionary.md`](data_dictionary.md). The licence is not stated anywhere I could find, so the data is used for non-commercial educational purposes, with attribution.
- **Database.** PostgreSQL is the system of record, in three layers: `raw` (exact copies loaded with `COPY`), `clean` (typed and cleaned) and `mart` (a star schema with receipt-grain and line-grain fact tables, client, product, store and date dimensions, and one row of pre-period features per client). Results for Power BI are loaded into a fourth schema, `report`.
- **Cleaning rules that matter.** Impossible ages (0.44% of clients) become "unknown" (D2). A redemption date that falls after the campaign would leak the outcome into the features, so it is dropped (D3). Receipt totals repeat on every line of a receipt, so they are aggregated once per receipt, never summed over lines (D4). All features are measured as of 2019-03-19, the day after the history ends (D1).
- **Checks.** Thirty reconciliation checks run after every load and build: 5 on the raw tables, 18 on the clean and mart layers, 7 on the Hillstrom data (row counts, keys, totals, cleaning rules). The SQL audit recomputes all 76 figures quoted in the data dictionary, and in doing so caught one wrong figure (D7).
- **A property of the data that shapes everything.** Every client bought something in the last 23 days of the history. This is a sample of active customers, so recency barely varies. The targeting rules therefore use spend and frequency.

## 3. Experiment readout (Q1)

Before treating the experiment as the answer key, I tested whether it behaves like a randomized one, because the organisers never say how the SMS was assigned (D11). Two checks:
- **Balance:** the standardized mean difference between the arms on 32 pre-period measures. The largest was 0.0086, against a threshold of 0.1.
- **Sample-ratio mismatch:** the 99,981 vs 100,058 split has a chi-square p-value of 0.86 against 50/50.

Both pass. The effect is the difference in purchase rates: 63.65% − 60.33% = **+3.32 points**, with a Wald 95% CI of 2.90 to 3.75 and a bootstrap CI of 2.91 to 3.74 (D13). This reproduces the published figures exactly, which checks the pipeline end to end. Covariate adjustment (CUPED and the Lin 2013 interacted regression, D14–D15) gives the same answer with up to 21% less variance.

## 4. The benchmark (Q2–Q4): the core of the project

### Building the "business as usual" data (D17)
A targeting rule gives each client a probability of being messaged, e(x): 0 or 1 for a hard rule, anywhere in between for a score-based one. In one draw, each client is targeted with probability e(x). The observational data set then keeps:
- **targeted clients from the SMS arm**, the "sent" group; and
- **untargeted clients from the control arm**, the comparison group.

That is exactly what a retailer who sent by the rule would see. The targeted clients in the *control* arm are hidden from the methods: they show what the sent group would have done without the SMS, so they give the **truth**, the effect on the targeted clients (the ATT).

### Scenarios (D18)
All rules target 30% of clients, so they differ only in how clients are chosen.

| Scenario | Rule | What it tests |
|---|---|---|
| P (positive control) | random 30% | every method should pass; tests the machinery |
| A | top 30% by 90-day spend, hard cut-off | no overlap: matching and weighting have nothing to compare; regression discontinuity at the cut-off |
| B-mild | probability rises with an activity score (90-day receipts and spend), β = 1 | good overlap |
| B-strong | the same score, β = 3 | thin overlap |
| B-hidden | B-strong, but the analyst cannot see the 30- and 90-day variables | an omitted selection variable, the usual real-world position |
| C (attribution) | every client who bought after the SMS is credited to it | the standard dashboard metric |

### Estimators (D20–D21)
1. Naive difference ("SMS vs no SMS").
2. Regression adjustment (OLS imputation).
3. Propensity-score matching (1:1 nearest neighbour, caliper 0.2 SD).
4. Inverse-probability weighting.
5. Doubly robust AIPW.
6. Regression discontinuity: local linear, triangular kernel, robust bias-corrected intervals at bandwidths of ±2.5, ±5 and ±10 percentile points.

All the models use the same 29 pre-period covariates (D19).

### Scoring (D22–D23, D27)
Each scenario is run over **1,000 draws**. Each draw resamples clients within arm, redraws the targeting rule and runs every estimator. The scores are:
- **bias:** the mean error;
- **RMSE:** the typical size of the error;
- **coverage:** how often the 95% interval contains the truth.

A method is **acceptable** if |bias| ≤ 0.5 points (15% of the campaign effect) and coverage is at least 90%. Because the truth is itself estimated, it is recomputed inside every resample, and each bias gets its own interval (D27). For B-hidden, the models are re-run on B-strong's exact draws, so what hiding the variables costs is measured free of noise in the truth.

### Holdout sizing (Q5, D26)
For holdout shares of 1–20% of a 200,039-client list, I compute the CI half-width, the minimum detectable effect, the power to detect +3.32 points, and the incremental buyers forgone. I checked these against 1,000 resamples per share. The same calculation is repeated for the top-30% list, where the effect is only +1.07 points.

## 5. Replication on Hillstrom (Q6, D28–D36)

The same functions run on the Hillstrom MineThatData e-mail experiment: a US apparel retailer, 64,000 customers, randomized thirds. The Mens and Womens e-mails are scored as separate campaigns, with website visits as the primary outcome. The scenarios are rebuilt from the variables that file holds: 12-month spend and recency.

What counts as "the conclusions hold" was fixed before any Hillstrom outcome was compared (D35): six criteria, including at least 20 of 25 pass/fail verdicts agreeing with X5. The replication also found a bug in the regression estimator: a floating-point test for constant columns. It was fixed and covered by a unit test, and a full X5 re-run gave identical results (D36).

## 6. Who responds, and who should get the SMS (Q7–Q8)

- **Segments (D37).** Seven families of client groups were fixed in advance: spend, frequency, basket value, age, gender, card tenure and points redemption. Each family is tested for differences in effect, with a Holm correction across the 7 families. A group is called "put off" only if its effect is significantly negative.
- **Uplift models (D38–D40).** I fitted three models on a 70/30 train/test split, stratified by arm × outcome and reproducible in SQL:
  - a T-learner;
  - class transformation;
  - a causal forest (econml).

  Each uses gradient-boosted trees with cross-validated tuning on the training split only. They are compared with three baselines: purchase probability, 90-day spend and random ranking. Evaluation uses the Qini curve and coefficient and the effect by score decile, with bootstrap intervals.
- **Profit (D41).** Profit at depth k = gross margin × incremental revenue-equivalent − SMS cost × clients sent. An extra purchase is valued at that client's own average past receipt. Base case: 24.6% margin (X5's 2019 gross margin) and 3 ₽ per SMS; varied 15–35% and 1–7 ₽.
- **A more precise profit analysis, added after the first results (D43).** On the test split alone, profit intervals were about ±270,000 ₽, and the pre-registered depth rule recommended a depth even for random ranking, which cannot be right. Three changes, all labelled post-results:
  - every client is scored by cross-fitting, by models that never saw that client, so all 200,039 clients are used;
  - the revenue outcome is CUPED-adjusted;
  - policies are compared with paired bootstrap intervals: the uplift list vs sending to everyone, and vs the spend list.

  The pre-registered results are reported alongside.

## 7. The decision layer

- **Excel** ([`excel/campaign_roi_model.xlsx`](../excel/campaign_roi_model.xlsx), D44):
  - **Live formulas.** Every profit, optimum, break-even and sensitivity cell is a live formula on five inputs. The margin × SMS cost grid uses array formulas, so it needs no Data Table.
  - **Live intervals.** Profit is a straight-line function of incremental revenue, so the stored revenue percentiles give exact profit intervals for any inputs.
  - **Reconciliation.** The build recalculates the file in desktop Excel. A test then checks every profit cell against Python to 0.01 ₽, for all six rankings.
- **Power BI** (D45). It reads only the PostgreSQL `report` schema. `python -m uplift publish` loads that schema and checks the views against Python. The benchmark's bias, RMSE and coverage are computed in SQL from the 97,000 stored draws, and match the Python scorer to 1e-14.

## 8. Reproducibility

- **Seeds and splits.** A fixed seed (20191201) is used everywhere. The train/test split is computed in SQL with a hash, so it never depends on random-number state.
- **One command.** `python -m uplift reproduce` runs every step from the raw files to the published results and re-executes the notebooks, which redraw the charts.
- **Tests.** The suite covers SMD and SRM on toy data, IPW and AIPW recovering a known effect on synthetic data, the profit arithmetic, reproducibility with the fixed seed, and the Excel reconciliation.

## 9. Limitations

- **The outcome is binary,** over an unpublished window. Revenue and profit therefore rest on stated assumptions: an extra purchase is worth one average receipt, plus the margin and the SMS cost.
- **The targeting rules are constructed.** They are realistic, but they are not the retailer's own.
- **Segment and decile intervals are wide.** The best depth is the peak of a noisy curve, so it is reported without an interval, and depths are judged by their paired gains instead.
- **The causal forest is the default ranking only because of post-results analysis (D43).** The pre-registered T-learner is shown in full.
- **The data is 2019 Russian grocery data on active loyalty-card clients.** The methods transfer to other settings; the numbers may not.
