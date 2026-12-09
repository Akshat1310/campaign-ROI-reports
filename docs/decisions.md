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

## Hillstrom replication (Phase 4b) — pre-registered 2026-12-08, before any Hillstrom outcome was compared between arms

The question (Q6): do the Phase 4 conclusions hold for a different retailer, channel and country? The Hillstrom MineThatData experiment (a US multichannel apparel retailer, 2008, e-mail) is run through the same benchmark code. Only the randomization gate below was run before this section was written: it uses no outcome.

### D28. Data, campaigns and outcomes
**Decision:**
- **Two campaigns, scored separately:** the Mens e-mail (21,307 customers) and the Womens e-mail (21,387), each against the shared no-e-mail arm (21,306). They are different creatives with possibly different effects; pooling them would make the truth an average of two campaigns that a marketing team would never run together.
- **Primary outcome: `visit`** (visited the website in the two weeks after the e-mail). **Secondary: `conversion`** (bought in the two weeks) and **`spend`** (dollars spent in the two weeks), used for the readout and the attribution gap (D33), not for the benchmark.
- **Reason for visit:** the benchmark needs a truth among the targeted 30% (≈6,400 customers per arm) that is precise relative to a 15% error. Purchase is the closer analogue of X5's outcome, but the purchase rate over all 64,000 customers, arms pooled (computed for this choice; no arm comparison), is 0.90%; with ≈6,400 per arm its truth SE would be ≈0.17 pp, about as large as any plausible e-mail effect on a 1% base, so no bias could be told from zero. The pooled visit rate is 14.7%, giving a truth SE of ≈0.6 pp, comparable to X5's precision.
- **Data handling:** the author's original CSV is loaded (`raw.hillstrom`); the scikit-uplift copy holds identical rows. The file has no customer id; `customer_key` numbers rows in file order. 6,562 rows repeat an earlier row on all 12 columns; with coarse features and 7,947 customers at the $29.99 minimum spend, identical rows are expected from different customers, so all rows are kept. `zip_code` "Surburban" is spelled "Suburban" in `mart.v_hillstrom_customers`.
- **Randomization gate (D11 thresholds), run 2026-12-08 before this section:** SRM against equal thirds χ² = 0.20, p = 0.90; per campaign against 50/50, p = 0.996 (Mens) and 0.70 (Womens). Max |SMD| over the 15 covariates (D30): 0.016 (Mens), 0.014 (Womens). **Pass.**
- **Readout per campaign and outcome:** difference in means with Wald 95% CI (D13), and the Lin (2013) regression adjustment on the D30 covariates (D15). No pipeline check against published rates: the author published none (checked 2026-12-08 on the challenge post and its "best answer" follow-up).

### D29. Scenarios
The X5 scenarios (D18), rebuilt from what the Hillstrom file holds. **Rules are computed once on the whole 64,000-customer file**, as a CRM team scores its customer file, then each campaign's two arms are taken from it. All rules target 30%.
- **P — positive control:** random 30%.
- **A — top 30% by 12-month spend (`history`):** running variable = percentile position of 12-month spend on the file, 0–100, with tied amounts sharing the lowest position of their group, so a cut-off never separates customers who spent the same. Cut-off = the position of the customer at 70% of the file. Two customers share the boundary amount ($281.21), so 19,201 customers (30.002%) are targeted. RD at this cut-off (D31).
- **B — probabilistic targeting on an RFM score:** s = mean of standardized log(1 + 12-month spend) and standardized −recency (months since the last purchase, so recent = high), rescaled to mean 0, SD 1; e(x) = logistic(α + β·s), α solved so mean e = 0.30. **B-mild β = 1** (e from 0.05 to 0.74 between the 1st and 99th percentile), **B-strong β = 3** (0.00 to 0.99). The file has no purchase counts, so recency replaces X5's frequency; spend plus recency is the classic RFM basis for "best customer" lists, and both variables vary widely here (recency 1–12 months).
- **B-hidden:** the B-strong rule; the analyst's models do not see exact 12-month spend or recency, only the 12-month spend band (7 levels), the merchandise and new-customer flags, area and channel. As in X5, the analyst holds a coarser correlate of the selection score, not the score itself.

### D30. Covariates
**Decision:** log(1 + 12-month spend), recency in months, `mens`, `womens`, `newbie` flags, dummies for spend band (6), area (2) and channel (2), first level dropped: 15 columns, standardized, with the D19 rule for rare indicators (none is dropped). **B-hidden:** the same minus log(1 + 12-month spend) and recency: 13 columns.

