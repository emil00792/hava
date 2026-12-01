from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load_make_samples():
    spec = importlib.util.spec_from_file_location(
        "make_samples", ROOT / "scripts" / "make_samples.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def env(tmp_path):
    """Fresh sample register + CRFs in a tmp dir, config pointed at them."""
    ms = _load_make_samples()
    sample_dir = tmp_path / "sample_data"
    sample_dir.mkdir()
    reg = sample_dir / "Subcontracts_Register.xlsx"
    ms.make_register(reg)
    crf_dup = sample_dir / "CRF_CR-2611-02661.xlsx"
    ms.make_crf(
        crf_dup, crf_number="CR-2611-02661", subcontractor="ESTIE MMC",
        project="Prefabrik Tabor Məntəqəsi", project_code="353.1.1",
        package="PTM-CLN-01", description="Təmizlik işləri",
        work_type="Supply & Install", contract_type="Lump Sum",
        start=__import__("datetime").datetime(2026, 11, 20),
        end=__import__("datetime").datetime(2026, 11, 20),
        scope="24 nefer 65 AZN 2 gun", amount=1560,
        signed_roles=("Requestor", "Project Manager", "Head of Local Projects"),
    )
    crf_new = sample_dir / "CRF_CR-2612-02662.xlsx"
    ms.make_crf(
        crf_new, crf_number="CR-2612-02662", subcontractor="TERMOSERVIS MMC",
        project="Xətai Terminal", project_code="350.2.1",
        package="XTM-INS-02", description="İzolyasiya işləri (mərhələ 2)",
        work_type="Supply & Install", contract_type="Unit Rate",
        start=__import__("datetime").datetime(2026, 12, 1),
        end=__import__("datetime").datetime(2027, 3, 15),
        scope="120 m² izolyasiya", amount=9600,
        bank_details="VÖEN 2003558877, Azərbank, SWIFT AZERAZ2X, AZ29AZER0000000123456789",
        cc="02.02.00.00.00",
        signed_roles=("Requestor", "Project Manager", "Contract Manager",
                      "Head of Local Projects"),
    )

    from crf_agent.agent import load_config
    config = load_config(str(ROOT / "config.yaml"))
    config["register"]["path"] = str(reg)
    config["register"]["backup_dir"] = str(tmp_path / "backups")
    config["journal"]["path"] = str(tmp_path / "logs" / "journal.jsonl")
    config["paths"]["pending_dir"] = str(tmp_path / "logs" / "pending")
    config["paths"]["drafts_dir"] = str(tmp_path / "logs" / "drafts")
    config["subcontractors_file"] = str(tmp_path / "missing.csv")

    from crf_agent.agent import CrfAgent
    agent = CrfAgent(config)
    return {"agent": agent, "config": config, "register": reg,
            "crf_dup": crf_dup, "crf_new": crf_new, "tmp": tmp_path}
