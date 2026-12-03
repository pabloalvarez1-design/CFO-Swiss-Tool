"""Propuesta de asientos de ajuste (accruals) para el cierre."""
from __future__ import annotations

import pandas as pd

from cfo_tool.modules.common import money
from cfo_tool.registry import Finding, InputSpec, TaskResult, task
from cfo_tool.rules import classify, rules


def _je_lines(je_id, date, debit_acct, debit_name, credit_acct, credit_name, amount, memo, reversing, project=None):
    base = {"je_id": je_id, "date": date, "memo": memo, "reversing": reversing, "project": project}
    return [base | {"account": debit_acct, "account_name": debit_name, "debit": round(amount, 2), "credit": 0.0},
            base | {"account": credit_acct, "account_name": credit_name, "debit": 0.0, "credit": round(amount, 2)}]


@task("accruals", "Asientos de ajuste (accruals)",
      "Propone asientos para gastos incurridos no facturados (lista de partidas abiertas) y detecta "
      "gastos recurrentes que faltan en el periodo a partir del historial del GL.",
      [InputSpec("open_items", "Partidas incurridas no facturadas (recepciones, servicios, avances de obra)", required=False),
       InputSpec("gl_history", "Mayor general con meses anteriores (para gastos recurrentes)", required=False)],
      params={"period_end": "Fecha de cierre (AAAA-MM-DD)"})
def run(period_end: str | pd.Timestamp, open_items: pd.DataFrame | None = None,
        gl_history: pd.DataFrame | None = None, **_) -> TaskResult:
    cfg = rules()["accruals"]
    liab, liab_name = str(cfg["cuenta_pasivo_devengado"]), cfg["nombre_pasivo_devengado"]
    reversing = bool(cfg["reversar_siguiente_mes"])
    pe = pd.Timestamp(period_end) + pd.offsets.MonthEnd(0)
    res = TaskResult("accruals", "Asientos de ajuste (accruals)")
    lines, n = [], 0

    if open_items is not None and len(open_items):
        for _, r in open_items.iterrows():
            amt = float(r.get("amount", 0) or 0)
            acct = str(r.get("account", "") or "")
            if amt == 0:
                continue
            if not acct:
                res.findings.append(Finding("media", "Datos", f"Partida '{r.get('description')}' sin cuenta de gasto.", amt))
                continue
            n += 1
            memo = f"Accrual: {r.get('counterparty') or ''} {r.get('description') or ''}".strip()
            lines += _je_lines(f"ACR-{pe:%Y%m}-{n:03d}", pe, acct, r.get("account_name", ""), liab, liab_name,
                               amt, memo, reversing, r.get("project"))

    if gl_history is not None and len(gl_history) and "date" in gl_history.columns:
        months_req = int(cfg["meses_historia_recurrentes"])
        h = gl_history.copy()
        h["month"] = h["date"].dt.to_period("M")
        h["cat"] = [classify(a, nm) for a, nm in zip(h["account"], h.get("account_name", pd.Series([""] * len(h))))]
        h = h[h["cat"].isin(["opex", "cogs"])]
        cur = pe.to_period("M")
        prior = [cur - i for i in range(1, months_req + 1)]
        by = h.groupby(["account", "month"])["amount"].sum().unstack(fill_value=0.0)
        names = h.groupby("account")["account_name"].first() if "account_name" in h.columns else {}
        accrued_accts = {l["account"] for l in lines}
        for acct, row in by.iterrows():
            if all(p in row.index and row[p] > 0 for p in prior) and row.get(cur, 0.0) <= 0 and acct not in accrued_accts:
                avg = float(sum(row[p] for p in prior) / len(prior))
                n += 1
                nm = names.get(acct, "") if hasattr(names, "get") else ""
                lines += _je_lines(f"ACR-{pe:%Y%m}-{n:03d}", pe, acct, nm, liab, liab_name, avg,
                                   f"Accrual estimado: gasto recurrente sin registrar en {cur} (promedio {months_req} meses)", reversing)
                res.findings.append(Finding("media", "Gasto recurrente faltante",
                                            f"Cuenta {acct} {nm}: sin gasto en {cur}; se propone accrual de {money(avg)}.", avg))

    je = pd.DataFrame(lines, columns=["je_id", "date", "account", "account_name", "debit", "credit", "memo", "reversing", "project"])
    res.journal_entries = je
    total_dr, total_cr = je["debit"].sum(), je["credit"].sum()
    if round(total_dr - total_cr, 2) != 0:
        res.findings.append(Finding("alta", "Cuadre", "Los asientos propuestos no cuadran.", total_dr - total_cr))
    res.summary = {"Fecha de cierre": pe.date().isoformat(), "Asientos propuestos": je["je_id"].nunique() if len(je) else 0,
                   "Total a devengar": round(total_dr, 2), "Cuenta de pasivo": f"{liab} {liab_name}",
                   "Reversión automática": "Sí" if reversing else "No"}
    res.tables = {"Asientos propuestos": je}
    res.narrative = [f"Se proponen {res.summary['Asientos propuestos']} asientos por {money(total_dr)} con crédito a {liab} {liab_name}"
                     + (", reversibles el primer día del mes siguiente." if reversing else ".")]
    return res
