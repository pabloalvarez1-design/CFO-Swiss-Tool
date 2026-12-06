"""Genera datos de ejemplo (empresa inmobiliaria/constructora ficticia) en sample_data/."""
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "sample_data"
OUT.mkdir(exist_ok=True)

ACCOUNTS = {
    "1010": "Operating Cash", "1200": "Accounts Receivable", "1300": "Prepaid Insurance",
    "1500": "Land", "1510": "Buildings", "1520": "Construction in Progress",
    "1590": "Accumulated Depreciation - Buildings", "2000": "Accounts Payable", "2100": "Accrued Liabilities",
    "2300": "Tenant Security Deposits", "2500": "Mortgage Payable", "3000": "Members' Equity",
    "3900": "Retained Earnings", "4000": "Rental Income", "4100": "Tenant Reimbursements",
    "4200": "Development Fee Income", "5000": "Property Operating Costs", "5100": "Repairs and Maintenance",
    "6000": "Salaries and Wages", "6100": "Office Rent", "6200": "Professional Fees",
    "6300": "Insurance Expense", "6400": "Utilities", "6500": "Property Management Fees",
    "6800": "Depreciation Expense", "8000": "Interest Income", "8100": "Interest Expense",
    "9000": "Income Tax Expense",
}

# Resultados del mes (signo natural: ingresos y gastos positivos)
PL_NOV = {"4000": 412_500, "4100": 38_200, "4200": 25_000, "5000": 96_400, "5100": 41_750,
          "6000": 88_000, "6100": 12_000, "6200": 18_500, "6300": 9_800, "6400": 14_300,
          "6500": 20_625, "6800": 54_000, "8000": 1_150, "8100": 61_200, "9000": 12_500}
PL_BUDGET = {"4000": 425_000, "4100": 40_000, "4200": 0, "5000": 90_000, "5100": 25_000,
             "6000": 85_000, "6100": 12_000, "6200": 12_000, "6300": 9_800, "6400": 13_000,
             "6500": 21_250, "6800": 54_000, "8000": 1_000, "8100": 61_200, "9000": 15_000}
PL_PRIOR = {"4000": 398_000, "4100": 36_900, "4200": 0, "5000": 91_200, "5100": 22_400,
            "6000": 86_500, "6100": 12_000, "6200": 11_200, "6300": 9_800, "6400": 12_100,
            "6500": 19_900, "6800": 52_500, "8000": 980, "8100": 61_900, "9000": 11_000}
CREDIT_PL = {"4000", "4100", "4200", "8000"}
BS = {"1200": 186_400, "1300": 58_800, "1500": 4_200_000, "1510": 12_960_000, "1520": 1_845_300,
      "1590": -2_376_000, "2000": -312_450, "2300": -164_000, "2500": -9_870_000, "3000": -5_000_000}


def tb(pl: dict) -> pd.DataFrame:
    rows = {}
    for a, v in pl.items():
        rows[a] = -v if a in CREDIT_PL else v
    rows.update(BS)
    rows["3900"] = -2_150_000
    rows["1010"] = -sum(rows.values())  # caja cuadra el balance
    df = pd.DataFrame([(a, ACCOUNTS[a], max(v, 0), max(-v, 0)) for a, v in sorted(rows.items())],
                      columns=["Account", "Account Name", "Debit", "Credit"])
    return df


tb(PL_NOV).to_csv(OUT / "trial_balance_2026_11.csv", index=False)
tb(PL_PRIOR).to_csv(OUT / "trial_balance_2026_10.csv", index=False)
pd.DataFrame([(a, ACCOUNTS[a], v) for a, v in PL_BUDGET.items()],
             columns=["Account", "Account Name", "Budget"]).to_csv(OUT / "budget_2026_11.csv", index=False)

# Mayor (estilo NetSuite) con 4 meses: Professional Fees no tiene gasto en noviembre
rows = []
for m, month in enumerate(["2026-08", "2026-09", "2026-10", "2026-11"]):
    for acct, amt in {"6100": 12_000, "6400": 13_000 + 300 * m, "6200": 11_500, "6300": 9_800}.items():
        if month == "2026-11" and acct == "6200":
            continue
        rows.append((acct, ACCOUNTS[acct], f"{month}-15", "Bill", f"B{month[-2:]}{acct}", "Vendor Co", "Monthly charge", amt, ""))
        rows.append(("2000", ACCOUNTS["2000"], f"{month}-15", "Bill", f"B{month[-2:]}{acct}", "Vendor Co", "Monthly charge", "", amt))
