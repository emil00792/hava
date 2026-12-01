import datetime as dt

from crf_agent.crf_parser import CRFParser
from crf_agent.register import SubcontractsRegister


def test_parse_sample_crf(env):
    crf = CRFParser(env["config"]).parse(str(env["crf_dup"]))
    assert crf.crf_number == "CR-2611-02661"
    assert crf.crf_date == dt.datetime(2026, 11, 20)
    assert crf.project_code == "353.1.1"
    assert crf.subcontractor == "ESTIE MMC"
    assert crf.description == "Təmizlik işləri"
    assert crf.start_date == dt.datetime(2026, 11, 20)
    assert crf.end_date == dt.datetime(2026, 11, 20)
    assert crf.proposed_total == 1560.0
    assert crf.budget_total == 1560.0
    assert crf.currency == "AZN"
    assert crf.work_scope == "24 nefer 65 AZN 2 gun"
    assert len(crf.proposal_lines) == 1
    assert crf.proposal_lines[0].quantity == 24
    assert crf.proposal_lines[0].total == 1560
    assert len(crf.budget_lines) == 1
    assert len(crf.signatories) == 6


def test_next_sequential_number(env):
    reg = SubcontractsRegister(env["config"])
    assert reg.next_sequential_number() == 3303


def test_abbreviations(env):
    reg = SubcontractsRegister(env["config"])
    assert reg.abbreviations_for("353.1.1") == ["PTM"]
    assert reg.abbreviations_for("336.1.1") == ["GEN", "DTG", "QTG"]
    assert reg.abbreviations_for("999.9.9") == []


def test_duplicate_found_with_fuzzy_name(env):
    reg = SubcontractsRegister(env["config"])
    hits = reg.find_duplicates("ESTIE MMC", "353.1.1", 1560.0,
                               dt.datetime(2026, 11, 20))
    assert [h.values["contract_number"] for h in hits] == ["26-NWC-PTM-3293"]
    assert hits[0].row_num == 6


def test_active_contracts_for_supplement(env):
    reg = SubcontractsRegister(env["config"])
    active = reg.find_active_contracts("TERMOSERVIS MMC", "350.2.1")
    assert [h.values["contract_number"] for h in active] == ["26-NWC-XTM-3298"]
