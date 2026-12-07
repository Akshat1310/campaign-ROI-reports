# Data dictionary: X5 RetailHero (core) and Hillstrom (replication)

All facts below were first profiled on the downloaded files (`data/SNAPSHOT.md`) with DuckDB on 2026-12-05, then re-computed in PostgreSQL by `sql/06_analysis/01_data_audit.sql` (run and compared in `notebooks/01_audit.ipynb`).

## Source, terms and what is not documented

- **Source:** X5 Retail Group, RetailHero uplift-modelling hackathon on ODS.ai (Dec 2019 – Feb 2020), <https://ods.ai/competitions/x5-retailhero-uplift-modeling>. Files taken from the Hugging Face mirror `dllllb/retailhero-uplift`, whose SHA-256 values all match. `uplift_train` is row-for-row identical to the copy distributed by scikit-uplift (`fetch_x5`).
- **Licence / terms:** not stated on the ODS competition or data pages, the scikit-uplift documentation or the Hugging Face card. The ODS `/rules` and `/terms` pages return 404, and the original site named in the data's description file (retailhero.ai) no longer resolves. This project uses the data for non-commercial educational purposes, with attribution: *data courtesy of X5 Retail Group via the RetailHero hackathon*.
- **Treatment:** the ODS data page says only that `treatment_flg` "indicates if there was a communication" (an SMS). **No source states how it was assigned.** The project treats randomization as a hypothesis, tested in Phase 3 (covariate balance and sample-ratio check), not as a given.
- **Outcome:** the ODS data page says `target` "shows if there was a purchase afterward". **The time window is not stated anywhere.** Results are therefore described as "purchase after the SMS (window not published)".
- **Campaign date:** not published. Purchase history ends 2019-03-18 23:40, so the SMS was sent after that date.

## Tables

### `clients` (400,162 rows; one row per loyalty-card client)
| Column | Type | Meaning | Profile |
|---|---|---|---|
| `client_id` | text (10 hex chars) | Client key | Unique; no nulls |
| `first_issue_date` | timestamp | Date the loyalty card was issued | 2017-04-04 → 2019-03-15 |
| `first_redeem_date` | timestamp | Date points were first redeemed | 2017-04-11 → **2019-11-20**; 35,469 null (never redeemed); **44,953 (11.2%) after the end of the purchase history**; 536 earlier than issue date |
| `age` | integer | Age as recorded | **−7,491 to 1,901**. 730 rows < 14 and 1,049 rows > 100 (0.44% in total); median 45 |
| `gender` | text | F / M / U | F 147,649; M 66,807; **U (unknown) 185,706 (46%)** |

**Leakage warning:** `first_redeem_date` extends beyond the end of the purchase history (the campaign is after 2019-03-18), so for some clients it records behaviour after the SMS. It must not be used as a pre-period feature. The cleaning rule (Phase 2) caps it at the history end date or derives only "had redeemed by 2019-03-18".

### `products` (43,038 rows; one row per product)
| Column | Type | Meaning | Profile |
|---|---|---|---|
| `product_id` | text | Product key | Unique; every product in `purchases` is present |
| `level_1` … `level_4` | text (hashed) | Category hierarchy, coarse → fine | 3 distinct level_1, 790 distinct level_4; 3 nulls each |
| `segment_id` | numeric | Product segment code | 1,572 null |
| `brand_id`, `vendor_id` | text (hashed) | Brand / supplier | 5,200 and 34 null |
| `netto` | numeric | Net weight / volume of the item | 3 null |
| `is_own_trademark` | 0/1 | X5 own-brand product | 3.5% of products |
| `is_alcohol` | 0/1 | Alcoholic product | 5.6% of products |

Category names are hashed, so categories can be grouped but not named.

### `purchases` (45,786,568 rows; one row per receipt line)
| Column | Type | Meaning | Profile |
|---|---|---|---|
| `client_id` | text | Client key | 400,162 distinct, so every client has purchase history |
| `transaction_id` | text | Receipt id | 8,045,201 distinct. **28 ids are shared by two clients**, so the receipt key is (`client_id`, `transaction_id`) |
| `transaction_datetime` | timestamp | Receipt time | **2018-11-21 21:02 → 2019-03-18 23:40** (≈ 4 months before the SMS) |
| `regular_points_received`, `express_points_received` | numeric | Loyalty points earned on the receipt (receipt-level, repeated on each line) | No nulls |
| `regular_points_spent`, `express_points_spent` | numeric | Points redeemed on the receipt (receipt-level) | No nulls; spending is stored as **negative** values (6.3% of receipts) |
| `purchase_sum` | numeric | Receipt total in roubles (receipt-level, repeated on each line) | 0 to 35,149.04; median receipt 282. Line amounts (money + points) reconcile to it only approximately: median gap 0.63, 99th percentile 766. `purchase_sum` is treated as the authoritative receipt total |
| `store_id` | text | Store key | 13,882 stores |
| `product_id` | text | Product key | 42,530 distinct |
| `product_quantity` | numeric | Quantity on the line | 0 to 14,941; never fractional. **2,707,278 lines with quantity 0** (22.7% of receipts contain at least one), all on products with `netto` = 1 and 99.7% of them paid with money: most likely goods sold by weight with the weight truncated to a whole number (see `docs/decisions.md` D5) |
| `trn_sum_from_iss` | numeric | Line amount paid with money | No nulls, none negative |
| `trn_sum_from_red` | numeric | Line amount paid with points | **42,743,212 null (93%)** |

No fully duplicated rows, and no receipt lists the same product on more than one line. (Grouping by `transaction_id` alone shows two such cases, but both are ids shared by two clients, i.e. two different receipts.) There are 8,045,229 receipts by (`client_id`, `transaction_id`) (= 8,045,201 ids + 28 shared). Receipts per client: minimum 1, 10th percentile 4, median 15, 90th percentile 42, 99th percentile 85.

