"""Deterministic checks Y1–Y13 (no LLM arithmetic).

Statuses: OK / ATTENTION / STOP / NOT_CHECKED. Sources 6 (project budget)
and 7 (price base) are not connected in the MVP, so Y6–Y9 are NOT_CHECKED.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .crf_parser import CRFData
from .register import SubcontractsRegister
from .textutil import normalize


@dataclass
class CheckResult:
    code: str
    title: str
    status: str            # OK | ATTENTION | STOP | NOT_CHECKED
    detail: str = ""


SEV_ORDER = {"OK": 0, "NOT_CHECKED": 1, "ATTENTION": 1, "STOP": 2}


def overall(results: list[CheckResult]) -> str:
    sev = max((SEV_ORDER[r.status] for r in results), default=0)
    return {0: "OK", 1: "ATTENTION", 2: "STOP"}[sev]


@dataclass
class CheckContext:
    crf: CRFData
    register: SubcontractsRegister
    config: dict
    subcontractors: dict = field(default_factory=dict)   # optional source 8


def run_all(ctx: CheckContext) -> list[CheckResult]:
    return [
        y1_duplicate(ctx),
        y2_project(ctx),
        y3_arithmetic(ctx),
        y4_scope(ctx),
        y5_dates(ctx),
        _not_checked("Y6", "Cost code vs project budget"),
        _not_checked("Y7", "Budget availability/remainder"),
        _not_checked("Y8", "Budget table in CRF vs project budget"),
        _not_checked("Y9", "Market price comparison"),
        y10_requisites(ctx),
        y11_terms(ctx),
        y12_signatures(ctx),
        y13_supplement(ctx),
    ]


def _not_checked(code: str, title: str) -> CheckResult:
    return CheckResult(code, title, "NOT_CHECKED", "data source not connected")


def y1_duplicate(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    hits = ctx.register.find_duplicates(
        crf.subcontractor, crf.project_code, crf.proposed_total, crf.start_date
    )
    if hits:
        parts = []
        for h in hits:
            v = h.values
            parts.append(
                f"{v.get('contract_number')}, {v.get('subcontractor')}, "
                f"{v.get('contract_amount')} {v.get('contract_currency') or ''} "
                f"(row {h.row_num})"
            )
        return CheckResult("Y1", "Duplicate in register", "STOP", "; ".join(parts))
    return CheckResult("Y1", "Duplicate in register", "OK", "no matches")


def y2_project(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    if not crf.project_code:
        return CheckResult("Y2", "Project and project code", "STOP", "project code is empty in CRF")
    abbrs = ctx.register.abbreviations_for(crf.project_code)
    if not abbrs:
        return CheckResult("Y2", "Project and project code", "STOP",
                           f"code {crf.project_code} not found in Project Drop list")
    if len(abbrs) > 1:
        return CheckResult("Y2", "Project and project code", "ATTENTION",
                           f"code {crf.project_code} maps to several abbreviations: "
                           f"{', '.join(abbrs)} — user must choose")
    name = ctx.register.project_name_for(crf.project_code)
    if name and crf.project and normalize(name) not in normalize(crf.project) \
            and normalize(crf.project) not in normalize(name):
        return CheckResult("Y2", "Project and project code", "ATTENTION",
                           f"CRF project {crf.project!r} vs register name {name!r}")
    return CheckResult("Y2", "Project and project code", "OK", f"{crf.project_code} → {abbrs[0]}")


def y3_arithmetic(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    problems = []
    for table_name, lines, ref in (
        ("proposal", crf.proposal_lines, crf.proposed_total),
        ("budget", crf.budget_lines, crf.budget_total),
    ):
        if not lines:
            continue
        total = sum(l.total or 0.0 for l in lines)
        if ref is not None and abs(total - ref) > 0.01:
            problems.append(f"{table_name}: sum of lines {total:.2f} ≠ total {ref:.2f}")
    if not crf.proposal_lines:
        problems.append("no proposal lines parsed")
    if crf.proposed_total is not None and crf.budget_total is not None \
            and abs(crf.proposed_total - crf.budget_total) > 0.01:
        problems.append(
            f"CRMain proposed {crf.proposed_total:.2f} ≠ budget table {crf.budget_total:.2f}"
        )
    if problems:
        return CheckResult("Y3", "Arithmetic", "STOP", "; ".join(problems))
    return CheckResult("Y3", "Arithmetic", "OK", "totals consistent")


def y4_scope(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    scope = crf.work_scope or ""
    if not scope:
        return CheckResult("Y4", "Work scope vs BOQ", "ATTENTION", "Work Scope is empty")
    numbers = re.findall(r"\d+(?:[.,]\d+)?", scope)
    if crf.proposal_lines:
        first = crf.proposal_lines[0]
        mismatch = []
        if numbers and first.quantity is not None \
                and abs(float(numbers[0].replace(",", ".")) - float(first.quantity)) > 1e-9:
            mismatch.append(f"scope says {numbers[0]}, BOQ quantity {first.quantity:g}")
        if first.unit and first.unit.lower() not in scope.lower():
            mismatch.append(f"BOQ unit {first.unit!r} not mentioned in scope")
        if mismatch:
            return CheckResult("Y4", "Work scope vs BOQ", "ATTENTION", "; ".join(mismatch))
    return CheckResult("Y4", "Work scope vs BOQ", "OK", "")


def y5_dates(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    start, end = crf.start_date, crf.end_date
    if (crf.start_date_raw and start is None) or (crf.end_date_raw and end is None):
        return CheckResult("Y5", "Dates", "ATTENTION",
                           f"unparseable dates: start={crf.start_date_raw!r}, end={crf.end_date_raw!r}")
    if start and end and end < start:
        return CheckResult("Y5", "Dates", "STOP",
                           f"end {end:%d.%m.%Y} is before start {start:%d.%m.%Y}")
    notes = []
    if start and end and start.date() == end.date():
        notes.append("start == end date")
    if start and crf.crf_date:
        max_days = ctx.config["checks"].get("start_date_max_days_before_crf", 30)
        delta = (crf.crf_date.date() - start.date()).days
        if delta > max_days:
            notes.append(f"start is {delta} days before CRF date")
    if notes:
        return CheckResult("Y5", "Dates", "ATTENTION", "; ".join(notes))
    return CheckResult("Y5", "Dates", "OK", "")


def y10_requisites(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    bank = crf.bank_details or ""
    sub = ctx.subcontractors.get(normalize(crf.subcontractor), {})
    missing = []
    if not re.search(r"\d{10}", bank) and not sub.get("voen"):
        missing.append("VÖEN")
    if not bank and not sub.get("bank"):
        missing.append("bank details")
    if missing:
        return CheckResult("Y10", "Subcontractor requisites", "ATTENTION",
                           f"missing: {', '.join(missing)}")
    return CheckResult("Y10", "Subcontractor requisites", "OK", "")


def y11_terms(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    missing = []
    if not crf.payment_terms:
        missing.append("payment terms")
    if not crf.currency:
        missing.append("currency")
    if not crf.warranties:
        missing.append("warranties")
    if missing:
        return CheckResult("Y11", "Commercial terms", "ATTENTION",
                           f"not filled: {', '.join(missing)}")
    return CheckResult("Y11", "Commercial terms", "OK",
                       f"currency {crf.currency}, advance: {crf.advance or 'none'}")


def y12_signatures(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    if not crf.signatories:
        return CheckResult("Y12", "Signatures", "ATTENTION", "no signatory blocks found")
    signed = [name for name, mark in crf.signatories.items() if mark]
    if not signed:
        return CheckResult("Y12", "Signatures", "ATTENTION", "no signatures detected")
    missing_roles = [
        role for role in ctx.config["signatories"]
        if not any(role.lower() in name.lower() and mark
                   for name, mark in crf.signatories.items())
    ]
    if missing_roles:
        return CheckResult("Y12", "Signatures", "ATTENTION",
                           f"signed: {len(signed)}/{len(crf.signatories)}; "
                           f"not signed: {', '.join(missing_roles)}")
    return CheckResult("Y12", "Signatures", "OK", f"signed: {len(signed)}")


def y13_supplement(ctx: CheckContext) -> CheckResult:
    crf = ctx.crf
    active = ctx.register.find_active_contracts(crf.subcontractor, crf.project_code)
    if active:
        refs = "; ".join(f"{h.values.get('contract_number')} (row {h.row_num})" for h in active)
        return CheckResult(
            "Y13", "New contract or supplement", "ATTENTION",
            f"active contract(s) exist: {refs} — propose supplement (App. 1A → 1B), user decides",
        )
    return CheckResult("Y13", "New contract or supplement", "OK",
                       "no active contracts for this subcontractor/project")