### D31. Estimators, draws and scoring
**Decision:** exactly D20–D22 and the D27 additions (bias intervals from the truth recomputed in each resample; B-hidden paired with B-strong), run by the same functions in `uplift.benchmark`. 1,000 draws per scenario per campaign, seed 20191201 offset by a hash of the campaign name, so the two campaigns' draws are independent.
**RD:** robust bias-corrected at ±5 percentile points primary, as in X5, for comparability; sensitivity ±2.5, ±10 and **±20**. The extra ±20 is added before results because a Hillstrom campaign has about a fifth of X5's customers, so ±5 holds only ≈2,100 customers in the observational data and is expected to be very imprecise. RD truth: experimental effect within ±5 points of the cut-off.

### D32. Acceptability rule
**Decision:** a method is acceptable if **|bias| ≤ 15% of the campaign's overall experimental visit effect** and coverage ≥ 90%. In X5 the approved 0.5 pp threshold is 15% of +3.32 pp; Hillstrom's effects are of a different size, so the same relative standard is used (fixed as a formula now, evaluated once the effect is known). The D27 test (does the bias interval exclude 0) is reported alongside, as in X5.

### D33. Attribution gap in observed dollars
**Decision:** D24 for each campaign, for (1) the actual send (every customer in the e-mail arm) and (2) Scenario A's top-30% list: attributed vs incremental **visitors**, **buyers** and **revenue**, with inflation factors and percentile bootstrap CIs (2,000 resamples within arm). Revenue uses the observed two-week `spend` (spend > 0 exactly when conversion = 1, checked in `sql/04_checks/03_hillstrom.sql`): attributed revenue = all spend by e-mailed customers in the window; incremental revenue = (mean spend e-mailed − mean spend control) × number e-mailed. Unlike X5, no revenue assumption is needed.

### D34. Holdout sizing
**Decision:** the D26 formula for a campaign list of 64,000 customers (the file) at holdout shares 1–20%, on visit, for each campaign; plus the top-30% list (19,201) at 5–50%. Formula only: in X5 it matched 1,000 resamples per share to three decimals.

### D35. What counts as "the conclusions hold" (Q6)
Fixed before results, so the replication cannot be judged generously afterwards. For each campaign, compared with X5:
1. **Naive report overstates:** the naive difference is above the truth in every targeted scenario (A, B-mild, B-strong, B-hidden) with coverage < 50%.
2. **Positive control works:** every method acceptable in P.
3. **Same verdicts:** the acceptable / not acceptable grid (5 methods × 5 scenarios) agrees with X5's in at least 20 of 25 cells; every disagreement is listed and explained.
4. **Hard cut-off defeats adjustment:** in A, none of regression, matching, IPW or AIPW is acceptable against the ATT.
5. **Hiding the targeting variables shifts the adjusted methods:** in the paired B-hidden comparison, the IPW and AIPW shifts have 95% intervals excluding 0, in the same direction as X5 (upward).
6. **RD is valid at the cut-off:** the bias of the primary RD against the near-cut-off truth has an interval containing 0.
Each item is reported as holds / does not hold for each campaign. Separately, the targeted-group effect is compared with the overall effect (in X5 the top 30% responded less); that is a finding about customers, not about methods, and is not a replication criterion.

## Added after the Phase 4b results (2026-12-08)

