"""JSONL journal: one entry per CRF with full history (TT section 7)."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path


class Journal:
    def __init__(self, config: dict):
        self.path = Path(config["journal"]["path"])
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, crf_number: str, event: str, payload: dict):
        entry = {
            "ts": dt.datetime.now().isoformat(timespec="seconds"),
            "crf": crf_number,
            "event": event,
            **payload,
        }
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")

    def history(self, crf_number: str) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                if rec.get("crf") == crf_number:
                    out.append(rec)
        return out
