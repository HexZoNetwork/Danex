#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
USER = "tool-test-user"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AI_DATA_DIR"] = tmp
        os.environ["AI_SHARED_SECRET"] = "test-secret"
        sys.path.insert(0, str(ROOT / "ai_gateway"))
        websocket_stub = types.ModuleType("websocket")
        websocket_stub.create_connection = None
        sys.modules.setdefault("websocket", websocket_stub)
        from app import store, tools

        assert store.add_pending_question(USER, "session-123", "call-1", [{"question": "Which panel?"}])["call_id"] == "call-1"
        assert store.pending_questions()[0]["questions"][0]["question"] == "Which panel?"
        store.mark_pending_reviewed("call-1", "prefer the reversible option")
        assert store.pending_questions()[0]["review"].startswith("prefer")
        assert store.resolve_pending_question("call-1") is True
        assert store.pending_questions() == []

        store.add_pending_question(USER, "session-123", "call-2", [{"question": "Delete the server?"}])
        assert store.resolve_pending_question("call-2", "someone-else") is False
        assert len(store.pending_questions()) == 1
        assert store.resolve_pending_question("call-2", USER) is True
        assert store.pending_questions() == []

        names = {tool["function"]["name"] for tool in tools.tool_definitions()}
        for required in {
            "patch_file",
            "search_files",
            "delete_file",
            "move_file",
            "make_dir",
            "file_info",
            "zip_create",
            "zip_extract",
            "panel_file_patch",
            "panel_file_delete",
            "panel_file_rename",
            "panel_file_mkdir",
            "question",
            "editor_patch",
            "panel_select",
            "panel_wait_for",
        }:
            assert required in names, required

        web_click = next(
            tool for tool in tools.tool_definitions() if tool["function"]["name"] == "web_click"
        )
        click_props = web_click["function"]["parameters"]["properties"]
        assert "index" in click_props and "wait_ms" in click_props

        assert tools.config.CHROME_USER_AGENT
        assert "HeadlessChrome" not in tools.config.CHROME_USER_AGENT
        assert "{query}" in tools.config.CHROME_SEARCH_URL
        assert "{query}" in tools.config.CHROME_SEARCH_FALLBACK_URL

        async def run(name, args):
            return await tools.execute_server_tool(USER, "session", name, args)

        async def exercise():
            assert (await run("make_dir", {"path": "src"})) == "created src"
            assert "wrote" in await run("write_file", {"path": "src/a.py", "content": "one\ntwo\nfoo\n"})
            assert "1 replacement" in await run("patch_file", {"path": "src/a.py", "old_string": "one", "new_string": "ONE"})
            assert "3 replacement" in await run(
                "patch_file", {"path": "src/a.py", "old_string": "o", "new_string": "0", "replace_all": True}
            )
            found = await run("search_files", {"pattern": "0", "file_glob": "*.py"})
            assert '"line": 2' in found and '"line": 3' in found
            assert '"sha256"' in await run("file_info", {"path": "src/a.py"})
            await run("write_file", {"path": "src/dup.txt", "content": "same\nsame\n"})
            rejected = await run("patch_file", {"path": "src/dup.txt", "old_string": "same", "new_string": "diff"})
            assert rejected.startswith("patch failed"), rejected
            assert "2 replacement" in await run(
                "patch_file", {"path": "src/dup.txt", "old_string": "same", "new_string": "diff", "replace_all": True}
            )
            assert "out.zip" in await run("zip_create", {"archive": "out.zip", "sources": ["src"]})
            assert "extracted 2 files" in await run("zip_extract", {"archive": "out.zip", "destination": "out"})
            assert "moved" in await run("move_file", {"from": "out/src/a.py", "to": "out/src/b.py"})
            assert "deleted out" in await run("delete_file", {"path": "out", "recursive": True})
            no_token = await run("panel_file_list", {"server": "abc", "directory": "/"})
            assert "panel session token missing" in no_token, no_token
            try:
                await run("read_file", {"path": "../../etc/passwd"})
            except ValueError:
                pass
            else:
                raise AssertionError("path traversal was not rejected")

        asyncio.run(exercise())
    print("ai gateway tools ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
