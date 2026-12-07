# Decisions

Each entry records what was decided, why, and what was rejected. Dates are when the decision was made. Facts quoted here come from `docs/data_dictionary.md` or from queries in `sql/`.

## Data cleaning and features (Phase 2)

### D1. Study period and reference date — 2026-12-07
**Decision:** purchase history runs 2018-11-21 21:02 → 2019-03-18 23:40. All features are measured as of a reference date of **2019-03-19 00:00**, the start of the day after the last receipt. "Last 30 / 90 days" means receipts on or after the reference date minus 30 / 90 days. Both dates live in one row of `clean.study_period`, so no query hard-codes them.
**Reason:** the SMS was sent after the history ends (exact date not published), so the end of the history is the latest point at which every feature is certainly pre-treatment.

### D2. Impossible ages — 2026-12-06
**Decision:** ages outside 14–100 become NULL and fall into an "unknown" age band. That is 1,779 of 400,162 clients (0.44%).
**Reason:** values such as −7,491 and 1,901 are entry errors, and no rule can recover the true age. Dropping those clients would remove real customers from the experiment; capping (e.g. to 100) would invent ages.
**Rejected:** dropping rows; winsorising to 14 / 100.

### D3. `first_redeem_date` is partly post-treatment — 2026-12-07
**Decision:** in `clean.clients`, `first_redeem_date` is kept only when it falls before the reference date; later dates become NULL. A flag `redeemed_by_ref_date` records whether the client had redeemed points by then. Counts: 319,740 redeemed before, 44,953 only after (11.2%), 35,469 never.
**Reason:** a redemption after the SMS may itself be caused by the SMS. Using it would leak the outcome into the features. Capped, the column means "first redemption, if it happened in the pre-period", which is what a marketer would have known at send time. The raw value stays available in `raw.clients`.
**Rejected:** capping late dates *at* the reference date (it would turn "redeemed later" into a fake pre-period event); dropping the column (redemption status is a useful engagement signal).
**Note:** 536 clients have a redeem date earlier than their card issue date. No feature uses the gap between the two dates, so these are left as recorded.

### D4. Receipt grain and key — 2026-12-05
**Decision:** a receipt is identified by (`client_id`, `transaction_id`); 28 transaction ids are shared by two clients. Receipt-level columns (`purchase_sum`, points, time, store) are taken once per receipt in `clean.receipts` and `mart.fact_receipt`, never summed over lines. `purchase_sum` is the authoritative receipt total.
**Reason:** these columns repeat on every line of a receipt (verified: no receipt has more than one distinct value of any of them), so summing them over lines multiplies spend by basket size. Line amounts reconcile to `purchase_sum` only approximately, so spend features use `purchase_sum`.
**Consequence:** the mart has a receipt-grain fact table (`fact_receipt`) in addition to the line-grain one.

### D5. Zero-quantity lines — 2026-12-07
**Decision:** keep the 2,707,278 lines with `product_quantity = 0` as real purchases. Do not use quantity as a "units bought" measure; basket size is the number of distinct products on a receipt.
**Reason:** every zero-quantity line is a product with `netto = 1`, no quantity in the data is fractional, and 99.7% of these lines have money paid. The most likely explanation is that goods sold by weight have their weight truncated to a whole number (0.4 kg is stored as 0). The same products also appear with quantities ≥ 1 (1,053 of the 1,330 affected products), which fits that explanation. The data has no documentation that confirms it.
**Rejected:** dropping the lines (they are paid purchases); imputing a quantity (no basis for a value).

### D6. Points and payment columns — 2026-12-07
**Decision:** points spent are stored as negative numbers in the raw data; `clean.receipts.points_spent` flips them to positive. `points_received` = regular + express points received; `points_spent` = regular + express points spent. On lines, a NULL `trn_sum_from_red` (93% of lines) means no part of the line was paid with points and becomes 0.
**Reason:** positive amounts make sums and averages read naturally; the NULL means "nothing paid with points", not "unknown".

