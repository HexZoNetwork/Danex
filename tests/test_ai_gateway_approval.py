#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def install_stub() -> None:
    websocket_stub = types.ModuleType("websocket")
    websocket_stub.create_connection = None
    sys.modules.setdefault("websocket", websocket_stub)


async def scenario(answer: str, executed: list[tuple]) -> list[dict]:
    from app import agent, store, tools, upstream

    session = {"id": f"approval-{answer}", "messages": [], "steps": 0}
    answered = [{"answer": answer}]

    async def fake_chat(messages, tools=None, **kwargs):
        if not any(item.get("role") == "tool" for item in messages):
            return {
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-delete",
                        "type": "function",
                        "function": {
                            "name": "delete_file",
                            "arguments": json.dumps({"path": "demo.txt"}),
                        },
                    }
                ],
            }
        return {"content": "done"}

    async def fake_wait(user, call_id, timeout=None):
        if not answered:
            raise AssertionError("approval was requested more than once")
        return answered.pop(0)

    async def fake_execute(user, session_id, name, arguments, panel_token=""):
        executed.append((name, arguments))
        return "deleted demo.txt"

    original_chat = upstream.chat
    original_wait = agent._wait_client_tool
    original_execute = tools.execute_server_tool
    upstream.chat = fake_chat
    agent._wait_client_tool = fake_wait
    tools.execute_server_tool = fake_execute
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    try:
        await agent.run_agent("approval-user", session, "delete demo.txt", {}, emit)
    finally:
        upstream.chat = original_chat
        agent._wait_client_tool = original_wait
        tools.execute_server_tool = original_execute
        for question in store.pending_questions():
            store.resolve_pending_question(question["call_id"])
    return events


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AI_DATA_DIR"] = tmp
        os.environ["AI_SHARED_SECRET"] = "test-secret"
        sys.path.insert(0, str(ROOT / "ai_gateway"))
        install_stub()

        denied: list[tuple] = []
        events = asyncio.run(scenario("deny", denied))
        assert denied == [], denied
        approval = [
            event
            for event in events
            if event.get("type") == "tool_call" and event.get("name") == "question"
        ]
        assert approval, events
        question = approval[0]["arguments"]["questions"][0]
        assert question["options"][0]["value"] == "approve_once"
        results = [event for event in events if event.get("type") == "tool_result"]
        assert results, events
        assert "approval denied" in results[0]["preview"], results[0]

        approved: list[tuple] = []
        events = asyncio.run(scenario("approve_once", approved))
        assert len(approved) == 1, approved
        assert approved[0][0] == "delete_file", approved
        results = [event for event in events if event.get("type") == "tool_result"]
        assert results and "deleted demo.txt" in results[0]["preview"], results
    print("ai gateway approval gate ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
