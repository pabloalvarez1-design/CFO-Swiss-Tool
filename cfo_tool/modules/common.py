"""Utilidades compartidas por los módulos."""
from __future__ import annotations

import pandas as pd

from cfo_tool.rules import INCOME_STATEMENT_ORDER, classify, classify_frame, normal_balance, statement


def signed_input(df: pd.DataFrame, overrides: dict[str, str] | None = None) -> pd.DataFrame:
    """Convierte presupuestos en signo natural (todo positivo) a débito - crédito.

    Se considera signo natural si el archivo trae columna de presupuesto/real sin
    monto, o si todos los montos son positivos e incluye cuentas de naturaleza
    acreedora (p. ej. ingresos)."""
    d = df.copy()
    natural = False
    if "amount" not in d.columns and "debit" not in d.columns:
        for c in ("budget", "actual"):
            if c in d.columns:
                d["amount"], natural = d[c], True
                break
    if "amount" not in d.columns or "account" not in d.columns:
        return d
    names = d["account_name"] if "account_name" in d.columns else pd.Series([""] * len(d), index=d.index)
    cats = [classify(a, n, overrides) for a, n in zip(d["account"], names)]
    nb = [normal_balance(c) for c in cats]
    only_pl = all(statement(c) == "resultados" for c in cats)
    if (not natural and only_pl and "debit" not in d.columns and len(d) and (d["amount"] >= 0).all()
            and "credit" in nb):
        natural = True
    if natural:
        d["amount"] = [v if b == "debit" else -v for v, b in zip(d["amount"], nb)]
    return d


def to_trial_balance(df: pd.DataFrame, overrides: dict[str, str] | None = None) -> pd.DataFrame:
    """Convierte un mayor (transacciones) o un balance de comprobación en
    saldos por cuenta. Convención: saldo = débito - crédito."""
    d = signed_input(df, overrides)
    if "amount" not in d.columns:
        if "balance" in d.columns:
            d["amount"] = d["balance"]
        else:
            raise ValueError("El archivo no tiene columnas de monto, débito/crédito ni saldo.")
    if "account_name" not in d.columns:
        d["account_name"] = ""
    d["account"] = d["account"].astype(str)
    d["account_name"] = d["account_name"].fillna("").astype(str)
    names = (d[d["account_name"] != ""].groupby("account")["account_name"].first())
    tb = d.groupby("account", as_index=False)["amount"].sum()
    tb["account_name"] = tb["account"].map(names).fillna("")
    tb["amount"] = tb["amount"].round(2)
    tb["debit"] = tb["amount"].clip(lower=0)
    tb["credit"] = (-tb["amount"]).clip(lower=0)
    tb = classify_frame(tb, overrides)
    return tb[["account", "account_name", "category", "category_label", "statement",
               "normal_balance", "debit", "credit", "amount"]].sort_values("account").reset_index(drop=True)


def income_statement(tb: pd.DataFrame) -> pd.DataFrame:
    """Estado de resultados por categoría, en signo natural (ingresos positivos)."""
    pl = tb[tb["statement"] == "resultados"].copy()
    pl["natural"] = -pl["amount"]  # crédito positivo = ingreso / utilidad
    by = pl.groupby("category")["natural"].sum()
    rows = [(c, by.get(c, 0.0)) for c in INCOME_STATEMENT_ORDER if c in by.index]
    return pd.DataFrame(rows, columns=["category", "amount"])


def net_income(tb: pd.DataFrame) -> float:
    return round(float(-tb.loc[tb["statement"] == "resultados", "amount"].sum()), 2)


def money(x: float) -> str:
    x = round(float(x), 2) + 0.0  # evita "-0.00"
    return f"${x:,.2f}" if x >= 0 else f"(${-x:,.2f})"
