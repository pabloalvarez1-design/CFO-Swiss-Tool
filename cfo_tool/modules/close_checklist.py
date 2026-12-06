"""Checklist de cierre mensual, trimestral y anual, con verificación automática."""
from __future__ import annotations

import pandas as pd

from cfo_tool.config import load_yaml
from cfo_tool.registry import InputSpec, TaskResult, task

PERIOD_TYPES = ("mensual", "trimestral", "anual")
SHORT = {"gl_structure": "GL", "ebitda": "EBITDA", "variance": "Var", "reconciliation": "Conc", "accruals": "Accr"}


def build_checklist(period_type: str, results: dict[str, TaskResult] | None = None) -> pd.DataFrame:
    if period_type not in PERIOD_TYPES:
        raise ValueError(f"Tipo de cierre inválido: {period_type}")
    rows = []
    for t in load_yaml("close_checklist.yaml")["tareas"]:
        if period_type not in t["periodos"]:
            continue
        auto = t.get("tarea_auto")
        status, note = "Pendiente", ""
        if results and auto in results:
            r = results[auto]
            status = "Completo" if r.passed else "Con excepciones"
            altas = sum(f.severity == "alta" for f in r.findings)
            note = f"{len(r.findings)} hallazgos ({altas} de severidad alta)"
        rows.append({"id": t["id"], "area": t["area"], "tarea": t["tarea"], "automatizada": "Sí" if auto else "No",
                     "estado": status, "nota": note})
    return pd.DataFrame(rows)


@task("close", "Cierre del periodo (orquestador)",
      "Ejecuta los módulos disponibles con los archivos cargados y arma el checklist de cierre mensual, "
      "trimestral o anual con el estado de cada tarea.",
      [InputSpec("trial_balance", "Balance de comprobación o mayor del periodo"),
       InputSpec("comparison", "Presupuesto o periodo anterior", required=False),
       InputSpec("gl", "Movimientos GL de la cuenta bancaria", required=False),
       InputSpec("subledger", "Estado bancario o auxiliar", required=False),
       InputSpec("open_items", "Partidas incurridas no facturadas", required=False),
       InputSpec("adjustments", "Ajustes de EBITDA", required=False),
       InputSpec("gl_history", "Mayor con meses anteriores (detecta gastos recurrentes faltantes)", required=False)],
      params={"period_type": "Tipo de cierre", "period_end": "Fecha de cierre"})
def run(trial_balance: pd.DataFrame, period_type: str = "mensual", period_end: str | None = None,
        comparison=None, gl=None, subledger=None, open_items=None, adjustments=None, account=None,
        flip_subledger_sign: bool = False, gl_history=None, **_) -> TaskResult:
    from cfo_tool.modules import accruals, ebitda, gl_structure, reconciliation, variance

    results: dict[str, TaskResult] = {"gl_structure": gl_structure.run(trial_balance)}
    results["ebitda"] = ebitda.run(trial_balance, comparison=comparison, adjustments=adjustments)
    if comparison is not None:
        results["variance"] = variance.run(trial_balance, comparison)
    if gl is not None and subledger is not None:
        results["reconciliation"] = reconciliation.run(gl, subledger, account=account, flip_subledger_sign=flip_subledger_sign)
    if period_end and (open_items is not None or gl_history is not None):
        results["accruals"] = accruals.run(period_end, open_items=open_items, gl_history=gl_history)

    res = TaskResult("close", f"Cierre {period_type}")
    checklist = build_checklist(period_type, results)
    res.tables["Checklist de cierre"] = checklist
    for key, r in results.items():
        for f in r.findings:
            f.area = f"{r.title} · {f.area}"
            res.findings.append(f)
        for name, tbl in r.tables.items():
            res.tables[f"{SHORT.get(key, key)} {name}"] = tbl
        res.narrative += r.narrative
        if r.journal_entries is not None:
            res.journal_entries = r.journal_entries
    done = (checklist["estado"] == "Completo").sum()
    res.summary = {"Tipo de cierre": period_type, "Tareas": len(checklist), "Completas": int(done),
                   "Con excepciones": int((checklist["estado"] == "Con excepciones").sum()),
                   "Pendientes (manuales o sin datos)": int((checklist["estado"] == "Pendiente").sum()),
                   "Hallazgos de severidad alta": sum(f.severity == "alta" for f in res.findings)}
    return res
