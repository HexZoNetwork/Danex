import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional

from . import config

USER_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

Summarizer = Callable[[str], Awaitable[str]]


class StoreError(Exception):
    pass


def safe_user(user: str) -> str:
    if not USER_RE.match(user or ""):
        raise StoreError("invalid user identifier")
    return user


def safe_session(session_id: str) -> str:
    if not SESSION_RE.match(session_id or ""):
        raise StoreError("invalid session identifier")
    return session_id


def user_dir(user: str) -> Path:
    root = (config.DATA_DIR / "users" / safe_user(user)).resolve()
    base = (config.DATA_DIR / "users").resolve()
    if base not in root.parents and root != base:
        raise StoreError("path escapes data root")
    return root


def session_dir(user: str) -> Path:
    path = user_dir(user) / "sessions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def workspace_dir(user: str) -> Path:
    path = user_dir(user) / "workspace"
    path.mkdir(parents=True, exist_ok=True)
    return path


def memory_path(user: str) -> Path:
    path = user_dir(user) / "memory.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _now() -> float:
    return time.time()


def _json_bytes(data: Any) -> int:
    return len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def new_session(user: str, title: str = "New chat") -> Dict[str, Any]:
    session = {
        "id": "s" + secrets.token_hex(12),
        "title": (title or "New chat")[:80],
        "created": _now(),
        "updated": _now(),
        "messages": [],
        "summary": "",
        "compactions": 0,
        "steps": 0,
    }
    save_session(user, session)
    return session


def _paths(user: str, session_id: str) -> tuple[Path, Path]:
    base = session_dir(user)
    sid = safe_session(session_id)
    return base / f"{sid}.json", base / f"{sid}.meta.json"


def save_session(user: str, session: Dict[str, Any]) -> None:
    path, meta_path = _paths(user, session["id"])
    session["updated"] = _now()
    payload = json.dumps(session, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp = path.with_suffix(".json.tmp")
    tmp.write_bytes(payload)
    os.replace(tmp, path)

    meta = {
        "id": session["id"],
        "title": session.get("title", "New chat"),
        "created": session.get("created"),
        "updated": session.get("updated"),
        "bytes": len(payload),
        "messages": len(session.get("messages", [])),
        "compactions": session.get("compactions", 0),
        "steps": session.get("steps", 0),
    }
    meta_tmp = meta_path.with_suffix(".meta.json.tmp")
    meta_tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    os.replace(meta_tmp, meta_path)


def load_session(user: str, session_id: str) -> Dict[str, Any]:
    path, _ = _paths(user, session_id)
    if not path.is_file():
        raise StoreError("session not found")
    try:
        session = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StoreError("session is unreadable") from exc
    if session.get("id") != session_id:
        raise StoreError("session identifier mismatch")
    session.setdefault("messages", [])
    session.setdefault("summary", "")
    session.setdefault("compactions", 0)
    session.setdefault("steps", 0)
    return session


def delete_session(user: str, session_id: str) -> bool:
    path, meta_path = _paths(user, session_id)
    removed = False
    for target in (path, meta_path):
        try:
            target.unlink()
            removed = True
        except FileNotFoundError:
            pass
    return removed


def list_sessions(user: str) -> List[Dict[str, Any]]:
    base = session_dir(user)
    rows: List[Dict[str, Any]] = []
    for meta_path in sorted(base.glob("*.meta.json")):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not SESSION_RE.match(str(meta.get("id", ""))):
            continue
        rows.append(meta)
    rows.sort(key=lambda row: float(row.get("updated") or 0), reverse=True)
    return rows


def user_bytes(user: str) -> int:
    base = user_dir(user)
    total = 0
    for path in base.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return total


def read_memory(user: str) -> str:
    path = memory_path(user)
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:200000]
    except OSError:
        return ""


def write_memory(user: str, content: str) -> str:
    path = memory_path(user)
    content = (content or "")[:200000]
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)
    return content


SKILL_ID_RE = re.compile(r"^[a-f0-9]{12}$")
MAX_SKILLS = 50
MAX_SKILL_CONTENT = 40000


def profile_path(user: str) -> Path:
    path = user_dir(user) / "profile.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def skills_path(user: str) -> Path:
    path = user_dir(user) / "skills.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def read_profile(user: str) -> Dict[str, Any]:
    path = profile_path(user)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {
        "name": str(data.get("name") or "HexAI")[:80],
        "instructions": str(data.get("instructions") or "")[:20000],
        "updated": float(data.get("updated") or 0),
    }


def write_profile(user: str, name: str, instructions: str) -> Dict[str, Any]:
    profile = {
        "name": (name or "HexAI").strip()[:80] or "HexAI",
        "instructions": (instructions or "")[:20000],
        "updated": _now(),
    }
    path = profile_path(user)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return profile


