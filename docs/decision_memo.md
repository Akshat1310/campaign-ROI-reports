# Decision memo: how to measure and target SMS campaigns

**For:** the marketing director and the CRM team
**Basis:** a randomized SMS experiment on 200,039 loyalty-card clients of a Russian grocery retailer (X5 RetailHero, 2019), replicated on a US apparel e-mail experiment (Hillstrom, 64,000 customers). All figures come from code in this repository; intervals are 95%.

## Recommendations

1. **Stop reporting "buyers after the SMS" as the campaign's result.** In this campaign the standard report would credit the SMS with 63,639 buyers. The SMS actually added about 3,322 (2,904 to 3,764), so the report is **19 times too high** (17 to 22). For a campaign sent to the top 30% of spenders it would be 75 times too high (47 to 194).

2. **Keep a random holdout in every campaign.** It is the only method that was right in every test. On a list of 200,000 clients with an effect of about 3 points, a 5% holdout measures the effect to within ±1.0 point and gives up about 332 incremental buyers. A holdout has to be larger when the expected effect is small: on the top-30% list (effect about 1 point), even a 20% holdout detects the effect only 74% of the time.

3. **When a holdout is genuinely impossible, use a doubly robust estimate (AIPW), and only under three conditions.**
   - It includes every variable the targeting rule used.
   - Some untargeted clients look like targeted ones (overlap); check this first.
   - It is never a simple comparison of "SMS vs no SMS" clients.

   If clients were chosen by a hard cut-off (for example "top 30% by spend"), no adjustment method works. Regression discontinuity gives an honest answer, but only for clients near the cut-off and with an error of ±5.5 points. If the rule used anything the analyst cannot see, treat the estimate as an upper bound: in my test, hiding the selection variables inflated AIPW by about 31%.

4. **Stop sending to "best customers" by spend. Rank clients by predicted response to the SMS and send to about 70% of the list.** The top spenders are the least persuadable clients: +1.07 points for the top 30%, against +3.32 overall and +5.89 for the lowest-spend fifth. At 3 ₽ per SMS and a 24.6% gross margin:

   | Policy (list of 200,039) | Profit | 95% interval |
   |---|---|---|
   | Send to everyone | 132,037 ₽ | 9,997 to 268,931 |
   | Top 70% by uplift model (causal forest) | 226,010 ₽ | 113,701 to 347,543 |
   | Gain of the 70% list over sending to everyone | +93,973 ₽ | +30,066 to +157,372 |
   | Gain of the 70% list over the top 70% by spend | +138,104 ₽ | +61,181 to +218,196 |

   Sending to everyone stops paying above **3.66 ₽ per SMS** (3.05 to 4.34). Run the 70% policy in the next campaign **with a holdout** to confirm it: the model choice was made after seeing results (see Limitations).

## Evidence

**The SMS worked.** Clients who received it bought more often: 63.65% vs 60.33%, an effect of **+3.32 points (2.90 to 3.75)**. The two groups match on all 32 pre-campaign measures (largest standardized difference 0.009, threshold 0.1), and the group sizes match a 50/50 split (p = 0.86). The experiment is therefore treated as randomized and used as the answer key.

**How wrong the usual methods are.** I imposed realistic targeting rules on the experiment, so that I knew the true effect on each targeted group. I then scored each method over 1,000 repeated draws. A method passes if its average error is within 0.5 points and its 95% interval contains the truth at least 90% of the time.

| Average error in points (coverage of the 95% interval) | Hard cut-off: top 30% by spend | Probabilistic targeting, mild | Probabilistic, strong | Strong, selection variables hidden |
|---|---|---|---|---|
| True effect on the targeted group | +1.07 | +2.37 | +1.64 | +1.64 |
| "SMS vs no SMS" comparison | +27.1 (0%) | +16.5 (0%) | +28.6 (0%) | +28.6 (0%) |
| Regression adjustment | −1.15 (29%) | −0.57 (51%) | −2.44 (0%) | −1.39 (8%) |
| Propensity matching | unstable (37%) | **−0.09 (93%)** | **−0.03 (95%)** | +0.46 (93%)* |
| Inverse-probability weighting | +16.3 (0%) | **−0.09 (97%)** | **+0.24 (94%)** | +0.77 (70%) |
| Doubly robust (AIPW) | +1.53 (51%) | **−0.08 (95%)** | **−0.02 (95%)** | +0.49 (85%) |

Bold = passes. *Matching scrapes through the rule, but hiding the variables moves it by the same +0.48 points as the other methods. Under random targeting (the positive control) every method passes, so the tests themselves work.

**The pattern holds for another retailer and channel.** On the Hillstrom e-mail experiment, run with the same code, 22 of the 25 pass/fail verdicts match the grocery results for both e-mails. The simple comparison overstates in every targeted case, and no adjustment rescues a hard cut-off. The "buyers after the send" report is inflated there too, but far less (1.8 to 2.8 times). That is because inflation equals the purchase rate of messaged clients divided by the effect, and grocery customers buy often anyway.

**Who responds.** The effect differs across 5 of the 7 pre-registered client groupings (Holm-corrected): it is larger for low spenders, infrequent shoppers, older clients and newer cards. No group responds negatively, so nobody is put off. Ranking by 90-day spend or by purchase probability does worse than random at finding persuadable clients.

## Limitations

- **The outcome is "bought or not" after the SMS, over a window that was never published.** Profit values each extra purchase at that client's average past receipt. Margin and SMS cost are assumptions, varied in the Excel model.
- **The targeting rules are mine:** realistic, but not the retailer's actual rules.
- **The causal forest was chosen after seeing results.** The pre-registered model (a T-learner) never beat sending to everyone with confidence. The 70% policy is the best estimate, not a proven optimum, which is why recommendation 4 asks for a holdout.
- **The data is 2019 Russian grocery data on active loyalty-card clients.** The methods transfer to other settings; the numbers may not.

Data courtesy of X5 Retail Group via the RetailHero hackathon, and of Kevin Hillstrom (MineThatData); used for non-commercial educational purposes.
