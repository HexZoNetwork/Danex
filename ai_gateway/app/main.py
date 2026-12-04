import asyncio
import json
import time
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import agent, auth, browser, config, store, upstream

app = FastAPI(title="HexAI Gateway", version="1.0.0", docs_url=None, redoc_url=None)

class RunState:
    def __init__(self, user: str, session_id: str) -> None:
        self.user = user
        self.session_id = session_id
        self.events: list[Dict[str, Any]] = []
        self.seq = 0
        self.persisted_seq = -1
        self.subscribers: set["asyncio.Queue[Optional[Dict[str, Any]]]"] = set()
        self.task: Optional[asyncio.Task] = None
        self.done = False
        self.max_events = 6000


RUNS: Dict[str, RunState] = {}


def _run_key(user: str, session_id: str) -> str:
    return f"{user}:{session_id}"


def _publish(run: RunState, event: Dict[str, Any]) -> None:
    event = dict(event)
    event["seq"] = run.seq
    run.seq += 1
    if event.get("type") in {"assistant", "thinking", "tool", "tool_result"}:
        run.persisted_seq = event["seq"]
    run.events.append(event)
    if len(run.events) > run.max_events:
        run.events = run.events[-run.max_events :]
    for subscriber in list(run.subscribers):
        subscriber.put_nowait(event)


class ChatBody(BaseModel):
    session_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=60000)
    context: Dict[str, Any] = Field(default_factory=dict)


class ToolResultBody(BaseModel):
    call_id: str = Field(min_length=1, max_length=80)
    result: Any = None


class MemoryBody(BaseModel):
    content: str = Field(default="", max_length=200000)


class ProfileBody(BaseModel):
    name: str = Field(default="HexAI", max_length=80)
    instructions: str = Field(default="", max_length=20000)


class SkillBody(BaseModel):
    name: str = Field(default="Skill", max_length=80)
    description: str = Field(default="", max_length=300)
    content: str = Field(default="", max_length=40000)
    enabled: bool = True


class SkillPatchBody(BaseModel):
    name: Optional[str] = Field(default=None, max_length=80)
    description: Optional[str] = Field(default=None, max_length=300)
    content: Optional[str] = Field(default=None, max_length=40000)
    enabled: Optional[bool] = None


def _sse(event: Dict[str, Any]) -> str:
    return f"event: {event.get('type', 'message')}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/healthz")
async def healthz() -> Dict[str, Any]:
    return {
        "ok": True,
        "model": config.UPSTREAM_MODEL,
        "max_steps": config.MAX_STEPS,
        "session_max_bytes": config.SESSION_MAX_BYTES,
        "context_window": config.CONTEXT_WINDOW,
        "compact_at": config.COMPACT_AT,
        "browser": config.ENABLE_BROWSER,
        "shell": config.ENABLE_SHELL,
        "sandbox": config.ENABLE_SANDBOX,
        "upstream": config.UPSTREAM_BASE,
    }


@app.get("/v1/config")
async def runtime_config(request: Request) -> Dict[str, Any]:
    auth.verify_request(request)
    return {
        "max_steps": config.MAX_STEPS,
        "session_max_bytes": config.SESSION_MAX_BYTES,
        "user_max_bytes": config.USER_MAX_BYTES,
        "context_window": config.CONTEXT_WINDOW,
        "compact_at": config.COMPACT_AT,
        "model": config.UPSTREAM_MODEL,
        "tools": len(__import__("app.tools", fromlist=["tool_definitions"]).tool_definitions()),
        "browser": config.ENABLE_BROWSER,
        "shell": config.ENABLE_SHELL,
        "sandbox": config.ENABLE_SANDBOX,
    }


