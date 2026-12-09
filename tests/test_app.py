"""The decision app shows the same numbers as Python, the Excel model and Power BI
(docs/decisions.md D46).

The app's inputs (app/data/*.parquet) and the recalculated workbook are committed, so these tests
run in CI; the comparison with the exported result files runs where they exist.
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from uplift.benchmark_run import RESULTS
from uplift.ingest import REPO_ROOT
from uplift.profit import curve_profit, gain_from_curve, optimum, profit
from uplift.workbook import OUT, RANKINGS

sys.path.insert(0, str(REPO_ROOT / "app"))
import core  # noqa: E402

RUB = 0.01  # one kopeck
N = 200_039


@pytest.fixture(scope="module")
def base():
    return core.base_case()


def test_app_data_is_complete():
    expected = {
        "readout": 1,
        "balance": 32,
        "benchmark_scores": 119,
        "attribution": 48,
        "holdout": 28,
        "segments": 30,
        "rankings": 6,
        "profit_curve": 606,
        "deciles": 60,
        "qini": 12,
        "model_constants": 1,
    }
    for name, rows in expected.items():
        assert len(core.table(name)) == rows, name
    assert core.table("readout").iloc[0]["ate_pp"] == pytest.approx(3.32, abs=0.005)
    assert core.constants()["list_size_estimated"] == N
    # aggregates only: no client identifiers leave the database
    for name in expected:
        assert not {"client_id", "client_key"} & set(core.table(name).columns), name


def test_base_case_matches_power_bi_spec(base):
    """The base-case table in powerbi/model_spec.md, to the rouble it is printed with."""
    assert base.best_depth == 0.72
    assert round(base.best_profit) == 234_738
    assert [round(x) for x in (base.all_profit, base.all_low, base.all_high)] == [
        132_037,
        9_997,
        268_931,
    ]
    assert [round(x) for x in (base.eval_profit, base.eval_low, base.eval_high)] == [
        226_010,
        113_701,
        347_543,
    ]
    assert [round(x) for x in (base.gain_vs_all, base.gain_vs_all_low, base.gain_vs_all_high)] == [
        93_973,
        30_066,
        157_372,
    ]
    assert round(base.break_even_cost_all, 2) == 3.66
    assert round(100 * base.break_even_uplift, 2) == 2.46


@pytest.mark.skipif(not OUT.exists(), reason="run `python -m uplift excel` first")
def test_base_case_equals_excel(base):
    wb = load_workbook(OUT, data_only=True)

    def one(name):
        (sheet, ref), *_ = wb.defined_names[name].destinations
        return wb[sheet][ref.replace("$", "")].value

    def col(name):
        return np.array(col_values(wb, name), float)

    assert one("Ranking_Id") == core.BASE_RANKING
    assert one("Gross_Margin") == core.BASE_MARGIN_PER_MILLE / 1000
    assert one("SMS_Cost") == core.BASE_COST_KOPECKS / 100
    assert one("Eval_Depth") == core.BASE_DEPTH_PCT / 100
    assert one("List_Size") == N

    assert one("S_Best_Depth") == base.best_depth
    pairs = {
        "S_Best_Profit": base.best_profit,
        "S_Eval_Profit": base.eval_profit,
        "S_Eval_Profit_Low": base.eval_low,
        "S_Eval_Profit_High": base.eval_high,
        "S_All_Profit": base.all_profit,
        "S_All_Profit_Low": base.all_low,
        "S_All_Profit_High": base.all_high,
        "S_Eval_vs_All": base.gain_vs_all,
        "S_Eval_vs_All_Low": base.gain_vs_all_low,
        "S_Eval_vs_All_High": base.gain_vs_all_high,
    }
    for name, value in pairs.items():
        assert one(name) == pytest.approx(value, abs=RUB), name
    assert one("S_All_Breakeven_Cost") == pytest.approx(base.break_even_cost_all, abs=1e-9)
    assert one("S_Breakeven_Uplift") == pytest.approx(base.break_even_uplift, abs=1e-12)

    c = base.curve
    for name, column in [
        ("P_profit", "profit"),
        ("P_low", "profit_low"),
        ("P_high", "profit_high"),
        ("P_vs_all", "gain_vs_all"),
        ("P_vs_all_low", "gain_vs_all_low"),
        ("P_vs_all_high", "gain_vs_all_high"),
    ]:
        np.testing.assert_allclose(col(name), c[column], atol=RUB, rtol=0, err_msg=name)

    # every ranking's optimum, as the Excel ranking table shows it
    table = np.array(col_values(wb, "R_Table"), dtype=object).reshape(len(RANKINGS), -1)
    for row, (score, label, _) in zip(table, RANKINGS, strict=True):
        t = core.targeting(
            score,
            core.BASE_MARGIN_PER_MILLE / 1000,
            core.BASE_COST_KOPECKS / 100,
            core.BASE_DEPTH_PCT,
        )
        assert row[0] == label
        assert row[1] == t.best_depth, score
        assert row[2] == pytest.approx(t.best_profit, abs=RUB), score
        assert row[3] == pytest.approx(t.eval_profit, abs=RUB), score
        assert row[6] == pytest.approx(t.gain_vs_all, abs=RUB), score


def col_values(wb, name):
    (sheet, ref), *_ = wb.defined_names[name].destinations
    return [c.value for row in wb[sheet][ref.replace("$", "")] for c in row]


@pytest.mark.skipif(
    not (RESULTS / "phase6_curves.csv").exists(), reason="exported results not present"
)
@pytest.mark.parametrize(("margin", "cost"), [(0.246, 3.0), (0.15, 1.0), (0.35, 7.0)])
def test_app_equals_python_on_exported_curves(margin, cost):
    ref = pd.read_csv(RESULTS / "phase6_curves.csv")
    for score in core.rankings()["score"]:
        r = ref[ref["score"] == score].sort_values("depth_pct", ignore_index=True)
        app_curve = core.curve(score)
        cols = ["depth", "revenue_effect", "rev_low", "rev_high", "rev_vs_all_low"]
        np.testing.assert_allclose(app_curve[cols], r[cols], rtol=1e-12, atol=0)

        t = core.targeting(score, margin, cost, 70)
        g = gain_from_curve(r, N)
        p, lo, hi = curve_profit(r, margin, cost, N)
        np.testing.assert_allclose(t.curve["profit"], profit(g, margin, cost), atol=RUB, rtol=0)
        np.testing.assert_allclose(t.curve["profit_low"], lo, atol=RUB, rtol=0)
        np.testing.assert_allclose(t.curve["profit_high"], hi, atol=RUB, rtol=0)
        opt = optimum(g, margin, cost)
        assert t.best_depth == opt.depth, score
        assert t.best_profit == pytest.approx(opt.profit, abs=RUB), score
        assert t.eval_profit == pytest.approx(p[70], abs=RUB), score


@pytest.mark.skipif(
    not (RESULTS / "phase5_d43_crossfit_vs_send_all.csv").exists(),
    reason="exported results not present",
)
def test_gain_interval_equals_phase5(base):
    """The app's paired gain-vs-everyone interval is the one reported in Phase 5 (D43)."""
    ref = pd.read_csv(RESULTS / "phase5_d43_crossfit_vs_send_all.csv")
    ref = ref[ref["score"] == core.BASE_RANKING]
    np.testing.assert_allclose(base.curve["gain_vs_all_low"], ref["ci_low"], atol=RUB, rtol=0)
    np.testing.assert_allclose(base.curve["gain_vs_all_high"], ref["ci_high"], atol=RUB, rtol=0)


def test_app_imports_without_heavy_dependencies():
    """The deployed app installs only app/requirements.txt, so `uplift.profit` must import
    without scikit-uplift, statsmodels or scikit-learn."""
    import subprocess

    code = (
        "import sys; sys.path.insert(0, 'app'); import core; "
        "bad = [m for m in ('sklift', 'statsmodels', 'sklearn', 'scipy') if m in sys.modules]; "
        "assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, check=True)
