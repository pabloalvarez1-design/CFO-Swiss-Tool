"""Reglas US GAAP: clasificación de cuentas, saldo normal y políticas."""
from __future__ import annotations

import re

import pandas as pd

from cfo_tool.config import load_yaml

INCOME_STATEMENT_ORDER = [
    "revenue", "cogs", "opex", "depreciation_amortization", "interest_income",
    "interest_expense", "other_income", "other_expense", "other_income_expense", "income_tax",
]
CATEGORY_LABELS = {
    "asset": "Activo", "contra_asset": "Contra-activo", "liability": "Pasivo", "equity": "Patrimonio",
    "revenue": "Ingresos", "cogs": "Costo de ventas", "opex": "Gastos operativos",
    "depreciation_amortization": "Depreciación y amortización", "interest_expense": "Gasto por intereses",
    "interest_income": "Ingreso por intereses", "other_income": "Otros ingresos",
    "other_expense": "Otros gastos", "other_income_expense": "Otros ingresos/gastos",
    "income_tax": "Impuesto sobre la renta", "unmapped": "Sin clasificar",
}


def rules() -> dict:
    return load_yaml("us_gaap_rules.yaml")


def _account_number(account: str) -> int | None:
    m = re.match(r"^\s*(\d+)", str(account))
    if not m:
        return None
    digits = m.group(1)
    # Normaliza a 4 dígitos para comparar con los rangos (p. ej. 600000 -> 6000)
    while len(digits) > 4:
        digits = digits[:-1]
    while len(digits) < 4:
        digits += "0"
    return int(digits)


def classify(account: str, name: str = "", overrides: dict[str, str] | None = None) -> str:
    """Devuelve la categoría US GAAP de una cuenta."""
    if overrides and str(account) in overrides:
        return overrides[str(account)]
    r = rules()
    lname = str(name or "").lower()
    for kw in r["palabras_clave"]:
        if any(k in lname for k in kw["claves"]):
            return kw["categoria"]
    num = _account_number(account)
    if num is not None:
        for rg in r["rangos_de_cuentas"]:
            if rg["desde"] <= num <= rg["hasta"]:
                return rg["categoria"]
    # Sin número: intenta por nombre
    if lname:
        hints = {
            "asset": ["cash", "receivable", "inventory", "prepaid", "building", "land", "equipment",
                      "construction in progress", "investment"],
            "liability": ["payable", "accrued", "loan", "mortgage", "deferred revenue", "note payable"],
            "equity": ["equity", "retained earnings", "capital", "distributions", "contributions"],
            "revenue": ["revenue", "sales", "rental income", "income"],
            "cogs": ["cost of goods", "cost of sales", "job cost", "direct cost"],
            "opex": ["expense", "salaries", "rent", "utilities", "insurance", "fees", "repairs"],
        }
        for cat, words in hints.items():
            if any(w in lname for w in words):
                return cat
    return "unmapped"


def normal_balance(category: str) -> str:
    return rules()["categorias"].get(category, {}).get("saldo_normal", "debit")


def statement(category: str) -> str:
    return rules()["categorias"].get(category, {}).get("estado", "")


def classify_frame(df: pd.DataFrame, overrides: dict[str, str] | None = None) -> pd.DataFrame:
    out = df.copy()
    names = out["account_name"] if "account_name" in out.columns else pd.Series([""] * len(out))
    out["category"] = [classify(a, n, overrides) for a, n in zip(out["account"], names)]
    out["category_label"] = out["category"].map(CATEGORY_LABELS).fillna(out["category"])
    out["statement"] = out["category"].map(statement)
    out["normal_balance"] = out["category"].map(normal_balance)
    return out


def tolerance(key: str) -> float:
    return float(rules()["tolerancias"][key])