pd.DataFrame(rows, columns=["Account", "Account Name", "Date", "Type", "Document Number", "Name", "Memo", "Debit", "Credit"]) \
    .assign(Subsidiary="Example Development LLC").to_csv(OUT / "gl_history_netsuite.csv", index=False)

# Conciliación bancaria de noviembre
gl_cash = [("2026-11-01", "DEP-1101", "Rent deposits", 205_000), ("2026-11-03", "CHK-5521", "ABC Plumbing", -18_400),
           ("2026-11-05", "CHK-5522", "City Utilities", -14_300), ("2026-11-10", "ACH-778", "Mortgage payment", -96_700),
           ("2026-11-15", "DEP-1115", "Rent deposits", 207_500), ("2026-11-28", "CHK-5530", "Smith Architects", -22_000),
           ("2026-11-30", "DEP-1130", "Tenant reimbursements", 38_200)]
bank = [("2026-11-02", "DEP-1101", "DEPOSIT", 205_000), ("2026-11-06", "CHK-5521", "CHECK 5521", -18_400),
        ("2026-11-07", "", "CITY UTILITIES ACH", -14_300), ("2026-11-10", "ACH-778", "LOAN PMT", -96_700),
        ("2026-11-16", "DEP-1115", "DEPOSIT", 207_500), ("2026-11-30", "", "BANK SERVICE FEE", -85),
        ("2026-11-30", "", "INTEREST CREDIT", 1_150)]
pd.DataFrame([("1010", *r) for r in gl_cash], columns=["Account", "Date", "Reference", "Memo", "Amount"]) \
    .to_csv(OUT / "gl_cash_2026_11.csv", index=False)
pd.DataFrame(bank, columns=["Date", "Reference", "Description", "Amount"]).to_csv(OUT / "bank_statement_2026_11.csv", index=False)

pd.DataFrame([("Smith Architects", "Design services Nov - Tower B", "1520", "Construction in Progress", 27_500, "TOWER-B"),
              ("ABC Plumbing", "Unit turn repairs received, not invoiced", "5100", "Repairs and Maintenance", 6_200, "OAKS"),
              ("Grid Power", "November electricity (estimate)", "6400", "Utilities", 4_100, "")],
             columns=["Vendor", "Description", "Account", "Account Name", "Amount", "Project"]) \
    .to_csv(OUT / "open_items_2026_11.csv", index=False)

pd.DataFrame([("Legal fees - one-time refinancing", "one-time", 9_500),
              ("Owner salary above market", "owner", 4_000)],
             columns=["Description", "Category", "Amount"]).to_csv(OUT / "ebitda_adjustments_2026_11.csv", index=False)

# Formatos de sistemas específicos para probar la importación
qb = """Example Development LLC
General Ledger
As of November 30, 2026
,Type,Date,Num,Name,Memo,Split,Debit,Credit,Balance
6100 · Office Rent,,,,,,,,,
,Bill,11/01/2026,R-11,Landlord LLC,November rent,2000 · Accounts Payable,"12,000.00",,"12,000.00"
Total 6100 · Office Rent,,,,,,,"12,000.00",0.00,"12,000.00"
6400 · Utilities,,,,,,,,,
,Bill,11/05/2026,U-77,City Utilities,Water & power,2000 · Accounts Payable,"14,300.00",,"14,300.00"
,Credit,11/20/2026,U-78,City Utilities,Refund,2000 · Accounts Payable,,500.00,"13,800.00"
Total 6400 · Utilities,,,,,,,"14,300.00",500.00,"13,800.00"
TOTAL,,,,,,,"26,300.00",500.00,
"""
(OUT / "quickbooks_desktop_gl.csv").write_text(qb)
sap = pd.DataFrame([("1000", "610000", "2026-11-01", "5100000123", "Office rent", "12000.00", "S", "SA"),
                    ("1000", "200000", "2026-11-01", "5100000123", "Office rent", "12000.00", "H", "SA"),
                    ("1000", "400000", "2026-11-03", "9000000456", "Rent billing", "50000.00", "H", "DR")],
                   columns=["Company Code", "G/L Account", "Posting Date", "Document Number", "Text",
                            "Amount in Local Currency", "Debit/Credit Ind.", "Document Type"])
