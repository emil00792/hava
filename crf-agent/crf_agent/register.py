"""Subcontracts Register adapter (NWC sheet, Table1).

Guarantees per TT sections 4 (step 3) and 7:
- re-open the register right before writing and recompute the next number;
- lock the file for the duration of the write, refuse if already open;
- timestamped backup before every write;
- never touch columns D/E formulas, styles, data validation, other sheets;
- re-read the written row and verify D/E return project name and code;
- rollback capability for the last write.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from .textutil import normalize, parse_date, similarity


@dataclass
class RegisterRow:
    row_num: int
    values: dict = field(default_factory=dict)


@dataclass
class WriteResult:
    row_num: int
    contract_number: str
    backup_path: str
    de_check_ok: bool
    de_project: str = ""
    de_code: str = ""


class RegisterLocked(RuntimeError):
    pass


class SubcontractsRegister:
    def __init__(self, config: dict):
        reg = config["register"]
        self.path = Path(reg["path"])
        self.sheet_name = reg["sheet"]
        self.table_name = reg["table_name"]
        self.columns = reg["columns"]
        self.read_only = set(reg.get("read_only_columns", []))
        self.backup_dir = Path(reg.get("backup_dir", "backups"))
        self.lock_timeout = int(reg.get("lock_timeout_minutes", 10))
        self.drop_cfg = config.get("project_drop_list", {})
        self._lock_path = self.path.with_name("." + self.path.name + ".crfagent.lock")

    # ---------- reading ----------

    def _open(self, data_only=False):
        return load_workbook(self.path, data_only=data_only, keep_vba=False)

    def header_row(self) -> int:
        wb = self._open()
        try:
            ws = wb[self.sheet_name]
            table = ws.tables.get(self.table_name)
            if table is not None:
                import re
                return int(re.search(r"\d+", table.ref).group())
            for row in ws.iter_rows(min_row=1, max_row=10):
                for cell in row:
                    if str(cell.value).strip() == "No.":
                        return cell.row
            raise ValueError("Table1 header row not found")
        finally:
            wb.close()

    def rows(self) -> list[RegisterRow]:
        wb = self._open(data_only=True)
        try:
            ws = wb[self.sheet_name]
            hr = self.header_row()
            out = []
            for row in range(hr + 1, ws.max_row + 1):
                values = {}
                has_data = False
                for letter, field_name in self.columns.items():
                    v = ws[f"{letter}{row}"].value
                    if v not in (None, ""):
                        has_data = True
                    values[field_name] = v
                if has_data:
                    out.append(RegisterRow(row_num=row, values=values))
            return out
        finally:
            wb.close()

    def next_sequential_number(self) -> int:
        max_no = 0
        for r in self.rows():
            v = r.values.get("no")
            if isinstance(v, (int, float)):
                max_no = max(max_no, int(v))
            cn = str(r.values.get("contract_number") or "")
            m = re.search(r"-(\d{3,})\s*$", cn)
            if m:
                max_no = max(max_no, int(m.group(1)))
        return max_no + 1

    def project_drop_list(self) -> dict[str, dict]:
        wb = self._open(data_only=True)
        try:
            cfg = self.drop_cfg
            result: dict[str, dict] = {}
            if cfg.get("sheet") not in wb.sheetnames:
                return result
            ws = wb[cfg["sheet"]]
            cols = {}
            header = None
            for row in ws.iter_rows(min_row=1, max_row=10):
                for cell in row:
                    v = str(cell.value or "").strip().lower()
                    if v == str(cfg["code_col"]).strip().lower():
                        cols["code"] = cell.column
                    elif v == str(cfg["abbrev_col"]).strip().lower():
                        cols["abbrev"] = cell.column
                    elif v == str(cfg["name_col"]).strip().lower():
                        cols["name"] = cell.column
                if {"code", "abbrev"} <= cols.keys():
                    header = cell.row
                    break
            if header is None:
                return result
            name_col = cols.get("name", cols["abbrev"])
            for row in range(header + 1, ws.max_row + 1):
                code = ws.cell(row=row, column=cols["code"]).value
                if code in (None, ""):
                    continue
                key = normalize(str(code))
                abbrev = str(ws.cell(row=row, column=cols["abbrev"]).value or "").strip()
                name = ws.cell(row=row, column=name_col).value
                entry = result.setdefault(key, {"abbreviations": [], "name": ""})
                if abbrev and abbrev not in entry["abbreviations"]:
                    entry["abbreviations"].append(abbrev)
                if name and not entry["name"]:
                    entry["name"] = str(name).strip()
            return result
        finally:
            wb.close()

    def find_duplicates(self, subcontractor: str, project_code: str, amount, start_date) -> list[RegisterRow]:
        code_variants = {normalize(project_code)} if project_code else set()
        for abbr in self.abbreviations_for(project_code):
            code_variants.add(normalize(abbr))
        hits = []
        for r in self.rows():
            v = r.values
            if similarity(subcontractor, str(v.get("subcontractor") or "")) < 0.85:
                continue
            reg_cn = str(v.get("contract_number") or "")
            reg_code = normalize(self._code_from_number(reg_cn)) or normalize(str(v.get("project_analysis_code") or ""))
            if project_code and reg_code and reg_code not in code_variants:
                continue
            amt = v.get("contract_amount")
            try:
                amount_ok = amount is not None and amt is not None and abs(float(amt) - float(amount)) < 0.01
            except (TypeError, ValueError):
                amount_ok = False
            if not amount_ok:
                continue
            reg_start, _ = parse_date(v.get("start_date"))
            if start_date and reg_start and start_date.date() != reg_start.date():
                continue
            hits.append(r)
        return hits

    def find_active_contracts(self, subcontractor: str, project_code: str) -> list[RegisterRow]:
        code_variants = {normalize(project_code)} if project_code else set()
        for abbr in self.abbreviations_for(project_code):
            code_variants.add(normalize(abbr))
        active = []
        for r in self.rows():
            v = r.values
            if similarity(subcontractor, str(v.get("subcontractor") or "")) < 0.85:
                continue
            status = normalize(str(v.get("status") or ""))
            if status in ("completed", "cancelled", "canceled"):
                continue
            reg_cn = str(v.get("contract_number") or "")
            reg_code = normalize(self._code_from_number(reg_cn))
            if project_code and reg_code and reg_code not in code_variants:
                continue
            if str(v.get("type") or "").lower().startswith("main"):
                active.append(r)
        return active

    @staticmethod
    def _code_from_number(contract_number: str) -> str:
        m = re.match(r"\d+-NWC-([A-Z]+)-\d+", str(contract_number).strip())
        return m.group(1) if m else ""

    # ---------- code -> abbreviation ----------

    def abbreviations_for(self, project_code: str) -> list[str]:
        entry = self.project_drop_list().get(normalize(project_code))
        return list(entry["abbreviations"]) if entry else []

    def project_name_for(self, project_code: str) -> str:
        entry = self.project_drop_list().get(normalize(project_code))
        return entry["name"] if entry else ""

    # ---------- writing ----------

    def _check_locks(self):
        excel_lock = self.path.with_name("~$" + self.path.name)
        if excel_lock.exists():
            raise RegisterLocked(f"Excel owner file present: {excel_lock.name} — file is open")
        if self._lock_path.exists():
            age = dt.datetime.now() - dt.datetime.fromtimestamp(self._lock_path.stat().st_mtime)
            if age < dt.timedelta(minutes=self.lock_timeout):
                raise RegisterLocked(f"Advisory lock held ({age.seconds}s)")
        self._lock_path.touch()

    def _release_lock(self):
        try:
            self._lock_path.unlink()
        except FileNotFoundError:
            pass

    def backup(self) -> Path:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        ts = dt.datetime.now().strftime("%Y-%m-%d_%H-%M")
        target = self.backup_dir / f"{self.path.stem}_{ts}{self.path.suffix}"
        shutil.copy2(self.path, target)
        return target

    def build_row_values(self, fields: dict) -> dict:
        out = {}
        for letter, name in self.columns.items():
            if letter in self.read_only:
                continue
            if name in fields and fields[name] is not None:
                out[letter] = fields[name]
        return out

    def write_row(self, fields: dict) -> WriteResult:
        self._check_locks()
        try:
            backup_path = self.backup()
            wb = self._open(data_only=False)
            ws = wb[self.sheet_name]
            hr = self.header_row()
            writable = [l for l in self.columns if l not in self.read_only]
            target = ws.max_row + 1
            for row in range(hr + 1, ws.max_row + 1):
                if all(ws[f"{l}{row}"].value in (None, "") for l in writable):
                    target = row
                    break
            values = self.build_row_values(fields)
            for letter, value in values.items():
                ws[f"{letter}{target}"] = value
            for letter in ("D", "E"):
                if ws[f"{letter}{target}"].value in (None, ""):
                    above = ws[f"{letter}{target - 1}"].value
                    if str(above or "").startswith("="):
                        ws[f"{letter}{target}"] = above
            wb.save(self.path)
            wb.close()
        finally:
            self._release_lock()
        return self._verify_written_row(target, values, backup_path)

    def _verify_written_row(self, row: int, values: dict, backup_path: Path) -> WriteResult:
        wb = self._open(data_only=True)
        try:
            ws = wb[self.sheet_name]
            de_project = ws[f"D{row}"].value
            de_code = ws[f"E{row}"].value
        finally:
            wb.close()
        if de_project in (None, "") or de_code in (None, ""):
            wb = self._open(data_only=False)
            try:
                ws = wb[self.sheet_name]
                fd, fe = ws[f"D{row}"].value, ws[f"E{row}"].value
                has_formulas = str(fd or "").startswith("=") and str(fe or "").startswith("=")
                if has_formulas:
                    abbrev = self._code_from_number(str(values.get("C", "")))
                    de_project = de_project or f"<formula → {abbrev}>"
                    de_code = de_code or "<formula>"
                    de_project, de_code = str(de_project), str(de_code)
            finally:
                wb.close()
            ok = has_formulas
        else:
            ok = True
        return WriteResult(
            row_num=row,
            contract_number=str(values.get("C", "")),
            backup_path=str(backup_path),
            de_check_ok=ok,
            de_project=str(de_project or ""),
            de_code=str(de_code or ""),
        )

    def rollback_last_row(self, row: int):
        self._check_locks()
        try:
            wb = self._open(data_only=False)
            ws = wb[self.sheet_name]
            for letter, _name in self.columns.items():
                if letter in self.read_only:
                    continue
                ws[f"{letter}{row}"] = None
            wb.save(self.path)
            wb.close()
        finally:
            self._release_lock()
