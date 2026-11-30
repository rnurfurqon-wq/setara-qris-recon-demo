"""Write the daily result to one Excel file (one sheet per category).

Excel has a limit of about 1 million rows per sheet, and big sheets are slow
to open. Any sheet larger than MAX_EXCEL_ROWS is written as CSV instead, and
the Summary sheet says where it went.
"""
import os

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

MAX_EXCEL_ROWS = 200_000
HEADER_FILL = PatternFill("solid", fgColor="1E4E79")
HIDE = {"key", "from_cutoff", "recon"}


def _clean(df):
    return df[[c for c in df.columns if c not in HIDE and not c.startswith("_")]]


def write_report(path, sheets):
    """sheets: ordered dict {sheet name: DataFrame}."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    base = os.path.splitext(path)[0]
    notes = {}
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df = _clean(df)
            if len(df) > MAX_EXCEL_ROWS:
                csv_path = f"{base}_{name.replace(' ', '_')}.csv"
                df.to_csv(csv_path, index=False)
                notes[name] = os.path.basename(csv_path)
                df = pd.DataFrame({"note": [f"{len(df):,} rows, saved to "
                                            f"{os.path.basename(csv_path)}"]})
            df.to_excel(xw, sheet_name=name[:31], index=False)

    wb = load_workbook(path)
    for ws in wb.worksheets:
        for cell in ws[1]:
            cell.fill = HEADER_FILL
            cell.font = Font(bold=True, color="FFFFFF")
            cell.alignment = Alignment(horizontal="center")
        ws.freeze_panes = "A2"
        for col in ws.iter_cols(min_row=1, max_row=min(ws.max_row, 200)):
            width = max((len(str(c.value)) for c in col if c.value is not None),
                        default=8)
            ws.column_dimensions[col[0].column_letter].width = min(45, width + 2)
    wb.save(path)
    return notes
