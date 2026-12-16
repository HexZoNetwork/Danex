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
        from app import agent, tools

        prompt = agent._system_prompt("prompt-test-user", {"server": "server-abc"})
        assert "Pterodactyl server and the gateway workspace are different" in prompt
        assert "use `panel_file_*` with that server for server file work" in prompt
        assert "never touch the pterodactyl server" in prompt.lower()

        def description(name: str) -> str:
            tool = next(item for item in tools.tool_definitions() if item["function"]["name"] == name)
            return tool["function"]["description"]

        for workspace_tool in ("read_file", "write_file", "patch_file", "list_files", "make_dir"):
            assert "not the Pterodactyl server" in description(workspace_tool), workspace_tool
        for server_tool in ("panel_file_list", "panel_file_read", "panel_file_write", "panel_file_patch"):
            assert "Pterodactyl server" in description(server_tool), server_tool

    print("ai gateway prompt ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