### D7. Line-grain fact table — 2026-12-07
**Decision:** `mart.fact_purchase_line` has one row per receipt × product, enforced by a primary key on (`receipt_key`, `product_key`). Source lines map one-to-one onto it.
**Reason:** a declared, enforced grain prevents double counting in Power BI and in feature queries. With the receipt key (`client_id`, `transaction_id`), no receipt lists a product on more than one line, so no lines need merging; if a future load broke this, the primary key would make the build fail rather than silently double count.
**Correction (same day):** an earlier profile grouped by `transaction_id` alone and reported two receipts listing a product twice; both were transaction ids shared by two clients. The first version of this table summed such lines with a GROUP BY over all 45.8M rows; it merged nothing and was removed, which also cut the build time of the step.

### D8. Gender — 2026-12-07
**Decision:** keep F, M and U ("unknown", 46% of clients) as three levels.
**Reason:** U is too large to drop or impute, and whether a client gave their gender may itself relate to engagement.

### D9. Client scope of features — 2026-12-07
**Decision:** `mart.client_features` covers all 400,162 clients with purchase history; every experiment analysis restricts to the 200,039 clients in `uplift_train` through `mart.fact_experiment`. `uplift_test` clients are never used for any estimate.
**Reason:** building features once for everyone costs little and keeps one definition. The restriction to labelled clients happens at the analysis step.

### D10. Train/validation split for uplift models — deferred
**Decision:** the `split` column in `fact_experiment` is added in Phase 5, when the uplift models are specified, not now.
**Reason:** the split ratio and stratification belong with the modelling decisions, and Phases 3–4 use the full experiment.

## Experiment readout (Phase 3) — pre-registered 2026-12-07, before any outcome was compared between arms

### D11. Randomization gate
**Decision:** the experiment is analysed as randomized only if both checks pass:
1. **Covariate balance:** |standardized mean difference| < 0.1 for every pre-specified covariate (D12). SMD = (mean in SMS arm − mean in control arm) / √((variance SMS + variance control) / 2); for a category level, the means are proportions.
2. **Sample-ratio mismatch (SRM):** a chi-square goodness-of-fit test of the arm sizes against a 50/50 split, failing if p < 0.001.
If either fails, no effect is reported until the cause is found.
**Reason:** no source states how X5 assigned the SMS, so randomization must be tested, not assumed. The 0.1 SMD threshold is the usual rule of thumb (Austin 2009). The SRM threshold is strict because SRM is a single check on a very large sample, where even tiny assignment bugs show up, and a false alarm would block the whole project. The intended ratio is not published; the sklift documentation describes the treatment share as about 0.5, so 50/50 is tested.

### D12. Covariates
**Decision:** balance is checked on all pre-period features in `mart.client_features`: recency, frequency (total, 30-day, 90-day), spend (total, 30-day, 90-day), average and median receipt value, basket size, average days between receipts, points received and spent, share of receipts with points spent, store count, own-brand share, alcohol share, days since card issue, days since first purchase, plus each level of gender, age band and `redeemed_by_ref_date`. The same set is used for regression adjustment (D15), with heavy-tailed counts and amounts (frequency, spend, receipt values, points, store count) entered as log(1 + x), and age entered through its bands (so the 1,779 unknown ages need no imputation). Missing values in the two variables that can be missing (average days between receipts: single-receipt clients; product shares: 3 clients) are set to 0 with a missing-indicator column.
**Reason:** every variable is measured before the SMS, so adjusting for it cannot bias the estimate; using all of them avoids choosing covariates after seeing results.

### D13. Primary estimate and intervals
**Decision:** the primary estimate is the average treatment effect on all 200,039 labelled clients: ATE = P(buy | SMS) − P(buy | no SMS), in percentage points. Two 95% intervals are reported: Wald (unpooled standard error) and bootstrap percentile with 2,000 resamples drawn within each arm (arm sizes fixed), seed 20191201.
**Pipeline check:** the result must reproduce the publicly reported purchase rates of 63.65% (SMS) and 60.33% (control), a difference of +3.32 pp, to two decimals. Any gap is investigated before going further.

### D14. CUPED
**Decision:** a CUPED estimate uses one pre-specified covariate, the number of receipts in the last 30 days (`frequency_30d`): Y_adj = Y − θ(X − mean X), θ = cov(X, Y) / var(X) on the pooled sample.
**Reason:** CUPED's covariate should be the pre-period version of the outcome. The binary analogue, "bought in the last 30 days", is 1 for every client in this data, so it carries no information; the count of recent receipts is the closest informative version.

