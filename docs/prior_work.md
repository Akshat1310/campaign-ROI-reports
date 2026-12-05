# Prior work

This project asks whether the methods analysts use to measure targeted campaigns recover the true effect, when the true effect is known from a randomized experiment. That question is well established. This page lists the work it builds on and how the project relates to each item. Sources were checked in December 2026. Where only an abstract was accessible, that is stated.

## 1. Benchmarking observational methods against experiments

**LaLonde (1986).** "Evaluating the Econometric Evaluations of Training Programs with Experimental Data", *American Economic Review* 76(4), 604–620. Uses a randomized job-training experiment as ground truth and shows that many standard non-experimental estimators fail to reproduce the experimental estimate. (Abstract only.) <https://econpapers.repec.org/article/aeaaecrev/v_3a76_3ay_3a1986_3ai_3a4_3ap_3a604-20.htm>
*Relation:* this project uses the same design (a "within-study comparison"), applied to a retail SMS campaign.

**Gordon, Zettelmeyer, Bhargava & Chapsky (2019).** "A Comparison of Approaches to Advertising Measurement: Evidence from Big Field Experiments at Facebook", *Marketing Science* 38(2), 193–225, doi:10.1287/mksc.2018.1135. Fifteen U.S. Facebook ad experiments (about 500 million user-experiment observations). Observational methods often fail to recover the experimental effect, even with extensive demographic and behavioural controls. (Abstract only.) <https://econpapers.repec.org/RePEc:inm:ormksc:v:38:y:2019:i:2:p:193-225>
*Relation:* this is the closest prior work. It covers online advertising at very large scale, with real (not constructed) observational comparison groups. This project is far smaller and constructs its targeting rules, but it is set in retail CRM messaging with rich pre-period purchase history.

**Gordon, Moakler & Zettelmeyer (2022).** "Close Enough? A Large-Scale Exploration of Non-Experimental Approaches to Advertising Measurement", arXiv:2201.07055. 663 Facebook experiments. Double/debiased machine learning and stratified propensity-score matching are compared with the RCT. The abstract reports median lifts of 29% / 18% / 5% (RCT, upper/mid/lower funnel), against 83% / 58% / 24% (DML) and 173% / 176% / 64% (SPSM). (Abstract only. A journal version is listed in *Marketing Science*, 2023, which I did not open.) <https://arxiv.org/abs/2201.07055>
*Relation:* strong evidence that observational estimates overstate campaign effects. This project tests whether the same pattern appears for SMS in grocery retail, where targeting rules are simple and the covariates are the ones a CRM team actually holds.

**Milli, Belli & Hardt (2022).** "Causal Inference Struggles with Agency on Online Platforms", FAccT '22, arXiv:2107.08995. Four within-study comparisons on Twitter: difference in means, exact matching, regression adjustment and IPW all fail to recover the A/B-test result, and in most cases they get the sign wrong. <https://arxiv.org/abs/2107.08995>
*Relation:* the same benchmark logic in a platform setting, where selection is user self-selection. In this project selection comes from the firm's targeting rule.

## 2. Regression discontinuity and targeting rules

**Hartmann, Nair & Narayanan (2011).** "Identifying Causal Marketing-Mix Effects Using a Regression Discontinuity Design", *Marketing Science* 30(6), 1079–1097. Firms often target by thresholds (e.g. expected profitability), which creates discontinuities that RD can exploit. The applications are casino e-mail and B2C direct mail. (Abstract only. It does not mention an experimental benchmark.) <https://www.gsb.stanford.edu/faculty-research/publications/identifying-causal-marketing-mix-effects-using-regression>
*Relation:* motivates the RD estimator in Scenario A. This project adds an experimental check of the RD estimate at the cut-off.

**Chaplin, Cook, Zurovac et al. (2018).** "The Internal and External Validity of the Regression Discontinuity Design: A Meta-Analysis of 15 Within-Study Comparisons", *Journal of Policy Analysis and Management* 37(2). Average RD bias relative to the RCT at the same cut-off is under 0.01 SD. (Abstract only; studies are mainly in education and social policy.) <https://mathematica.org/publications/the-internal-and-external-validity-of-the-regression-discontinuity-design-a-meta-analysis-of-15>
*Relation:* the expectation for Scenario A is that RD should do well near the cut-off and say nothing about customers far from it. This project checks that in a marketing setting.

