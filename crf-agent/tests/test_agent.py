import json

import pytest
from openpyxl import load_workbook

from crf_agent.register import RegisterLocked, SubcontractsRegister


def _snapshot(path):
    wb = load_workbook(path, data_only=False)
    data = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value not in (None, ""):
                    data[f"{ws.title}!{cell.coordinate}"] = str(cell.value)
    wb.close()
    return data


def test_acceptance_duplicate_detected_and_no_new_row(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_dup"]))
    assert result["verdict"] == "STOP"
    y1 = next(c for c in result["checks"] if c.code == "Y1")
    assert y1.status == "STOP"
    assert "26-NWC-PTM-3293" in y1.detail
    before = _snapshot(env["register"])
    assert result["summary"].startswith("CRF CR-2611-02661")
    assert "Davam edilsin? Bəli / Xeyr / Dəyişdir" in result["summary"]
    out = agent.confirm(result["pending_id"], "Xeyr", reason="duplicate")
    assert out["action"] == "return_to_initiator"
    assert _snapshot(env["register"]) == before          # no row was created


def test_no_write_without_explicit_yes(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_new"]))
    before = _snapshot(env["register"])
    with pytest.raises(ValueError):
        agent.confirm(result["pending_id"], "maybe")
    assert _snapshot(env["register"]) == before


def test_stop_requires_reason(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_dup"]))
    out = agent.confirm(result["pending_id"], "bəli")
    assert out["action"] == "confirmation_required"
    out = agent.confirm(result["pending_id"], "bəli", reason="CEO override")
    assert out["action"] == "registered"


def test_registration_full_flow(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_new"]))
    assert result["verdict"] in ("OK", "ATTENTION")
    before = _snapshot(env["register"])
    out = agent.confirm(result["pending_id"], "Bəli")
    assert out["action"] == "registered"
    assert out["contract_number"] == "26-NWC-XTM-3303"
    assert out["row"] == 10

    wb = load_workbook(env["register"])
    ws = wb["NWC"]
    assert ws["C10"].value == "26-NWC-XTM-3303"
    assert ws["B10"].value == 3303
    assert str(ws["D10"].value).startswith("=IFERROR(VLOOKUP")
    assert str(ws["E10"].value).startswith("=IFERROR(VLOOKUP")
    assert ws["K10"].value == __import__("datetime").datetime(2026, 12, 1)
    assert ws["N10"].value == "AZE"
    assert ws["P10"].value is None          # no advance -> empty
    wb.close()
    after = _snapshot(env["register"])
    changed = {k for k in set(before) | set(after)
               if before.get(k) != after.get(k)}
    assert all(k.startswith("NWC!") and k[4:6].rstrip("0123456789") in ("B", "C", "D", "E", "F", "H", "I", "J", "K", "L", "M", "N", "O", "P") for k in changed), changed


def test_rejection_draft_not_sent(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_dup"]))
    out = agent.confirm(result["pending_id"], "Xeyr", reason="duplicate")
    assert out["action"] == "return_to_initiator"
    draft = env["tmp"] / "logs" / "drafts" / "CR-2611-02661_draft_letter.txt"
    assert draft.exists()
    assert "26-NWC-PTM-3293" in draft.read_text(encoding="utf-8")


def test_rollback(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_new"]))
    out = agent.confirm(result["pending_id"], "Bəli")
    assert out["action"] == "registered"
    before = _snapshot(env["register"])
    agent.register.rollback_last_row(out["row"])
    after = _snapshot(env["register"])
    removed = set(before) - set(after)
    assert all(k.startswith("NWC!") and k[4] in "BCFHIJKLMNOP" for k in removed)


def test_lock_refuses_write(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_new"]))
    lock = env["register"].with_name("~$" + env["register"].name)
    lock.touch()
    out = agent.confirm(result["pending_id"], "Bəli")
    assert out["action"] == "write_refused"
    lock.unlink()


def test_backup_created(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_new"]))
    out = agent.confirm(result["pending_id"], "Bəli")
    assert out["action"] == "registered"
    backups = list((env["tmp"] / "backups").glob("Subcontracts_Register_*.xlsx"))
    assert len(backups) == 1


def test_journal_history(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_dup"]))
    agent.confirm(result["pending_id"], "Xeyr", reason="duplicate found")
    history = agent.journal.history("CR-2611-02661")
    events = [h["event"] for h in history]
    assert events == ["analyzed", "rejected"]
    analyzed = history[0]
    assert analyzed["verdict"] == "STOP"
    assert any(c["code"] == "Y1" and c["status"] == "STOP" for c in analyzed["checks"])
    assert history[1]["reason"] == "duplicate found"


def test_unavailable_sources_marked_not_checked(env):
    agent = env["agent"]
    result = agent.process(str(env["crf_new"]))
    nc = {c.code for c in result["checks"] if c.status == "NOT_CHECKED"}
    assert nc == {"Y6", "Y7", "Y8", "Y9"}


def test_bad_dates_flagged(env):
    agent = env["agent"]
    reg = SubcontractsRegister(env["config"])
    y1 = agent.process(str(env["crf_dup"]))
    rows = {r.values["contract_number"]: r for r in reg.rows()}
    assert rows["26-NWC-XTM-3298"].values["start_date"] is not None
