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
        assert policy.requires_approval(
            "panel_api",
            {"method": "POST", "path": "/api/client/servers/abc/files/write"},
        ) is False
        assert policy.requires_approval(
            "panel_api",
            {"method": "POST", "path": "/api/client/servers/abc/files/delete"},
        ) is True
        assert policy.requires_approval(
            "panel_api",
            {"method": "PUT", "path": "/api/client/servers/abc/files/rename"},
        ) is True
        assert policy.requires_approval(
            "panel_api",
            {"method": "DELETE", "path": "/api/client/servers/abc"},
        ) is True
        assert policy.requires_approval("shell") is False
        assert policy.requires_approval(
            "shell",
            {
                "command": (
                    "which java javac mvn gradle; java -version 2>&1 | head -3; "
                    "echo ---; ls /workspace; "
                    "timeout 5 curl -sI https://repo.papermc.io 2>&1 | head -3 || echo no-net"
                )
            },
        ) is False
        assert policy.requires_approval("shell", {"command": "echo rm -rf /workspace"}) is False
        assert policy.requires_approval("shell", {"command": "rm -rf /workspace/build"}) is True
        assert policy.requires_approval("shell", {"command": "sudo rm -f /workspace/a"}) is True
        assert policy.requires_approval("shell", {"command": "mv /workspace/a /workspace/b"}) is True
        assert policy.requires_approval(
            "shell", {"command": "find /workspace -name '*.tmp' -delete"}
        ) is True
        assert policy.requires_approval("shell", {"command": "printf 'x' | xargs rm"}) is True
        assert policy.requires_approval("python", {"code": "print('hi')"}) is False
        assert policy.requires_approval(
            "python", {"code": "import shutil; shutil.rmtree('/workspace/x')"}
        ) is True
        assert policy.requires_approval(
            "python", {"code": "import os; os.rename('a', 'b')"}
        ) is True
        assert policy.requires_approval("terminal_run") is False
        assert policy.requires_approval("editor_save") is False
        assert policy.requires_approval("write_file") is False
        assert policy.requires_approval("zip_extract") is False
        assert policy.requires_approval("delete_file") is True
        assert policy.requires_approval("move_file") is True
        assert policy.requires_approval("panel_file_delete") is True
        assert policy.requires_approval("panel_file_rename") is True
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
