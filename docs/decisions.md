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
