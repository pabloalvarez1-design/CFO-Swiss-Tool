# CFO Swiss Tool

Asistente de contabilidad y finanzas para el CFO. Importa exportaciones de cualquier sistema contable
(Excel, CSV o PDF), aplica reglas US GAAP configurables y produce reportes en Excel con hallazgos, asientos
propuestos y una explicación en lenguaje claro.

## Instalación y uso

**Windows, la forma fácil:** instala Python 3.10+ (marcando "Add python.exe to PATH") y haz doble clic en `iniciar_app.bat`. La primera vez instala lo necesario; luego abre la app en el navegador. La ventana negra debe quedar abierta mientras usas la app.

Manual:

```bash
pip install -r requirements.txt
streamlit run app.py          # app web local en http://localhost:8501
```

Línea de comandos:

```bash
python -m cfo_tool list
python -m cfo_tool run ebitda --trial_balance sample_data/trial_balance_2026_11.csv \
    --comparison sample_data/trial_balance_2026_10.csv \
    --adjustments sample_data/ebitda_adjustments_2026_11.csv -o ebitda.xlsx
python -m cfo_tool run close --trial_balance sample_data/trial_balance_2026_11.csv \
    --comparison sample_data/budget_2026_11.csv --gl sample_data/gl_cash_2026_11.csv \
    --subledger sample_data/bank_statement_2026_11.csv --open_items sample_data/open_items_2026_11.csv \
    --param period_end=2026-11-30 --param period_type=mensual -o cierre.xlsx
```

Pruebas: `pip install pytest && python -m pytest`.

## Arquitectura

```
cfo_tool/
  ingest/       Importación Excel/CSV → esquema común (fecha, cuenta, débito, crédito, monto, proyecto…)
  config/       Reglas editables en YAML
    source_profiles.yaml   Columnas de cada sistema contable
    us_gaap_rules.yaml     Clasificación de cuentas, tolerancias, umbrales, accruals, capitalización
    close_checklist.yaml   Tareas de cierre mensual, trimestral y anual
  rules.py      Clasificación US GAAP y saldo normal de cada cuenta
  registry.py   Registro de tareas (@task) y resultado estándar (TaskResult)
  modules/      Una tarea por archivo
  reports/      Exportación a Excel con fórmulas de control
app.py          App web local (Streamlit)
```

Convención de signos: todo se guarda como **débito − crédito**. Los presupuestos en signo natural
(todo positivo) se convierten automáticamente.

### Sistemas contables soportados

El importador detecta el sistema por sus columnas y encuentra la fila de encabezados aunque el reporte
traiga títulos arriba.

| Sistema | Particularidades que maneja |
|---|---|
| QuickBooks Desktop | Cuenta en filas de sección (`6000 · Rent`), filas `Total` descartadas |
| QuickBooks Online | `Account full name`, `Distribution account`, columna única de monto |
| NetSuite | `Subsidiary`, `Document Number` |
| Sage (50/100/300/Intacct) | `Account No.`, `Jrnl`, `Debit Amt`/`Credit Amt` |
| Microsoft Dynamics GP | `TRX Date`, `Journal Entry`, cuentas segmentadas `000-6100-00` |
| SAP | Indicador débito/crédito S/H, cuentas de 6+ dígitos, WBS como proyecto |
| Monday.com | Tableros de proyectos (presupuesto, real) |
| Dataplus | Perfil provisional: hay que validarlo con un archivo real |
| Cualquier otro | Coincidencia genérica de encabezados (inglés y español) |

**PDF:** también se aceptan reportes en PDF con texto (balances, mayores, estados bancarios, reportes de QuickBooks), con o sin bordes y en varias páginas. Los PDF escaneados (solo imagen) se rechazan con un aviso: expórtalos con texto o pásalos por un OCR.

Montos como `$(1,234.50)`, `1234.50-` o `500 CR` se interpretan correctamente.
Para añadir un sistema, agrega un bloque en `source_profiles.yaml`.

## Tareas disponibles (fase 1)

| Tarea | Qué hace |
|---|---|
| `gl_structure` | Cuadre del balance, clasificación US GAAP, saldos contrarios, ecuación contable, balance general y estado de resultados resumidos |
| `reconciliation` | Banco o auxiliar vs GL: empareja por referencia+monto y luego monto+fecha; partidas abiertas y diferencia sin explicar |
| `accruals` | Asientos de ajuste desde partidas incurridas no facturadas y detección de gastos recurrentes faltantes; reversibles |
| `ebitda` | EBITDA operativo y desde utilidad neta (deben coincidir), EBITDA ajustado, márgenes y puente contra periodo comparativo |
| `variance` | Real vs presupuesto o periodo anterior, favorable/desfavorable según naturaleza, umbrales de monto y porcentaje |
| `close` | Orquesta las tareas anteriores y arma el checklist de cierre mensual, trimestral o anual |

## Añadir una tarea

1. Crea `cfo_tool/modules/mi_tarea.py` con una función decorada con `@task(...)` que devuelva un `TaskResult`.
2. Impórtala en `cfo_tool/modules/__init__.py`.

Aparece sola en la app, en la línea de comandos y en la exportación a Excel.

## Hoja de ruta

- **Fase 2, proyectos y activos:** presupuestos por proyecto, costo comprometido vs real, change orders y
  contingencia, capitalización (ASC 360) y conciliación del ledger de proyectos/CIP con el GL.
- **Fase 3, cuentas por cobrar:** aging, estados de cuenta, short payments y cash no aplicado.
- **Fase 4, planificación:** presupuesto operativo anual, forecast, pipeline de flujo de caja, capital planning.
- **Fase 5, conectores directos:** QuickBooks Online por API y demás sistemas.