def read_skills(user: str) -> List[Dict[str, Any]]:
    path = skills_path(user)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    skills = []
    for item in data:
        if not isinstance(item, dict):
            continue
        skill_id = str(item.get("id") or "")
        if not SKILL_ID_RE.match(skill_id):
            continue
        skills.append(
            {
                "id": skill_id,
                "name": str(item.get("name") or "Skill")[:80],
                "description": str(item.get("description") or "")[:300],
                "content": str(item.get("content") or "")[:MAX_SKILL_CONTENT],
                "enabled": bool(item.get("enabled", True)),
                "created": float(item.get("created") or 0),
                "updated": float(item.get("updated") or 0),
            }
        )
    return skills[:MAX_SKILLS]


def write_skills(user: str, skills: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    clean = []
    for item in skills[:MAX_SKILLS]:
        if not isinstance(item, dict) or not SKILL_ID_RE.match(str(item.get("id") or "")):
            continue
        clean.append(
            {
                "id": str(item["id"]),
                "name": str(item.get("name") or "Skill")[:80],
                "description": str(item.get("description") or "")[:300],
                "content": str(item.get("content") or "")[:MAX_SKILL_CONTENT],
                "enabled": bool(item.get("enabled", True)),
                "created": float(item.get("created") or _now()),
                "updated": float(item.get("updated") or _now()),
            }
        )
    path = skills_path(user)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return clean


def create_skill(user: str, name: str, description: str, content: str) -> Dict[str, Any]:
    skills = read_skills(user)
    if len(skills) >= MAX_SKILLS:
        raise StoreError(f"skill limit reached ({MAX_SKILLS})")
    skill = {
        "id": secrets.token_hex(6),
        "name": (name or "Skill").strip()[:80] or "Skill",
        "description": (description or "").strip()[:300],
        "content": (content or "")[:MAX_SKILL_CONTENT],
        "enabled": True,
        "created": _now(),
        "updated": _now(),
    }
    skills.append(skill)
    write_skills(user, skills)
    return skill


def update_skill(user: str, skill_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
    if not SKILL_ID_RE.match(skill_id or ""):
        raise StoreError("invalid skill identifier")
    skills = read_skills(user)
    for skill in skills:
        if skill["id"] != skill_id:
            continue
        if "name" in fields:
            skill["name"] = str(fields.get("name") or skill["name"]).strip()[:80] or skill["name"]
        if "description" in fields:
            skill["description"] = str(fields.get("description") or "")[:300]
        if "content" in fields:
            skill["content"] = str(fields.get("content") or "")[:MAX_SKILL_CONTENT]
        if "enabled" in fields:
            skill["enabled"] = bool(fields.get("enabled"))
        skill["updated"] = _now()
        write_skills(user, skills)
        return skill
    raise StoreError("skill not found")


def delete_skill(user: str, skill_id: str) -> bool:
    if not SKILL_ID_RE.match(skill_id or ""):
        raise StoreError("invalid skill identifier")
    skills = read_skills(user)
    remaining = [skill for skill in skills if skill["id"] != skill_id]
    if len(remaining) == len(skills):
        return False
    write_skills(user, remaining)
    return True


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _message_tokens(message: Dict[str, Any]) -> int:
    total = 6
    content = message.get("content")
    if isinstance(content, list):
        content = " ".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
    total += estimate_tokens(str(content or ""))
    for call in message.get("tool_calls") or []:
        function = call.get("function", {}) if isinstance(call, dict) else {}
        total += estimate_tokens(str(function.get("name", ""))) + estimate_tokens(str(function.get("arguments", ""))) + 12
    return total


def session_tokens(session: Dict[str, Any]) -> int:
    total = estimate_tokens(str(session.get("summary") or ""))
    for message in session.get("messages", []):
        total += _message_tokens(message)
    return total


def context_state(session: Dict[str, Any], extra_tokens: int = 0) -> Dict[str, Any]:
    used = session_tokens(session) + max(0, extra_tokens)
    limit = config.CONTEXT_WINDOW
    percent = min(1.0, used / limit) if limit else 0.0
    return {
        "tokens": used,
        "limit": limit,
        "percent": round(percent, 4),
        "compact_at": config.COMPACT_AT,
        "trigger_tokens": config.COMPACT_TRIGGER_TOKENS,
        "should_compact": used >= config.COMPACT_TRIGGER_TOKENS,
    }


def _render_for_summary(messages: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for message in messages:
        role = message.get("role", "?")
        content = message.get("content")
        if isinstance(content, list):
            content = " ".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
        text = str(content or "")
        tool_calls = message.get("tool_calls") or []
        if tool_calls:
            calls = []
            for call in tool_calls:
                fn = call.get("function", {}) if isinstance(call, dict) else {}
                calls.append(f"{fn.get('name', 'tool')}({str(fn.get('arguments', ''))[:400]})")
            text += " | tool_calls: " + "; ".join(calls)
        if text:
            lines.append(f"{role}: {text[:4000]}")
    return "\n".join(lines)


def _trim_tool_outputs(messages: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    trimmed: List[Dict[str, Any]] = []
    for message in messages:
        copy = dict(message)
        if copy.get("role") == "tool":
            content = str(copy.get("content") or "")
            if len(content) > limit:
                copy["content"] = content[:limit] + "\n[truncated during compaction]"
        trimmed.append(copy)
    return trimmed


def _fallback_summary(previous: str, messages: List[Dict[str, Any]]) -> str:
    rendered = _render_for_summary(messages)
    if len(rendered) > 6000:
        rendered = rendered[:3000] + "\n...\n" + rendered[-3000:]
    prefix = (previous + "\n") if previous else ""
    return (prefix + "Earlier conversation (compacted):\n" + rendered)[-12000:]


async def compact_session(
    user: str,
    session: Dict[str, Any],
    summarizer: Optional[Summarizer] = None,
) -> Dict[str, Any]:
    messages: List[Dict[str, Any]] = list(session.get("messages", []))
    keep = config.KEEP_MESSAGES_AFTER_COMPACT
    if len(messages) <= keep:
        keep = max(2, len(messages) // 2)
    older = messages[:-keep] if keep else messages
    tail = messages[-keep:] if keep else []

    if tail and tail[0].get("role") == "tool":
        index = len(messages) - len(tail) - 1
        while index >= 0 and messages[index].get("role") == "tool":
            index -= 1
        if index >= 0 and messages[index].get("role") == "assistant":
            tail = [messages[index]] + tail

    summary = session.get("summary", "")
    if older:
        rendered = _render_for_summary(older)
        if summarizer is not None and rendered.strip():
            prompt = (
                "Summarize this agent conversation for future context. Preserve: user goals, "
                "decisions, file paths, commands run, tool outcomes, unresolved tasks, and any "
                "security constraints. Be dense and factual. Do not add commentary.\n\n"
                + (f"Existing summary:\n{summary}\n\n" if summary else "")
                + rendered[-60000:]
            )
            try:
                summary = (await summarizer(prompt))[:12000]
            except Exception:
                summary = _fallback_summary(summary, older)
        else:
            summary = _fallback_summary(summary, older)

    tail = _trim_tool_outputs(tail, 6000)
    session["messages"] = tail
    session["summary"] = summary[-12000:]
    session["compactions"] = int(session.get("compactions", 0)) + 1

    while _json_bytes(session) > config.SESSION_MAX_BYTES and len(session["messages"]) > 2:
        session["messages"] = _trim_tool_outputs(session["messages"][len(session["messages"]) // 4 :], 2000)
        session["summary"] = session["summary"][-6000:]

    save_session(user, session)
    return session


def needs_compaction(session: Dict[str, Any], extra_tokens: int = 0) -> bool:
    if len(session.get("messages", [])) > config.COMPACT_TRIGGER_MESSAGES:
        return True
    if _json_bytes(session) > config.SESSION_MAX_BYTES:
        return True
    return session_tokens(session) + max(0, extra_tokens) >= config.COMPACT_TRIGGER_TOKENS


def _pending_path() -> Path:
    path = config.DATA_DIR / "pending_questions.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _load_pending() -> List[Dict[str, Any]]:
    path = _pending_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _save_pending(rows: List[Dict[str, Any]]) -> None:
    path = _pending_path()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def add_pending_question(
    user: str,
    session_id: str,
    call_id: str,
    questions: Any,
    created_at: Optional[float] = None,
) -> Dict[str, Any]:
    rows = [row for row in _load_pending() if row.get("call_id") != call_id]
    record = {
        "user": safe_user(user),
        "session_id": safe_session(session_id),
        "call_id": call_id,
        "questions": questions if isinstance(questions, list) else [questions],
        "created_at": float(created_at or _now()),
        "reviewed_at": None,
        "review": "",
    }
    rows.append(record)
    _save_pending(rows)
    return record


def pending_questions() -> List[Dict[str, Any]]:
    return _load_pending()


def mark_pending_reviewed(call_id: str, review: str) -> None:
    rows = _load_pending()
    for row in rows:
        if row.get("call_id") == call_id:
            row["reviewed_at"] = _now()
            row["review"] = review[:4000]
            break
    _save_pending(rows)


def resolve_pending_question(call_id: str, user: Optional[str] = None) -> bool:
    rows = _load_pending()
    if user is None:
        kept = [row for row in rows if row.get("call_id") != call_id]
    else:
        owner = safe_user(user)
        kept = [row for row in rows if not (row.get("call_id") == call_id and row.get("user") == owner)]
    if len(kept) == len(rows):
        return False
    _save_pending(kept)
    return True
