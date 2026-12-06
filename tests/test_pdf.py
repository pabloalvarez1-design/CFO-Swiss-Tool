import pandas as pd
import pytest

from cfo_tool import registry
from cfo_tool.ingest import load, load_df
from cfo_tool.ingest.pdf import ScannedPDFError
from tests.conftest import DATA


def test_pdf_trial_balance_matches_csv():
    pdf = load_df(DATA / "trial_balance_2026_11.pdf")
    csv = load_df(DATA / "trial_balance_2026_11.csv")
    assert len(pdf) == len(csv) == 27  # encabezado repetido en página 2 descartado
    pd.testing.assert_series_equal(pdf["amount"], csv["amount"])
    assert list(pdf["account"]) == list(csv["account"])


def test_pdf_bank_statement_without_borders():
    d = load_df(DATA / "bank_statement_2026_11.pdf")
    csv = load_df(DATA / "bank_statement_2026_11.csv")
    assert list(d["amount"]) == list(csv["amount"])
    # filas sin referencia no corren las columnas
    assert d.loc[2, "description"] == "CITY UTILITIES ACH"
    assert pd.isna(d.loc[2, "reference"])


def test_pdf_quickbooks_sections():
    r = load(DATA / "quickbooks_desktop_gl.pdf")
    assert r.system == "quickbooks_desktop"
    assert list(r.data["account"]) == ["6100", "6400", "6400"]
    assert r.data["amount"].sum() == pytest.approx(25_800)


def test_scanned_pdf_is_reported():
    with pytest.raises(ScannedPDFError):
        load(DATA / "scanned_example.pdf")


def test_tasks_run_on_pdf_inputs():
    g = registry.run("gl_structure", trial_balance=load_df(DATA / "trial_balance_2026_11.pdf"))
    assert g.summary["Diferencia"] == 0 and g.summary["Resultado del periodo"] == 47_775
    r = registry.run("reconciliation", gl=load_df(DATA / "gl_cash_2026_11.csv"),
                     subledger=load_df(DATA / "bank_statement_2026_11.pdf"))
    assert r.summary["Partidas conciliadas"] == 5 and r.summary["Diferencia sin explicar"] == 0


def test_pdf_from_bytes():
    data = (DATA / "bank_statement_2026_11.pdf").read_bytes()
    assert len(load_df(data, filename="estado.pdf")) == 7
