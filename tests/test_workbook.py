"""The Excel model equals Python (docs/decisions.md D42, D44).

The workbook in excel/ is saved after a full recalculation in desktop Excel, so the values read
here are Excel's own. Python recomputes every figure from the workbook's data sheets with
`uplift.profit`; where the exported files are present, the data sheets and the Phase 5 results
are checked as well.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from uplift.benchmark_run import RESULTS
from uplift.excel_calc import error_cells
from uplift.profit import break_even_uplift, optimum, profit, sensitivity_grid
from uplift.workbook import MARGINS, OUT, RANKINGS

RUB = 0.01  # tolerance: one kopeck
pytestmark = pytest.mark.skipif(not OUT.exists(), reason="run `python -m uplift excel` first")


@pytest.fixture(scope="module")
def wb():
    return load_workbook(OUT, data_only=True)


def _cells(wb, name: str) -> list:
    dests = list(wb.defined_names[name].destinations)
    assert len(dests) == 1
    sheet, ref = dests[0]
    rng = wb[sheet][ref.replace("$", "")]
    if not isinstance(rng, tuple):
        return [rng.value]
    return [c.value for row in rng for c in (row if isinstance(row, tuple) else (row,))]


def _one(wb, name: str):
    return _cells(wb, name)[0]


def _grid(wb, name: str) -> np.ndarray:
    dests = list(wb.defined_names[name].destinations)
    sheet, ref = dests[0]
    return np.array(
        [[c.value for c in row] for row in wb[sheet][ref.replace("$", "")]], dtype=float
    )


def _table(wb, sheet: str) -> pd.DataFrame:
    rows = list(wb[sheet].iter_rows(values_only=True))
    return pd.DataFrame(rows[1:], columns=rows[0])


def _gain(curve: pd.DataFrame, list_size: float) -> pd.DataFrame:
    """The gain table `uplift.profit` works with, from a stored curve."""
    targeted = curve["depth"].to_numpy(float) * list_size
    return pd.DataFrame(
        {
            "depth": curve["depth"].to_numpy(float),
            "targeted": targeted,
            "incremental_revenue": curve["revenue_effect"].to_numpy(float) * targeted,
        }
    )


@pytest.fixture(scope="module")
def setup(wb):
    inputs = {
        n: _one(wb, n)
        for n in ("SMS_Cost", "Gross_Margin", "List_Size", "Ranking_Id", "Eval_Depth")
    }
    curves = _table(wb, "Curve_data")
    return inputs, curves


def test_no_errors_and_every_formula_has_a_value():
    assert error_cells(OUT) == []


def test_saved_at_base_case(setup):
    inputs, _ = setup
    assert inputs == {
        "SMS_Cost": 3,
        "Gross_Margin": 0.246,
        "List_Size": 200_039,
        "Ranking_Id": "causal_forest",
        "Eval_Depth": 0.7,
    }


def test_profit_table_equals_python(wb, setup):
    inputs, curves = setup
    m, c, n = inputs["Gross_Margin"], inputs["SMS_Cost"], inputs["List_Size"]
    sel = curves[curves["score"] == inputs["Ranking_Id"]].reset_index(drop=True)
    spend = curves[curves["score"] == "spend_90d"].reset_index(drop=True)
    g = _gain(sel, n)
    p = profit(g, m, c)
    sent = g["targeted"].to_numpy()

    def col(name):
        return np.array(_cells(wb, name), float)

    np.testing.assert_allclose(col("P_profit"), p, atol=RUB, rtol=0)
    np.testing.assert_allclose(col("P_low"), m * (sel["rev_low"] * n) - c * sent, atol=RUB, rtol=0)
    np.testing.assert_allclose(
        col("P_high"), m * (sel["rev_high"] * n) - c * sent, atol=RUB, rtol=0
    )
    np.testing.assert_allclose(col("P_vs_all"), p - p[-1], atol=RUB, rtol=0)
    np.testing.assert_allclose(
        col("P_vs_all_low"), m * sel["rev_vs_all_low"] * n - c * (sent - n), atol=RUB, rtol=0
    )
    np.testing.assert_allclose(col("P_spend"), profit(_gain(spend, n), m, c), atol=RUB, rtol=0)
    np.testing.assert_allclose(
        col("P_vs_spend_high"), m * sel["rev_vs_spend_high"] * n, atol=RUB, rtol=0
    )
    np.testing.assert_allclose(col("P_buyers"), sel["effect"].to_numpy() * sent, atol=1e-6, rtol=0)

    opt = optimum(g, m, c)
    assert _one(wb, "S_Best_Depth") == opt.depth
    assert _one(wb, "S_Best_Profit") == pytest.approx(opt.profit, abs=RUB)
    i = int(round(inputs["Eval_Depth"] * 100))
    assert _one(wb, "S_Eval_Profit") == pytest.approx(p[i], abs=RUB)
    assert _one(wb, "S_All_Breakeven_Cost") == pytest.approx(
        m * g["incremental_revenue"].iloc[-1] / n, abs=1e-9
    )
    assert _one(wb, "S_Breakeven_Uplift") == pytest.approx(
        break_even_uplift(_one(wb, "Avg_Receipt"), m, c), abs=1e-12
    )


def test_every_ranking_equals_python(wb, setup):
    inputs, curves = setup
    m, c, n = inputs["Gross_Margin"], inputs["SMS_Cost"], inputs["List_Size"]
    i = int(round(inputs["Eval_Depth"] * 100))
    table = np.array(_cells(wb, "R_Table"), dtype=object).reshape(len(RANKINGS), 10)
    for row, (sid, label, _) in zip(table, RANKINGS, strict=True):
        assert row[0] == label
        g = _gain(curves[curves["score"] == sid].reset_index(drop=True), n)
        p = profit(g, m, c)
        opt = optimum(g, m, c)
        assert row[1] == opt.depth, sid
        assert row[2] == pytest.approx(opt.profit, abs=RUB), sid
        assert row[3] == pytest.approx(p[i], abs=RUB), sid
        assert row[6] == pytest.approx(p[i] - p[-1], abs=RUB), sid


def test_sensitivity_grids_equal_python(wb, setup):
    inputs, curves = setup
    sel = curves[curves["score"] == inputs["Ranking_Id"]].reset_index(drop=True)
    g = _gain(sel, inputs["List_Size"])
    margins = _cells(wb, "G_Depth_Margins")
    costs = _cells(wb, "G_Depth_Costs")
    assert tuple(margins) == MARGINS
    expected = sensitivity_grid(g, margins, costs, mean_value=_one(wb, "Avg_Receipt"))
    shape = (len(margins), len(costs))
    np.testing.assert_array_equal(
        _grid(wb, "G_Depth"), expected["optimal_depth"].to_numpy().reshape(shape)
    )
    np.testing.assert_allclose(
        _grid(wb, "G_Profit"), expected["max_profit"].to_numpy().reshape(shape), atol=RUB, rtol=0
    )
    send_all = np.array([[profit(g, mg, cs)[-1] for cs in costs] for mg in margins])
    np.testing.assert_allclose(
        _grid(wb, "G_Gain"),
        expected["max_profit"].to_numpy().reshape(shape) - send_all,
        atol=RUB,
        rtol=0,
    )
    np.testing.assert_allclose(
        _grid(wb, "G_Breakeven"),
        expected["break_even_uplift"].to_numpy().reshape(shape),
        atol=1e-12,
        rtol=0,
    )


def test_decile_profit_adds_up_to_the_curve(wb):
    added = np.array(_cells(wb, "D_Profit_Added"), float)
    assert added.sum() == pytest.approx(_cells(wb, "P_profit")[-1], abs=RUB)


def test_preregistered_sheet_equals_python(wb, setup):
    inputs, _ = setup
    m, c, n = inputs["Gross_Margin"], inputs["SMS_Cost"], inputs["List_Size"]
    g = _gain(_table(wb, "Prereg_data"), n)
    p = profit(g, m, c)
    opt = optimum(g, m, c)
    np.testing.assert_allclose(np.array(_cells(wb, "PR_profit"), float), p, atol=RUB, rtol=0)
    assert _one(wb, "PR_Best_Depth") == opt.depth
    assert _one(wb, "PR_Best_Profit") == pytest.approx(opt.profit, abs=RUB)


needs_results = pytest.mark.skipif(
    not (RESULTS / "phase6_curves.csv").exists(), reason="exported results not present"
)


@needs_results
def test_data_sheets_equal_exported_files(wb):
    for sheet, file in [
        ("Curve_data", "phase6_curves.csv"),
        ("Decile_data", "phase6_deciles.csv"),
        ("Prereg_data", "phase6_prereg_curve.csv"),
    ]:
        got = _table(wb, sheet)
        ref = pd.read_csv(RESULTS / file)
        key = "key" if "key" in got else "depth_pct"
        ref = ref.set_index(key).loc[got[key]].reset_index()[got.columns]
        # Excel keeps 15 significant digits when it saves a number.
        pd.testing.assert_frame_equal(got, ref, check_dtype=False, rtol=1e-14, atol=1e-300)


@needs_results
def test_base_case_reproduces_phase5(wb):
    """At the base assumptions the workbook must show the Phase 5 figures already reported."""
    d43 = pd.read_csv(RESULTS / "phase5_d43_crossfit_optimum.csv").set_index("score")
    table = np.array(_cells(wb, "R_Table"), dtype=object).reshape(len(RANKINGS), 10)
    for row, (sid, _, _) in zip(table, RANKINGS, strict=True):
        assert row[1] == d43.loc[sid, "optimal_depth"], sid
        assert row[2] == pytest.approx(d43.loc[sid, "max_profit"], abs=RUB), sid
    gain = pd.read_csv(RESULTS / "phase5_d43_crossfit_gain.csv")
    forest = gain[gain["score"] == "causal_forest"]
    np.testing.assert_allclose(
        np.array(_cells(wb, "P_low"), float), forest["profit_low"], atol=RUB, rtol=0
    )
    np.testing.assert_allclose(
        np.array(_cells(wb, "P_high"), float), forest["profit_high"], atol=RUB, rtol=0
    )
    vs_all = pd.read_csv(RESULTS / "phase5_d43_crossfit_vs_send_all.csv")
    vs_all = vs_all[vs_all["score"] == "causal_forest"]
    np.testing.assert_allclose(
        np.array(_cells(wb, "P_vs_all_low"), float), vs_all["ci_low"], atol=RUB, rtol=0
    )
    pre = pd.read_csv(RESULTS / "phase5_optimum.csv").set_index("score").loc["t_learner"]
    assert _one(wb, "PR_Best_Depth") == pre["optimal_depth"]
    assert _one(wb, "PR_Best_Profit") == pytest.approx(pre["max_profit"], abs=RUB)
    assert _one(wb, "PR_All_Profit") == pytest.approx(pre["profit_all_list"], abs=RUB)
