#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "render_ai_tool_policy.py"
JSON_PATH = ROOT / "ai_gateway" / "tool_policy.json"
DOC_PATH = ROOT / "docs" / "ai-gateway-tool-policy.md"


def main() -> int:
    sys.path.insert(0, str(ROOT / "ai_gateway"))
    from app import policy

    check = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    if check.returncode != 0:
        raise SystemExit(f"FAIL rendered policy is stale: {check.stderr}")

    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    assert data["count"] == len(policy.POLICY), data["count"]
    assert data["tools"] == policy.matrix(), "tool_policy.json drifted from policy.py"

    doc = DOC_PATH.read_text(encoding="utf-8")
    for row in policy.matrix():
        assert f"| `{row['name']}` |" in doc, row["name"]
    print("ai gateway policy matrix ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