### D15. Regression adjustment
**Decision:** two adjusted estimates, both with the D12 covariates:
1. **Linear probability model with treatment × centred-covariate interactions** (Lin 2013), heteroscedasticity-robust HC2 standard errors. The treatment coefficient is the ATE.
2. **Logistic regression** (treatment + covariates, no interactions), with the ATE taken as the average marginal effect of treatment (average over all clients of the predicted probability with SMS minus without), delta-method standard error.
For each, report the estimate, its 95% CI and the variance reduction, 1 − (SE adjusted / SE unadjusted)².
**Reason:** under randomization, adjustment does not change what is estimated, only its precision. Lin's interacted model cannot reduce precision asymptotically, even when the linear model is wrong; the logistic version respects the 0–1 outcome. The headline number stays the simple difference (D13), with adjusted versions shown alongside.

### D16. Per-segment ground truth
**Decision:** segment-level experimental effects are computed in Phase 4 (for each targeting scenario's targeted group) and Phase 5 (pre-registered segments, Holm correction), not here.

## Observational benchmark (Phase 4) — pre-registered 2026-12-08, before any benchmark estimate was computed on the experiment's outcomes

The question (Q3, Q4): if a retailer targets an SMS at chosen customers and has no control group, how far are the usual measurement methods from the true effect, and which one should be the standard? The experiment gives the true effect, so each method can be scored.

### D17. Construction of an observational data set
**Decision:** a targeting rule gives every labelled client a probability e(x) of being targeted (0 or 1 for a deterministic rule). In one draw, each client is targeted with probability e(x). The observational data set keeps **targeted clients from the SMS arm** (the "sent" group) and **untargeted clients from the control arm** (the comparison group); the rest are discarded. This is what the retailer would see had it sent the SMS by the rule: everyone targeted received it, nobody else did.
**Truth:** the experimental effect among the clients the rule targets (the ATT), from the random split inside that group: the difference between arm purchase rates with each client weighted by e(x). For a 0/1 rule this is the plain difference inside the targeted group. It is reported with its own 95% CI.
**Reason:** because the SMS arm and control arm are random halves, the targeted SMS-arm clients are exactly the sent group, and the targeted control-arm clients show what that group would have done without the SMS; the observational methods never see them.

### D18. Scenarios
All rules target 30% of clients, so the scenarios differ only in *how* clients are chosen. All rules use only pre-period features.
- **P — positive control:** random 30% (e = 0.3 for everyone). Every estimator should be unbiased with ~95% coverage; this tests the machinery. Truth = the overall ATE.
- **A — deterministic top 30% by 90-day spend:** targeted if the client's percentile rank of `monetary_90d` among the 200,039 labelled clients is ≥ 70 (the top 60,011; no ties at the cut-off). Overlap fails by construction, so matching and weighting are expected to fail. Also scored with regression discontinuity (D21).
- **B — probabilistic targeting on an activity score.** Score s = mean of the standardized log(1 + 90-day receipts) and log(1 + 90-day spend), rescaled to mean 0, SD 1. e(x) = logistic(α + β·s), α solved so mean e = 0.30.
  - **B-mild, β = 1:** e ranges 0.02–0.72 between the 1st and 99th percentile of clients; overlap is good.
  - **B-strong, β = 3:** e ranges 0.00–0.98; close to deterministic at the extremes, overlap is thin.
  These spreads were computed from the features alone, before any outcome was used.
- **B-hidden — the B-strong rule, analysed without the targeting variables:** the same targeted group as B-strong, but the analyst's models do not see the 30- and 90-day features (receipts and spend), only lifetime totals, basket, points, tenure and demographics (D19). This is the usual real-world position: the CRM team's selection score is not in the analyst's data set, only things correlated with it.
**Reason:** 90-day spend and frequency are the most common bases for "best customer" targeting, and recency is nearly constant in this data (every client bought in the last 23 days), so it cannot drive a rule. The two β values bracket a loose and a strict selection.
**Rejected:** pre/post and difference-in-differences (the outcome window is unpublished and the pre-period analogue of the outcome is 1 for everyone); a recency rule.
**Note:** in A, B-mild and B-strong, targeting depends only on variables the analyst has (D19), so "no hidden confounding" holds by construction; these scenarios test overlap, functional form and estimator mechanics. B-hidden breaks that assumption on purpose, to measure what an omitted selection variable costs (added at the project owner's request, 2026-12-08).

### D19. Covariates for the estimators
**Decision:** the D12 covariate matrix, with indicator columns held by fewer than 30 of the 200,039 clients dropped (this drops only `product_shares_missing`, 2 clients: in a resample it can single out one client, whose leverage of 1 breaks robust standard errors), standardized to mean 0 and SD 1. 29 columns. The same matrix is used for every model in P, A, B-mild and B-strong. **B-hidden** uses the same matrix minus the four 30/90-day columns (`log1p_frequency_30d`, `log1p_frequency_90d`, `log1p_monetary_30d`, `log1p_monetary_90d`): 25 columns.

### D20. Estimators (all target the ATT)
1. **Naive difference:** purchase rate of the sent group minus that of the comparison group; Wald SE. This is what a dashboard comparing "SMS vs no SMS" customers reports.
2. **Regression adjustment (OLS imputation):** fit purchase ~ covariates on the comparison group by OLS, predict each sent client's no-SMS purchase probability, ATT = mean(observed − predicted) over the sent group. SE = residual variance of the sent group / n + HC2 coefficient uncertainty at the sent group's mean covariates.
3. **Propensity-score matching:** logistic propensity model (scikit-learn defaults: L2, C = 1, on the standardized covariates), 1:1 nearest-neighbour matching on the log-odds with replacement, caliper 0.2 SD of the log-odds (Austin 2011); sent clients with no match inside the caliper are dropped (the share matched is reported). Abadie–Imbens (2006) variance with each comparison client's outcome variance from its nearest comparison neighbour; propensity estimation is ignored in the SE.
4. **Inverse-probability weighting:** same propensity model, clipped to [0.01, 0.99]; sent clients weight 1, comparison clients weight e/(1 − e), normalized; linearized SE.
5. **Doubly robust (AIPW):** the IPW weights applied to residuals from a logistic outcome model fitted on the comparison group; linearized SE ignoring nuisance estimation. No cross-fitting (parametric models, ~10^5 rows).
6. **Regression discontinuity** (Scenario A only): D21.
All intervals are 95%, estimate ± 1.96 SE (the RD interval as in D21).

### D21. Regression discontinuity at the Scenario A cut-off
**Decision:** running variable = percentile rank of 90-day spend (0–100), cut-off 70. Sharp RD by local linear regression with separate slopes either side and a triangular kernel, with two intervals at each bandwidth:
- **conventional:** local-linear estimate ± 1.96 HC1 SE;
- **robust bias-corrected** (Calonico, Cattaneo & Titiunik 2014) with pilot bandwidth equal to the main bandwidth, for which the bias-corrected estimate and robust SE equal the local-quadratic estimate and its HC1 SE. This is the interval current RD practice reports; the conventional one is kept to show what a typical analyst would get.
**Primary: robust bias-corrected, bandwidth ±5 percentile points; sensitivity ±2.5 and ±10.**
**RD truth:** the experimental effect for clients within ±5 points of the cut-off (both arms, both sides). RD is scored against this local truth *and* against the Scenario A ATT, because the RD estimates the effect at the margin, while the business question is the effect on everyone targeted.
**Rejected:** a data-driven MSE-optimal bandwidth. It would need the `rdrobust` package (not in the pinned environment) and would choose a different bandwidth in each draw, which mixes bandwidth selection into the scoring; three fixed, pre-registered bandwidths make the sensitivity visible instead. With the percentile running variable each side of a ±5 band holds about 10,000 clients (≈5,000 in the observational data), so the fixed bandwidths are not starved of data.

### D22. Draws and scoring
**Decision:** for each scenario, **1,000 draws**. Each draw resamples clients with replacement within each experiment arm (arm sizes fixed), then draws the targeting rule afresh, builds the observational data set and runs every estimator. Seed 20191201, with an independent stream per scenario derived from its name.
Scoring is against the full-sample truth (the parameter of the resampling world): **bias** = mean(estimate) − truth; **RMSE** = √mean((estimate − truth)²); **coverage** = share of draws whose 95% CI contains the truth. Monte Carlo standard errors are reported (with 1,000 draws, ±0.7 pp on a 95% coverage). Overlap and balance are reported once per scenario on the full sample: propensity distributions by group, share of sent clients matched, effective sample size of the IPW weights, and SMD of every covariate before and after matching and after weighting.
**Caveat stated with results:** the truth is itself estimated from the experiment; its CI is shown next to every bias, and a bias smaller than that uncertainty is not distinguishable from zero.

### D23. Acceptability rule (for Q4's measurement standard)
**Decision (approved by the project owner, 2026-12-08):** a method is **acceptable** in a scenario if |bias| ≤ 0.5 pp and coverage ≥ 90%. 0.5 pp is 15% of the +3.32 pp campaign effect, about the error at which a campaign's ROI conclusion could flip at typical SMS costs.

### D24. Attribution gap (Q2, Scenario C)
**Decision:** for a campaign, **attributed buyers** = every sent client who bought afterwards (the "conversions after send" a campaign report credits); **incremental buyers** = experimental effect among the campaign's clients × number sent. Revenue-equivalent: each buyer weighted by their pre-period average receipt value (the outcome is binary, so this is an assumption, not observed revenue). Report both counts, both revenue-equivalents and the inflation factor attributed / incremental, with percentile bootstrap CIs (2,000 resamples within arm). Two campaigns: (1) the experiment's actual send (all SMS-arm clients); (2) Scenario A's top-30% campaign.

### D25. Converting bias into money
**Decision:** a bias of b pp means a report states b/100 × n targeted incremental buyers that did not happen (or misses them). It is shown per 100,000 clients targeted, in buyers and in revenue-equivalent (× mean pre-period average receipt value of the scenario's targeted clients). Margin is applied only in the Excel model (Phase 6).

### D26. Holdout sizing (Q5)
**Decision:** for a campaign list of N = 200,039 clients (the experiment's size) and holdout shares 1, 2, 5, 10, 15 and 20%: Wald SE and CI half-width of the effect, minimum detectable effect at 80% power (two-sided 5%), power to detect the observed +3.32 pp, and incremental buyers forgone (holdout size × 3.32 pp), using the experiment's arm purchase rates. Checked empirically with 1,000 resamples per share (with replacement within arm, since a 90% SMS share of 200,039 exceeds the 99,981 SMS-arm clients): mean CI half-width, coverage of +3.32 pp, share significant.

## Added after the Phase 4 results (2026-12-08)

None of these changes a pre-registered estimator, scenario, metric or the acceptability rule (D17–D26); they add uncertainty and context to the results.

### D27. Intervals on each measured bias, a paired hidden-variable comparison, and holdout sizing for a targeted list
**Decision:**
1. **Bias intervals.** The experimental truth is recomputed inside every bootstrap resample (same seeds, so the same clients). The standard deviation of (estimate − truth) across the 1,000 resamples is the sampling SE of a measured bias, including the noise of the experimental truth; each bias is reported with a 95% interval, and called real only if that interval excludes 0. RD is scored the same way against the near-cut-off truth.
2. **Paired B-hidden comparison.** B-hidden's models are re-run on exactly B-strong's resamples and rule draws. Both scenarios then have the same truth in every draw, so the per-draw difference between the two estimates of a method measures what hiding the targeting variables costs, free of the truth's noise.
3. **Holdout for a targeted list.** The D26 formula is also applied to the Scenario A list (60,011 clients, effect +1.07 pp), at holdout shares 5–50%.
**Reason:** a measured bias of 0.3–0.5 pp is the same size as the experimental truth's own noise (±0.3–0.6 pp), so the pre-registered point bias alone cannot say whether such a bias is real; the RD truth in particular is noisy (±1.2 pp). The paired comparison answers the B-hidden question the unpaired one could not. The targeted-list holdout shows that holdout size depends on the expected effect, which the 200,039-client calculation alone hides.
**Effect on conclusions:** under the pre-registered rule, propensity matching passes in B-hidden (bias +0.45 pp, coverage 92.7%), but the paired comparison shows its estimate moves by the same +0.48 pp as IPW and AIPW (whose moves of +0.52 and +0.50 pp are clearly non-zero). The write-up reports the rule's verdict and this caveat side by side.
