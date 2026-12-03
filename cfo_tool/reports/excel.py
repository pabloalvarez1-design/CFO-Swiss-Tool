"""Exporta un TaskResult a Excel con formato, totales con fórmulas y control de cuadre."""
from __future__ import annotations

import io
import re

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)
SEV_FILL = {"alta": "F8CBAD", "media": "FFE699", "baja": "C6E0B4"}
MONEY_HINTS = ("amount", "debit", "credit", "monto", "real", "comparativo", "varianza", "actual", "variacion", "saldo")


def _sheet_name(name: str, used: set[str]) -> str:
    base = re.sub(r"[\[\]\*\?/\\:]", "-", name)[:31]
    n, out = 1, base
    while out in used:
        n += 1
        out = f"{base[:28]}~{n}"
    used.add(out)
    return out


def _format(ws, df: pd.DataFrame, start_row: int = 1):
    for j, col in enumerate(df.columns, 1):
        c = ws.cell(row=start_row, column=j)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200).tolist()]) + 2
        ws.column_dimensions[get_column_letter(j)].width = min(width, 60)
        lc = str(col).lower()
        if "pct" in lc or "margen" in lc:
            fmt = "0.0%"
        elif any(h in lc for h in MONEY_HINTS):
            fmt = '#,##0.00;(#,##0.00)'
        else:
            fmt = None
        if fmt:
            for i in range(start_row + 1, start_row + len(df) + 1):
                ws.cell(row=i, column=j).number_format = fmt
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)


def write(result, path=None) -> bytes:
    buf = io.BytesIO()
    used: set[str] = set()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        summary = pd.DataFrame(list(result.summary.items()), columns=["Indicador", "Valor"])
        summary.to_excel(xw, sheet_name=_sheet_name("Resumen", used), index=False)
        ws = xw.sheets["Resumen"]
        _format(ws, summary)
        ws.column_dimensions["B"].width = 22
        r0 = len(summary) + 3
        ws.cell(row=r0, column=1, value="Explicación").font = Font(bold=True, size=12)
        for k, line in enumerate(result.narrative, 1):
            c = ws.cell(row=r0 + k, column=1, value=line)
            c.alignment = Alignment(wrap_text=False)

        f = result.findings_frame()
        if len(f):
            f.columns = ["Severidad", "Área", "Hallazgo", "Monto"]
            name = _sheet_name("Hallazgos", used)
            f.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            _format(ws, f.rename(columns={"Monto": "amount"}))
            for i, sev in enumerate(f["Severidad"], 2):
                ws.cell(row=i, column=1).fill = PatternFill("solid", fgColor=SEV_FILL.get(sev, "FFFFFF"))

        if result.journal_entries is not None and len(result.journal_entries):
            je = result.journal_entries.copy()
            name = _sheet_name("Asientos", used)
            je.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            _format(ws, je)
            n = len(je) + 1
            dcol = get_column_letter(list(je.columns).index("debit") + 1)
            ccol = get_column_letter(list(je.columns).index("credit") + 1)
            ws.cell(row=n + 1, column=1, value="TOTAL").font = Font(bold=True)
            ws[f"{dcol}{n + 1}"] = f"=SUM({dcol}2:{dcol}{n})"
            ws[f"{ccol}{n + 1}"] = f"=SUM({ccol}2:{ccol}{n})"
            ws.cell(row=n + 2, column=1, value="Control (debe = 0)").font = Font(bold=True)
            ws[f"{dcol}{n + 2}"] = f"={dcol}{n + 1}-{ccol}{n + 1}"

        for tname, df in result.tables.items():
            if df is None or not len(df) or (result.journal_entries is not None and df is result.journal_entries):
                continue
            out = df.copy()
            for c in out.columns:
                if pd.api.types.is_datetime64_any_dtype(out[c]):
                    out[c] = out[c].dt.date
            name = _sheet_name(tname, used)
            out.to_excel(xw, sheet_name=name, index=False)
            _format(xw.sheets[name], out)
    data = buf.getvalue()
    if path:
        with open(path, "wb") as fh:
            fh.write(data)
    return data
