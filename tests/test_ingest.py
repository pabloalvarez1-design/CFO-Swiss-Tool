import pandas as pd
import pytest

from cfo_tool.ingest import load, normalize, parse_money, split_account
from tests.conftest import DATA


@pytest.mark.parametrize("raw,expected", [
    ("1,234.50", 1234.5), ("$(1,234.50)", -1234.5), ("1234.50-", -1234.5), ("500 CR", -500.0),
    ("", 0.0), (None, 0.0), (12.3, 12.3), ("-75", -75.0),
])
def test_parse_money(raw, expected):
    assert parse_money(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("6000 · Rent Expense", ("6000", "Rent Expense")), ("1000-00 Cash", ("1000-00", "Cash")),
    ("4000", ("4000", "")), ("Rental Income", ("", "Rental Income")), (6100.0, ("6100", "")),
])
def test_split_account(raw, expected):
    assert split_account(raw) == expected


def test_quickbooks_desktop_section_accounts():
    r = load(DATA / "quickbooks_desktop_gl.csv")
    assert r.system == "quickbooks_desktop"
    assert r.header_row == 3
    d = r.data
    assert list(d["account"]) == ["6100", "6400", "6400"]
    assert d["amount"].sum() == pytest.approx(12000 + 14300 - 500)


def test_sap_debit_credit_indicator():
    r = load(DATA / "sap_gl_export.xlsx")
    assert r.system == "sap"
    assert list(r.data["amount"]) == [12000.0, -12000.0, -50000.0]


def test_netsuite_detection():
    r = load(DATA / "gl_history_netsuite.csv")
    assert r.system == "netsuite"
    assert r.data["amount"].sum() == pytest.approx(0.0)


@pytest.mark.parametrize("system,headers", [
    ("dynamics_gp", ["Account Number", "Account Description", "TRX Date", "Journal Entry", "Source Document",
                     "Debit Amount", "Credit Amount", "Originating Master Name"]),
    ("sage", ["Account No.", "Account Description", "Trans Date", "Reference", "Jrnl", "Trans Description",
              "Debit Amt", "Credit Amt"]),
    ("quickbooks_online", ["Transaction date", "Transaction type", "Num", "Name", "Memo/Description",
                           "Account full name", "Amount", "Balance"]),
])
def test_other_systems(system, headers):
    row = {
        "dynamics_gp": ["000-6100-00", "Office Rent", "11/01/2026", "1001", "GLTRX", "1,000.00", "", "Landlord"],
        "sage": ["6100", "Office Rent", "11/01/26", "R1", "GENJ", "Rent", "1000", ""],
        "quickbooks_online": ["2026-11-01", "Bill", "R1", "Landlord", "Rent", "6100 Office Rent", "1000", "1000"],
    }[system]
    raw = pd.DataFrame([["Report title"] + [None] * (len(headers) - 1), headers, row])
    r = normalize(raw)
    assert r.system == system
    assert r.header_row == 1
    assert r.data["amount"].iloc[0] == 1000.0
    assert r.data["date"].iloc[0] == pd.Timestamp("2026-11-01")
