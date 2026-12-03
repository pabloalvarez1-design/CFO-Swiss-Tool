"""Estructura del mayor general y del balance de comprobación."""
from __future__ import annotations

import pandas as pd

from cfo_tool.modules.common import income_statement, money, net_income, to_trial_balance
from cfo_tool.registry import Finding, InputSpec, TaskResult, task
from cfo_tool.rules import CATEGORY_LABELS, tolerance


@task("gl_structure", "Estructura del GL y balance de comprobación",
      "Valida que el balance cuadre, clasifica cada cuenta según US GAAP, detecta saldos "
      "contrarios a su naturaleza y arma balance general y estado de resultados resumidos.",
      [InputSpec("trial_balance", "Balance de comprobación o mayor general",
                 help="Exportación del sistema contable (Excel/CSV).")])
def run(trial_balance: pd.DataFrame, overrides: dict | None = None, **_) -> TaskResult:
    tb = to_trial_balance(trial_balance, overrides)
    res = TaskResult("gl_structure", "Estructura del GL y balance de comprobación")
    tol = tolerance("cuadre")

    total_dr, total_cr = tb["debit"].sum(), tb["credit"].sum()
    diff = round(total_dr - total_cr, 2)
    if abs(diff) > tol:
        res.findings.append(Finding("alta", "Cuadre",
                                    f"El balance no cuadra: débitos {money(total_dr)} vs créditos {money(total_cr)}.", diff))

    unmapped = tb[tb["category"] == "unmapped"]
    for _, r in unmapped.iterrows():
        res.findings.append(Finding("media", "Clasificación",
                                    f"Cuenta {r.account} '{r.account_name}' sin clasificar; agrégala a las reglas.", r.amount))

    def abnormal(r):
        if abs(r.amount) <= tol or r.category == "unmapped":
            return False
        return (r.normal_balance == "debit" and r.amount < 0) or (r.normal_balance == "credit" and r.amount > 0)

    ab = tb[tb.apply(abnormal, axis=1)]
    for _, r in ab.iterrows():
        res.findings.append(Finding("media", "Saldo contrario",
                                    f"Cuenta {r.account} '{r.account_name}' ({CATEGORY_LABELS.get(r.category)}) "
                                    f"tiene saldo contrario a su naturaleza: {money(r.amount)}.", r.amount))

    bs = tb[tb["statement"] == "balance"]
    assets = bs.loc[bs["category"].isin(["asset", "contra_asset"]), "amount"].sum()
    liabilities = -bs.loc[bs["category"] == "liability", "amount"].sum()
    equity = -bs.loc[bs["category"] == "equity", "amount"].sum()
    ni = net_income(tb)
    eq_diff = round(assets - liabilities - equity - ni, 2)

    res.summary = {
        "Cuentas": len(tb), "Total débitos": round(total_dr, 2), "Total créditos": round(total_cr, 2),
        "Diferencia": diff, "Activos": round(assets, 2), "Pasivos": round(liabilities, 2),
        "Patrimonio": round(equity, 2), "Resultado del periodo": ni,
        "Ecuación contable (A - P - Pat - RN)": eq_diff,
        "Cuentas sin clasificar": len(unmapped), "Saldos contrarios": len(ab),
    }
    bs_sum = (bs.assign(natural=lambda x: x.apply(lambda r: r.amount if r.category in ("asset", "contra_asset") else -r.amount, axis=1))
                .groupby("category_label", as_index=False)["natural"].sum().rename(columns={"natural": "amount"}))
    is_sum = income_statement(tb)
    is_sum["category"] = is_sum["category"].map(CATEGORY_LABELS)
    res.tables = {"Balance de comprobación": tb, "Balance general": bs_sum, "Estado de resultados": is_sum}
    res.narrative = [
        f"El balance tiene {len(tb)} cuentas; débitos {money(total_dr)} y créditos {money(total_cr)} "
        + ("cuadran." if abs(diff) <= tol else f"NO cuadran (diferencia {money(diff)})."),
        f"Activos {money(assets)} = Pasivos {money(liabilities)} + Patrimonio {money(equity)} + Resultado {money(ni)}"
        + (" (cumple)." if abs(eq_diff) <= tol else f" (diferencia {money(eq_diff)})."),
    ]
    if len(unmapped):
        res.narrative.append(f"{len(unmapped)} cuentas necesitan clasificación manual.")
    return res
