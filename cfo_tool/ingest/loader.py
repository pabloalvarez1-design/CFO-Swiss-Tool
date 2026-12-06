"""Importación de Excel/CSV de cualquier sistema contable a un esquema común.

Flujo:
1. Leer el archivo sin encabezado (``read_raw``).
2. Encontrar la fila de encabezados (no siempre es la primera: los reportes
   de QuickBooks, Sage o GP traen títulos arriba).
3. Detectar el sistema de origen por su "firma" de columnas.
4. Renombrar columnas a campos canónicos y limpiar montos, fechas y cuentas.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from cfo_tool.config import load_yaml

CANONICAL_ORDER = [
    "date", "account", "account_name", "description", "reference", "debit", "credit",
    "amount", "balance", "entity", "project", "counterparty", "source_type", "period",
    "budget", "actual", "committed", "due_date", "invoice", "dc_indicator",
]
MONEY_FIELDS = {"debit", "credit", "amount", "balance", "budget", "actual", "committed"}
DATE_FIELDS = {"date", "due_date"}


@dataclass
class ImportResult:
    data: pd.DataFrame
    system: str
    system_name: str
    column_map: dict[str, str]
    header_row: int
    warnings: list[str] = field(default_factory=list)
    extra_columns: list[str] = field(default_factory=list)


def _norm(text: Any) -> str:
    s = str(text).strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def profiles() -> dict:
    return load_yaml("source_profiles.yaml")


def available_systems() -> dict[str, str]:
    p = profiles()
    return {"auto": "Detectar automáticamente", "generico": "Genérico (Excel/CSV)"} | {
        k: v.get("nombre", k) for k, v in p["sistemas"].items()
    }


# --------------------------------------------------------------------------- lectura

def read_raw(source: Any, filename: str | None = None, sheet: str | int | None = 0) -> pd.DataFrame:
    """Lee CSV o Excel sin asumir encabezado. ``source`` puede ser ruta, bytes o buffer."""
    name = filename or (str(source) if isinstance(source, (str, Path)) else "")
    ext = Path(name).suffix.lower()
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    if ext == ".pdf":
        from cfo_tool.ingest.pdf import read_pdf
        return read_pdf(source)
    if ext in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(source, sheet_name=sheet, header=None, dtype=object)
    # CSV / TXT: detectar separador
    if hasattr(source, "read"):
        content = source.read()
        if isinstance(content, bytes):
            content = content.decode("utf-8-sig", errors="replace")
    else:
        content = Path(source).read_text(encoding="utf-8-sig", errors="replace")
    sample = content[:5000]
    sep = max([",", ";", "\t", "|"], key=sample.count)
    # csv.reader tolera reportes con filas de distinto largo (títulos arriba)
    rows = list(csv.reader(io.StringIO(content), delimiter=sep))
    width = max((len(r) for r in rows), default=0)
    rows = [[(c if c.strip() else None) for c in r] + [None] * (width - len(r)) for r in rows]
    return pd.DataFrame(rows, dtype=object)


# --------------------------------------------------------------------------- detección

def _alias_map(system: str | None) -> dict[str, str]:
    """Devuelve {encabezado_normalizado: campo_canónico}. El sistema tiene prioridad."""
    p = profiles()
    amap: dict[str, str] = {}
    for fld, aliases in p["comunes"].items():
        for a in aliases:
            amap.setdefault(_norm(a), fld)
    if system and system in p["sistemas"]:
        for fld, aliases in p["sistemas"][system].get("alias", {}).items():
            for a in aliases:
                amap[_norm(a)] = fld
    return amap


def find_header_row(raw: pd.DataFrame, max_rows: int = 40) -> int:
    amap = _alias_map(None)
    best, best_score = 0, -1
    for i in range(min(max_rows, len(raw))):
        cells = [_norm(c) for c in raw.iloc[i].tolist() if pd.notna(c) and str(c).strip()]
        score = sum(1 for c in cells if c in amap)
        if score > best_score:
            best, best_score = i, score
    return best


def detect_system(headers: list[str]) -> str:
    p = profiles()
    hs = {_norm(h) for h in headers}
    best, best_score = "generico", 0
    for key, prof in p["sistemas"].items():
        firma = {_norm(f) for f in prof.get("firma", [])}
        score = len(hs & firma) / max(len(firma), 1)
        if score > best_score:
            best, best_score = key, score
    return best if best_score >= 0.4 else "generico"


# --------------------------------------------------------------------------- limpieza

_ACCOUNT_RE = re.compile(r"^\s*([0-9][0-9.\-]*[0-9]|[0-9])\s*(?:[·\-–:|]\s*)?(.*)$")


def split_account(value: Any) -> tuple[str, str]:
    """'6000 · Rent Expense' -> ('6000', 'Rent Expense'). Sin número -> ('', nombre)."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "", ""
    s = str(value).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    m = _ACCOUNT_RE.match(s)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", s


