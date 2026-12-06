"""Lectura de PDF: extrae tablas de reportes con texto (no escaneados).

Estrategia:
1. Tablas con líneas o bordes (``page.extract_tables``).
2. Si no hay, las palabras se ubican en las columnas del encabezado según su
   posición horizontal (estados bancarios, reportes sin bordes), así una celda
   vacía no corre las demás columnas.
Las filas de todas las páginas se juntan; los encabezados repetidos en cada
página se descartan después, en ``normalize``.
"""
from __future__ import annotations

import io
import re
from typing import Any

import pandas as pd


class ScannedPDFError(ValueError):
    pass


def _clean(cell: Any) -> Any:
    if cell is None:
        return None
    s = re.sub(r"\s+", " ", str(cell)).strip()
    return s or None


def _rows_from_tables(pdf) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for page in pdf.pages:
        for table in page.extract_tables():
            for r in table:
                cells = [_clean(c) for c in r]
                if any(cells):
                    rows.append(cells)
    return rows


def _lines(page, tol: float = 3.0) -> list[list[dict]]:
    words = sorted(page.extract_words(), key=lambda w: (w["top"], w["x0"]))
    lines: list[list[dict]] = []
    for w in words:
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= tol:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(l, key=lambda w: w["x0"]) for l in lines]


def _phrases(line: list[dict]) -> list[dict]:
    """Une palabras separadas por un espacio normal en frases (p. ej. 'Account Name')."""
    out: list[dict] = []
    for w in line:
        size = (w["bottom"] - w["top"]) or 8
        if out and w["x0"] - out[-1]["x1"] < size * 0.6:
            out[-1] = {"text": out[-1]["text"] + " " + w["text"], "x0": out[-1]["x0"], "x1": w["x1"]}
        else:
            out.append({"text": w["text"], "x0": w["x0"], "x1": w["x1"]})
    return out


def _header_score(phrases: list[dict]) -> int:
    from cfo_tool.ingest.loader import _alias_map, _norm
    amap = _alias_map(None)
    return sum(1 for p in phrases if _norm(p["text"]) in amap)


def _rows_from_text(pdf) -> list[list[Any]]:
    rows: list[list[Any]] = []
    bounds: list[float] | None = None
    ncols = 0
    for page in pdf.pages:
        lines = [_phrases(l) for l in _lines(page)]
        scored = [(_header_score(l), i) for i, l in enumerate(lines) if len(l) >= 2]
        best = max(scored, default=(0, -1))
        if best[0] >= 2:
            head = lines[best[1]]
            ncols = len(head)
            bounds = [(head[i]["x1"] + head[i + 1]["x0"]) / 2 for i in range(ncols - 1)]
        for l in lines:
            if not bounds:
                rows.append([p["text"] for p in l])
                continue
            cells: list[Any] = [None] * ncols
            for p in l:
                center = (p["x0"] + p["x1"]) / 2
                col = sum(1 for b in bounds if center > b)
                cells[col] = p["text"] if cells[col] is None else f"{cells[col]} {p['text']}"
            rows.append(cells)
    return rows


def read_pdf(source: Any) -> pd.DataFrame:
    import pdfplumber

    if isinstance(source, bytes):
        source = io.BytesIO(source)
    with pdfplumber.open(source) as pdf:
        if not any((p.chars or []) for p in pdf.pages):
            raise ScannedPDFError(
                "El PDF no tiene texto seleccionable (parece escaneado). Exporta el reporte desde el "
                "sistema contable como PDF con texto, Excel o CSV, o pásalo antes por un OCR.")
        rows = _rows_from_tables(pdf)
        if len(rows) < 2:
            rows = _rows_from_text(pdf)
    if not rows:
        raise ValueError("No se encontraron tablas en el PDF.")
    width = max(len(r) for r in rows)
    return pd.DataFrame([r + [None] * (width - len(r)) for r in rows], dtype=object)
