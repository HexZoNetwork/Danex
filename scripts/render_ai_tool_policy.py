#!/usr/bin/env python3
"""Render the HexAI tool capability matrix from app.policy."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = ROOT / "ai_gateway" / "tool_policy.json"
DOC_PATH = ROOT / "docs" / "ai-gateway-tool-policy.md"

sys.path.insert(0, str(ROOT / "ai_gateway"))

from app import policy


def payload() -> dict:
    return {"count": len(policy.POLICY), "tools": policy.matrix()}


def render_json() -> str:
    return json.dumps(payload(), indent=2) + "\n"


def render_markdown() -> str:
    lines = [
        "# HexAI tool policy",
        "",
        "The matrix is the single source of truth for tool scope, approval, and",
        "egress. `tests/test_ai_gateway_policy_matrix.py` fails when this file,",
        "`ai_gateway/tool_policy.json`, or `ai_gateway/app/policy.py` drift apart.",
        "",
        "Approval prompts are single-use and bound to the calling user, session,",
        "and the exact call arguments shown in the prompt. Approval is limited to",
        "delete and move operations: direct delete/move tools always ask; `shell`",
        "and `python` ask only when the command or code deletes or moves;",
        "`panel_api` asks only for HTTP DELETE and file delete/rename/move",
        "endpoints. Other writes, edits, and exec calls run directly.",
        "Browser navigation is checked against `AI_BROWSER_ALLOWED_HOSTS` and blocks",
        "loopback, private, link-local, and reserved addresses unless",
        "`AI_BROWSER_ALLOW_PRIVATE=true` is set.",
        "",
        "| Tool | Scope | Kind | Approval | Egress |",
        "|---|---|---|---|---|",
    ]
    for row in policy.matrix():
        approval = "yes" if row["approval"] else "no"
        if row["name"] == "panel_api":
            approval = "delete/move"
        elif row["name"] in {"shell", "python"}:
            approval = "delete/move cmds"
        egress = "yes" if row["egress"] else "no"
        lines.append(
            f"| `{row['name']}` | {row['scope']} | {row['kind']} | {approval} | {egress} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    targets = {JSON_PATH: render_json(), DOC_PATH: render_markdown()}
    if args.check:
        failed = False
        for path, expected in targets.items():
            actual = path.read_text(encoding="utf-8") if path.exists() else ""
            if actual != expected:
                print(f"stale: {path}", file=sys.stderr)
                failed = True
        return 1 if failed else 0

    for path, content in targets.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
