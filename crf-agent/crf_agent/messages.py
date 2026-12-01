"""Standard agent messages: summary (step 2, TT 6.1) and contract card (step 4, TT 6.2)."""
from __future__ import annotations

import datetime as dt

from .checks import CheckResult
from .crf_parser import CRFData
from .register import RegisterRow, WriteResult
from .textutil import fmt_amount, fmt_date


def _group(results: list[CheckResult], status: str) -> list[CheckResult]:
    return [r for r in results if r.status == status]


def render_summary(crf: CRFData, results: list[CheckResult], verdict: str,
                   abbrev: str) -> str:
    lines = [
        f"CRF {crf.crf_number} · tarix {fmt_date(crf.crf_date)}",
        f"Layihə: {crf.project or '—'} ({crf.project_code} · {abbrev or '?'})",
        f"Podratçı: {crf.subcontractor or '—'}",
        f"Predmet: {crf.description or '—'} · {crf.contract_type or '—'} · "
        f"{fmt_amount(crf.proposed_total, crf.currency)}",
        f"Müddətlər: {fmt_date(crf.start_date)} – {fmt_date(crf.end_date)}",
    ]
    if verdict == "STOP":
        lines.append("YEKUN: STOP")
    elif verdict == "ATTENTION":
        lines.append("YEKUN: DİQQƏT")
    else:
        lines.append("YEKUN: OK")
    lines.append("")

    stops = _group(results, "STOP")
    if stops:
        lines.append("STOP")
        for r in stops:
            lines.append(f"- {r.code} {r.title}: {r.detail}")
        lines.append("")

    warnings = _group(results, "ATTENTION")
    if warnings:
        lines.append("DİQQƏT")
        for r in warnings:
            lines.append(f"- {r.code} {r.title}: {r.detail}")
        lines.append("")

    oks = _group(results, "OK")
    if oks:
        lines.append("OK: " + " · ".join(f"{r.code} {r.title.split()[0].lower()}" for r in oks))
    not_checked = _group(results, "NOT_CHECKED")
    if not_checked:
        lines.append("YOXLANILMAYIB (məlumat yoxdur): "
                     + " · ".join(f"{r.code} {r.title.split()[0].lower()}" for r in not_checked))
    lines.append("")
    lines.append("Davam edilsin? Bəli / Xeyr / Dəyişdir")
    return "\n".join(lines)


def render_card(crf: CRFData, write: WriteResult, contract_type: str,
                subcontractor_info: dict, boq_lines: list) -> str:
    lines = [
        f"Müqavilə qeydiyyata alındı: {write.contract_number} · {contract_type} · "
        f"NWC vərəqinin {write.row_num}-cü sətri",
        f"Podratçı:    {crf.subcontractor}",
        f"VÖEN:        {subcontractor_info.get('voen', '<sorğu kitabçasından>')}",
        f"Direktor:    {subcontractor_info.get('director', '<Soyadı Adı Atasızın adı>')}",
        f"Bank:        {subcontractor_info.get('bank', '<bank, kod, SWIFT>')}",
        f"IBAN:        {subcontractor_info.get('iban', '<IBAN>')}",
        f"Layihə:      {crf.project} ({crf.project_code})",
        f"Predmet:     {crf.description} · {crf.work_type or 'Service'} · {crf.contract_type or 'Lump Sum'}",
        f"Məbləğ:      {fmt_amount(crf.proposed_total, crf.currency)} · "
        f"avans: {crf.advance or 'yoxdur'} · tutulma: {crf.retention or '0 %'}",
        f"Ödəniş:      {crf.payment_terms or '—'}",
        f"Müddətlər:   başlama {fmt_date(crf.start_date)} · bitmə {fmt_date(crf.end_date)}",
        "",
        "BOQ",
        "№ | Təsvir | Miqdar | Vahid | Qiymət | Məbləğ | Xərc kodu",
    ]
    total = 0.0
    for l in boq_lines:
        total += l.total or 0.0
        cc = l.common_cc or l.material_cc or l.labour_cc or ""
        lines.append(
            f"{l.item} | {l.description} | {l.quantity if l.quantity is not None else '—'} | "
            f"{l.unit} | — | {fmt_amount(l.total)} | {cc}"
        )
    lines.append(f"  | Cəmi | | | | {fmt_amount(total)} |")
    lines.append("")
    lines.append(f"Açıq iradlar: xülasəyə bax")
    lines.append(f"Reyestrin ehtiyat nüsxəsi: {write.backup_path}")
    if not write.de_check_ok:
        lines.append("XƏBƏRDARLIQ: yazıdan sonra D/E düsturları layihə adı/kodu qaytarmadı")
    return "\n".join(lines)


def render_rejection_draft(crf: CRFData, results: list[CheckResult]) -> str:
    """Draft email to the CRF initiator after 'No' / 'Change' — never sent automatically."""
    issues = [f"- {r.code} {r.title}: {r.detail}"
              for r in results if r.status in ("STOP", "ATTENTION")]
    return "\n".join([
        f"Mövzu: CRF {crf.crf_number} — təsdiqə qaytarıldı",
        "",
        f"Salam,",
        "",
        f"CRF {crf.crf_number} ({crf.subcontractor}) yoxlama zamanı aşağıdakı iradlar aşkarlandı:",
        "",
        *issues,
        "",
        f"Zəhmət olmasa, qeyd olunan məsələləri aradan qaldıraraq CRF-i yenidən göndərin.",
        "",
        f"— Müqavilələr şöbəsi (CRF agenti tərəfindən qaralama, avtomatik göndərilmir)",
    ])
