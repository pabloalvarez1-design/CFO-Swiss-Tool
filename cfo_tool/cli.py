"""Línea de comandos.

Ejemplos:
  python -m cfo_tool list
  python -m cfo_tool run ebitda --trial_balance tb.xlsx --comparison tb_prior.csv -o ebitda.xlsx
  python -m cfo_tool run reconciliation --gl gl_bank.csv --subledger bank.csv --param account=1010
"""
from __future__ import annotations

import argparse
import sys

from cfo_tool import registry
from cfo_tool.ingest import load
from cfo_tool.reports import excel


def main(argv=None) -> int:
    import cfo_tool.modules  # noqa: F401

    # Consolas de Windows (cp1252) no soportan todos los caracteres: forzar UTF-8
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(prog="cfo_tool")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="Lista las tareas disponibles")
    r = sub.add_parser("run", help="Ejecuta una tarea")
    r.add_argument("task", choices=sorted(registry.TASKS))
    r.add_argument("-o", "--output", help="Archivo Excel de salida")
    r.add_argument("--system", default="auto", help="Sistema de origen (auto, quickbooks_desktop, sap, ...)")
    r.add_argument("--param", action="append", default=[], help="Parámetro clave=valor")
    keys = sorted({i.key for t in registry.TASKS.values() for i in t.inputs})
    for k in keys:
        r.add_argument(f"--{k}", help=f"Archivo para '{k}'")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        for t in registry.TASKS.values():
            print(f"{t.key:16} Fase {t.phase}  {t.title}\n{'':16} {t.description}\n")
        return 0
    spec = registry.TASKS[a.task]
    kwargs = {}
    for i in spec.inputs:
        path = getattr(a, i.key, None)
        if path:
            imp = load(path, system=a.system)
            print(f"[{i.key}] {path}: sistema {imp.system_name}, {len(imp.data)} filas", file=sys.stderr)
            for w in imp.warnings:
                print(f"  aviso: {w}", file=sys.stderr)
            kwargs[i.key] = imp.data
    for p in a.param:
        k, _, v = p.partition("=")
        kwargs[k] = {"true": True, "false": False}.get(v.lower(), v)
    res = registry.run(a.task, **kwargs)
    print(f"\n== {res.title} ==")
    for k, v in res.summary.items():
        print(f"  {k}: {v}")
    print()
    for line in res.narrative:
        print(f"- {line}")
    if res.findings:
        print(f"\nHallazgos ({len(res.findings)}):")
        for f in res.findings[:30]:
            print(f"  [{f.severity}] {f.area}: {f.message}")
    if a.output:
        excel.write(res, a.output)
        print(f"\nReporte guardado en {a.output}")
    return 0
