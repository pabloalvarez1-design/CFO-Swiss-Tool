import pandas as pd
import pytest

from cfo_tool import registry
from cfo_tool.reports import excel
from cfo_tool.rules import classify


@pytest.mark.parametrize("acct,name,cat", [
    ("1010", "Operating Cash", "asset"), ("1590", "Accumulated Depreciation - Buildings", "contra_asset"),
    ("6800", "Depreciation Expense", "depreciation_amortization"), ("8100", "Interest Expense", "interest_expense"),
    ("8000", "Interest Income", "interest_income"), ("610000", "", "opex"), ("", "Rental Income", "revenue"),
    ("XYZ", "Misc", "unmapped"),
])
def test_classify(acct, name, cat):
    assert classify(acct, name) == cat


def test_gl_structure_balances(data):
    r = registry.run("gl_structure", trial_balance=data("trial_balance_2026_11.csv"))
    assert r.summary["Diferencia"] == 0
    assert r.summary["Ecuación contable (A - P - Pat - RN)"] == 0
    assert r.summary["Resultado del periodo"] == 47_775
    assert r.passed


def test_gl_structure_detects_imbalance_and_abnormal():
    tb = pd.DataFrame({"account": ["1010", "2000", "6100"], "account_name": ["Cash", "Accounts Payable", "Office Rent"],
                       "amount": [100.0, 50.0, 0.0]})
    r = registry.run("gl_structure", trial_balance=tb)
    assert not r.passed
    areas = {f.area for f in r.findings}
    assert {"Cuadre", "Saldo contrario"} <= areas


def test_ebitda_ties_both_ways(data):
    r = registry.run("ebitda", trial_balance=data("trial_balance_2026_11.csv"),
                     comparison=data("trial_balance_2026_10.csv"),
                     adjustments=data("ebitda_adjustments_2026_11.csv"))
    # 475,700 ingresos - 138,150 costo - 163,225 gastos operativos
    assert r.summary["EBITDA"] == 174_325
    assert r.summary["EBITDA desde utilidad neta"] == 174_325
    assert r.summary["EBITDA ajustado"] == 187_825
    assert r.summary["Variación EBITDA"] == 174_325 - 169_800
    bridge = r.tables["Puente de EBITDA"]
    assert bridge["monto"].iloc[0] + bridge["monto"].iloc[1:-1].sum() == pytest.approx(bridge["monto"].iloc[-1])
    assert r.passed


def test_ebitda_against_budget(data):
    r = registry.run("ebitda", trial_balance=data("trial_balance_2026_11.csv"), comparison=data("budget_2026_11.csv"))
    # presupuesto: 465,000 - 115,000 - 153,050
    assert r.summary["EBITDA comparativo"] == 196_950


def test_reconciliation(data):
    r = registry.run("reconciliation", gl=data("gl_cash_2026_11.csv"), subledger=data("bank_statement_2026_11.csv"))
    assert r.summary["Partidas conciliadas"] == 5
    assert r.summary["Diferencia sin explicar"] == 0
    assert r.summary["Diferencia"] == 15_135
    assert r.passed


def test_accruals(data):
    r = registry.run("accruals", period_end="2026-11-30", open_items=data("open_items_2026_11.csv"),
                     gl_history=data("gl_history_netsuite.csv"))
    je = r.journal_entries
    assert je["debit"].sum() == je["credit"].sum() == 27_500 + 6_200 + 4_100 + 11_500
    assert "6200" in set(je["account"])  # gasto recurrente faltante
    assert set(je.loc[je["credit"] > 0, "account"]) == {"2100"}


def test_variance(data):
    r = registry.run("variance", actual=data("trial_balance_2026_11.csv"), comparison=data("budget_2026_11.csv"))
    t = r.tables["Varianzas por cuenta"].set_index("account")
    assert t.loc["5100", "varianza"] == 16_750 and t.loc["5100", "efecto"] == "Desfavorable"
    assert t.loc["4000", "varianza"] == -12_500 and t.loc["4000", "efecto"] == "Desfavorable"
    assert t.loc["4200", "efecto"] == "Favorable"
    assert r.summary["Varianzas marcadas"] == 3


def test_close_and_excel(data, tmp_path):
    r = registry.run("close", trial_balance=data("trial_balance_2026_11.csv"), comparison=data("budget_2026_11.csv"),
                     gl=data("gl_cash_2026_11.csv"), subledger=data("bank_statement_2026_11.csv"),
                     open_items=data("open_items_2026_11.csv"), period_end="2026-11-30", period_type="anual")
    cl = r.tables["Checklist de cierre"]
    assert len(cl) == 19
    assert (cl.set_index("id").loc["C02", "estado"]) == "Completo"
    out = tmp_path / "close.xlsx"
    excel.write(r, out)
    import openpyxl
    wb = openpyxl.load_workbook(out)
    assert {"Resumen", "Hallazgos", "Asientos", "Checklist de cierre"} <= set(wb.sheetnames)


def test_missing_required_input():
    with pytest.raises(ValueError):
        registry.run("ebitda")
