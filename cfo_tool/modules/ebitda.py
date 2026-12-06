"""EBITDA y EBITDA ajustado: cálculo, conciliación y explicación."""
from __future__ import annotations

import pandas as pd

from cfo_tool.modules.common import money, to_trial_balance
from cfo_tool.registry import Finding, InputSpec, TaskResult, task
from cfo_tool.rules import rules


def _pl(tb: pd.DataFrame) -> dict[str, float]:
    pl = tb[tb["statement"] == "resultados"]
    g = (-pl.groupby("category")["amount"].sum()).to_dict()  # signo natural: ingreso +, gasto -
    get = lambda k: round(float(g.get(k, 0.0)), 2)  # noqa: E731
    revenue = get("revenue")
    cogs = -get("cogs")
    opex = -get("opex")
    da = -get("depreciation_amortization")
    int_exp = -get("interest_expense")
    int_inc = get("interest_income")
    other = get("other_income") + get("other_expense") + get("other_income_expense")
    tax = -get("income_tax")
    unmapped = round(float(-tb.loc[tb["category"] == "unmapped", "amount"].sum()), 2)
    gross = revenue - cogs
    ebitda = gross - opex + other
    ni = round(float(-pl["amount"].sum()), 2)
    return {"revenue": revenue, "cogs": cogs, "gross_profit": gross, "opex": opex, "other": other,
            "ebitda": round(ebitda, 2), "da": da, "ebit": round(ebitda - da, 2), "interest_expense": int_exp,
            "interest_income": int_inc, "income_tax": tax, "net_income": ni, "unmapped": unmapped}


@task("ebitda", "Reporte EBITDA",
      "Calcula EBITDA de arriba hacia abajo y desde la utilidad neta (deben coincidir), EBITDA ajustado "
      "con ajustes documentados, márgenes y una explicación de los movimientos frente a un periodo comparativo.",
      [InputSpec("trial_balance", "Balance de comprobación o mayor del periodo"),
       InputSpec("comparison", "Balance del periodo comparativo (anterior o presupuesto)", required=False),
       InputSpec("adjustments", "Ajustes de EBITDA (descripción, monto, categoría)", required=False)])
