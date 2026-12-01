"""Generate sample Subcontracts Register and sample CRFs (CR-2611-02661 example
from the TT, plus a clean CRF for the registration demo).

Run:  python scripts/make_samples.py
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data"

D = dt.datetime


def make_register(path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "NWC"

    headers = {
        "B": "No.", "C": "Contract Number", "D": "Project", "E": "Project Analysis Code",
        "F": "Type", "G": "Title", "H": "Title-Description", "I": "Type of Agreement",
        "J": "Subcontractor", "K": "Start Date", "L": "End Date", "M": "Contract Amount",
        "N": "Contract Language", "O": "Contract Currency", "P": "Advance Payment",
        "Q": "Status",
    }
    hr = 3
    for letter, name in headers.items():
        ws[f"{letter}{hr}"] = name

    abbrev_lookup = f"'Project Drop list'!$A:$C"
    rows = [
        # No, Contract Number, Type, Title-Description, TypeOfAgreement, Subcontractor,
        # Start, End, Amount, Currency, Advance, Status
        (3226, "26-NWC-XTM-3226", "Main", "Təmizlik işləri", "Service",
         "ƏSTİE MMC", D(2026, 8, 3), D(2026, 12, 31), 60000, "AZN", 0, ""),
        (3290, "26-NWC-MSG-3290", "Main", "Təmizlik işləri", "Service",
         "ESTIE MMC", D(2026, 11, 20), D(2026, 11, 23), 21450, "AZN", 0, ""),
        (3293, "26-NWC-PTM-3293", "Main", "Təmizlik işləri", "Supply & Install",
         "ƏSTİE MMC", D(2026, 11, 20), D(2026, 11, 23), 1560, "AZN", 0, ""),
        (3298, "26-NWC-XTM-3298", "Main", "İzolyasiya işləri", "Supply & Install",
         "TERMOSERVIS MMC", D(2026, 12, 30), D(2026, 9, 25), 8400, "AZN", 0, ""),
        (3300, "26-NWC-GEN-3300", "Main", "Boyakar işləri", "Service",
         "BOYA STANDARD MMC", "11/18/206", D(2026, 10, 30), 4200, "AZN", 0, ""),
        (3302, "26-NWC-DBQ-3302", "Main", "Təmizlik işləri", "Service",
         "ESTIE MMC", D(2026, 11, 20), D(2026, 11, 23), 21450, "AZN", 0, ""),
    ]
    row = hr + 1
    for no, cn, typ, descr, toa, sub, start, end, amount, cur, adv, status in rows:
        ws[f"B{row}"] = no
        ws[f"C{row}"] = cn
        ws[f"D{row}"] = (f'=IFERROR(VLOOKUP(TRIM(MID(SUBSTITUTE($C{row},"-",'
                         f'REPT(" ",100)),201,100)),{abbrev_lookup},3,0),"")')
        ws[f"E{row}"] = (f'=IFERROR(VLOOKUP(TRIM(MID(SUBSTITUTE($C{row},"-",'
                         f'REPT(" ",100)),201,100)),{abbrev_lookup},2,0),"")')
        ws[f"F{row}"] = typ
        ws[f"G{row}"] = ""
        ws[f"H{row}"] = descr
        ws[f"I{row}"] = toa
        ws[f"J{row}"] = sub
        ws[f"K{row}"] = start
        ws[f"L{row}"] = end
        ws[f"M{row}"] = amount
        ws[f"N{row}"] = "AZE"
        ws[f"O{row}"] = cur
        ws[f"P{row}"] = adv
        ws[f"Q{row}"] = status
        row += 1

    for _ in range(12):  # pre-filled D/E formula rows ahead of the last record
        ws[f"D{row}"] = (f'=IFERROR(VLOOKUP(TRIM(MID(SUBSTITUTE($C{row},"-",'
                         f'REPT(" ",100)),201,100)),{abbrev_lookup},3,0),"")')
        ws[f"E{row}"] = (f'=IFERROR(VLOOKUP(TRIM(MID(SUBSTITUTE($C{row},"-",'
                         f'REPT(" ",100)),201,100)),{abbrev_lookup},2,0),"")')
        row += 1
    last = row - 1

    table = Table(displayName="Table1", ref=f"B{hr}:Q{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)
    ws.column_dimensions["H"].width = 30
    ws.column_dimensions["J"].width = 24

    pdl = wb.create_sheet("Project Drop list")
    pdl["A1"], pdl["B1"], pdl["C1"] = "Abbreviation", "Project Analysis Code", "Project"
    pdl_rows = [
        ("XTM", "350.2.1", "Xətai Terminal"),
        ("PTM", "353.1.1", "Prefabrik Tabor Məntəqəsi"),
        ("MSG", "336.2.4", "Magistral Səngər Qrupu"),
        ("DBQ", "336.2.5", "Dubəndi Qaz Xətti"),
        ("GEN", "336.1.1", "Genişmiş Ərazinin Təmiri"),
        ("DTG", "336.1.1", "Depo Təmiri Qrupu"),
        ("QTG", "336.1.1", "Quraşdırma Təmiri Qrupu"),
    ]
    for i, r in enumerate(pdl_rows, start=2):
        for j, v in enumerate(r, start=1):
            pdl.cell(row=i, column=j, value=v)

    wb.save(path)
    print(f"written: {path}")


def _boq_block(ws, start_row):
    """Two tables with identical structure: proposal caption + header + line."""
    headers = ["Item", "Description", "Quantity", "Unit", "Material CC", "Labour CC",
               "Transport CC", "Common CC", "Rate", "Total"]
    return headers


def make_crf(path: Path, crf_number: str, subcontractor: str, project: str,
             project_code: str, package: str, description: str, work_type: str,
             contract_type: str, start, end, scope: str, amount, currency="AZN",
             bank_details: str = "", cc: str = "01.01.00.00.00",
             signed_roles=("Requestor", "Project Manager")):
    wb = Workbook()
    ws = wb.active
    ws.title = "CRMain"
    ws["B3"] = crf_number
    ws["F10"] = work_type
    ws["J10"] = start
    ws["J12"] = contract_type
    ws["C15"] = project
    ws["G15"] = package
    ws["M15"] = project_code
    ws["C17"] = subcontractor
    if bank_details:
        ws["C20"] = bank_details
    ws["C25"] = description
    ws["C29"] = start
    ws["C31"] = end
    ws["A34"] = "Budget (BOQ Rates)"
    ws["C34"] = amount
    ws["A36"] = "Proposed Value"
    ws["C36"] = amount
    ws["B40"] = cc
    ws["G40"] = scope
    ws["B54"] = currency
    ws["A44"], ws["D44"] = "Payment terms", "SR/SO/AKT"
    ws["A45"], ws["D45"] = "Retention", "0%"
    ws["A46"], ws["D46"] = "Warranty", "12 ay"
    ws["A47"], ws["D47"] = "Advance payment", "yoxdur"
    for i, prov in enumerate(
            ["Transport — contractor", "Crane — contractor", "Tools — contractor",
             "Catering — contractor", "Fuel — contractor", "PPE (FMV) — contractor",
             "Accommodation — contractor", "Migration — contractor"], start=56):
        ws[f"B{i}"] = prov
    roles = ["Requestor", "Project Manager", "Contract Manager",
             "Head of Local Projects", "Commercial Manager", "CEO"]
    for col, role in zip("ABCDEF", roles):
        ws[f"{col}92"] = f"{role}"
    signed = set(signed_roles)
    for col, role in zip("ABCDEF", roles):
        if role in signed:
            ws[f"{col}93"] = "imzalı 20.11.2026"

    lines = wb.create_sheet("CRLinesInfo")
    lines["A1"] = "Subcontractor's Proposal"
    headers = ["Item", "Description", "Quantity", "Unit", "Material CC", "Labour CC",
               "Transport CC", "Common CC", "Rate", "Total"]
    for j, h in enumerate(headers, start=1):
        lines.cell(row=2, column=j, value=h)
    lines.cell(row=3, column=1, value=1)
    lines.cell(row=3, column=2, value="Temizlik iscileri")
    lines.cell(row=3, column=3, value=24)
    lines.cell(row=3, column=4, value="SET")
    lines.cell(row=3, column=8, value=cc)
    lines.cell(row=3, column=9, value=65)
    lines.cell(row=3, column=10, value=amount)

    lines["A6"] = "BOQ Rates (Budget)"
    for j, h in enumerate(headers, start=1):
        lines.cell(row=7, column=j, value=h)
    lines.cell(row=8, column=1, value=1)
    lines.cell(row=8, column=2, value="Temizlik iscileri")
    lines.cell(row=8, column=3, value=24)
    lines.cell(row=8, column=4, value="SET")
    lines.cell(row=8, column=8, value=cc)
    lines.cell(row=8, column=9, value=65)
    lines.cell(row=8, column=10, value=amount)

    wb.save(path)
    print(f"written: {path}")


def main():
    SAMPLE.mkdir(exist_ok=True)
    make_register(SAMPLE / "Subcontracts_Register.xlsx")
    make_crf(
        SAMPLE / "CRF_CR-2611-02661.xlsx",
        crf_number="CR-2611-02661",
        subcontractor="ESTIE MMC",
        project="Prefabrik Tabor Məntəqəsi",
        project_code="353.1.1",
        package="PTM-CLN-01",
        description="Təmizlik işləri",
        work_type="Supply & Install",
        contract_type="Lump Sum",
        start=D(2026, 11, 20), end=D(2026, 11, 20),
        scope="24 nefer 65 AZN 2 gun",
        amount=1560,
        signed_roles=("Requestor", "Project Manager", "Head of Local Projects"),
    )
    make_crf(
        SAMPLE / "CRF_CR-2612-02662.xlsx",
        crf_number="CR-2612-02662",
        subcontractor="TERMOSERVIS MMC",
        project="Xətai Terminal",
        project_code="350.2.1",
        package="XTM-INS-02",
        description="İzolyasiya işləri (mərhələ 2)",
        work_type="Supply & Install",
        contract_type="Unit Rate",
        start=D(2026, 12, 1), end=D(2027, 3, 15),
        scope="120 m² izolyasiya",
        amount=9600,
        bank_details="VÖEN 2003558877, Azərbank, SWIFT: AZERAZ2X, AZ29AZER0000000123456789",
        cc="02.02.00.00.00",
        signed_roles=("Requestor", "Project Manager", "Contract Manager",
                      "Head of Local Projects"),
    )


if __name__ == "__main__":
    main()
