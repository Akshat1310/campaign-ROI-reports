"""Recalculate a workbook in desktop Excel (Windows, via COM) and check it for errors.

openpyxl writes formulas without results. Opening, fully recalculating and saving the file in
Excel stores Excel's own values, which the reconciliation test then reads.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from openpyxl import load_workbook

ERRORS = ("#N/A", "#VALUE!", "#REF!", "#NAME?", "#DIV/0!", "#NUM!", "#NULL!", "#SPILL!", "#CALC!")


def excel_available() -> bool:
    """True if desktop Excel can be started through COM on this machine."""
    script = (
        "$x = New-Object -ComObject Excel.Application; $x.Quit(); "
        "[void][Runtime.InteropServices.Marshal]::ReleaseComObject($x)"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            timeout=120,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def recalculate(path: Path) -> None:
    target = str(Path(path).resolve()).replace("'", "''")
    script = f"""
$ErrorActionPreference = 'Stop'
$x = New-Object -ComObject Excel.Application
$x.Visible = $false
$x.DisplayAlerts = $false
try {{
    $wb = $x.Workbooks.Open('{target}')
    $x.CalculateFullRebuild()
    $wb.Save()
    $wb.Close($false)
}} finally {{
    $x.Quit()
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($x)
}}
"""
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], check=True)
    problems = error_cells(path)
    if problems:
        raise RuntimeError(f"{len(problems)} cells evaluate to errors, e.g. {problems[:10]}")


def error_cells(path: Path) -> list[str]:
    """Cells whose saved value is an Excel error, and formula cells with no saved value."""
    values = load_workbook(path, data_only=True)
    formulas = load_workbook(path)
    out = []
    for ws in formulas.worksheets:
        wv = values[ws.title]
        for row in ws.iter_rows():
            for cell in row:
                v = wv[cell.coordinate].value
                is_formula = cell.data_type == "f" or type(cell.value).__name__ == "ArrayFormula"
                if (isinstance(v, str) and v in ERRORS) or (is_formula and v is None):
                    out.append(f"{ws.title}!{cell.coordinate}")
    return out