### D36. Regression adjustment: constant columns are dropped with an exact test
**Problem found in the first Hillstrom run:** in Scenario A the comparison group is every customer below the spend cut-off, so the four top spend-band dummies are 0 for all of them. D20's regression adjustment already dropped columns constant in the comparison group, but tested this with the floating-point standard deviation, which for a constant standardized column can be ~1e-17 rather than exactly 0. The columns were kept, the design was singular, and the estimates exploded (mean bias 3.8 × 10¹² pp in both campaigns).
**Decision:** the test is now max − min > 0, which is exact. This is the behaviour D20 already intended (and what R's `lm` does by aliasing such columns); the estimator is unchanged. A unit test fails on the old code and passes on the new.
**Effect:** Hillstrom Scenario A regression bias is now +3.2 pp (Mens) and +3.3 pp (Womens), still failing. Every other cell of the Hillstrom bias and coverage tables is the same as in the first run (compared on the scored tables; the first run's draw files were overwritten). The X5 benchmark was re-run in full with the fix (`python -m uplift benchmark`, 22 min) and all seven X5 result files are identical to the pre-fix files, value for value (31,000 draws, truths, paired draws, attribution and holdout), so no X5 figure changes.

## Heterogeneity, uplift models and profit (Phase 5) — pre-registered 2026-12-08, before any segment, model or profit result was computed on the experiment's outcomes

The questions: who responds to the SMS, and is anyone put off (Q7); how many customers deep should the retailer go to maximise profit, and how sensitive is that depth to SMS cost and margin (Q8). Known before this section was written: the overall effect (+3.32 pp, Phase 3) and the effect in the top 30% by 90-day spend (+1.07 pp) and within ±5 points of that cut-off (Phase 4). No other subgroup effect has been computed. Segment sizes below come from the features alone.

### D37. Pre-registered segments (Q7)
**Decision:** seven segment families, each a partition of the 200,039 labelled clients, defined in SQL on pre-period features (`mart.v_experiment_segments`):
1. **90-day spend quintile** (ranked, no ties at the cut-offs for a continuous amount). *Not blind:* Phase 4 showed the top 30% responds less; the family is kept because the profit question needs the full gradient, and its result is labelled as a confirmation, not a discovery.
2. **90-day receipt count band:** ≤ 5, 6–10, 11–15, 16–24, ≥ 25 (the quintile cut-offs of an integer count; bands rather than NTILE so clients with the same count are never split).
3. **Average receipt value quintile.**
4. **Age band:** 14–24, 25–34, 35–44, 45–54, 55–64, 65+, unknown (883 clients; reported, with a wide interval).
5. **Gender:** F, M, U.
6. **Card tenure tertile:** days since card issue < 369, 369–583, > 583.
7. **Redeemed points before the reference date:** yes (80%) / no.
**Tests:**
- **Primary, per family:** a Wald χ² test that the effect is equal across the family's levels (difference in purchase rates per level, unpooled variances). Holm correction across the 7 families, α = 0.05.
- **Secondary, per segment:** effect with 95% Wald CI and a Holm-adjusted p-value for H0: effect = 0, across all 30 segments together (written as 34 when pre-registered; the families have 5 + 5 + 5 + 7 + 3 + 3 + 2 = 30 levels, and the correction was always computed over all of them; corrected 2026-12-08). A segment is called **put off** only if its effect is negative with Holm-adjusted p < 0.05; a negative point estimate alone is reported as such, not as harm.
**Reason:** the families are the variables a CRM team can target on and that marketing commonly assumes drive response (value, frequency, basket, demographics, loyalty engagement). Testing heterogeneity per family first asks the decision-relevant question ("does targeting on this variable matter?") with only 7 tests; Holm controls the family-wise error without assuming independence.
**Rejected:** searching for the best-responding subgroup (that is what the uplift models do, on a held-out split, D39–D40); finer cuts (deciles would give 70+ segments with intervals too wide to act on).

### D38. Train/test split (resolves D10)
**Decision:** a `split` column in `mart.fact_experiment`: 70% `train`, 30% `test`, stratified exactly by treatment × target: inside each of the four strata, clients are ordered by MD5('20191201' || `client_id`) and the first 30% (rounded down) go to `test`. Reproducible in SQL, with no random-number state. All model fitting and tuning use `train`; `test` is used once, for the final evaluation (D40) and the profit curve (D41).
**Reason:** about 60,000 test clients give a Qini and profit curve with usable precision for a ~3 pp effect; one untouched test set is the simplest guarantee that the evaluation is not tuned to.

### D39. Models and baselines
**Decision:** features = the D19 covariate matrix (29 columns; unstandardized is fine for trees). Base learner = scikit-learn `HistGradientBoostingClassifier`, hyperparameters chosen by 5-fold cross-validated log loss on `train` for each model's own target, over learning rate {0.05, 0.1} × max leaf nodes {15, 31} × min samples per leaf {200, 1,000}, with early stopping.
- **Uplift models:** (1) **T-learner** (one classifier per arm; uplift = difference in predicted purchase probability); (2) **class transformation** (Z = 1 if treated and bought or control and did not buy; uplift = 2·P(Z = 1) − 1; valid because the arms are 50/50, SRM p = 0.86); (3) **causal forest** (econml `CausalForestDML`: honest generalized random forest on the residualized outcome, 1,000 trees; outcome nuisance = `HistGradientBoostingRegressor` with early stopping; treatment nuisance = the constant 50/50 assignment probability, since assignment is randomized; 5-fold cross-fitting; `min_samples_leaf` and `max_features` chosen by econml's built-in out-of-sample R-loss `tune` on `train`).
- **Baselines (what marketing does without uplift):** rank by **predicted purchase probability** (one classifier on purchase, arms pooled, treatment ignored), by **90-day spend**, and **random**.
**Reason:** the T-learner and class transformation are the two standard meta-learner families; the causal forest is the most widely used tree method built for treatment effects (it splits on effect heterogeneity, not on purchase), which the replicated public X5 work mostly lacks. scikit-uplift 0.6 has no uplift tree and causalml does not build on this machine. **Rejected:** an S-learner (treatment as one feature of a single booster; trees often ignore a weak treatment feature and shrink uplift to zero). Third model, segment families and SMS cost base approved by the project owner, 2026-12-08.

### D40. Evaluation (on `test` only)
**Decision:** for every model and baseline: Qini curve and Qini coefficient (area between the model's curve and random targeting, scikit-uplift's `qini_auc_score`); uplift at 10, 20, 30 and 50% depth; observed effect by decile of the score with 95% Wald CIs (this table feeds the Excel model). Uncertainty: 1,000 bootstrap resamples of `test` within arm; each model's Qini is compared with the spend baseline's by a paired bootstrap difference. **Put off, from the models:** the observed effect in the bottom score decile with its CI.
**Model choice for targeting:** the model with the highest Qini coefficient on `test`; if its paired interval against the best other model contains 0, the simpler model is preferred (T-learner over class transformation over the third model).

### D41. Profit curve (Q8)
**Decision:** clients in `test` are ranked by a score; for depth k (1% steps), with n_k targeted out of a list scaled to N = 200,039:
- **incremental revenue-equivalent(k)** = (mean of v·y in the SMS arm − mean of v·y in the control arm) among the top k, × n_k, where y = purchase and v = the client's pre-period average receipt value (the D24 convention: an incremental purchase is worth one of that client's average receipts);
- **profit(k)** = gross margin × incremental revenue-equivalent(k) − SMS cost × n_k.
**Assumptions:** gross margin **24.6%** (X5 Retail Group full-year 2019, IAS 17), varied 15–35%; SMS cost **3 ₽** per message, varied 1–7 ₽ (no dated 2019 price was found; current Russian bulk prices are about 1.5–6.5 ₽). The mean average receipt value of the labelled clients is 496 ₽, so the base-case margin per incremental purchase is ≈ 122 ₽ and the **break-even uplift** = SMS cost / (margin × value) ≈ 2.5 pp.
**Outputs:** profit by depth for every model and baseline; the optimal depth and its profit with a bootstrap distribution of the optimum (the argmax of a noisy curve is biased upward, so the depth is reported as an interval, and the **recommended depth** is the shallowest depth k whose paired bootstrap 95% interval of profit(k) − profit(k̂), k̂ = the full-`test` argmax, contains 0: the same profit within noise for fewer messages); a margin × SMS-cost grid of optimal depth and profit, which the Excel model reproduces exactly (D42).
**Limitation stated with results:** the outcome is a purchase, not incremental revenue; valuing it at one average receipt is an assumption, and the margin and SMS cost are external.

### D42. Excel reconciliation
**Decision:** the uplift-by-decile and profit-by-depth tables are exported once from Python; the Excel model recomputes profit, optimal depth and break-even uplift with formulas, and a test asserts that Excel's values equal Python's to the rouble.

## Added after the Phase 5 results (2026-12-08)

None of these changes a pre-registered segment, model, metric or assumption (D37–D42). The pre-registered single-split results stay primary and are reported in full; these additions are labelled as post-results wherever they appear.

### D43. A more precise profit analysis and the decisions it must answer
**Problem found in the first run:** on the 60,009 test clients, scaled to a 200,039-client list, the 95% interval of profit at any depth is about ±270,000 ₽, because the revenue-equivalent outcome (purchase × the client's average receipt value) varies a lot between clients. The D41 rule ("the shallowest depth whose profit is not distinguishable from the maximum") therefore picks very shallow depths for every score, including random ranking (8%), which has no information about who responds. A rule that recommends a depth for a random ranking is not measuring anything, so its output cannot be the recommendation.
**Decision (approved by the project owner, 2026-12-08):**
1. **Compare the decisions a marketing team actually faces, with paired bootstrap intervals** on the same resamples: (a) uplift targeting at depth k vs sending to everyone, for every k; (b) the selected model's top 30% vs the top 30% by 90-day spend (the "best customers" campaign of Scenario A); (c) sending to everyone vs sending to nobody. These differences are paired, so much of the noise they share cancels.
2. **CUPED on the revenue-equivalent outcome:** within each depth, the arm difference in v·y is adjusted by the client's pre-period average receipt value v: difference − θ·(difference in mean v), θ = cov(v, v·y) / var(v) pooled over both arms in that depth. v is measured before the SMS, so under randomization the adjustment cannot bias the estimate; it only removes noise (the same argument as D14).
3. **Cross-fitted scores for all 200,039 clients:** 5 folds, stratified by treatment × target (seed 20191201); each fold is scored by every model trained (with the D39 tuning) on the other four folds, so no client is scored by a model that saw them. Evaluation then uses all clients, about 3.3× the test split. The models in different folds differ slightly; that is standard for cross-validated uplift evaluation and is stated with the results.
4. **The D41 rule is re-applied** on the cross-fitted, CUPED-adjusted curves, and **random ranking is the positive control:** the rule is trusted only if, for random ranking, it does not recommend a depth far below the full list (in expectation random targeting's profit is a straight line, so its best depth is 0% or 100%).
**Reported:** the pre-registered single-split results (including the rule's failure), then the D43 results, side by side. The model is still chosen by the D40 rule on the test split.
**Rejected:** dropping the revenue weighting and valuing every incremental buyer at the list's mean receipt value (less noisy, but it ignores that persuadable clients have smaller baskets: in the first run, the causal forest's top decile averages 305 ₽ against about 496 ₽ overall); choosing a new depth rule after seeing which depths it picks.

## Excel model and Power BI (Phase 6) — recorded 2026-12-08, before the workbook was built

### D44. Which results feed the Excel model, and how it stays equal to Python
**Decision (approved by the project owner, 2026-12-08):**
1. **The ranking is an input.** The workbook carries the D43 cross-fitted, CUPED-adjusted profit curves of all six rankings (causal forest, T-learner, class transformation, purchase probability, 90-day spend, random) for all 200,039 clients, and a drop-down on `Inputs` selects the ranking that the `Profit`, `Sensitivity` and `Uplift_by_decile` sheets follow. **Default: causal forest**, the only ranking whose profit beats sending to everyone with a paired 95% interval above 0 (D43). Every sheet states that this choice was made after the results, and a `Preregistered` sheet reproduces the pre-registered T-learner test-split curve (D40–D41) with the same live inputs.
2. **Intervals move with the inputs.** Profit at depth k is margin × R(k) − cost × n(k), where n(k) is fixed by the depth and only the incremental revenue-equivalent R(k) is resampled. For a positive margin this is an increasing affine function of R(k), so its bootstrap percentiles are margin × percentile(R) − cost × n(k), exactly. The export therefore stores the 2.5th and 97.5th percentiles of R(k), of R(k) − R(send to everyone) and of R(k) − R(90-day spend list at the same depth), from the D43 resamples (same seed, same resamples). The workbook turns them into intervals for any margin, SMS cost and list size. At the base assumptions they must equal the D43 intervals already reported. The optimal depth is an argmax, which has no such shortcut, so the workbook shows it as a point estimate. Whether a depth beats sending to everyone is judged by its paired interval, as in D43.
3. **Live formulas only.** Data sheets hold exported numbers; every profit, optimum, break-even and sensitivity cell is a formula on named input ranges. Optimal depth and maximum profit in the margin × cost grid use array formulas over the stored curve, so the grid works without Excel's Data Table feature. Break-even uplift = SMS cost / (margin × mean receipt value) and the break-even SMS cost of a depth = margin × R(k) / n(k), both closed-form.
4. **Reconciliation (D42).** The build recalculates the workbook in desktop Excel, so the saved file carries Excel's own computed values. A test reads those values and asserts that they equal Python's (`uplift.profit`) to 0.01 ₽ for profit, and exactly for the optimal depth. The test covers all six rankings and the full margin × cost grid, plus the pre-registered sheet against the Phase 5 files.
5. **Decile profit comes from the curve.** On `Uplift_by_decile`, the profit added by each decile is the profit-curve difference between consecutive 10% depths, so the deciles add up to the curve. The decile effects on purchase rate (with Wald CIs) are the D40 table, computed on the cross-fitted scores.

**Rejected:** feeding only the pre-registered T-learner curve. It is shown in full, but its profit intervals (±270k ₽) cannot support a targeting decision, and D43 was adopted for exactly that reason. Also rejected: showing only the causal forest, which would hide the pre-registered result and the baselines that make the case (90-day spend, random). And rejected: static interval columns at the base assumptions, which go stale the moment an input changes.

### D45. Power BI data source
**Decision:** Power BI reads only PostgreSQL. The result tables it needs (readout, balance, benchmark summaries for X5 and Hillstrom, segment effects, profit curves and deciles) are loaded by `python -m uplift publish` into a `report` schema, and Power BI imports thin `report.v_pbi_*` views. Profit by depth is recomputed in DAX from the same stored curve and percentiles as the Excel model, with what-if parameters for margin and SMS cost. The base-assumption figures must match Excel.
**Reason:** one system of record (PostgreSQL, CLAUDE §3), no file paths inside the .pbix, and the same numbers in Excel and Power BI by construction.
**Rejected:** importing CSVs from `data/results/`. Those are local, untracked paths, and the import would bypass the database.

## Decision app and continuous integration (Phase 8) — recorded 2026-12-09, before the app was built

### D46. What the live app shows, where its numbers come from, and how they are checked
**Decision:**
1. **Scope.** A Streamlit app in `app/` with the three pages of the Power BI report: (1) did the SMS work (effect with CI, purchase rate by arm, balance of all 32 covariates and the SRM test); (2) how wrong the usual methods are (bias and coverage of every estimator by scenario for X5 and both Hillstrom campaigns, the regression-discontinuity rows against the near-cut-off truth, attribution inflation, holdout precision); (3) who should get the next SMS (ranking, gross margin, SMS cost and evaluated depth as inputs; profit curve with its 95% interval, best depth, profit at the evaluated depth, gain versus sending to everyone with its paired interval, break-even SMS cost and break-even uplift, effect by decile and by segment). It shows results; it fits no model and reads no client-level data.
2. **Data.** `python -m uplift export-app` reads the same `report.v_pbi_*` views Power BI imports (D45) and writes them to `app/data/*.parquet`. Those files are committed (they are aggregates, about 1,000 rows in all, with no client identifiers), so the deployed app needs neither PostgreSQL nor `data/`. The export refuses to write if the views are missing or the readout does not reproduce +3.32 pp.
3. **Profit arithmetic.** The app computes profit with `uplift.profit`, the module the Excel reconciliation test already uses; the interval arithmetic (profit percentiles = margin × percentile of R(k) − cost × n(k), D44) moves from `uplift.phase6` into `uplift.profit` so there is one implementation. `uplift.profit` imports scikit-uplift and statsmodels only inside the functions that need them, so the app's own `app/requirements.txt` stays light (Streamlit, pandas, NumPy, PyArrow). The input ranges and steps are the Power BI parameters (margin 10.0–40.0% in steps of 0.1 point, SMS cost 0.50–8.00 ₽ in steps of 0.10 ₽, depth 0–100%), so every base-case figure is reachable exactly. The list size is fixed at 200,039, as in Power BI.
4. **Reconciliation.** A test computes the app's base case (causal forest, margin 24.6%, SMS 3.00 ₽, evaluated depth 70%) from `app/data/` and asserts that it equals Python (`uplift.profit` on `data/results/phase6_curves.csv`, when present) and the Excel model's recalculated values to 0.01 ₽ for profit and its intervals, and exactly for the best depth. It also checks the `powerbi/model_spec.md` base-case table.
5. **Continuous integration.** GitHub Actions runs `ruff check`, `ruff format --check`, `sqlfluff lint sql` and `pytest` on every push and pull request, on Ubuntu with Python 3.14 and the pinned `requirements.txt`. Tests that need PostgreSQL, `data/raw` or `data/results` skip with a stated reason; the app and Excel reconciliation tests run, because their inputs are committed.
6. **Wording.** "Live" means deployed and interactive. The data is a frozen 2019 experiment, so the app is not refreshed and says so on every page, with the X5 Retail Group attribution and the limitations shown in the Power BI report.

**Reason:** the app lets a reader change the assumptions that drive the targeting decision without installing Excel or Power BI, while every figure it shows is the one already reconciled across Python, Excel and Power BI. Reading the published views keeps one system of record (D45); committing only aggregates keeps the raw data out of the repository (§3).
**Rejected:** connecting the deployed app to a hosted database (a cost and a credential for a frozen data set); recomputing the bootstrap in the app (minutes per change, and results could drift from the reconciled ones); a separate copy of the profit formulas inside the app (a second implementation that could disagree with Excel and Power BI); a list-size input (Power BI has none, and profit scales linearly with it, so it adds no decision).
