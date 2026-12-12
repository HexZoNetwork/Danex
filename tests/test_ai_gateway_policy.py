#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import tempfile
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AI_DATA_DIR"] = tmp
        os.environ["AI_SHARED_SECRET"] = "test-secret"
        sys.path.insert(0, str(ROOT / "ai_gateway"))
        websocket_stub = types.ModuleType("websocket")
        websocket_stub.create_connection = None
        sys.modules.setdefault("websocket", websocket_stub)
        from app import policy

        missing = policy.missing_tools()
        assert not missing, f"tools without policy rows: {missing}"
        extra = policy.unadvertised_tools()
        assert not extra, f"policy rows without tools: {extra}"

        rows = policy.matrix()
        assert len(rows) == len(policy.POLICY)
        for row in rows:
            assert row["scope"] in policy.VALID_SCOPES, row
            assert row["kind"] in policy.VALID_KINDS, row

        assert policy.requires_approval("panel_api", {"method": "GET"}) is False
        assert policy.requires_approval("panel_api", {"method": "post"}) is True
        assert policy.requires_approval("panel_api", {"method": "DELETE"}) is True
        assert policy.requires_approval("shell") is True
        assert policy.requires_approval("terminal_run") is True
        assert policy.requires_approval("panel_file_delete") is True
        assert policy.requires_approval("read_file") is False
        assert policy.requires_approval("not_a_tool") is True

        question = policy.approval_question("shell", {"command": "rm -rf /tmp/demo"})
        assert question["required"] is True
        assert question["options"][0]["value"] == "approve_once"
        assert "rm -rf /tmp/demo" in question["question"]
        assert policy.approval_granted({"answer": "approve_once"}) is True
        assert policy.approval_granted({"answers": [{"answer": "approve_once"}]}) is True
        assert policy.approval_granted({"answer": "deny"}) is False
        assert policy.approval_granted(None) is False

        egress = policy.egress_tools()
        assert {"web_open", "web_search", "web_click"}.issubset(egress)
    print("ai gateway policy ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