## 3. The X5 RetailHero dataset

**Competition.** X5 Retail Group RetailHero uplift-modelling hackathon on ODS.ai (17 Dec 2019 – 22 Feb 2020). The task was to rank clients by the extra purchase probability caused by an SMS; scoring used uplift in the top 30%. <https://ods.ai/competitions/x5-retailhero-uplift-modeling>
The data is distributed through scikit-uplift (`fetch_x5`) <https://www.uplift-modeling.com/en/latest/api/datasets/fetch_x5.html> and mirrored with the products table on Hugging Face <https://huggingface.co/datasets/dllllb/retailhero-uplift>.

**Research using X5.**
- Connolly et al. (2023), "Task-specific experimental design for treatment effect estimation", ICML 2023, arXiv:2306.05484. Uses X5 as a real marketing-trial dataset for adaptive experimental design. <https://arxiv.org/abs/2306.05484>
- Panagopoulos et al. (2024), "Uplift Modeling Under Limited Supervision", arXiv:2403.19289. Graph-neural-network uplift models with X5 as the main dataset. <https://arxiv.org/abs/2403.19289>

**Public analyses (GitHub).** X5 is a popular portfolio dataset. Projects I reviewed:
[marynasaid/uplift-x5-retailhero](https://github.com/marynasaid/uplift-x5-retailhero),
[juggler14/x5-uplift-modeling](https://github.com/juggler14/x5-uplift-modeling),
[ShrinjayK/causal-uplift-retail-sms](https://github.com/ShrinjayK/causal-uplift-retail-sms),
[surajsinhpatil/Uplift_Project](https://github.com/surajsinhpatil/Uplift_Project),
[venfun77/retailhero-ab-uplift](https://github.com/venfun77/retailhero-ab-uplift),
[marimirals/x5-uplift](https://github.com/marimirals/x5-uplift),
[Trytime-ds/x5_retailhero](https://github.com/Trytime-ds/x5_retailhero),
[artyombelyaev/x5-uplift-modeling](https://github.com/artyombelyaev/x5-uplift-modeling),
[AndrienkoMic/uplift-decision-lab](https://github.com/AndrienkoMic/uplift-decision-lab),
[yablochnikovds/uplift-bench](https://github.com/yablochnikovds/uplift-bench),
[iitiff/recommender PR #18](https://github.com/iitiff/recommender/pull/18).
Together they cover:
- the experiment readout (several report treatment 63.65% vs control 60.33%, +3.32 pp, 95% CI 2.90–3.75);
- balance and SRM checks;
- S/T/X-learners, class transformation and causal forests, with Qini evaluation;
- comparison with a purchase-probability ("response model") targeting rule;
- profit curves net of message cost (artyombelyaev, AndrienkoMic);
- SQL feature engineering in DuckDB or BigQuery.

None of the projects I reviewed imposes a targeting rule on X5 and tests whether observational estimators recover the experimental effect.
*Relation:* the readout and the uplift/profit parts of this project are replications of common work. The published +3.32 pp figure is used as a check on this project's pipeline.

## 4. Selection bias injected into randomized marketing data

- [JAYANSHUBADLANI/causal-uplift-marketing](https://github.com/JAYANSHUBADLANI/causal-uplift-marketing) (Hillstrom e-mail). Keeps treated customers with probability e(x) and controls with 1 − e(x), where e(x) depends on spend history, recency and channel. On one constructed dataset, naive comparison overstates the effect by about 68%, while regression adjustment, IPW and AIPW land within about 0.1 pp of the RCT.
- [GrafZemeliSeverochecanskih/budget-uplift](https://github.com/GrafZemeliSeverochecanskih/budget-uplift) (Hillstrom). Treatment probability depends on spend history. Naive overstates by 1.4–1.8 pp, and IPW/AIPW recover the effect to within 0.2 pp. It also reports CI coverage for policy-value estimates in a separate semi-synthetic exercise.
- De Bartolomeis et al. (2024), arXiv:2404.18905, and Yang, Liu & Huang (2026, KDD), arXiv:2603.20775. Both use Hillstrom covariates in semi-synthetic designs to study, respectively, bias detection and the stability of uplift metrics under selection bias. <https://arxiv.org/abs/2404.18905>, <https://arxiv.org/abs/2603.20775>

*Relation:* injecting selection into a randomized marketing dataset and checking IPW/AIPW against the RCT has been done, on Hillstrom, as single-draw exercises with probabilistic selection. This project differs in four ways:
- **deterministic** threshold rules, where overlap fails, together with an RD estimate at the cut-off;
- **"responders vs non-responders"** reporting as its own scenario;
- **repeated draws** reporting bias, RMSE and CI coverage per estimator;
- a retail dataset with transaction-level purchase history, so targeting rules can be written the way a CRM team would write them.

## 5. Other public randomized marketing datasets

| Dataset | Source / licence | Size | Real? | Treatment (ratio) | Outcome | Pre-period behaviour | Randomized | Fit for this project |
|---|---|---|---|---|---|---|---|---|
| **X5 RetailHero** (core) | X5 Retail Group via ODS.ai; licence not stated on pages read | 200,039 labelled clients; 45.8M purchase lines | Real | SMS (0.50) | Purchase afterwards (window not stated) | Yes, transaction-level | Not stated on the competition page; to be checked by balance/SRM tests | Core dataset |
| **Hillstrom MineThatData** | Kevin Hillstrom blog (2008); no licence stated | 64,000 | Real | Men's / Women's / no e-mail (1/3 each) | Visit, conversion, spend in 2 weeks | Yes: recency, 12-month spend, channel | Yes ("randomly chosen") | Good replication candidate; very common in portfolios |
| **Lenta** (BigTarget Hackathon 2020) | Lenta & Microsoft; licence not stated | 687,029 | Real (aggregated features) | Communication group (0.75) | Store visit | Yes: 3/6/12-month aggregates | Not stated | Possible; randomization unclear |
| **Criteo Uplift v2.1** | Criteo AI Lab; CC BY-NC-SA 4.0 | 13,979,592 | Anonymized, randomly projected features | Ad targeting (0.85) | Visit, conversion | No interpretable history | Yes (incrementality tests) | Poor: anonymous features rule out realistic business rules |
| **MegaFon** (2021) | MegaFon competition; licence not stated | 600,000 | **Synthetic** | 0.50 | Conversion | No | Not stated | Excluded: synthetic |
| **Orange Belgium churn** (OpenML 45580) | Verhelst et al. 2023, arXiv:2312.07206 | 11,896 | Real, PCA-anonymized | Retention call (0.76) | Churn in 2 months | Partly (usage features) | Yes (control drawn from high-risk customers) | Poor: small, anonymized, already-targeted population |
| **Starbucks promotion exercise** | Udacity take-home (seen in search results only, not opened) | ~120,000 | Anonymized V1–V7 | Promotion | Purchase | No | Unclear | Excluded |

Sources: <https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html>, <https://www.uplift-modeling.com/en/latest/api/datasets/fetch_lenta.html>, <https://www.uplift-modeling.com/en/latest/api/datasets/fetch_hillstrom.html>, <https://ailab.criteo.com/criteo-uplift-prediction-dataset/>, <https://www.uplift-modeling.com/en/latest/api/datasets/fetch_megafon.html>, <https://arxiv.org/abs/2312.07206>.

## 6. What this project adds

The project applies the LaLonde-style "does the observational method recover the experimental truth?" test to retail SMS campaigns under realistic targeting rules (threshold, score-based and responder reporting). It reports bias, RMSE and CI coverage over repeated draws, includes an RD check at the targeting cut-off, and turns the results into a measurement standard and a profit-based targeting policy for a marketing team. It is an application of established methods, not new research.
