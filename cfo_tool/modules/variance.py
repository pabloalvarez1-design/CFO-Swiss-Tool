"""Análisis de varianzas: real vs presupuesto o periodo anterior."""
from __future__ import annotations

import pandas as pd

from cfo_tool.modules.common import money, to_trial_balance
from cfo_tool.registry import Finding, InputSpec, TaskResult, task
from cfo_tool.rules import rules

CREDIT_NATURE = {"revenue", "interest_income", "other_income"}


def _by_account(df: pd.DataFrame, overrides) -> pd.DataFrame:
    tb = to_trial_balance(df, overrides)
    return tb[tb["statement"] == "resultados"]


@task("variance", "Análisis de varianzas",
      "Compara resultados reales contra presupuesto o periodo anterior por cuenta, clasifica la varianza "
      "como favorable/desfavorable y marca las que superan los umbrales de la política.",
      [InputSpec("actual", "Real del periodo (balance de comprobación o mayor)"),
       InputSpec("comparison", "Presupuesto o periodo anterior (cuenta, monto)")])
def run(actual: pd.DataFrame, comparison: pd.DataFrame, overrides: dict | None = None,
        comparison_label: str = "Presupuesto", **_) -> TaskResult:
    res = TaskResult("variance", "Análisis de varianzas")
    cfg = rules()["varianzas"]
    min_amt, min_pct = float(cfg["monto_minimo"]), float(cfg["porcentaje_minimo"])
    a, c = _by_account(actual, overrides), _by_account(comparison, overrides)
    # Signo natural: ingresos y gastos en positivo.
    def natural(df, already_natural):
        sign = df["category"].map(lambda k: -1 if k in CREDIT_NATURE else 1)
        out = df[["account", "account_name", "category", "category_label"]].copy()
        out["value"] = df["amount"] * sign
        return out
    na, nc = natural(a, False), natural(c, False)
    m = na.merge(nc[["account", "value", "account_name", "category", "category_label"]], on="account", how="outer",
                 suffixes=("", "_c"))
    for col in ("account_name", "category", "category_label"):
        m[col] = m[col].fillna(m[f"{col}_c"])
    m = m.drop(columns=[c_ for c_ in m.columns if c_.endswith("_c") and c_ != "value_c"])
    m["real"] = m["value"].fillna(0.0).round(2)
    m["comparativo"] = m["value_c"].fillna(0.0).round(2)
    m["varianza"] = (m["real"] - m["comparativo"]).round(2)
    m["varianza_pct"] = m.apply(lambda r: round(r.varianza / r.comparativo, 4) if r.comparativo else None, axis=1)
    m["efecto"] = m.apply(lambda r: "—" if r.varianza == 0 else (
        "Favorable" if (r.varianza > 0) == (r.category in CREDIT_NATURE) else "Desfavorable"), axis=1)
    m["marcada"] = m.apply(lambda r: abs(r.varianza) >= min_amt and (pd.isna(r.varianza_pct) or abs(r.varianza_pct) >= min_pct), axis=1)
    m = m[["account", "account_name", "category_label", "real", "comparativo", "varianza", "varianza_pct", "efecto", "marcada"]]
    m = m.sort_values("varianza", key=lambda s: -s.abs()).reset_index(drop=True)

    flagged = m[m["marcada"]]
    for _, r in flagged.iterrows():
        pct = f" ({r.varianza_pct:+.1%})" if pd.notna(r.varianza_pct) else " (sin comparativo)"
        sev = "alta" if r.efecto == "Desfavorable" else "baja"
        res.findings.append(Finding(sev, r.category_label,
                                    f"{r.account} {r.account_name}: real {money(r.real)} vs {comparison_label.lower()} "
                                    f"{money(r.comparativo)} → {money(r.varianza)}{pct}, {r.efecto.lower()}.", r.varianza))
    cat = m.groupby("category_label", as_index=False)[["real", "comparativo", "varianza"]].sum()
    res.tables = {"Varianzas por cuenta": m, "Varianzas por categoría": cat}
    unfav = flagged[flagged["efecto"] == "Desfavorable"]
    res.summary = {"Cuentas comparadas": len(m), "Varianzas marcadas": len(flagged),
                   "Desfavorables marcadas": len(unfav), "Umbral": f"{money(min_amt)} y {min_pct:.0%}"}
    res.narrative = [f"{len(flagged)} cuentas superan el umbral ({money(min_amt)} y {min_pct:.0%}); {len(unfav)} son desfavorables."]
    for _, r in unfav.head(5).iterrows():
        res.narrative.append(f"Revisar {r.account_name or r.account}: {money(r.varianza)} sobre {comparison_label.lower()}. "
                             "Recomendación: confirmar si es timing (accrual faltante o adelantado) o un cambio real de costo, "
                             "y actualizar el forecast si es permanente.")
    return res
