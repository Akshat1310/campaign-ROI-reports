"""The campaign ROI model: excel/campaign_roi_model.xlsx (docs/decisions.md D41-D44).

python -m uplift excel  ->  builds the workbook from data/results/phase6_*.csv and Phase 5
tables, then recalculates it in desktop Excel so the file carries Excel's own values.

Data sheets hold exported numbers only. Every profit, optimum, interval, break-even and
sensitivity figure is a live formula on the named inputs, so changing the SMS cost, margin,
list size, ranking or depth on `Inputs` updates the whole model.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference, Series
from openpyxl.chart.data_source import NumDataSource, NumRef
from openpyxl.chart.error_bar import ErrorBars
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.workbook.properties import CalcProperties
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula
from openpyxl.worksheet.table import Table, TableStyleInfo

from uplift.benchmark_run import RESULTS
from uplift.ingest import REPO_ROOT

OUT = REPO_ROOT / "excel" / "campaign_roi_model.xlsx"

RANKINGS = [
    (
        "causal_forest",
        "Causal forest (cross-fitted)",
        "Default. Only ranking that beats sending to everyone (D43).",
    ),
    ("t_learner", "T-learner (cross-fitted)", "The model the pre-registered D40 rule chose."),
    ("class_transformation", "Class transformation (cross-fitted)", "Second uplift model."),
    (
        "purchase_probability",
        "Purchase probability",
        "'Most likely to buy': ignores the SMS effect.",
    ),
    ("spend_90d", "90-day spend", "'Best customers': the Scenario A rule."),
    ("random", "Random", "No information: the positive control."),
]
DEFAULT_RANKING = "Causal forest (cross-fitted)"
DEFAULT_DEPTH = 0.70
MARGINS = (0.15, 0.20, 0.246, 0.30, 0.35)
COSTS = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0)
N_DEPTHS = 101

# Styles: inputs blue on light yellow (financial-model convention), exported data grey.
NAVY = "1F3A5F"
TITLE = Font(size=14, bold=True, color=NAVY)
SUBTITLE = Font(italic=True, color="595959")
BOLD = Font(bold=True)
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
INPUT_FONT = Font(bold=True, color="1F4E79")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
DATA_FILL = PatternFill("solid", fgColor="EDEDED")
KEY_FILL = PatternFill("solid", fgColor="E2EFDA")
NOTE_FONT = Font(italic=True, size=9, color="595959")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")

RUB = '#,##0" ₽";[Red]-#,##0" ₽"'
RUB2 = '#,##0.00" ₽";[Red]-#,##0.00" ₽"'
PCT0 = "0%"
PCT1 = "0.0%"
PCT2 = "0.00%"
INT = "#,##0"


# --------------------------------------------------------------------------- helpers
def _name(wb: Workbook, name: str, ref: str) -> None:
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def _abs(ws, cell: str) -> str:
    col = "".join(c for c in cell if c.isalpha())
    row = "".join(c for c in cell if c.isdigit())
    return f"'{ws.title}'!${col}${row}"


def _col_range(ws, col: str, first: int, last: int) -> str:
    return f"'{ws.title}'!${col}${first}:${col}${last}"


def _header(ws, row: int, values: list[str], col: int = 1) -> None:
    for i, v in enumerate(values):
        c = ws.cell(row=row, column=col + i, value=v)
        c.font, c.fill, c.alignment, c.border = HEADER_FONT, HEADER_FILL, WRAP, BOX


def _widths(ws, widths: dict[str, float]) -> None:
    for col, w in widths.items():
        ws.column_dimensions[col].width = w


def _title(ws, title: str, subtitle: str | None = None) -> None:
    ws["A1"] = title
    ws["A1"].font = TITLE
    if subtitle:
        ws["A2"] = subtitle
        ws["A2"].font = SUBTITLE
    ws.sheet_view.showGridLines = False


def _data_table(wb, ws, frame: pd.DataFrame, table: str, prefix: str, style: str) -> None:
    """Write an exported table as an Excel table and name every column `prefix_column`."""
    _header(ws, 1, list(frame.columns))
    for r, row in enumerate(frame.itertuples(index=False), start=2):
        for c, value in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=value.item() if hasattr(value, "item") else value)
    last = len(frame) + 1
    ref = f"A1:{get_column_letter(frame.shape[1])}{last}"
    t = Table(displayName=table, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name=style, showRowStripes=True)
    ws.add_table(t)
    for c, col in enumerate(frame.columns, start=1):
        letter = get_column_letter(c)
        _name(wb, f"{prefix}_{col}", _col_range(ws, letter, 2, last))
        ws.column_dimensions[letter].width = max(12, len(col) + 2)
    ws.freeze_panes = "A2"


def _block_range(name: str, start: str, n: int = N_DEPTHS - 1) -> str:
    """The n+1 rows of named column `name` starting at position `start` (a cell)."""
    return f"INDEX({name},{start}):INDEX({name},{start}+{n})"


# --------------------------------------------------------------------------- loading
def load_tables(results: Path = RESULTS) -> dict[str, pd.DataFrame]:
    curves = pd.read_csv(results / "phase6_curves.csv")
    deciles = pd.read_csv(results / "phase6_deciles.csv")
    prereg = pd.read_csv(results / "phase6_prereg_curve.csv")
    constants = pd.read_csv(results / "phase6_constants.csv").set_index("name")["value"]
    qini = pd.read_csv(results / "phase5_qini.csv")
    pairs = pd.read_csv(results / "phase5_qini_pairs.csv")
    optimum = pd.read_csv(results / "phase5_optimum.csv")
    pre_dec = pd.read_csv(results / "phase5_deciles.csv")
    order = [r[0] for r in RANKINGS]
    curves["score"] = pd.Categorical(curves["score"], order, ordered=True)
    curves = curves.sort_values(["score", "depth_pct"]).reset_index(drop=True)
    curves["score"] = curves["score"].astype(str)
    deciles["score"] = pd.Categorical(deciles["score"], order, ordered=True)
    deciles = deciles.sort_values(["score", "decile"]).reset_index(drop=True)
    deciles["score"] = deciles["score"].astype(str)
    return {
        "curves": curves[
            [
                "key", "score", "depth_pct", "depth", "effect", "revenue_effect",
                "rev_low", "rev_high", "rev_vs_all_low", "rev_vs_all_high",
                "rev_vs_spend_low", "rev_vs_spend_high",
            ]
        ],
        "deciles": deciles[
            [
                "key", "score", "decile", "n_sms", "n_control", "rate_sms", "rate_control",
                "effect", "ci_low", "ci_high", "mean_receipt_value",
            ]
        ],
        "prereg": prereg[
            ["depth_pct", "depth", "effect", "revenue_effect", "rev_low", "rev_high",
             "rev_vs_all_low", "rev_vs_all_high"]
        ],
        "constants": constants,
        "qini": qini,
        "pairs": pairs,
        "optimum": optimum,
        "prereg_deciles": pre_dec[pre_dec["score"] == "t_learner"].reset_index(drop=True),
    }  # fmt: skip


# --------------------------------------------------------------------------- sheets
def inputs_sheet(wb: Workbook, ws, constants: pd.Series) -> None:
    _title(
        ws,
        "Campaign ROI model: who should get the SMS, and how many?",
        "X5 RetailHero randomized SMS campaign, 200,039 clients. Change the yellow cells; "
        "every other figure in the workbook is a formula.",
    )
    _widths(ws, {"A": 44, "B": 30, "C": 18, "D": 100})
    _header(ws, 4, ["Assumption", "Value", "Allowed", "What it means"])
    rows = [
        ("SMS_Cost", "SMS cost per message (₽)", 3.0, RUB2, "0.01 to 50",
         "Price of one SMS. Base 3 ₽ (D41); Russian bulk prices are about 1.5-6.5 ₽."),
        ("Gross_Margin", "Gross margin on incremental sales", 0.246, PCT1, "1% to 90%",
         "Share of an incremental purchase kept as gross profit. Base 24.6% "
         "(X5 Retail Group, FY2019)."),
        ("List_Size", "Clients on the campaign list", 200_039, INT, "whole number >= 1",
         "Profit scales with the list; assumes a new list looks like these 200,039 clients."),
        ("Ranking_Label", "Ranking used to choose who gets the SMS", DEFAULT_RANKING, None,
         "drop-down", "Clients are sorted by this score, highest first. Drives Profit, "
         "Sensitivity and Uplift_by_decile."),
        ("Eval_Depth", "Depth to evaluate (share of the list sent)", DEFAULT_DEPTH, PCT0,
         "0% to 100%, whole %", "The depth whose profit and intervals Profit reports in detail."),
    ]  # fmt: skip
    for i, (name, label, value, fmt, allowed, note) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=label).font = BOLD
        c = ws.cell(row=i, column=2, value=value)
        c.font, c.fill, c.border = INPUT_FONT, INPUT_FILL, BOX
        if fmt:
            c.number_format = fmt
        ws.cell(row=i, column=3, value=allowed).font = NOTE_FONT
        ws.cell(row=i, column=4, value=note).alignment = WRAP
        _name(wb, name, _abs(ws, f"B{i}"))

    dv = [
        DataValidation(type="decimal", operator="between", formula1="0.01", formula2="50"),
        DataValidation(type="decimal", operator="between", formula1="0.01", formula2="0.9"),
        DataValidation(type="whole", operator="between", formula1="1", formula2="100000000"),
        DataValidation(type="list", formula1="=rank_labels"),
        DataValidation(
            type="custom", formula1="=AND(B9>=0,B9<=1,ABS(ROUND(B9*100,0)-B9*100)<1E-9)"
        ),
    ]
    for i, v in enumerate(dv, start=5):
        v.error = "Outside the allowed range (see column C)."
        v.errorTitle = "Input not allowed"
        v.showErrorMessage = True
        ws.add_data_validation(v)
        v.add(f"B{i}")

    ws["A12"] = "From the data (do not edit)"
    ws["A12"].font = Font(bold=True, color=NAVY, size=12)
    _header(ws, 13, ["Figure", "Value", "", "Source"])
    data = [
        ("Avg_Receipt", "Mean pre-period receipt value, all clients (₽)",
         constants["mean_receipt_value_all"], RUB2,
         "mart.client_features.avg_receipt_value; values an incremental purchase (D24)."),
        ("Avg_Receipt_Test", "Mean pre-period receipt value, test split (₽)",
         constants["mean_receipt_value_test"], RUB2, "Used on the Preregistered sheet (D41)."),
        ("Clients_Estimated", "Clients the curves were estimated on",
         int(constants["list_size_estimated"]), INT, "All labelled clients, cross-fitted (D43)."),
        ("N_Boot", "Bootstrap resamples behind every interval", int(constants["n_boot"]), INT,
         "Within-arm resamples, D43 seed; intervals are exact for any margin and cost (D44)."),
        ("Base_Margin", "Base-case gross margin", constants["gross_margin_base"], PCT1,
         "Type it back into B6 to return to the base case."),
        ("Base_Cost", "Base-case SMS cost (₽)", constants["sms_cost_base"], RUB2,
         "Type it back into B5 to return to the base case."),
    ]  # fmt: skip
    for i, (name, label, value, fmt, note) in enumerate(data, start=14):
        ws.cell(row=i, column=1, value=label)
        c = ws.cell(row=i, column=2, value=float(value))
        c.fill, c.number_format, c.border = DATA_FILL, fmt, BOX
        ws.cell(row=i, column=4, value=note).alignment = WRAP
        _name(wb, name, _abs(ws, f"B{i}"))

    ws["A21"] = "Rankings"
    ws["A21"].font = Font(bold=True, color=NAVY, size=12)
    _header(ws, 22, ["Ranking (drop-down label)", "Score id in the data", "", "Note"])
    first = 23
    for i, (sid, label, note) in enumerate(RANKINGS, start=first):
        ws.cell(row=i, column=1, value=label)
        ws.cell(row=i, column=2, value=sid).fill = DATA_FILL
        ws.cell(row=i, column=4, value=note).alignment = WRAP
    last = first + len(RANKINGS) - 1
    _name(wb, "rank_labels", _col_range(ws, "A", first, last))
    _name(wb, "rank_ids", _col_range(ws, "B", first, last))

    ws["A31"] = "Lookup helpers (formulas)"
    ws["A31"].font = Font(bold=True, color=NAVY, size=12)
    helpers = [
        ("Ranking_Id", "Score id of the selected ranking",
         "=INDEX(rank_ids,MATCH(Ranking_Label,rank_labels,0))"),
        ("Curve_Start", "Row of its 0% depth in Curve_data", '=MATCH(Ranking_Id&"|0",cur_key,0)'),
        ("Spend_Start", "Row of the 90-day spend curve", '=MATCH("spend_90d|0",cur_key,0)'),
        ("Random_Start", "Row of the random curve", '=MATCH("random|0",cur_key,0)'),
        ("Eval_Pct", "Evaluated depth as a whole percent", "=ROUND(Eval_Depth*100,0)"),
        ("Decile_Start", "Row of its decile 1 in Decile_data",
         '=MATCH(Ranking_Id&"|1",dec_key,0)'),
    ]  # fmt: skip
    for i, (name, label, formula) in enumerate(helpers, start=32):
        ws.cell(row=i, column=1, value=label)
        ws.cell(row=i, column=2, value=formula).border = BOX
        _name(wb, name, _abs(ws, f"B{i}"))
    ws.freeze_panes = "A4"


PROFIT_COLS = [
    ("A", "Depth (share of list sent)", PCT0, 10),
    ("B", "Clients sent the SMS", INT, 12),
    ("C", "Effect on purchase rate (pp)", PCT2, 11),
    ("D", "Incremental buyers", INT, 11),
    ("E", "Revenue effect per client sent (₽)", RUB2, 13),
    ("F", "Incremental revenue-equivalent (₽)", RUB, 15),
    ("G", "Gross profit on it (₽)", RUB, 13),
    ("H", "SMS cost (₽)", RUB, 12),
    ("I", "Profit (₽)", RUB, 13),
    ("J", "Profit 95% low", RUB, 12),
    ("K", "Profit 95% high", RUB, 12),
    ("L", "Gain vs sending to everyone (₽)", RUB, 13),
    ("M", "95% low", RUB, 11),
    ("N", "95% high", RUB, 11),
    ("O", "Profit: 90-day spend list (₽)", RUB, 13),
    ("P", "Profit: random list (₽)", RUB, 13),
    ("Q", "Gain vs 90-day spend list at this depth (₽)", RUB, 14),
    ("R", "95% low", RUB, 11),
    ("S", "95% high", RUB, 11),
]
P_FIRST = 36  # first data row of the profit table
P_LAST = P_FIRST + N_DEPTHS - 1


def profit_sheet(wb: Workbook, ws) -> None:
    _title(ws, "Profit by targeting depth")
    ws["A2"] = (
        '="Ranking: "&Ranking_Label&"  |  SMS "&TEXT(SMS_Cost,"0.00")&" ₽  |  margin "'
        '&TEXT(Gross_Margin,"0.0%")&"  |  list of "&TEXT(List_Size,"#,##0")&" clients"'
    )
    ws["A2"].font = SUBTITLE
    for col, _, _, w in PROFIT_COLS:
        ws.column_dimensions[col].width = w
    ws.column_dimensions["A"].width = 46

    # Main table first, so the summary can name its columns.
    hdr = P_FIRST - 1
    _header(ws, hdr, [h for _, h, _, _ in PROFIT_COLS])
    ws.row_dimensions[hdr].height = 58
    for k in range(N_DEPTHS):
        r = P_FIRST + k
        row = f"Curve_Start+{k}"
        f = {
            "A": k / 100,
            "B": f"=A{r}*List_Size",
            "C": f"=INDEX(cur_effect,{row})",
            "D": f"=C{r}*B{r}",
            "E": f"=INDEX(cur_revenue_effect,{row})",
            "F": f"=E{r}*B{r}",
            "G": f"=Gross_Margin*F{r}",
            "H": f"=SMS_Cost*B{r}",
            "I": f"=G{r}-H{r}",
            "J": f"=Gross_Margin*(INDEX(cur_rev_low,{row})*List_Size)-H{r}",
            "K": f"=Gross_Margin*(INDEX(cur_rev_high,{row})*List_Size)-H{r}",
            "L": f"=I{r}-$I${P_LAST}",
            "M": f"=Gross_Margin*(INDEX(cur_rev_vs_all_low,{row})*List_Size)"
            f"-SMS_Cost*(B{r}-List_Size)",
            "N": f"=Gross_Margin*(INDEX(cur_rev_vs_all_high,{row})*List_Size)"
            f"-SMS_Cost*(B{r}-List_Size)",
            "O": f"=Gross_Margin*(INDEX(cur_revenue_effect,Spend_Start+{k})*B{r})-H{r}",
            "P": f"=Gross_Margin*(INDEX(cur_revenue_effect,Random_Start+{k})*B{r})-H{r}",
            "Q": f"=I{r}-O{r}",
            "R": f"=Gross_Margin*(INDEX(cur_rev_vs_spend_low,{row})*List_Size)",
            "S": f"=Gross_Margin*(INDEX(cur_rev_vs_spend_high,{row})*List_Size)",
        }
        for col, _, fmt, _ in PROFIT_COLS:
            c = ws[f"{col}{r}"]
            c.value, c.number_format = f[col], fmt
    for col, short in [("A", "depth"), ("B", "sent"), ("C", "effect"), ("D", "buyers"),
                       ("E", "rev"), ("F", "incr_rev"), ("I", "profit"), ("J", "low"),
                       ("K", "high"), ("L", "vs_all"), ("M", "vs_all_low"),
                       ("N", "vs_all_high"), ("O", "spend"), ("P", "random"),
                       ("Q", "vs_spend"), ("R", "vs_spend_low"),
                       ("S", "vs_spend_high")]:  # fmt: skip
        _name(wb, f"P_{short}", _col_range(ws, col, P_FIRST, P_LAST))
    ws.conditional_formatting.add(
        f"I{P_FIRST}:I{P_LAST}",
        ColorScaleRule(start_type="min", start_color="F8CBAD", mid_type="num", mid_value=0,
                       mid_color="FFFFFF", end_type="max", end_color="A9D08E"),
    )  # fmt: skip

    # Summary block.
    ws["A4"] = "Headline at the assumptions on Inputs"
    ws["A4"].font = Font(bold=True, color=NAVY, size=12)
    _header(ws, 5, ["Figure", "Estimate", "95% low", "95% high", "How it is computed"])
    ws.merge_cells("E5:I5")
    at = "Eval_Pct+1"  # row k of the profit table is depth k%
    best = "MATCH(MAX(P_profit),P_profit,0)"
    rows = [
        ("Best estimated depth", f"=INDEX(P_depth,{best})", None, None, PCT0, True,
         "Depth with the highest profit (first if tied). A point estimate: argmax of a noisy "
         "curve; judge it by the intervals below."),
        ("Profit at the best depth (₽)", "=MAX(P_profit)", f"=INDEX(P_low,{best})",
         f"=INDEX(P_high,{best})", RUB, True, "Margin x incremental revenue - SMS cost."),
        ("Profit if every client gets the SMS (₽)", f"=INDEX(P_profit,{N_DEPTHS})",
         f"=INDEX(P_low,{N_DEPTHS})", f"=INDEX(P_high,{N_DEPTHS})", RUB, False,
         "Send to everyone minus send to nobody."),
        ("Depth evaluated (from Inputs)", "=Eval_Depth", None, None, PCT0, False, ""),
        ("Profit at the evaluated depth (₽)", f"=INDEX(P_profit,{at})", f"=INDEX(P_low,{at})",
         f"=INDEX(P_high,{at})", RUB, True, "Bootstrap 95% interval (D43 resamples)."),
        ("Gain vs sending to everyone (₽)", f"=INDEX(P_vs_all,{at})",
         f"=INDEX(P_vs_all_low,{at})", f"=INDEX(P_vs_all_high,{at})", RUB, True,
         "Paired on the same resamples. If the whole interval is above 0, this depth beats "
         "a blanket send."),
        ("Gain vs the 90-day spend list at the same depth (₽)", f"=INDEX(P_vs_spend,{at})",
         f"=INDEX(P_vs_spend_low,{at})", f"=INDEX(P_vs_spend_high,{at})", RUB, True,
         "Paired. The 'best customers' campaign of Scenario A, same number of SMS."),
        ("Incremental buyers at the evaluated depth", f"=INDEX(P_buyers,{at})", None, None,
         INT, False, "Effect on purchase rate x clients sent."),
        ("Clients sent the SMS at the evaluated depth", f"=INDEX(P_sent,{at})", None, None,
         INT, False, ""),
        ("SMS cost at which the evaluated depth stops paying (₽)",
         f'=IFERROR(Gross_Margin*INDEX(P_incr_rev,{at})/INDEX(P_sent,{at}),"n/a")',
         f'=IFERROR(Gross_Margin*INDEX(cur_rev_low,Curve_Start+Eval_Pct)*List_Size'
         f'/INDEX(P_sent,{at}),"n/a")',
         f'=IFERROR(Gross_Margin*INDEX(cur_rev_high,Curve_Start+Eval_Pct)*List_Size'
         f'/INDEX(P_sent,{at}),"n/a")', RUB2, False,
         "Closed form: margin x incremental revenue / SMS sent."),
        ("SMS cost at which sending to everyone stops paying (₽)",
         f"=Gross_Margin*INDEX(P_incr_rev,{N_DEPTHS})/INDEX(P_sent,{N_DEPTHS})",
         f"=Gross_Margin*INDEX(cur_rev_low,Curve_Start+100)*List_Size/INDEX(P_sent,{N_DEPTHS})",
         f"=Gross_Margin*INDEX(cur_rev_high,Curve_Start+100)*List_Size/INDEX(P_sent,{N_DEPTHS})",
         RUB2, False, "Same, for the whole list."),
        ("Break-even uplift for one SMS", "=SMS_Cost/(Gross_Margin*Avg_Receipt)", None, None,
         PCT2, False, "Closed form: SMS cost / (margin x mean receipt value). A client must "
         "gain at least this much purchase probability for the SMS to pay."),
        ("Gross margin on one incremental purchase (₽)", "=Gross_Margin*Avg_Receipt", None,
         None, RUB2, False, "Margin x mean receipt value."),
    ]  # fmt: skip
    names = ["S_Best_Depth", "S_Best_Profit", "S_All_Profit", None, "S_Eval_Profit",
             "S_Eval_vs_All", "S_Eval_vs_Spend", "S_Eval_Buyers", "S_Eval_Sent",
             "S_Eval_Breakeven_Cost", "S_All_Breakeven_Cost", "S_Breakeven_Uplift",
             "S_Margin_Per_Purchase"]  # fmt: skip
    for i, ((label, est, lo, hi, fmt, key, note), nm) in enumerate(
        zip(rows, names, strict=True), start=6
    ):
        ws.cell(row=i, column=1, value=label).font = BOLD if key else Font()
        for col, value in zip("BCD", (est, lo, hi), strict=True):
            if value is None:
                continue
            c = ws[f"{col}{i}"]
            c.value, c.number_format, c.border = value, fmt, BOX
            if key:
                c.fill = KEY_FILL
        ws.merge_cells(f"E{i}:I{i}")
        ws[f"E{i}"] = note
        ws[f"E{i}"].font = NOTE_FONT
        ws[f"E{i}"].alignment = WRAP
        if len(note) > 95:
            ws.row_dimensions[i].height = 30
        if nm:
            _name(wb, nm, _abs(ws, f"B{i}"))
            if lo is not None:
                _name(wb, nm + "_Low", _abs(ws, f"C{i}"))
                _name(wb, nm + "_High", _abs(ws, f"D{i}"))
    # All rankings at the same assumptions.
    top = 6 + len(rows) + 1
    ws.cell(row=top, column=1, value="Every ranking at these assumptions").font = Font(
        bold=True, color=NAVY, size=12
    )
    _header(ws, top + 1, ["Ranking", "Best depth", "Profit at best depth (₽)",
                          "Profit at evaluated depth (₽)", "95% low", "95% high",
                          "Gain vs everyone at evaluated depth (₽)", "95% low", "95% high",
                          "Row in Curve_data"])  # fmt: skip
    ws.row_dimensions[top + 1].height = 45
    for j, (sid, label, _) in enumerate(RANKINGS):
        r = top + 2 + j
        st = f"$J{r}"
        rev, dep = _block_range("cur_revenue_effect", st), _block_range("cur_depth", st)
        arr = f"Gross_Margin*({rev}*({dep}*List_Size))-SMS_Cost*({dep}*List_Size)"
        at_ = f"{st}+Eval_Pct"
        sent = f"(INDEX(cur_depth,{at_})*List_Size)"
        cells = {
            "A": label,
            "J": f'=MATCH("{sid}|0",cur_key,0)',
            "B": ArrayFormula(f"B{r}", f"=INDEX({dep},MATCH(MAX({arr}),{arr},0))"),
            "C": ArrayFormula(f"C{r}", f"=MAX({arr})"),
            "D": f"=Gross_Margin*(INDEX(cur_revenue_effect,{at_})*(INDEX(cur_depth,{at_})"
            f"*List_Size))-SMS_Cost*(INDEX(cur_depth,{at_})*List_Size)",
            "E": f"=Gross_Margin*(INDEX(cur_rev_low,{at_})*List_Size)-SMS_Cost*{sent}",
            "F": f"=Gross_Margin*(INDEX(cur_rev_high,{at_})*List_Size)-SMS_Cost*{sent}",
            "G": f"=D{r}-(Gross_Margin*(INDEX(cur_revenue_effect,{st}+100)*List_Size)"
            f"-SMS_Cost*List_Size)",
            "H": f"=Gross_Margin*(INDEX(cur_rev_vs_all_low,{at_})*List_Size)"
            f"-SMS_Cost*({sent}-List_Size)",
            "I": f"=Gross_Margin*(INDEX(cur_rev_vs_all_high,{at_})*List_Size)"
            f"-SMS_Cost*({sent}-List_Size)",
        }
        for col, v in cells.items():
            c = ws[f"{col}{r}"]
            c.value = v
            c.border = BOX
            c.number_format = {"B": PCT0, "J": "0"}.get(col, RUB)
        ws[f"J{r}"].font = NOTE_FONT
    ws.cell(row=top + 2 + len(RANKINGS), column=1,
            value="Intervals: bootstrap 95%, 1,000 within-arm resamples (D43), exact for any "
                  "margin, SMS cost and list size (D44). The best depth has no interval: it is "
                  "an argmax.").font = NOTE_FONT  # fmt: skip
    _name(wb, "R_Table", f"'{ws.title}'!$A${top + 2}:$J${top + 1 + len(RANKINGS)}")
    assert top + 3 + len(RANKINGS) < hdr, "summary overlaps the profit table"

    ws.freeze_panes = f"B{P_FIRST}"

    chart = LineChart()
    chart.title = (
        "Profit (₽) by share of the list sent: selected ranking vs 'best customers' and random"
    )
    chart.y_axis.number_format = '#,##0,"k"'
    chart.x_axis.number_format = "0%"
    chart.height, chart.width = 12, 24
    for col, label, dash in [("I", "Selected ranking", None), ("J", "95% low", "dash"),
                             ("K", "95% high", "dash"), ("O", "90-day spend list", None),
                             ("P", "Random list", None)]:  # fmt: skip
        s = Series(Reference(ws, min_col=ord(col) - 64, min_row=P_FIRST, max_row=P_LAST),
                   title=label)  # fmt: skip
        s.smooth = False
        s.graphicalProperties.line.width = 22000 if dash is None else 12000
        if dash:
            s.graphicalProperties.line.dashStyle = dash
            s.graphicalProperties.line.solidFill = "7F7F7F"
        chart.series.append(s)
    chart.set_categories(Reference(ws, min_col=1, min_row=P_FIRST, max_row=P_LAST))
    chart.x_axis.tickLblSkip = 10
    _style_chart(chart)
    chart.y_axis.delete = False
    ws.add_chart(chart, "K4")


def sensitivity_sheet(wb: Workbook, ws) -> None:
    _title(
        ws,
        "Sensitivity: gross margin x SMS cost",
        "Selected ranking (Inputs). Row and column headers are editable; every cell is an "
        "array formula over the 101-point profit curve, so no Data Table is needed.",
    )
    _widths(ws, {"A": 30, "B": 12, **{get_column_letter(c): 12 for c in range(3, 11)}})
    dep, rev = "P_depth", "P_rev"
    grids = [
        ("Best estimated depth", "G_Depth", PCT0,
         lambda m, c: f"=INDEX({dep},MATCH(MAX({_arr(m, c)}),{_arr(m, c)},0))", True),
        ("Profit at the best depth (₽)", "G_Profit", RUB,
         lambda m, c: f"=MAX({_arr(m, c)})", True),
        ("Gain from targeting vs sending to everyone (₽)", "G_Gain", RUB,
         lambda m, c: f"=MAX({_arr(m, c)})-({m}*(INDEX({rev},{N_DEPTHS})*List_Size)"
                      f"-{c}*List_Size)", True),
        ("Break-even uplift for one SMS (closed form)", "G_Breakeven", PCT2,
         lambda m, c: f"={c}/({m}*Avg_Receipt)", False),
    ]  # fmt: skip
    row = 4
    for title, name, fmt, formula, array in grids:
        ws.cell(row=row, column=1, value=title).font = Font(bold=True, color=NAVY, size=12)
        ws.cell(row=row + 1, column=1, value="Gross margin  \\  SMS cost (₽)").font = BOLD
        for j, cost in enumerate(COSTS):
            c = ws.cell(row=row + 1, column=3 + j, value=cost)
            c.font, c.fill, c.number_format, c.border = INPUT_FONT, INPUT_FILL, RUB2, BOX
        for i, m in enumerate(MARGINS):
            r = row + 2 + i
            c = ws.cell(row=r, column=2, value=m)
            c.font, c.fill, c.number_format, c.border = INPUT_FONT, INPUT_FILL, PCT1, BOX
            for j in range(len(COSTS)):
                col = get_column_letter(3 + j)
                mref, cref = f"$B{r}", f"{col}${row + 1}"
                f = formula(mref, cref)
                cell = ws[f"{col}{r}"]
                cell.value = ArrayFormula(f"{col}{r}", f) if array else f
                cell.number_format, cell.border = fmt, BOX
        first, last = row + 2, row + 1 + len(MARGINS)
        rng = f"C{first}:{get_column_letter(2 + len(COSTS))}{last}"
        _name(wb, name, f"'{ws.title}'!$C${first}:${get_column_letter(2 + len(COSTS))}${last}")
        _name(wb, name + "_Margins", f"'{ws.title}'!$B${first}:$B${last}")
        last_col = get_column_letter(2 + len(COSTS))
        _name(wb, name + "_Costs", f"'{ws.title}'!$C${row + 1}:${last_col}${row + 1}")
        ws.conditional_formatting.add(
            rng,
            ColorScaleRule(start_type="min", start_color="F8CBAD", end_type="max",
                           end_color="A9D08E"),
        )  # fmt: skip
        row = last + 2
    ws.cell(row=row, column=1, value=(
        "Reading the grids: where the best depth is 100%, a blanket send is the best estimate; "
        "where it is 0%, no SMS pays. The gain grid shows how much a targeted list adds over a "
        "blanket send. Profit intervals at any single margin and cost are on Profit."
    )).font = NOTE_FONT  # fmt: skip


def _style_chart(chart) -> None:
    """Legend below the plot, axis labels at the low edge (not on the zero line)."""
    chart.legend.position = "b"
    chart.legend.overlay = False
    chart.title.overlay = False
    chart.x_axis.tickLblPos = "low"
    chart.x_axis.delete = False
    chart.y_axis.delete = False


def _arr(m: str, c: str) -> str:
    return f"{m}*(P_rev*(P_depth*List_Size))-{c}*(P_depth*List_Size)"


def decile_sheet(wb: Workbook, ws) -> None:
    _title(ws, "Uplift by score decile")
    ws["A2"] = (
        '="Ranking: "&Ranking_Label&"  |  decile 1 = highest score  |  all 200,039 clients, '
        'cross-fitted scores (D43)"'
    )
    ws["A2"].font = SUBTITLE
    cols = [
        ("A", "Decile", "0", 8),
        ("B", "Clients sent SMS", INT, 11),
        ("C", "Clients in control", INT, 11),
        ("D", "Purchase rate, SMS", PCT1, 11),
        ("E", "Purchase rate, control", PCT1, 11),
        ("F", "Effect (pp)", PCT2, 10),
        ("G", "95% low", PCT2, 10),
        ("H", "95% high", PCT2, 10),
        ("I", "Mean receipt value (₽)", RUB, 12),
        ("J", "Break-even uplift for this decile", PCT2, 13),
        ("K", "Does the SMS pay here?", None, 26),
        ("L", "Profit added by this decile (₽)", RUB, 14),
        ("M", "Chart: CI below", PCT2, 9),
        ("N", "Chart: CI above", PCT2, 9),
    ]
    _header(ws, 4, [h for _, h, _, _ in cols])
    ws.row_dimensions[4].height = 45
    for col, _, _, w in cols:
        ws.column_dimensions[col].width = w
    for d in range(1, 11):
        r = 4 + d
        at = f"Decile_Start+{d - 1}"
        f = {
            "A": d,
            "B": f"=INDEX(dec_n_sms,{at})",
            "C": f"=INDEX(dec_n_control,{at})",
            "D": f"=INDEX(dec_rate_sms,{at})",
            "E": f"=INDEX(dec_rate_control,{at})",
            "F": f"=INDEX(dec_effect,{at})",
            "G": f"=INDEX(dec_ci_low,{at})",
            "H": f"=INDEX(dec_ci_high,{at})",
            "I": f"=INDEX(dec_mean_receipt_value,{at})",
            "J": f"=SMS_Cost/(Gross_Margin*I{r})",
            "K": f'=IF(G{r}>J{r},"Yes, clearly",IF(F{r}>J{r},"Probably (CI spans it)",'
            f'IF(H{r}<J{r},"No, clearly","Probably not (CI spans it)")))',
            "L": f"=INDEX(P_profit,{10 * d + 1})-INDEX(P_profit,{10 * (d - 1) + 1})",
            "M": f"=F{r}-G{r}",
            "N": f"=H{r}-F{r}",
        }
        for col, _, fmt, _ in cols:
            c = ws[f"{col}{r}"]
            c.value, c.border = f[col], BOX
            if fmt:
                c.number_format = fmt
        ws[f"M{r}"].font = ws[f"N{r}"].font = NOTE_FONT
    _name(wb, "D_Profit_Added", f"'{ws.title}'!$L$5:$L$14")
    _name(wb, "D_Effect", f"'{ws.title}'!$F$5:$F$14")
    ws["A16"] = (
        "Effect = purchase rate with SMS minus without, within the decile (randomized, so "
        "unbiased); Wald 95% CI (D40). Break-even uplift uses the decile's own mean receipt "
        "value: SMS cost / (margin x value). Profit added = profit curve at 10d% minus at "
        "10(d-1)% (CUPED-adjusted, so the deciles add up to the curve; D44)."
    )
    ws["A16"].font = NOTE_FONT
    ws.merge_cells("A16:L18")
    ws["A16"].alignment = WRAP

    bar = BarChart()
    bar.title = (
        "SMS effect on purchase rate (pp, 95% CI) by score decile (1 = highest), vs break-even"
    )
    bar.y_axis.number_format = "0%"
    s = Series(Reference(ws, min_col=6, min_row=5, max_row=14), title="Effect")
    s.graphicalProperties.solidFill = "4472C4"
    s.errBars = ErrorBars(
        errDir="y",
        errBarType="both",
        errValType="cust",
        noEndCap=False,
        plus=NumDataSource(numRef=NumRef(f=f"'{ws.title}'!$N$5:$N$14")),
        minus=NumDataSource(numRef=NumRef(f=f"'{ws.title}'!$M$5:$M$14")),
    )
    bar.series.append(s)
    line = LineChart()
    ls = Series(Reference(ws, min_col=10, min_row=5, max_row=14), title="Break-even uplift")
    ls.graphicalProperties.line.solidFill = "C00000"
    ls.graphicalProperties.line.dashStyle = "dash"
    ls.smooth = False
    line.series.append(ls)
    cats = Reference(ws, min_col=1, min_row=5, max_row=14)
    bar.set_categories(cats)
    line.set_categories(cats)
    bar.x_axis.delete = False
    bar.y_axis.delete = False
    bar += line
    _style_chart(bar)
    bar.height, bar.width = 9, 20
    ws.add_chart(bar, "A20")


def preregistered_sheet(wb: Workbook, ws, t: dict) -> None:
    _title(
        ws,
        "Pre-registered result: T-learner on the test split (D39-D41)",
        "Chosen by the pre-registered D40 rule before any profit was computed. 60,009 test "
        "clients, unadjusted revenue difference, scaled to the list on Inputs.",
    )
    _widths(ws, {"A": 34, "B": 14, "C": 14, "D": 14, "E": 14, "F": 14, "G": 14, "H": 14,
                 "I": 14, "J": 14})  # fmt: skip

    ws["A4"] = "Qini coefficient on the test split (D40)"
    ws["A4"].font = Font(bold=True, color=NAVY, size=12)
    _header(ws, 5, ["Score", "Qini", "95% low", "95% high"])
    label = {sid: lab.replace(" (cross-fitted)", "") for sid, lab, _ in RANKINGS}
    for i, q in enumerate(t["qini"].itertuples(index=False), start=6):
        ws.cell(row=i, column=1, value=label.get(q.score, q.score))
        for col, v in zip("BCD", (q.qini, q.ci_low, q.ci_high), strict=True):
            c = ws[f"{col}{i}"]
            c.value, c.number_format, c.fill, c.border = float(v), "0.0000", DATA_FILL, BOX
    r = 6 + len(t["qini"])
    pairs = t["pairs"]
    tie = bool(((pairs["ci_low"] <= 0) & (pairs["ci_high"] >= 0)).all())
    note = f"Best Qini: {label[pairs['best'].iloc[0]]}. " + (
        "Its paired differences with the other uplift models all have 95% intervals "
        "containing 0, so the D40 rule picks the simplest model: the T-learner."
        if tie
        else "The D40 rule picks the T-learner (see docs/decisions.md D40)."
    )
    ws.cell(row=r, column=1, value=note).font = NOTE_FONT
    ws.cell(row=r, column=1).alignment = WRAP
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    ws.row_dimensions[r].height = 42

    top = r + 2
    ws.cell(row=top, column=1, value="Profit at the assumptions on Inputs").font = Font(
        bold=True, color=NAVY, size=12
    )
    _header(ws, top + 1, ["Figure", "Estimate", "95% low", "95% high"])
    first, last = top + 12, top + 12 + N_DEPTHS - 1
    rng = {c: f"${c}${first}:${c}${last}" for c in "ABCDEFGHIJ"}
    best = f"MATCH(MAX({rng['F']}),{rng['F']},0)"
    summary = [
        ("Best estimated depth", f"=INDEX({rng['A']},{best})", None, None, PCT0, "PR_Best_Depth"),
        ("Profit at the best depth (₽)", f"=MAX({rng['F']})", f"=INDEX({rng['G']},{best})",
         f"=INDEX({rng['H']},{best})", RUB, "PR_Best_Profit"),
        ("Profit if every client gets the SMS (₽)", f"=F{last}", f"=G{last}", f"=H{last}", RUB,
         "PR_All_Profit"),
        ("Break-even uplift for one SMS", "=SMS_Cost/(Gross_Margin*Avg_Receipt_Test)", None,
         None, PCT2, "PR_Breakeven_Uplift"),
    ]  # fmt: skip
    for i, (lab, est, lo, hi, fmt, nm) in enumerate(summary, start=top + 2):
        ws.cell(row=i, column=1, value=lab).font = BOLD
        for col, v in zip("BCD", (est, lo, hi), strict=True):
            if v is not None:
                c = ws[f"{col}{i}"]
                c.value, c.number_format, c.border = v, fmt, BOX
        _name(wb, nm, _abs(ws, f"B{i}"))
        if lo is not None:
            _name(wb, nm + "_Low", _abs(ws, f"C{i}"))
            _name(wb, nm + "_High", _abs(ws, f"D{i}"))
    opt = t["optimum"].set_index("score").loc["t_learner"]
    ws.cell(row=top + 7, column=1, value=(
        f"Phase 5 rule (D41), base assumptions only: recommended depth "
        f"{opt['recommended_depth']:.0%}. That rule also recommends 8% for a random ranking, so "
        "it fails its positive control (D43). At ±270k ₽ the single-split intervals cannot "
        "support a depth decision; the Profit sheet uses the D43 analysis."
    )).font = NOTE_FONT  # fmt: skip
    ws.merge_cells(start_row=top + 7, start_column=1, end_row=top + 9, end_column=10)
    ws.cell(row=top + 7, column=1).alignment = WRAP

    hdr = first - 1
    _header(ws, hdr, ["Depth", "Clients sent the SMS", "Effect on purchase rate (pp)",
                      "Revenue effect per client sent (₽)", "Incremental revenue-equivalent (₽)",
                      "Profit (₽)", "Profit 95% low", "Profit 95% high",
                      "Gain vs sending to everyone (₽)", "Incremental buyers"])  # fmt: skip
    ws.row_dimensions[hdr].height = 45
    for k in range(N_DEPTHS):
        r = first + k
        at = f"{k + 1}"
        f = {
            "A": (k / 100, PCT0),
            "B": (f"=A{r}*List_Size", INT),
            "C": (f"=INDEX(pre_effect,{at})", PCT2),
            "D": (f"=INDEX(pre_revenue_effect,{at})", RUB2),
            "E": (f"=D{r}*B{r}", RUB),
            "F": (f"=Gross_Margin*E{r}-SMS_Cost*B{r}", RUB),
            "G": (f"=Gross_Margin*(INDEX(pre_rev_low,{at})*List_Size)-SMS_Cost*B{r}", RUB),
            "H": (f"=Gross_Margin*(INDEX(pre_rev_high,{at})*List_Size)-SMS_Cost*B{r}", RUB),
            "I": (f"=F{r}-$F${last}", RUB),
            "J": (f"=C{r}*B{r}", INT),
        }
        for col, (v, fmt) in f.items():
            c = ws[f"{col}{r}"]
            c.value, c.number_format = v, fmt
    _name(wb, "PR_profit", f"'{ws.title}'!$F${first}:$F${last}")
    _name(wb, "PR_low", f"'{ws.title}'!$G${first}:$G${last}")
    _name(wb, "PR_high", f"'{ws.title}'!$H${first}:$H${last}")
    ws.freeze_panes = f"B{first}"

    # Pre-registered T-learner deciles, static (D40 table).
    c0 = 6
    ws.cell(row=4, column=c0, value="T-learner deciles on the test split (D40)").font = Font(
        bold=True, color=NAVY, size=12
    )
    heads = ["Decile", "Effect (pp)", "95% low", "95% high", "Mean receipt (₽)"]
    _header(ws, 5, heads, col=c0)
    for i, d in enumerate(t["prereg_deciles"].itertuples(index=False), start=6):
        for j, (v, fmt) in enumerate(
            [
                (int(d.decile), "0"),
                (d.effect, PCT2),
                (d.ci_low, PCT2),
                (d.ci_high, PCT2),
                (d.mean_receipt_value, RUB),
            ]  # fmt: skip
        ):
            c = ws.cell(row=i, column=c0 + j, value=float(v) if j else v)
            c.number_format, c.fill, c.border = fmt, DATA_FILL, BOX
    for j in range(len(heads)):
        ws.column_dimensions[get_column_letter(c0 + j)].width = 12


NOTES = [
    ("What this workbook answers",
     "Q8: how many clients deep should an SMS campaign go to maximise profit, which ranking "
     "should choose them, and how sensitive is that to SMS cost and gross margin."),
    ("Where the numbers come from",
     "A randomized experiment: X5 RetailHero, 200,039 labelled clients, about half sent an SMS "
     "at random. Within any group of clients chosen by a pre-period score, the purchase-rate "
     "difference between the SMS and control arms is an unbiased estimate of the SMS effect. "
     "Curves: data/results/phase6_curves.csv, exported by `python -m uplift export-curves`; "
     "this workbook: `python -m uplift excel`."),
    ("Profit",
     "Profit(depth) = gross margin x incremental revenue-equivalent - SMS cost x SMS sent. "
     "Incremental revenue-equivalent = the CUPED-adjusted arm difference in (purchase x the "
     "client's pre-period average receipt value) among the top clients, x clients sent "
     "(D41, D43)."),
    ("Rankings",
     "Scores are cross-fitted: each client is scored by models trained on the other four folds "
     "(D43). The causal forest is the default because it is the only ranking whose gain over a "
     "blanket send has a 95% interval above 0. That choice was made after the results; the "
     "pre-registered T-learner result is on its own sheet and in every comparison table."),
    ("Intervals",
     "Bootstrap 95%, 1,000 within-arm resamples (D43). Profit is an increasing affine function "
     "of incremental revenue when margin > 0, so the stored revenue percentiles give exact "
     "profit intervals for any margin, SMS cost and list size (D44). Gains vs sending to "
     "everyone and vs the 90-day spend list are paired on the same resamples."),
    ("Best depth",
     "The depth with the highest estimated profit. It is the argmax of a noisy curve, so it "
     "has no interval here and is optimistic; the pre-registered depth rule failed its "
     "positive control (D43). Read it as 'the best estimated policy, to be confirmed with a "
     "holdout', and judge depths by their paired gains."),
    ("Break-even",
     "Break-even uplift = SMS cost / (margin x mean receipt value): the purchase-probability "
     "gain one SMS must cause to pay for itself. Break-even SMS cost of a depth = margin x "
     "incremental revenue / SMS sent."),
    ("Reconciliation",
     "Saved values are computed by desktop Excel. tests/test_workbook.py asserts that every "
     "profit, interval, best depth and sensitivity cell equals the Python calculation "
     "(uplift.profit) to 0.01 ₽, and that the data sheets equal the exported files (D42, D44)."),
    ("Limitations",
     "The outcome is a purchase (yes/no), not measured incremental revenue; an incremental "
     "purchase is valued at one average receipt. Margin and SMS cost are external "
     "assumptions. The data is Russian grocery data from 2019: the method transfers, the "
     "numbers may not. Scaling to another list size assumes the same mix of clients."),
    ("Data attribution",
     "Data courtesy of X5 Retail Group via the RetailHero hackathon (2019), used for "
     "non-commercial educational purposes."),
]  # fmt: skip


def notes_sheet(ws) -> None:
    _title(ws, "Notes and assumptions")
    _widths(ws, {"A": 26, "B": 110})
    for i, (k, v) in enumerate(NOTES, start=3):
        ws.cell(row=i, column=1, value=k).font = BOLD
        c = ws.cell(row=i, column=2, value=v)
        c.alignment = WRAP
        ws.cell(row=i, column=1).alignment = WRAP
        ws.row_dimensions[i].height = 15 * (len(v) // 105 + 1)


def build(path: Path = OUT, results: Path = RESULTS) -> Path:
    t = load_tables(results)
    wb = Workbook()
    ws_in = wb.active
    ws_in.title = "Inputs"
    ws_profit = wb.create_sheet("Profit")
    ws_sens = wb.create_sheet("Sensitivity")
    ws_dec = wb.create_sheet("Uplift_by_decile")
    ws_pre = wb.create_sheet("Preregistered")
    ws_notes = wb.create_sheet("Notes")
    ws_curve = wb.create_sheet("Curve_data")
    ws_dd = wb.create_sheet("Decile_data")
    ws_pd = wb.create_sheet("Prereg_data")

    _data_table(wb, ws_curve, t["curves"], "tblCurves", "cur", "TableStyleLight1")
    _data_table(wb, ws_dd, t["deciles"], "tblDeciles", "dec", "TableStyleLight1")
    _data_table(wb, ws_pd, t["prereg"], "tblPrereg", "pre", "TableStyleLight1")
    for ws in (ws_curve, ws_dd, ws_pd):
        ws.sheet_properties.tabColor = "A6A6A6"
    ws_in.sheet_properties.tabColor = "FFC000"

    inputs_sheet(wb, ws_in, t["constants"])
    profit_sheet(wb, ws_profit)
    sensitivity_sheet(wb, ws_sens)
    decile_sheet(wb, ws_dec)
    preregistered_sheet(wb, ws_pre, t)
    notes_sheet(ws_notes)

    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def main() -> int:
    from uplift.excel_calc import recalculate

    path = build()
    print(f"built {path.relative_to(REPO_ROOT).as_posix()}")
    recalculate(path)
    print("recalculated in Excel")
    return 0
