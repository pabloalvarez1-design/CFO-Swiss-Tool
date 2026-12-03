"""App web local: streamlit run app.py"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import cfo_tool.modules  # noqa: F401  (registra módulos)
from cfo_tool import __version__, registry
from cfo_tool.ingest import available_systems, load
from cfo_tool.reports import excel

st.set_page_config(page_title="CFO Swiss Tool", layout="wide")
st.title("CFO Swiss Tool")
st.caption(f"Asistente de contabilidad y finanzas · US GAAP · v{__version__}")

tasks = registry.TASKS
with st.sidebar:
    st.header("Tarea")
    key = st.radio("Elige una tarea", list(tasks), format_func=lambda k: tasks[k].title)
    systems = available_systems()
    system = st.selectbox("Sistema contable de origen", list(systems), format_func=systems.get,
                          help="Con 'Detectar automáticamente' se reconoce el sistema por sus columnas.")
    st.divider()
    st.caption("Las reglas (umbrales, rangos de cuentas, checklist) se editan en cfo_tool/config/*.yaml")

spec = tasks[key]
st.subheader(spec.title)
st.write(spec.description)

inputs: dict[str, pd.DataFrame] = {}
cols = st.columns(2)
for n, inp in enumerate(spec.inputs):
    with cols[n % 2]:
        f = st.file_uploader(f"{inp.label}{'' if inp.required else ' (opcional)'}", type=["csv", "xlsx", "xls", "txt"],
                             key=f"{key}-{inp.key}", help=inp.help or None)
        if f is not None:
            try:
                imp = load(f.getvalue(), filename=f.name, system=system)
            except Exception as e:  # noqa: BLE001
                st.error(f"No se pudo leer {f.name}: {e}")
                continue
            inputs[inp.key] = imp.data
            with st.expander(f"{f.name}: {imp.system_name}, {len(imp.data)} filas"):
                st.write("Columnas reconocidas:", imp.column_map)
                for w in imp.warnings:
                    st.warning(w)
                st.dataframe(imp.data.head(50), use_container_width=True)

params: dict = {}
if spec.params:
    st.markdown("**Parámetros**")
    pcols = st.columns(max(len(spec.params), 1))
    for (pk, plabel), c in zip(spec.params.items(), pcols):
        with c:
            if pk == "period_end":
                params[pk] = st.date_input(plabel, value=pd.Timestamp.today() - pd.offsets.MonthEnd(1))
            elif pk == "period_type":
                params[pk] = st.selectbox(plabel, ["mensual", "trimestral", "anual"])
            elif pk.startswith("flip"):
                params[pk] = st.checkbox(plabel)
            else:
                params[pk] = st.text_input(plabel) or None

if st.button("Ejecutar", type="primary"):
    try:
        res = registry.run(key, **inputs, **params)
    except Exception as e:  # noqa: BLE001
        st.error(str(e))
        st.stop()
    st.session_state["result"] = res

res = st.session_state.get("result")
if res is not None and res.task == key:
    st.divider()
    metrics = [(k, v) for k, v in res.summary.items() if isinstance(v, (int, float))][:8]
    mcols = st.columns(min(len(metrics), 4) or 1)
    for i, (k, v) in enumerate(metrics):
        txt = f"{v:.1%}" if "Margen" in k and v is not None else (f"{v:,.2f}" if isinstance(v, float) else f"{v:,}")
        mcols[i % len(mcols)].metric(k, txt)
    st.markdown("#### Explicación")
    for line in res.narrative:
        st.markdown(f"- {line}")
    f = res.findings_frame()
    if len(f):
        st.markdown(f"#### Hallazgos ({len(f)})")
        st.dataframe(f, use_container_width=True, hide_index=True)
    if res.journal_entries is not None and len(res.journal_entries):
        st.markdown("#### Asientos propuestos")
        st.dataframe(res.journal_entries, use_container_width=True, hide_index=True)
    for name, df in res.tables.items():
        if df is None or not len(df) or df is res.journal_entries:
            continue
        with st.expander(name):
            st.dataframe(df, use_container_width=True, hide_index=True)
    st.download_button("Descargar reporte Excel", data=excel.write(res), file_name=f"{key}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
