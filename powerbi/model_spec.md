# Power BI model: campaign measurement report

Three pages for a marketing director: did the SMS work (readout), how wrong are the usual measurement methods (benchmark), and who should get the next SMS (targeting). Every number comes from PostgreSQL, from the `report` schema loaded by `python -m uplift publish` (docs/decisions.md D45). The profit measures use the same stored curve and the same formulas as `excel/campaign_roi_model.xlsx`, so at the base assumptions Power BI, Excel and Python show the same figures.

## Refresh

```powershell
python -m uplift publish
```

Then **Home → Refresh** in Power BI Desktop. `publish` reloads the result tables, recreates the views and checks them against the Python results; it must print `[PASS]` for every check. Run it after `build`, because `build` drops and recreates the mart views that two report views depend on.

## Source: PostgreSQL, database `retail_uplift`, Import mode

| Table in Power BI | Source view | Grain | Used on |
|---|---|---|---|
| Readout | `report.v_pbi_readout` | 1 row | 1 |
| Balance | `report.v_pbi_balance` | covariate (32) | 1 |
| Benchmark Scores | `report.v_pbi_benchmark_scores` | experiment × scenario × method × truth (119) | 2 |
| Attribution | `report.v_pbi_attribution` | experiment × list × measure (48) | 2 |
| Holdout | `report.v_pbi_holdout` | experiment × list × holdout share (28) | 2 |
| Segments | `report.v_pbi_segments` | segment family × level (30) | 3 |
| Rankings | `report.v_pbi_rankings` | ranking (6) | 3 |
| Profit Curve | `report.v_pbi_profit_curve` | ranking × depth 0–100% (606) | 3 |
| Deciles | `report.v_pbi_deciles` | ranking × score decile (60) | 3 |
| Qini | `report.v_pbi_qini` | ranking × evaluation (12) | 3 |
| Model Constants | `report.v_pbi_model_constants` | 1 row | 3 |

`v_pbi_readout` and `v_pbi_balance` are the Phase 3 queries (`sql/06_analysis/03_srm_and_readout.sql`, `02_balance_smd.sql`) wrapped as views, so each check has one definition.

## Relationships

| From (many) | To (one) | Cardinality | Filter direction |
|---|---|---|---|
| Profit Curve[score] | Rankings[score] | many-to-one | single |
| Deciles[score] | Rankings[score] | many-to-one | single |
| Qini[score] | Rankings[score] | many-to-one | single |

All other tables stand alone; they are filtered by their own columns (experiment, scenario, family).

## Parameters (Modeling → New parameter → Numeric range)

Whole-number parameters, so the base case is exact:

| Parameter table | Column | Range | Default | Measure |
|---|---|---|---|---|
| Gross Margin | Margin per mille | 100 to 400, step 1 | 246 | `[Margin]` = value / 1000 |
| SMS Cost | Cost kopecks | 50 to 800, step 10 | 300 | `[SMS Cost]` = value / 100 |
| Evaluated Depth | Depth pct | 0 to 100, step 1 | 70 | `[Evaluated Depth Pct]` |

## Measures

All in `measures.dax`, grouped by page. The profit measures need exactly one ranking in context (a single-select slicer on `Rankings[ranking]`); they return blank otherwise, rather than adding curves together.

- `[Verdict]` and `[Verdict Colour]` count acceptable rows (`[Acceptable Cells]`) instead of taking `MAX` of the True/False `acceptable` column, which DAX does not allow. `[Verdict Colour]` drives the green/red cell backgrounds on page 2.
- The label measures (`[Assumptions Label]`, `[Profit at Best Depth Label]`, `[Profit at Evaluated Depth Label]`, `[Gain vs Everyone at Evaluated Depth Label]`) format numbers with `FORMAT ( …, "en-US" )`, so thousands are grouped 226,010 whatever the Windows region setting.

## Files

| File | What it is |
|---|---|
| `campaign_measurement.pbip` | Power BI project (open this to edit); the report and model are stored as text in the `.Report` and `.SemanticModel` folders |
| `campaign_measurement.pbix` | the same report as a single file |
| `campaign_measurement.pdf` | PDF export of the three pages |
| `report_theme.json` | report theme: colours, fonts, card borders (shared with my other Power BI project) |

## Pages

**1. Did the SMS work?** Cards: `[SMS Effect Label]` and `[Randomization Check]`. Column chart: purchase rate by arm (`[Purchase Rate Control (%)]` grey, `[Purchase Rate SMS (%)]` blue, axis from 0). Bar chart: `Balance[smd]` by covariate, axis fixed at −0.1 to +0.1 so the axis ends are the balance threshold.

**2. How wrong are the usual methods?** Slicer on `Benchmark Scores[experiment]` (default X5). Matrix: rows `[method]`, columns `[scenario]`, values `[Bias (pp)]` and `[Coverage (%)]`, cell colour from `[Verdict Colour]`, filtered to `scored_against = "ATT"` and `is_rd = false`. Table: the regression-discontinuity rows scored against the near-cut-off truth, with `[Bias (pp)]`, `[Bias CI Low (pp)]`, `[Bias CI High (pp)]` and `[Coverage (%)]`; it shows the error interval rather than a pass/fail verdict, because every interval includes 0 (valid but imprecise, D35 criterion 6). Table: attribution inflation (`measure = "attributed / incremental (buyers)"`) with its CI, by data set and list. Line chart: X5 holdout CI half-width by holdout share.

**3. Who should get the next SMS?** Dropdown slicers: ranking (default causal forest), gross margin (246), SMS cost (300), evaluated depth (70). Card: `[Assumptions Label]`. Line chart: `[Profit]` with dashed `[Profit Low]` and `[Profit High]` by `Profit Curve[depth_pct]`. Cards: `[Best Depth]`, `[Profit at Best Depth Label]`, `[Profit at Evaluated Depth Label]`, `[Gain vs Everyone at Evaluated Depth Label]`, `[Break-even SMS Cost Send To Everyone]`, `[Break-even Uplift]`. Column chart: measured effect by decile of the selected ranking. Slicer on segment family (default `spend_90d_quintile`) and bar chart of segment effects. Text: limitations.

## Base-case checks (causal forest, margin 24.6%, SMS 3.00 ₽, evaluated depth 70%)

These must match the `Profit` sheet of the Excel model:

| Measure | Expected |
|---|---|
| Best Depth | 72% |
| Profit at Best Depth | 234,738 ₽ |
| Profit Send To Everyone | 132,037 ₽ (9,997 to 268,931) |
| Profit at Evaluated Depth | 226,010 ₽ (113,701 to 347,543) |
| Gain vs Everyone at Evaluated Depth | 93,973 ₽ (30,066 to 157,372) |
| Break-even SMS Cost Send To Everyone | 3.66 ₽ |
| Break-even Uplift | 2.46% |
| SMS Effect Label | +3.32 pp (95% CI 2.90 to 3.75) |

## Limitations shown in the report

The outcome is a purchase (yes/no); an incremental purchase is valued at the client's pre-period average receipt, so profit depends on that assumption and on the stated margin and SMS cost. The best depth is the argmax of a noisy curve and has no interval; the decision is read from the paired gains. Data: X5 Retail Group (RetailHero, 2019), used for non-commercial educational purposes.
