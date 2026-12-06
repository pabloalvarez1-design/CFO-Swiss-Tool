"""Conciliación de una cuenta del GL contra un auxiliar o estado bancario."""
from __future__ import annotations

import pandas as pd

from cfo_tool.modules.common import money
from cfo_tool.registry import Finding, InputSpec, TaskResult, task
from cfo_tool.rules import tolerance


def _prep(df: pd.DataFrame, side: str) -> pd.DataFrame:
    d = df.copy().reset_index(drop=True)
    if "amount" not in d.columns:
        raise ValueError(f"El archivo {side} no tiene montos.")
    for c in ("date", "reference", "description"):
        if c not in d.columns:
            d[c] = None
    d["reference"] = d["reference"].fillna("").astype(str).str.strip().str.upper()
    d["_id"] = [f"{side}-{i + 1}" for i in range(len(d))]
    d["_matched"] = False
    return d


@task("reconciliation", "Conciliación de cuenta (banco / auxiliar vs GL)",
      "Empareja partidas del GL con el estado bancario o auxiliar por referencia, monto y fecha; "
      "lista partidas abiertas y explica la diferencia de saldos.",
      [InputSpec("gl", "Movimientos del GL de la cuenta"),
       InputSpec("subledger", "Estado bancario o auxiliar (AR, AP, proyectos)")],
      params={"account": "Cuenta del GL a conciliar (vacío = todo el archivo)",
              "flip_subledger_sign": "Invertir signo del auxiliar (p. ej. banco: depósitos positivos)"})
def run(gl: pd.DataFrame, subledger: pd.DataFrame, account: str | None = None,
        flip_subledger_sign: bool = False, gl_opening: float = 0.0, sub_opening: float = 0.0,
        **_) -> TaskResult:
    res = TaskResult("reconciliation", "Conciliación de cuenta")
    if account and "account" in gl.columns:
        gl = gl[gl["account"].astype(str) == str(account)]
    g, s = _prep(gl, "GL"), _prep(subledger, "AUX")
    if flip_subledger_sign:
        s["amount"] = -s["amount"]
    tol = tolerance("conciliacion")
    days = int(tolerance("dias_conciliacion"))
    matches = []

    # 1) referencia + monto
    for i, gr in g.iterrows():
        if not gr.reference:
            continue
        cand = s[(~s["_matched"]) & (s["reference"] == gr.reference) & ((s["amount"] - gr.amount).abs() <= tol)]
        if len(cand):
            j = cand.index[0]
            g.at[i, "_matched"] = s.at[j, "_matched"] = True
            matches.append((gr["_id"], s.at[j, "_id"], "Referencia y monto"))
    # 2) monto + fecha cercana
    for i, gr in g[~g["_matched"]].iterrows():
        cand = s[(~s["_matched"]) & ((s["amount"] - gr.amount).abs() <= tol)]
        if pd.notna(gr.date) and cand["date"].notna().any():
            cand = cand[(cand["date"] - gr.date).abs().dt.days <= days]
            cand = cand.assign(_gap=(cand["date"] - gr.date).abs()).sort_values("_gap")
        if len(cand):
            j = cand.index[0]
            g.at[i, "_matched"] = s.at[j, "_matched"] = True
            matches.append((gr["_id"], s.at[j, "_id"], "Monto y fecha"))

    cols = ["_id", "date", "reference", "description", "amount"]
    open_gl = g.loc[~g["_matched"], cols].rename(columns={"_id": "id"})
    open_sub = s.loc[~s["_matched"], cols].rename(columns={"_id": "id"})
    matched = pd.DataFrame(matches, columns=["gl_id", "aux_id", "criterio"])
    if len(matched):
        matched = matched.merge(g[["_id", "date", "reference", "amount"]].rename(columns={"_id": "gl_id"}), on="gl_id")

    gl_bal = round(gl_opening + g["amount"].sum(), 2)
    sub_bal = round(sub_opening + s["amount"].sum(), 2)
    diff = round(gl_bal - sub_bal, 2)
    explained = round(open_gl["amount"].sum() - open_sub["amount"].sum(), 2)
    unexplained = round(diff - explained - (gl_opening - sub_opening), 2)

    res.summary = {"Saldo GL": gl_bal, "Saldo auxiliar/banco": sub_bal, "Diferencia": diff,
                   "Partidas conciliadas": len(matched), "Abiertas en GL": len(open_gl),
                   "Abiertas en auxiliar": len(open_sub), "Explicado por partidas abiertas": explained,
                   "Diferencia sin explicar": unexplained}
    for _, r in open_gl.iterrows():
        res.findings.append(Finding("media", "Solo en GL",
                                    f"{r.id} {r.reference or ''} {r.description or ''}: {money(r.amount)} no aparece en el auxiliar.".strip(), r.amount))
    for _, r in open_sub.iterrows():
        res.findings.append(Finding("media", "Solo en auxiliar",
                                    f"{r.id} {r.reference or ''} {r.description or ''}: {money(r.amount)} no está registrado en el GL.".strip(), r.amount))
    if abs(unexplained) > tol:
        res.findings.append(Finding("alta", "Diferencia", f"Diferencia sin explicar de {money(unexplained)}; revisar saldos iniciales.", unexplained))
    res.tables = {"Conciliadas": matched, "Abiertas GL": open_gl, "Abiertas auxiliar": open_sub}
    res.narrative = [
        f"Saldo GL {money(gl_bal)} vs auxiliar {money(sub_bal)}: diferencia {money(diff)}.",
        f"{len(matched)} partidas conciliadas; {len(open_gl)} abiertas en GL y {len(open_sub)} en el auxiliar "
        f"explican {money(explained)}.",
        "Conciliación completa." if abs(unexplained) <= tol else f"Quedan {money(unexplained)} sin explicar.",
    ]
    return res
