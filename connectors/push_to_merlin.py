#!/usr/bin/env python3
"""
Zero-dependency CLI helper for Codex CLI, Claude Code, or any other script:
  python connectors/push_to_merlin.py --agent CLAUDE --title "CFD Run 14" --summary "Updated root fillet" --files cfd_run_14.zip
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "mcp_server"))
from merlin_mcp import _post_multipart, agent_list


def main():
    parser = argparse.ArgumentParser(description="Push finished work directly into The Round Table (M.E.R.L.I.N.)")
    parser.add_argument("--agent", required=True, choices=[a["id"] for a in agent_list()])
    parser.add_argument("--title", required=True)
    parser.add_argument("--summary", default="")
    parser.add_argument("--domain", default=None, help="a topic from frontend/public/topics.json; without one the hub sorts it")
    parser.add_argument("--files", nargs="*", default=[])
    args = parser.parse_args()

    res = _post_multipart(
        fields={
            "source_agent": args.agent,
            "title": args.title,
            "summary": args.summary,
            "domain": args.domain,
            "metrics_json": "[]",
        },
        file_paths=args.files,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