sap.to_excel(OUT / "sap_gl_export.xlsx", index=False)
print(f"Datos de ejemplo en {OUT}")


# ----------------------------------------------------------------- PDFs de ejemplo
def make_pdfs():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    # 1) Balance de comprobación con cuadrícula, repartido en 2 páginas (encabezado repetido)
    tb_df = pd.read_csv(OUT / "trial_balance_2026_11.csv", dtype=str)
    rows = [list(tb_df.columns)] + [[r[0], r[1], f"{float(r[2]):,.2f}", f"{float(r[3]):,.2f}"] for r in tb_df.values]
    doc = SimpleDocTemplate(str(OUT / "trial_balance_2026_11.pdf"), pagesize=letter)
    style = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("ALIGN", (2, 0), (-1, -1), "RIGHT")])
    ss = getSampleStyleSheet()
    half = 15
    story = [Paragraph("Example Development LLC", ss["Title"]), Paragraph("Trial Balance as of November 30, 2026", ss["Normal"]),
             Spacer(1, 12), Table(rows[: half + 1], style=style)]
    from reportlab.platypus import PageBreak
    story += [PageBreak(), Table([rows[0]] + rows[half + 1:], style=style)]
    doc.build(story)

    # 2) Estado bancario sin bordes (texto en columnas)
    c = canvas.Canvas(str(OUT / "bank_statement_2026_11.pdf"), pagesize=letter)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, 740, "First National Bank - Account Statement")
    c.setFont("Helvetica", 10)
    c.drawString(50, 722, "Account ****4821   Period: 11/01/2026 - 11/30/2026")
    y = 690
    cols = [50, 140, 250, 470]
    c.setFont("Helvetica-Bold", 10)
    for x, h in zip(cols, ["Date", "Reference", "Description", "Amount"]):
        c.drawString(x, y, h)
    c.setFont("Helvetica", 10)
    for d, ref, desc, amt in bank:
        y -= 18
        c.drawString(cols[0], y, pd.Timestamp(d).strftime("%m/%d/%Y"))
        if ref:
            c.drawString(cols[1], y, ref)
        c.drawString(cols[2], y, desc)
        txt = f"{abs(amt):,.2f}" if amt >= 0 else f"({abs(amt):,.2f})"
        c.drawRightString(540, y, txt)
    c.save()

    # 3) Mayor tipo QuickBooks Desktop: cuentas como filas de sección, sin bordes
    c = canvas.Canvas(str(OUT / "quickbooks_desktop_gl.pdf"), pagesize=letter)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, 750, "Example Development LLC - General Ledger - As of November 30, 2026")
    xs = {"Type": 60, "Date": 110, "Num": 175, "Name": 215, "Memo": 310, "Debit": 470, "Credit": 540}
    y = 720
    c.setFont("Helvetica-Bold", 9)
    for h, x in xs.items():
        (c.drawRightString if h in ("Debit", "Credit") else c.drawString)(x, y, h)
    c.setFont("Helvetica", 9)
    lines = [("6100 · Office Rent", None), (None, ("Bill", "11/01/2026", "R-11", "Landlord LLC", "November rent", "12,000.00", "")),
             ("Total 6100 · Office Rent", ("", "", "", "", "", "12,000.00", "0.00")),
             ("6400 · Utilities", None), (None, ("Bill", "11/05/2026", "U-77", "City Utilities", "Water & power", "14,300.00", "")),
             (None, ("Credit", "11/20/2026", "U-78", "City Utilities", "Refund", "", "500.00")),
             ("Total 6400 · Utilities", ("", "", "", "", "", "14,300.00", "500.00"))]
    for label, vals in lines:
        y -= 15
        if label:
            c.drawString(20, y, label)
        if vals:
            for (h, x), v in zip(xs.items(), vals):
                if v:
                    (c.drawRightString if h in ("Debit", "Credit") else c.drawString)(x, y, v)
    c.save()

    # 4) PDF "escaneado": solo una imagen, sin texto
    from reportlab.lib.utils import ImageReader
    from PIL import Image
    img = Image.new("RGB", (400, 200), "white")
    c = canvas.Canvas(str(OUT / "scanned_example.pdf"), pagesize=letter)
    c.drawImage(ImageReader(img), 50, 500, 400, 200)
    c.save()


make_pdfs()
print("PDFs de ejemplo creados")
