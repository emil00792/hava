"""CLI: process a CRF file, then confirm registration.

Usage:
  python -m crf_agent.cli process <crf.xlsx> [--config config.yaml]
  python -m crf_agent.cli confirm <pending_id> <Bəli|Xeyr|Dəyişdir> [--reason "..."]
  python -m crf_agent.cli next-number
"""
from __future__ import annotations

import argparse
import sys

from .agent import CrfAgent, load_config


def main(argv=None):
    ap = argparse.ArgumentParser(prog="crf-agent")
    ap.add_argument("--config", default="config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("process")
    p.add_argument("crf")
    p.add_argument("--register", default=None, help="override register path")

    c = sub.add_parser("confirm")
    c.add_argument("pending_id")
    c.add_argument("decision", choices=["Bəli", "Xeyr", "Dəyişdir", "bəli", "xeyr", "dəyişdir"])
    c.add_argument("--reason", default="")
    c.add_argument("--register", default=None)

    n = sub.add_parser("next-number")
    n.add_argument("--register", default=None)

    args = ap.parse_args(argv)
    config = load_config(args.config)
    if args.register and hasattr(args, "register"):
        config["register"]["path"] = args.register

    agent = CrfAgent(config)

    if args.cmd == "process":
        result = agent.process(args.crf)
        print(result["summary"])
        print(f"\n[pending_id: {result['pending_id']} · verdict: {result['verdict']}]")
        return 0

    if args.cmd == "confirm":
        result = agent.confirm(args.pending_id, args.decision, args.reason)
        if "card" in result:
            print(result["card"])
        else:
            import json
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "next-number":
        print(agent.register.next_sequential_number())
        return 0


if __name__ == "__main__":
    sys.exit(main())
