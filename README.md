# How Wrong Are Campaign ROI Reports?

[![CI](https://github.com/Akshat1310/campaign-ROI-reports/actions/workflows/ci.yml/badge.svg)](https://github.com/Akshat1310/campaign-ROI-reports/actions/workflows/ci.yml)

**Benchmarking standard campaign-measurement methods against a real randomized retail experiment.**

Most retail SMS campaigns go to chosen customers, with no random control group. Those customers would often have bought anyway, so the usual reports overstate what the campaign did, and normally nobody can check by how much. I used a real randomized SMS experiment from a grocery retailer (X5 RetailHero, 200,039 clients), where the true effect is known. I imposed realistic targeting rules on it and scored the methods analysts actually use against the experimental answer. Then I turned the results into a measurement standard and a profit-based targeting policy for a marketing team.

**[Try the decision app](https://campaign-roi.streamlit.app)**: change the margin, SMS cost, ranking and depth, and see the profit and its 95% interval. The figures match the Excel model and the Power BI report, and the data is a frozen 2019 experiment, so the app is interactive but not refreshed.

## Headline findings

1. **The standard campaign report overstates the SMS's impact 19-fold.** It credits the SMS with every client who bought afterwards: 63,639 buyers. The SMS actually added 3,322 (95% CI 2,904 to 3,764), an inflation factor of **19× (17 to 22)**. For a campaign aimed at the top 30% of spenders, the factor is 75× (47 to 194). The experiment itself shows a real but modest effect: **+3.32 percentage points** (63.65% vs 60.33%, CI 2.90 to 3.75).
2. **Without a control group, only some methods recover the truth, and only under conditions.** Each method was scored over 1,000 draws per scenario.
   - The simple "SMS vs no SMS" comparison is 8 to 26 times too high, and its interval never contains the truth.
   - With a hard "top 30% by spend" cut-off, no adjustment method passes. Regression discontinuity is valid, but only near the cut-off, and its error is ±5.5 points.
   - With overlap, AIPW passes (error −0.02 to −0.08 points, 95% coverage). If the targeting variables are hidden from the analyst, it over-claims by about 31%.
   - The same verdicts hold in 22 of 25 cells on a second experiment (Hillstrom e-mail).
3. **Targeting "best customers" picks the least persuadable clients.** The top 30% by spend respond at +1.07 points, the lowest-spend fifth at +5.89. Ranking clients by an uplift model and sending to 70% of the list earns **226,010 ₽ (113,701 to 347,543)**. That beats sending to everyone by **+93,973 ₽ (30,066 to 157,372)** and the same-size spend list by **+138,104 ₽ (61,181 to 218,196)**. Base case: 3 ₽ per SMS and a 24.6% margin.

![Error of each measurement method by targeting scenario](docs/img/benchmark_error.png)

## What the marketing team should do

1. **Never report post-send buyers as campaign impact.** Report incremental buyers, measured against a holdout.
2. **Keep a random holdout in every campaign.** 5% of a 200,000-client list measures a 3-point effect to ±1.0 point, at a cost of about 332 buyers. A targeted list with a small effect needs a much larger holdout.
3. **If a holdout is impossible, use AIPW** with every targeting variable, after checking overlap. Never use a hard cut-off without knowing that only regression discontinuity can say anything about it. Treat estimates as upper bounds when the targeting rule is not fully known.
4. **Rank by predicted uplift, not by spend.** Send to about 70% of the list at current costs, and confirm that depth in the next campaign with a holdout. Sending to everyone stops paying above 3.66 ₽ per SMS (3.05 to 4.34).

The full reasoning is in the [decision memo](docs/decision_memo.md).

## Limitations

- **The outcome is "purchased or not",** over a window that was never published. Profit values each extra purchase at the client's average past receipt, with an assumed margin and SMS cost, all of which can be varied in the Excel model and the decision app.
- **The targeting rules are constructed by me.** They are realistic, but they are not the retailer's own.
- **The uplift ranking used in the profit figures was chosen after seeing results.** The pre-registered model never beat sending to everyone with confidence. Both are reported.
- **The data is 2019 Russian grocery data on active loyalty-card clients.** The methods transfer to other settings; the numbers may not.

## Reproduce

You need Python 3.11+, PostgreSQL 16+, about 12 GB of free disk and about 2 hours. Desktop Excel is optional; it is used only to recalculate the workbook. In PowerShell:

```powershell
git clone https://github.com/Akshat1310/campaign-ROI-reports.git; cd campaign-ROI-reports
```

```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt; pip install -e . --no-deps
```

```powershell
Copy-Item .env.example .env   # then set PGPASSWORD in .env
```

```powershell
python -m uplift reproduce
```

`reproduce` downloads the raw files and checks their SHA-256 hashes. It then loads PostgreSQL, builds the clean and mart layers (with reconciliation checks), and runs the experiment readout, benchmark, replication, uplift models and profit analysis. It ends by rebuilding the Excel model, loading the Power BI `report` schema, exporting the decision app's tables and re-executing the notebooks. Run `python -m pytest` afterwards to check everything, including that the Excel model and the app equal the Python results to 0.01 ₽. Each step can also be run on its own: `python -m uplift --help`.

### Run only the decision app

The app needs no database or raw data: its tables are committed in `app/data/`. After cloning and creating the venv as above:

```powershell
pip install -r app/requirements.txt
```

```powershell
streamlit run app/streamlit_app.py
```

## What is in the repository

| Path | Contents |
|---|---|
| [`docs/decision_memo.md`](docs/decision_memo.md) | Two-page recommendation for a marketing director |
| [`docs/methodology.md`](docs/methodology.md) | How the benchmark, replication and profit analysis work |
| [`docs/decisions.md`](docs/decisions.md) | Every analytical decision with its reason, pre-registered before the results it governs |
| [`docs/data_dictionary.md`](docs/data_dictionary.md), [`data/SNAPSHOT.md`](data/SNAPSHOT.md) | Columns, data quality, sources and file hashes |
| [`docs/prior_work.md`](docs/prior_work.md) | Literature and public projects this builds on |
| `sql/` | PostgreSQL: raw → clean → mart star schema, checks, views and analysis queries |
| `src/uplift/` | Python package and CLI: loading, experiment, benchmark, uplift models, profit, exports |
| `notebooks/` | 01 data audit · 02 experiment readout · 03 benchmark · 03b Hillstrom replication · 04 heterogeneity · 05 targeting |
| [`excel/campaign_roi_model.xlsx`](excel/campaign_roi_model.xlsx) | Live profit model: inputs, profit by depth with intervals, sensitivity grids ([guide](excel/build_guide.md)) |
| `powerbi/` | Power BI report ([PDF](powerbi/campaign_measurement.pdf)), model spec and DAX measures; the report reads the PostgreSQL `report` schema |
| `app/` | [Streamlit decision app](https://campaign-roi.streamlit.app): the three report pages with live margin, SMS cost, ranking and depth inputs; reads only the small exported tables in `app/data/` |
| `tests/` | Unit tests and the reconciliation of Excel, the app and Python; run by [CI](.github/workflows/ci.yml) on every push |

### Power BI report

Three pages for the marketing director, read from the PostgreSQL `report` schema; the base case matches the Excel model, the decision app and Python to the rouble. [PDF of all three pages](powerbi/campaign_measurement.pdf).

![Page 1: the SMS raised purchases by 3.3 points, and the two groups were balanced](docs/img/powerbi_page1.png)

![Page 2: without a control group, the usual methods overstate the effect](docs/img/powerbi_page2.png)

![Page 3: ranking by predicted uplift beats sending to everyone and targeting best customers](docs/img/powerbi_page3.png)

## Prior work

The design is a within-study comparison, as in LaLonde (1986). The closest prior work is Gordon et al.'s benchmarks of observational methods against Facebook advertising experiments (2019, 2023). Public projects on X5 already do the experiment readout, uplift models and profit curves, so those parts here are replications. Single-draw selection-bias exercises on the Hillstrom data also exist. This project's own contribution is applied, not new research:
- it imposes deterministic and score-based targeting rules on a retail SMS experiment;
- it scores the methods by bias, RMSE and CI coverage over repeated draws, with a regression-discontinuity check at the cut-off;
- it replicates the benchmark on a second experiment;
- it turns the results into a measurement standard and a targeting policy.

Sources and links: [`docs/prior_work.md`](docs/prior_work.md).

## Data

X5 RetailHero uplift data, courtesy of X5 Retail Group via the RetailHero hackathon (2019); Hillstrom MineThatData e-mail data, courtesy of Kevin Hillstrom. Neither source states a licence. Both are used here for non-commercial educational purposes. Raw data is not included in this repository; `python -m uplift download` fetches it from the sources listed in [`data/SNAPSHOT.md`](data/SNAPSHOT.md).

**Tools:** Python (pandas, statsmodels, scikit-learn, scikit-uplift, econml, Streamlit), PostgreSQL, Excel, Power BI, GitHub Actions; Claude Code as AI coding assistant.