### `uplift_train` (200,039 rows; the experiment)
| Column | Type | Meaning | Profile |
|---|---|---|---|
| `client_id` | text | Client key | Unique; all present in `clients` and `purchases`; no overlap with `uplift_test` |
| `treatment_flg` | 0/1 | 1 = received the SMS | 99,981 treated (**49.98%**) |
| `target` | 0/1 | 1 = purchased after the communication | 61.99% overall |

### `uplift_test` (200,123 rows)
`client_id` only. Unlabelled, so it is **never used for any estimate** in this project. It is loaded only so the raw layer is a complete copy.

### Who is in the data: recently active clients
Every one of the 400,162 clients made a purchase in the last 23 days of the history (recency 1–23 days as of 2019-03-19; 58% within the last 6 days), and this holds equally for experiment and non-experiment clients. Purchase histories mostly start at the beginning of the window (median first purchase 2018-11-28). The dataset is therefore a sample of currently active loyalty-card customers, not the whole customer base. Consequences: recency has little range and is a weak targeting variable here; spend and frequency carry most of the variation; results describe active customers only.

## Issues carried into cleaning (Phase 2)
All resolved in Phase 2; the rules are in `docs/decisions.md`.
1. Impossible ages → NULL and an "unknown" age band (D2).
2. `first_redeem_date` after the history end → NULL, plus a `redeemed_by_ref_date` flag (D3).
3. Receipt key = (`client_id`, `transaction_id`) (D4).
4. Receipt-level columns are taken once per receipt in `clean.receipts` / `mart.fact_receipt`; verified constant within every receipt (D4).
5. Zero-quantity lines are kept; quantity is not used as a units measure (D5).
6. Gender "U" (46% of clients) is kept as its own level (D8).

---

# Hillstrom MineThatData e-mail experiment (replication data set, Phase 4b)

Profiled in Python and PostgreSQL on 2026-12-08 (`sql/04_checks/03_hillstrom.sql` checks the counts below on every build). Files and checksums: `data/SNAPSHOT.md`.

## Source, terms and what is not documented

- **Source:** Kevin Hillstrom, "MineThatData E-Mail Analytics And Data Mining Challenge", blog post of 2008-03-20, <https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html>. The author's CSV is loaded; the copy distributed by scikit-uplift (`fetch_hillstrom`) holds identical rows.
- **Who is in the data:** "64,000 customers who last purchased within twelve months" (the post); no other selection rule is stated.
- **Treatment:** the post states the customers were split at random into thirds: an e-mail featuring Mens merchandise, an e-mail featuring Womens merchandise, and no e-mail. The randomization method is not described. Tested here (D28): arm sizes 21,307 / 21,387 / 21,306, SRM p = 0.90; max |SMD| 0.016.
- **Outcomes:** tracked "during a period of two weeks following the e-mail campaign" (the post). Whether the window starts at send or delivery, and the send date, are not stated.
- **Licence / terms:** none stated. The post offers the file for download for the challenge. This project uses it for non-commercial educational purposes, with attribution: *data courtesy of Kevin Hillstrom, MineThatData*.
- **Published results:** the author published no per-arm rates (checked on the challenge post and its "best answer" follow-up, <http://blog.minethatdata.com/2008/05/best-answer-e-mail-analytics-challenge.html>), so there is no published figure to reproduce; Python and SQL are cross-checked against each other instead.

## Table `raw.hillstrom` / view `mart.v_hillstrom_customers` (64,000 rows; one row per customer)

| Source column | View column | Meaning (the post's definition) | Profile |
|---|---|---|---|
| — | `customer_key` | Row number in file order (the file has no id) | 1–64,000 |
| `segment` | `arm` | E-mail received | `mens` 21,307; `womens` 21,387; `control` 21,306 |
| `recency` | `recency_months` | Months since last purchase | 1–12, all values present; median 6; bumps at 9–10 months (6,441 and 7,565) |
| `history` | `spend_12m` | Dollars spent in the past year | $29.99–$3,345.93; median $158.11; **7,947 customers (12.4%) at exactly $29.99**, the minimum |
| `history_segment` | `spend_12m_band` | Band of the past year's spend | 7 bands from "$0–$100" (22,970) to "$1,000 +" (1,308); every value lies inside its band |
| `mens` | `bought_mens` | Bought Mens merchandise in the past year | 35,266 (55%) |
| `womens` | `bought_womens` | Bought Womens merchandise in the past year | 35,182 (55%); every customer bought at least one of the two (6,448 both) |
| `newbie` | `newbie` | New customer in the past twelve months | 32,144 (50%) |
| `zip_code` | `zip_area` | Urban / Suburban / Rural classification | Suburban 28,776; Urban 25,661; Rural 9,563. Source spells "Surburban"; corrected in the view |
| `channel` | `channel` | Channels purchased from in the past year | Web 28,217; Phone 28,021; Multichannel 7,762 |
| `visit` | `visit` | Visited the website in the two weeks after | 0/1; 14.7% over all arms |
| `conversion` | `conversion` | Bought in the two weeks after | 0/1; 0.90% over all arms; never without a visit |
| `spend` | `spend` | Dollars spent in the two weeks after | $0–$499; > 0 exactly when `conversion` = 1 |

No missing values. 6,562 rows repeat an earlier row on every column; with coarse features and many customers at the minimum spend these are expected to be different customers, and all are kept (D28).

**Differences from X5 that matter for the replication:** Hillstrom has no purchase counts, so the targeting score uses spend and recency (D29); recency varies widely here, unlike X5; the outcome window (two weeks) is published; and observed post-campaign spend allows the attribution gap in real dollars (D33).
