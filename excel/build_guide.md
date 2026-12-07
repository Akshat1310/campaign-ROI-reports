# Campaign ROI model (`campaign_roi_model.xlsx`)

A working model for the question a marketing director asks before an SMS campaign: **how many clients should get it, chosen how, and does it pay at our SMS price and margin?** Change the yellow cells on `Inputs`; everything else is a formula.

## Sheets

| Sheet | What it shows |
|---|---|
| `Inputs` | The five assumptions (SMS cost, gross margin, list size, ranking, depth to evaluate) with data validation; the figures taken from the data; the ranking list; lookup helpers. |
| `Profit` | Headline figures with 95% intervals, every ranking side by side at the same assumptions, and profit by depth (0–100% of the list) for the selected ranking, with a chart against the "best customers" (90-day spend) list and a random list. |
| `Sensitivity` | Gross margin × SMS cost grids: best depth, profit at the best depth, gain over sending to everyone, and break-even uplift. Row and column headers are editable. |
| `Uplift_by_decile` | The measured SMS effect in each score decile with 95% CIs, each decile's break-even uplift, whether the SMS pays there, and the profit each decile adds. |
| `Preregistered` | The pre-registered result (T-learner, test split, D39–D41), live on the same inputs, with the Qini table that chose it. |
| `Notes` | Definitions, sources, intervals, limitations, data attribution. |
| `Curve_data`, `Decile_data`, `Prereg_data` | Exported numbers only (grey tabs). |

## How the numbers are computed

- **Profit at depth k** = gross margin × incremental revenue-equivalent − SMS cost × SMS sent, where SMS sent = k × list size and the incremental revenue-equivalent is the measured (CUPED-adjusted) difference between the SMS and control arms in purchase × the client's average receipt, among the top k of the ranking (docs/decisions.md D41, D43).
- **Intervals.** Bootstrap 95%, 1,000 resamples within arm. Profit is an increasing straight-line function of incremental revenue when the margin is positive, so the stored revenue percentiles give the exact profit interval for any margin, SMS cost and list size (D44). Gains over sending to everyone, and over the 90-day spend list, are paired on the same resamples.
- **Best depth** is the depth with the highest estimated profit. It is the maximum of a noisy curve, so it is optimistic and has no interval; read a depth's case from its paired gain.
- **Break-even uplift** = SMS cost / (margin × mean receipt value): the rise in purchase probability one SMS must cause to pay for itself. **Break-even SMS cost** of a depth = margin × incremental revenue / SMS sent.
- **Sensitivity grids** use array formulas over the 101-point curve, so they work without Excel's Data Table feature.

## Rebuilding and checking

```powershell
python -m uplift export-curves
```

```powershell
python -m uplift excel
```

```powershell
python -m pytest tests/test_workbook.py
```

`export-curves` (about 4 minutes) recomputes the curves and their bootstrap percentiles from the database and stops unless they reproduce every Phase 5 profit figure and interval. `excel` writes the workbook and recalculates it in desktop Excel, so the saved file carries Excel's own values; it stops if any cell evaluates to an error. The test then reads those values and checks that every profit, interval, best depth and sensitivity cell equals the Python calculation to within 0.01 ₽, for all six rankings. It also checks that the base case reproduces the Phase 5 results.

## Named ranges

Inputs: `SMS_Cost`, `Gross_Margin`, `List_Size`, `Ranking_Label`, `Eval_Depth`. Data: `Avg_Receipt`, `Avg_Receipt_Test`. Headline cells on `Profit`: `S_Best_Depth`, `S_Best_Profit`, `S_All_Profit`, `S_Eval_Profit`, `S_Eval_vs_All`, `S_Eval_vs_Spend`, `S_All_Breakeven_Cost`, `S_Breakeven_Uplift` (the ones with intervals also have `_Low` and `_High`). Grids: `G_Depth`, `G_Profit`, `G_Gain`, `G_Breakeven`. Data columns: `cur_*`, `dec_*`, `pre_*`.

## Limitations

The outcome is a purchase (yes/no), not measured revenue; an incremental purchase is valued at the client's own average receipt. Margin and SMS cost are external assumptions. Scaling to another list size assumes the same mix of clients. The data is Russian grocery data from 2019: the method transfers, the numbers may not. Data courtesy of X5 Retail Group via the RetailHero hackathon, used for non-commercial educational purposes.
