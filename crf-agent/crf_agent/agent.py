"""Agent orchestrator with the human-in-the-loop confirmation gate.

Step 1 (analyze) and step 2 (summary) run freely. Step 3 (register write)
and step 4 (card) run ONLY after an explicit "yes" decision. Pending state
is persisted so confirmation can arrive in a later session.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .checks import CheckContext, CheckResult, overall, run_all
from .crf_parser import CRFData, LineItem, CRFParser
from .journal import Journal
from .messages import render_card, render_rejection_draft, render_summary
from .register import RegisterLocked, SubcontractsRegister
from .textutil import normalize


def load_config(path: str = "config.yaml") -> dict:
    import yaml
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_subcontractors(path) -> dict:
    """Source 8 (optional): normalize(name) -> record."""
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    import csv
    out = {}
    with p.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row.get("name"):
                out[normalize(row["name"])] = row
    return out


class CrfAgent:
    def __init__(self, config: dict):
        self.config = config
        self.register = SubcontractsRegister(config)
        self.parser = CRFParser(config)
        self.journal = Journal(config)
        self.pending_dir = Path(config["paths"]["pending_dir"])
        self.drafts_dir = Path(config["paths"]["drafts_dir"])
        self.pending_dir.mkdir(parents=True, exist_ok=True)
        self.drafts_dir.mkdir(parents=True, exist_ok=True)

    # ---------- Steps 1–2 ----------

    def process(self, crf_path: str) -> dict:
        crf = self.parser.parse(crf_path)
        subcontractors = load_subcontractors(self.config.get("subcontractors_file"))
        ctx = CheckContext(crf=crf, register=self.register, config=self.config,
                           subcontractors=subcontractors)
        results = run_all(ctx)
        verdict = overall(results)

        abbrs = self.register.abbreviations_for(crf.project_code)
        abbrev = abbrs[0] if len(abbrs) == 1 else (abbrs[0] if abbrs else "")

        pending_id = re.sub(r"[^\w\-]", "_", crf.crf_number or "CRF")
        pending = {
            "id": pending_id,
            "crf_path": str(crf_path),
            "crf": _crf_to_dict(crf),
            "verdict": verdict,
            "checks": [r.__dict__ for r in results],
            "abbrev": abbrev,
            "decided": False,
        }
        (self.pending_dir / f"{pending_id}.json").write_text(
            json.dumps(pending, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        self.journal.append(crf.crf_number, "analyzed", {
            "verdict": verdict,
            "checks": [{k: r.__dict__[k] for k in ("code", "status", "detail")}
                       for r in results],
        })
        summary = render_summary(crf, results, verdict, abbrev)
        return {"pending_id": pending_id, "verdict": verdict,
                "summary": summary, "checks": results}

    # ---------- Step 3–4 (confirmation gate) ----------

    def confirm(self, pending_id: str, decision: str, reason: str = "") -> dict:
        decision = decision.strip().lower()
        path = self.pending_dir / f"{pending_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"pending request {pending_id} not found")
        state = json.loads(path.read_text(encoding="utf-8"))
        crf_number = state["crf"]["crf_number"]

        if decision in ("xeyr", "no", "нет", "hayır", "change", "deyisdir", "dəyişdir"):
            crf = _crf_from_state(state["crf"])
            results = [CheckResult(**r) for r in state["checks"]]
            draft = render_rejection_draft(crf, results)
            draft_path = self.drafts_dir / f"{pending_id}_draft_letter.txt"
            draft_path.write_text(draft, encoding="utf-8")
            state["decided"] = True
            path.write_text(json.dumps(state, ensure_ascii=False, indent=2),
                            encoding="utf-8")
            self.journal.append(crf_number, "rejected", {"reason": reason})
            return {"action": "return_to_initiator", "draft_letter": str(draft_path),
                    "note": "Draft not sent — user must send it manually"}

        if decision not in ("beli", "bəli", "yes", "да", "evet"):
            raise ValueError(f"unknown decision: {decision!r} (expected Bəli / Xeyr / Dəyişdir)")

        if state.get("decided"):
            return {"action": "already_decided"}

        if state["verdict"] == "STOP" and not reason:
            return {"action": "confirmation_required",
                    "note": "STOP verdict: explicit reason is required to register"}

        crf = _crf_from_state(state["crf"])
        abbrev = state.get("abbrev", "")
        next_no = self.register.next_sequential_number()
        yy = (crf.crf_date or __import__("datetime").datetime.now()).strftime("%y")
        contract_number = f"{yy}-NWC-{abbrev}-{next_no}" if abbrev else ""

        fields = {
            "no": next_no,
            "contract_number": contract_number,
            "type": "Main",
            "title_description": crf.description,
            "type_of_agreement": crf.work_type or "Service",
            "subcontractor": crf.subcontractor,
            "start_date": crf.start_date,
            "end_date": crf.end_date,
            "contract_amount": crf.proposed_total,
            "contract_language": "AZE",
            "contract_currency": crf.currency or "AZN",
            "advance_payment": _advance_share(crf.advance),
            "status": None,
        }
        try:
            write = self.register.write_row(fields)
        except RegisterLocked as e:
            self.journal.append(crf_number, "write_refused", {"reason": str(e)})
            return {"action": "write_refused", "reason": str(e)}

        state["decided"] = True
        state["registered"] = {"row": write.row_num, "contract_number": write.contract_number}
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        self.journal.append(crf_number, "registered", {
            "row": write.row_num,
            "contract_number": write.contract_number,
            "backup": write.backup_path,
            "de_formulas_ok": write.de_check_ok,
            "decision_reason": reason,
        })

        subcontractors = load_subcontractors(self.config.get("subcontractors_file"))
        sub_info = subcontractors.get(normalize(crf.subcontractor), {})
        boq = [LineItem(**l) for l in state["crf"].get("budget_lines", [])]
        card = render_card(crf, write, "Main", sub_info, boq)
        card_path = self.drafts_dir / f"{pending_id}_contract_card.txt"
        card_path.write_text(card, encoding="utf-8")
        return {"action": "registered", "row": write.row_num,
                "contract_number": write.contract_number,
                "card": card, "card_file": str(card_path)}


def _advance_share(advance: str):
    if not advance:
        return None
    text = normalize(advance)
    if any(word in text for word in ("yox", "none", "no", "0%", "—")):
        return None
    return advance


def _crf_to_dict(crf: CRFData) -> dict:
    out = {}
    for k, v in crf.__dict__.items():
        if k in ("proposal_lines", "budget_lines"):
            out[k] = [l.__dict__ for l in v]
        elif hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


def _crf_from_state(d: dict) -> CRFData:
    import copy
    import datetime as dt
    d = copy.deepcopy(d)
    for key in ("crf_date", "start_date", "end_date"):
        if isinstance(d.get(key), str) and d[key]:
            try:
                d[key] = dt.datetime.fromisoformat(d[key])
            except ValueError:
                d[key] = None
    for key in ("proposal_lines", "budget_lines"):
        d[key] = [LineItem(**l) for l in d.get(key, [])]
    allowed = set(CRFData.__dataclass_fields__)
    return CRFData(**{k: v for k, v in d.items() if k in allowed})