def parse_money(value: Any) -> float:
    """Convierte '$(1,234.50)', '1234.50-', '1,234.50 CR' en float con signo."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float, np.number)):
        return 0.0 if pd.isna(value) else float(value)
    s = re.sub(r"[$€£\s]|USD", "", str(value))
    if not s or s in {"-", "--"}:
        return 0.0
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.upper().endswith("CR"):
        neg, s = True, s[:-2]
    elif s.upper().endswith("DR"):
        s = s[:-2]
    s = re.sub(r"[^0-9.\-]", "", s)
    if s.startswith("-"):
        neg, s = (not neg), s[1:]
    try:
        v = float(s) if s else 0.0
    except ValueError:
        return 0.0
    return -v if neg else v


def _expand_header_accounts(df: pd.DataFrame, first_col: str) -> pd.DataFrame:
    """Reportes tipo QuickBooks: la cuenta viene como fila de sección.

    Una fila es sección si solo tiene texto en la primera columna (o en las
    primeras celdas vacías) y ningún monto. Las filas 'Total ...' se descartan.
    """
    account_col = []
    current = None
    keep = []
    money_cols = [c for c in df.columns if c in MONEY_FIELDS]
    for _, row in df.iterrows():
        label = row.get(first_col)
        label_s = str(label).strip() if pd.notna(label) else ""
        has_money = any(pd.notna(row.get(c)) and str(row.get(c)).strip() not in {"", "nan"}
                        for c in money_cols)
        others = [c for c in df.columns if c != first_col and c not in money_cols]
        has_other = any(pd.notna(row.get(c)) and str(row.get(c)).strip() for c in others)
        if label_s.lower().startswith("total") or label_s.upper() == "TOTAL":
            keep.append(False)
            account_col.append(current)
            continue
        if label_s and not has_money and not has_other:
            current = label_s
            keep.append(False)
            account_col.append(current)
            continue
        keep.append(has_money)
        account_col.append(current)
    if current is None:  # no había filas de sección: no es un reporte agrupado
        return df
    out = df.copy()
    out["account"] = account_col
    return out[keep].reset_index(drop=True)


def normalize(raw: pd.DataFrame, system: str = "auto", header_row: int | None = None) -> ImportResult:
    warnings: list[str] = []
    if header_row is None:
        header_row = find_header_row(raw)
    headers = [str(h).strip() if pd.notna(h) else "" for h in raw.iloc[header_row].tolist()]
    if system == "auto":
        system = detect_system(headers)
    p = profiles()
    prof = p["sistemas"].get(system, {})
    amap = _alias_map(system)

    body = raw.iloc[header_row + 1:].reset_index(drop=True)
    body.columns = [h if h else f"_col{i}" for i, h in enumerate(headers)]
    body = body.dropna(how="all")
    hdr_norm = [_norm(h) for h in headers if h]
    repeated = body.apply(lambda r: [_norm(c) for c in r.tolist() if pd.notna(c) and str(c).strip()] == hdr_norm, axis=1)
    body = body[~repeated]

    column_map: dict[str, str] = {}
    used: set[str] = set()
    for h in body.columns:
        fld = amap.get(_norm(h))
        if fld and fld not in used:
            column_map[h] = fld
            used.add(fld)
    extra = [h for h in body.columns if h not in column_map and not h.startswith("_col")]
    df = body.rename(columns=column_map)

    # QuickBooks y similares: la cuenta está en filas de sección
    if "account" not in df.columns and any(c in df.columns for c in MONEY_FIELDS):
        expanded = _expand_header_accounts(df, df.columns[0])
        if "account" in expanded.columns:
            df = expanded
            warnings.append("Cuentas tomadas de las filas de sección del reporte (formato tipo QuickBooks).")
    keep_cols = [c for c in df.columns if c in CANONICAL_ORDER]
    df = df[keep_cols + [c for c in extra if c in df.columns]].copy()

    for c in MONEY_FIELDS & set(df.columns):
        df[c] = df[c].map(parse_money)
    for c in DATE_FIELDS & set(df.columns):
        df[c] = pd.to_datetime(df[c], errors="coerce")
        bad = df[c].isna().sum()
        if bad and c == "date":
            warnings.append(f"{bad} filas sin fecha válida.")

    # Indicador débito/crédito (SAP: S = débito, H = crédito)
    if "dc_indicator" in df.columns:
        if "amount" in df.columns:
            ind = df["dc_indicator"].astype(str).str.upper().str.strip()
            sign = np.where(ind.isin(["H", "C", "CR", "CREDIT"]), -1, 1)
            df["amount"] = df["amount"].abs() * sign
        df = df.drop(columns="dc_indicator")

    if "account" in df.columns:
        parts = df["account"].map(split_account)
        nums = parts.map(lambda t: t[0])
        names = parts.map(lambda t: t[1])
        if "account_name" not in df.columns:
            df["account_name"] = names
        df["account"] = np.where(nums != "", nums, names)
        df["account"] = df["account"].astype(str)

    if "debit" in df.columns or "credit" in df.columns:
        d = df["debit"] if "debit" in df.columns else 0.0
        cr = df["credit"] if "credit" in df.columns else 0.0
        if "amount" not in df.columns:
            df["amount"] = d - cr
    elif "amount" in df.columns:
        df["debit"] = df["amount"].clip(lower=0)
        df["credit"] = (-df["amount"]).clip(lower=0)

    for c in ("amount", "debit", "credit"):
        if c in df.columns:
            df[c] = df[c].astype(float).round(2)

    ordered = [c for c in CANONICAL_ORDER if c in df.columns]
    df = df[ordered + [c for c in df.columns if c not in ordered]].reset_index(drop=True)
    return ImportResult(df, system, prof.get("nombre", "Genérico"), column_map, header_row, warnings, extra)


def load(source: Any, filename: str | None = None, system: str = "auto",
         sheet: str | int | None = 0) -> ImportResult:
    raw = read_raw(source, filename, sheet)
    return normalize(raw, system)


def load_df(source: Any, filename: str | None = None, system: str = "auto") -> pd.DataFrame:
    return load(source, filename, system).data
