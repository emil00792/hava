"""CRF Excel parser (CRMain + CRLinesInfo sheets).

Cell addresses come from config, but line tables are located by their header
captions and column keywords so rows may shift without breaking parsing.
In case of Excel/PDF discrepancies the signed PDF wins (MVP: PDF/OCR module
is a later phase, so the parser reports pdf_available=False).
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from openpyxl import load_workbook

from .textutil import parse_amount, parse_date


@dataclass
class LineItem:
    item: str = ""
    description: str = ""
    quantity: float | None = None
    unit: str = ""
    material_cc: str = ""
    labour_cc: str = ""
    transport_cc: str = ""
    common_cc: str = ""
    total: float | None = None


@dataclass
class CRFData:
    crf_number: str = ""
    crf_date: dt.datetime | None = None
    crf_date_raw: str = ""
    work_type: str = ""
    contract_type: str = ""
    project: str = ""
    package: str = ""
    project_code: str = ""
    subcontractor: str = ""
    bank_details: str = ""
    description: str = ""
    start_date: dt.datetime | None = None
    start_date_raw: str = ""
    end_date: dt.datetime | None = None
    end_date_raw: str = ""
    budget_total: float | None = None
    proposed_total: float | None = None
    cost_code: str = ""
    work_scope: str = ""
    currency: str = ""
    payment_terms: str = ""
    retention: str = ""
    warranties: str = ""
    advance: str = ""
    provisions: list[str] = field(default_factory=list)
    signatories: dict[str, str] = field(default_factory=dict)
    proposal_lines: list[LineItem] = field(default_factory=list)
    budget_lines: list[LineItem] = field(default_factory=list)
    pdf_available: bool = False
    parse_warnings: list[str] = field(default_factory=list)


class CRFParser:
    def __init__(self, config: dict):
        self.cfg = config["crf"]

    def parse(self, path: str) -> CRFData:
        wb = load_workbook(path, data_only=True)
        data = CRFData()
        if "CRMain" in wb.sheetnames:
            self._parse_crmain(wb["CRMain"], data)
        if "CRLinesInfo" in wb.sheetnames:
            self._parse_crlines(wb["CRLinesInfo"], data)
        else:
            data.parse_warnings.append("CRLinesInfo sheet is missing")
        return data

    def _get(self, ws, addr):
        return ws[addr].value

    def _date(self, ws, addr, data: CRFData, label: str):
        raw = self._get(ws, addr)
        parsed, was_text = parse_date(raw)
        if parsed is None and raw not in (None, ""):
            data.parse_warnings.append(f"{label}: unparseable date {raw!r}")
        return parsed, "" if raw is None else str(raw)

    def _parse_crmain(self, ws, data: CRFData):
        c = self.cfg["crmain_cells"]
        data.crf_number = str(self._get(ws, c["crf_number"]) or "").strip()
        data.crf_date, data.crf_date_raw = self._date(ws, c["crf_date"], data, "CRF date")
        data.work_type = str(self._get(ws, c["work_type_note1"]) or "").strip()
        wt2 = str(self._get(ws, c["work_type_note2"]) or "").strip()
        if wt2:
            data.work_type = (data.work_type + " " + wt2).strip()
        data.contract_type = str(self._get(ws, c["contract_type"]) or "").strip()
        data.project = str(self._get(ws, c["project"]) or "").strip()
        data.package = str(self._get(ws, c["package"]) or "").strip()
        data.project_code = str(self._get(ws, c["project_code"]) or "").strip()
        data.subcontractor = str(self._get(ws, c["subcontractor"]) or "").strip()
        bank = str(self._get(ws, c["bank_details"]) or "").strip()
        data.bank_details = bank
        data.description = str(self._get(ws, c["description"]) or "").strip()
        data.start_date, data.start_date_raw = self._date(ws, c["start_date"], data, "Start date")
        data.end_date, data.end_date_raw = self._date(ws, c["end_date"], data, "End date")

        row_b = int(c["budget_row"])
        row_p = int(c["proposed_row"])
        data.budget_total = parse_amount(self._find_row_amount(ws, row_b))
        data.proposed_total = parse_amount(self._find_row_amount(ws, row_p))

        data.cost_code = str(self._get(ws, c["cost_code"]) or "").strip()
        data.work_scope = str(self._get(ws, c["work_scope"]) or "").strip()
        data.currency = str(self._get(ws, c["currency"]) or "").strip()

        for row in range(int(c["provisions_first_row"]), int(c["provisions_last_row"]) + 1):
            for col in "BCDEFG":
                v = ws[f"{col}{row}"].value
                if v is not None and str(v).strip():
                    data.provisions.append(str(v).strip())

        data.payment_terms = self._scan_label(ws, "Payment")
        data.retention = self._scan_label(ws, "Retention")
        data.warranties = self._scan_label(ws, "Warranty")
        data.advance = self._scan_label(ws, "Advance")

        sig_row = int(c["signatories_row"])
        names: list[str] = []
        for row in range(max(1, sig_row - 3), sig_row + 4):
            for col in "ABCDEFGHIJKLMN":
                v = ws[f"{col}{row}"].value
                if v is None:
                    continue
                s = str(v).strip()
                if any(role.lower() in s.lower() for role in KNOWN_ROLES) and s not in names:
                    names.append(s)
        for name in names:
            marked = self._signature_mark_near(ws, name, sig_row)
            data.signatories[name] = marked

    def _find_row_amount(self, ws, row: int):
        best = None
        for col in "BCDEFGHIJKLMN":
            v = ws[f"{col}{row}"].value
            amt = parse_amount(v)
            if amt is not None and (best is None or amt > best):
                best = amt
        return best

    def _scan_label(self, ws, keyword: str) -> str:
        for row in ws.iter_rows(min_row=40, max_row=58):
            for cell in row:
                if cell.value and keyword.lower() in str(cell.value).lower():
                    row_vals = [
                        ws.cell(row=cell.row, column=col).value
                        for col in range(cell.column + 1, cell.column + 6)
                    ]
                    tail = " ".join(str(v).strip() for v in row_vals if v is not None)
                    return tail or str(cell.value).strip()
        return ""

    def _signature_mark_near(self, ws, name: str, sig_row: int) -> str:
        for col in "ABCDEFGHIJKLMN":
            v = ws[f"{col}{sig_row}"].value
            if v is not None and name.lower() in str(v).lower():
                mark = ws[f"{col}{sig_row + 1}"].value or ws[f"{col}{sig_row - 1}"].value
                return str(mark).strip() if mark else ""
        return ""

    def _parse_crlines(self, ws, data: CRFData):
        cols = self.cfg["crlines"]["columns"]
        tables = self._locate_tables(ws, self.cfg["crlines"])
        data.proposal_lines = self._read_table(ws, tables.get("proposal"), cols)
        data.budget_lines = self._read_table(ws, tables.get("budget"), cols)
        if tables.get("proposal") is None:
            data.parse_warnings.append("Subcontractor's Proposal table not found in CRLinesInfo")
        if tables.get("budget") is None:
            data.parse_warnings.append("BOQ Rates (Budget) table not found in CRLinesInfo")

    def _locate_tables(self, ws, cfg) -> dict:
        found = {}
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                text = str(cell.value)
                if "proposal" not in found and cfg["proposal_header"].lower() in text.lower() \
                        and "table" not in text.lower():
                    found["proposal"] = (cell.row, cell.column)
                elif "budget" not in found and cfg["budget_header"].lower() in text.lower():
                    found["budget"] = (cell.row, cell.column)
        return found

    def _read_table(self, ws, anchor, cols: dict) -> list[LineItem]:
        if anchor is None:
            return []
        start_row, start_col = anchor
        header_row, header_map = self._find_header(ws, start_row, cols)
        if header_row is None:
            return []
        lines: list[LineItem] = []
        empty = 0
        for row in range(header_row + 1, ws.max_row + 1):
            vals = {key: ws.cell(row=row, column=col_idx).value
                    for key, col_idx in header_map.items()}
            if all(v in (None, "") for v in vals.values()):
                empty += 1
                if empty >= 3 or lines:
                    break
                continue
            empty = 0
            line = LineItem(
                item="" if vals.get("item") is None else str(vals.get("item")).strip(),
                description="" if vals.get("description") is None else str(vals.get("description")).strip(),
                quantity=parse_amount(vals.get("quantity")),
                unit="" if vals.get("unit") is None else str(vals.get("unit")).strip(),
                material_cc="" if vals.get("material_cc") is None else str(vals.get("material_cc")).strip(),
                labour_cc="" if vals.get("labour_cc") is None else str(vals.get("labour_cc")).strip(),
                transport_cc="" if vals.get("transport_cc") is None else str(vals.get("transport_cc")).strip(),
                common_cc="" if vals.get("common_cc") is None else str(vals.get("common_cc")).strip(),
                total=parse_amount(vals.get("total")),
            )
            if line.description or line.total is not None:
                lines.append(line)
        return lines

    def _find_header(self, ws, start_row: int, cols: dict):
        for row in range(start_row, min(start_row + 25, ws.max_row + 1)):
            header_map = {}
            for col in range(1, ws.max_column + 1):
                v = ws.cell(row=row, column=col).value
                if v is None:
                    continue
                text = str(v).strip().lower()
                for key, aliases in cols.items():
                    if key in header_map:
                        continue
                    if any(a.lower() in text for a in aliases):
                        header_map[key] = col
            if {"description", "total"} <= set(header_map):
                return row, header_map
        return None, None


KNOWN_ROLES = [
    "Requestor", "Tələb edən", "Project Manager", "PM",
    "Contract Manager", "Head of Local Projects",
    "Commercial Manager", "CEO",
]