@app.post("/v1/sessions")
async def create_session(request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    try:
        session = store.new_session(user)
    except store.StoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return JSONResponse({"session": _session_payload(session)})


@app.get("/v1/sessions")
async def list_sessions(request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    rows = store.list_sessions(user)
    return JSONResponse({"sessions": rows, "bytes": store.user_bytes(user)})


@app.get("/v1/sessions/{session_id}")
async def get_session(session_id: str, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    try:
        session = store.load_session(user, session_id)
    except store.StoreError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return JSONResponse({"session": _session_payload(session, RUNS.get(_run_key(user, session_id)))})


@app.get("/v1/sessions/{session_id}/stream")
async def stream_session(session_id: str, request: Request, after: int = -1) -> StreamingResponse:
    user = auth.verify_request(request)
    try:
        store.load_session(user, session_id)
    except store.StoreError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    run = RUNS.get(_run_key(user, session_id))
    if run is None:
        run = RunState(user, session_id)
        run.done = True
    return _stream_run(run, request, after)


@app.post("/v1/sessions/{session_id}/cancel")
async def cancel_session(session_id: str, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    run = RUNS.get(_run_key(user, session_id))
    if run is None or run.done or run.task is None:
        return JSONResponse({"cancelled": False})
    run.task.cancel()
    return JSONResponse({"cancelled": True})


@app.delete("/v1/sessions/{session_id}")
async def delete_session(session_id: str, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    try:
        removed = store.delete_session(user, session_id)
    except store.StoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    run = RUNS.pop(_run_key(user, session_id), None)
    if run and run.task and not run.task.done():
        run.task.cancel()
    browser.POOL.close(session_id)
    return JSONResponse({"deleted": removed})


@app.get("/v1/memory")
async def get_memory(request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    return JSONResponse({"content": store.read_memory(user)})


@app.put("/v1/memory")
async def put_memory(body: MemoryBody, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    content = store.write_memory(user, body.content)
    return JSONResponse({"content": content})


@app.get("/v1/profile")
async def get_profile(request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    return JSONResponse({"profile": store.read_profile(user)})


@app.put("/v1/profile")
async def put_profile(body: ProfileBody, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    profile = store.write_profile(user, body.name, body.instructions)
    return JSONResponse({"profile": profile})


@app.get("/v1/skills")
async def list_skills(request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    return JSONResponse({"skills": store.read_skills(user)})


@app.post("/v1/skills")
async def create_skill(body: SkillBody, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    try:
        skill = store.create_skill(user, body.name, body.description, body.content)
    except store.StoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return JSONResponse({"skill": skill})


@app.put("/v1/skills/{skill_id}")
async def update_skill(skill_id: str, body: SkillPatchBody, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    fields = {key: value for key, value in body.model_dump().items() if value is not None}
    try:
        skill = store.update_skill(user, skill_id, fields)
    except store.StoreError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return JSONResponse({"skill": skill})


@app.delete("/v1/skills/{skill_id}")
async def delete_skill(skill_id: str, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    try:
        removed = store.delete_skill(user, skill_id)
    except store.StoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return JSONResponse({"deleted": removed})


@app.post("/v1/tool-result")
async def tool_result(body: ToolResultBody, request: Request) -> JSONResponse:
    user = auth.verify_request(request)
    ok = agent.resolve_tool_result(user, body.call_id, body.result)
    store.resolve_pending_question(body.call_id)
    return JSONResponse({"accepted": ok})


@app.post("/v1/chat")
async def chat(body: ChatBody, request: Request) -> StreamingResponse:
    user = auth.verify_request(request)
    try:
        if body.session_id:
            try:
                session = store.load_session(user, body.session_id)
            except store.StoreError:
                session = store.new_session(user)
        else:
            session = store.new_session(user)
    except store.StoreError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    key = _run_key(user, session["id"])
    previous = RUNS.get(key)
    if previous and not previous.done and previous.task and not previous.task.done():
        previous.task.cancel()
        try:
            await previous.task
        except (asyncio.CancelledError, Exception):
            pass

    run = RunState(user, session["id"])
    RUNS[key] = run
    panel_token = (request.headers.get("x-hexai-panel-token") or "").strip()[:200]

    async def emit(event: Dict[str, Any]) -> None:
        _publish(run, event)

    async def producer() -> None:
        try:
            await agent.run_agent(user, session, body.message, body.context or {}, emit, panel_token)
        finally:
            run.done = True
            for subscriber in list(run.subscribers):
                subscriber.put_nowait(None)

    run.task = asyncio.create_task(producer())

    return _stream_run(run, request, -1)


def _stream_run(run: RunState, request: Request, after: int) -> StreamingResponse:
    async def stream():
        cursor = -1
        queue: "asyncio.Queue[Optional[Dict[str, Any]]]" = asyncio.Queue()
        run.subscribers.add(queue)
        try:
            yield _sse(
                {
                    "type": "meta",
                    "session_id": run.session_id,
                    "model": config.UPSTREAM_MODEL,
                    "running": not run.done,
                }
            )
            for event in list(run.events):
                if event["seq"] <= after:
                    continue
                cursor = event["seq"]
                yield _sse(event)
            if run.done:
                return
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=20)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if event is None:
                    break
                if event["seq"] <= cursor:
                    continue
                cursor = event["seq"]
                yield _sse(event)
        finally:
            run.subscribers.discard(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def _session_payload(session: Dict[str, Any], run: Optional[RunState] = None) -> Dict[str, Any]:
    return {
        "id": session["id"],
        "title": session.get("title", "New chat"),
        "created": session.get("created"),
        "updated": session.get("updated"),
        "messages": session.get("messages", []),
        "summary": session.get("summary", ""),
        "compactions": session.get("compactions", 0),
        "steps": session.get("steps", 0),
        "bytes": store._json_bytes(session),
        "context": store.context_state(session),
        "running": bool(run and not run.done),
        "run_seq": run.persisted_seq if run else -1,
        "run_id": run.seq if run else 0,
    }


@app.exception_handler(store.StoreError)
async def store_error_handler(request: Request, exc: store.StoreError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=400)


def _text_content(message: Dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(str(part.get("text", "")))
        return "\n".join(parts)
    return str(content or "")


def _question_context(record: Dict[str, Any]) -> str:
    try:
        session = store.load_session(record["user"], record["session_id"])
    except (store.StoreError, KeyError):
        return ""
    lines = []
    for item in session.get("messages", [])[-12:]:
        role = str(item.get("role", ""))
        text = _text_content(item)[:1200]
        if text:
            lines.append(f"{role}: {text}")
    return "\n".join(lines)[-8000:]


async def _question_review(record: Dict[str, Any]) -> str:
    prompt = (
        "An AI agent asked the user a structured question and it has been unanswered for 12 hours. "
        "Review the question against the conversation and give a short recommendation: the safest "
        "default answer, any risk, and what still needs human confirmation. Do not claim the user "
        "answered. Keep it under 120 words.\n\n"
        f"Questions:\n{json.dumps(record.get('questions'), ensure_ascii=False)[:6000]}\n\n"
        f"Conversation:\n{_question_context(record)}"
    )
    reply = await upstream.chat(
        [
            {"role": "system", "content": "You review stalled agent questions for a panel operator. Be concise and safety-first."},
            {"role": "user", "content": prompt},
        ],
        max_tokens=500,
    )
    return _text_content(reply).strip()[:4000]


async def _question_auto_answer(record: Dict[str, Any]) -> Dict[str, Any]:
    review = str(record.get("review") or "").strip()
    prompt = (
        "The user did not answer this structured question within 18 hours. Choose the best answer now. "
        "Prefer the safest reversible option; never choose a destructive action when it is ambiguous. "
        "Reply with JSON only: {\"answer\": <string or selected label>, \"reason\": <short reason>}.\n\n"
        f"Questions:\n{json.dumps(record.get('questions'), ensure_ascii=False)[:6000]}\n\n"
        f"Earlier auto-review:\n{review[:2000]}\n\n"
        f"Conversation:\n{_question_context(record)}"
    )
    reply = await upstream.chat(
        [
            {"role": "system", "content": "You answer stalled questions for a panel operator. Reply as strict JSON."},
            {"role": "user", "content": prompt},
        ],
        max_tokens=500,
    )
    text = _text_content(reply).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return {
                "auto": True,
                "answer": str(parsed.get("answer", "")).strip()[:4000],
                "reason": str(parsed.get("reason", "")).strip()[:1000],
                "auto_reviewed_at": int(time.time()),
            }
    except ValueError:
        pass
    return {"auto": True, "answer": text[:4000], "reason": "auto-selected after 18h", "auto_reviewed_at": int(time.time())}


def _append_session_note(user: str, session_id: str, text: str, call_id: str = "", tool: bool = False) -> None:
    try:
        session = store.load_session(user, session_id)
    except store.StoreError:
        return
    if tool and call_id:
        session.setdefault("messages", []).append(
            {"role": "tool", "tool_call_id": call_id, "content": text}
        )
    else:
        session.setdefault("messages", []).append({"role": "assistant", "content": text})
    store.save_session(user, session)
    run = RUNS.get(_run_key(user, session_id))
    if run and not run.done:
        _publish(run, {"type": "assistant", "content": text, "step": int(session.get("steps", 0))})


async def _question_reviewer() -> None:
    while True:
        try:
            now = time.time()
            for record in store.pending_questions():
                user = str(record.get("user", ""))
                session_id = str(record.get("session_id", ""))
                call_id = str(record.get("call_id", ""))
                if not user or not session_id or not call_id:
                    continue
                created = float(record.get("created_at") or now)
                age = now - created
                if age >= config.QUESTION_AUTO_ANSWER_SECONDS:
                    payload = await _question_auto_answer(record)
                    resolved = agent.resolve_tool_result(user, call_id, payload)
                    store.resolve_pending_question(call_id)
                    if not resolved:
                        _append_session_note(
                            user,
                            session_id,
                            json.dumps(payload, ensure_ascii=False),
                            call_id=call_id,
                            tool=True,
                        )
                    continue
                if age >= config.QUESTION_REVIEW_SECONDS and not record.get("reviewed_at"):
                    review = await _question_review(record)
                    store.mark_pending_reviewed(call_id, review)
                    _append_session_note(
                        user,
                        session_id,
                        f"Auto-review after 12h without an answer:\n{review}\n\nI will pick the safest answer automatically at 18h if this stays unanswered.",
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(300)


@app.on_event("startup")
async def _start_question_reviewer() -> None:
    asyncio.create_task(_question_reviewer())