def run(trial_balance: pd.DataFrame, comparison: pd.DataFrame | None = None,
        adjustments: pd.DataFrame | None = None, overrides: dict | None = None, **_) -> TaskResult:
    res = TaskResult("ebitda", "Reporte EBITDA")
    tb = to_trial_balance(trial_balance, overrides)
    p = _pl(tb)
    bottom_up = round(p["net_income"] + p["income_tax"] + p["interest_expense"] - p["interest_income"] + p["da"], 2)
    if abs(bottom_up - p["ebitda"]) > 0.01:
        res.findings.append(Finding("alta", "Conciliación",
                                    f"EBITDA desde utilidad neta ({money(bottom_up)}) no coincide con el cálculo operativo ({money(p['ebitda'])}). "
                                    "Revisa cuentas sin clasificar.", bottom_up - p["ebitda"]))
    if p["unmapped"]:
        res.findings.append(Finding("media", "Clasificación", f"{money(p['unmapped'])} en cuentas sin clasificar no entran al EBITDA.", p["unmapped"]))

    adj_total, adj_rows = 0.0, pd.DataFrame(columns=["description", "category", "amount"])
    if adjustments is not None and len(adjustments):
        a = adjustments.copy()
        if "amount" not in a.columns:
            raise ValueError("El archivo de ajustes necesita una columna de monto (Amount).")
        if "description" not in a.columns:
            a["description"] = a["account_name"] if "account_name" in a.columns else ""
        if "category" not in a.columns:
            a["category"] = a.get("source_type", "other")
        a["category"] = a["category"].fillna("other").astype(str).str.lower()
        allowed = set(rules()["ebitda"]["categorias_de_ajuste"])
        for _, r in a[~a["category"].isin(allowed)].iterrows():
            res.findings.append(Finding("baja", "Ajustes", f"Ajuste '{r.get('description')}' con categoría '{r['category']}' fuera de la política.", r.get("amount")))
        adj_rows = a[["description", "category", "amount"]]
        adj_total = round(float(a["amount"].sum()), 2)
    adj_ebitda = round(p["ebitda"] + adj_total, 2)

    margin = lambda x: round(x / p["revenue"], 4) if p["revenue"] else None  # noqa: E731
    lines = [("Ingresos", p["revenue"]), ("Costo de ventas", -p["cogs"]), ("Utilidad bruta", p["gross_profit"]),
             ("Gastos operativos (sin D&A)", -p["opex"]), ("Otros ingresos/gastos", p["other"]),
             ("EBITDA", p["ebitda"]), ("Ajustes", adj_total), ("EBITDA ajustado", adj_ebitda),
             ("Depreciación y amortización", -p["da"]), ("EBIT", p["ebit"]),
             ("Gasto por intereses", -p["interest_expense"]), ("Ingreso por intereses", p["interest_income"]),
             ("Impuesto sobre la renta", -p["income_tax"]), ("Utilidad neta", p["net_income"])]
    report = pd.DataFrame(lines, columns=["concepto", "actual"])
    recon = pd.DataFrame([("Utilidad neta", p["net_income"]), ("+ Impuesto sobre la renta", p["income_tax"]),
                          ("+ Gasto por intereses", p["interest_expense"]), ("- Ingreso por intereses", -p["interest_income"]),
                          ("+ Depreciación y amortización", p["da"]), ("= EBITDA", bottom_up)], columns=["concepto", "monto"])

    res.summary = {"Ingresos": p["revenue"], "EBITDA": p["ebitda"], "Margen EBITDA": margin(p["ebitda"]),
                   "Ajustes": adj_total, "EBITDA ajustado": adj_ebitda, "Margen EBITDA ajustado": margin(adj_ebitda),
                   "Utilidad neta": p["net_income"], "EBITDA desde utilidad neta": bottom_up}
    res.narrative = [
        f"EBITDA de {money(p['ebitda'])}" + (f" (margen {margin(p['ebitda']):.1%})" if p["revenue"] else "")
        + f" sobre ingresos de {money(p['revenue'])}.",
        f"Desde la utilidad neta de {money(p['net_income'])} se suman impuestos {money(p['income_tax'])}, intereses netos "
        f"{money(p['interest_expense'] - p['interest_income'])} y D&A {money(p['da'])}, llegando a {money(bottom_up)}.",
    ]
    if adj_total:
        res.narrative.append(f"Los ajustes por {money(adj_total)} llevan el EBITDA ajustado a {money(adj_ebitda)}.")

    if comparison is not None and len(comparison):
        c = _pl(to_trial_balance(comparison, overrides))
        comp_map = {"Ingresos": c["revenue"], "Costo de ventas": -c["cogs"], "Utilidad bruta": c["gross_profit"],
                    "Gastos operativos (sin D&A)": -c["opex"], "Otros ingresos/gastos": c["other"], "EBITDA": c["ebitda"],
                    "Ajustes": None, "EBITDA ajustado": None, "Depreciación y amortización": -c["da"], "EBIT": c["ebit"],
                    "Gasto por intereses": -c["interest_expense"], "Ingreso por intereses": c["interest_income"],
                    "Impuesto sobre la renta": -c["income_tax"], "Utilidad neta": c["net_income"]}
        report["comparativo"] = report["concepto"].map(comp_map)
        report["variacion"] = report["actual"] - report["comparativo"]
        delta = p["ebitda"] - c["ebitda"]
        drivers = [("ingresos", p["revenue"] - c["revenue"]), ("costo de ventas", -(p["cogs"] - c["cogs"])),
                   ("gastos operativos", -(p["opex"] - c["opex"])), ("otros", p["other"] - c["other"])]
        drivers = sorted([d for d in drivers if abs(d[1]) > 0.005], key=lambda d: -abs(d[1]))
        bridge = pd.DataFrame([("EBITDA comparativo", c["ebitda"])] + [(f"Efecto {n}", v) for n, v in drivers]
                              + [("EBITDA actual", p["ebitda"])], columns=["concepto", "monto"])
        res.tables["Puente de EBITDA"] = bridge
        txt = ", ".join(f"{n} {money(v)}" for n, v in drivers[:3])
        res.narrative.append(f"Frente al comparativo, el EBITDA {'sube' if delta >= 0 else 'baja'} {money(abs(delta))}; "
                             f"principales efectos: {txt}.")
        res.summary["EBITDA comparativo"] = c["ebitda"]
        res.summary["Variación EBITDA"] = round(delta, 2)
    res.tables = {"EBITDA": report, "Conciliación desde utilidad neta": recon, "Ajustes": adj_rows} | res.tables
    return res
