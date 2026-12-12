"""Tool capability policy for the HexAI gateway.

Every tool advertised by ``tools.tool_definitions()`` must have a row here.
The agent loop refuses unknown tools and asks the user before running any tool
marked ``approval=True``.  ``panel_api`` is approved per request: GET is a read,
every other method asks first.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

READ = "read"
WRITE = "write"
EXEC = "exec"
UI = "ui"
API = "api"
EGRESS = "egress"

SCOPE_NONE = "none"
SCOPE_TENANT = "tenant"
SCOPE_ADMIN = "admin"

VALID_KINDS = {READ, WRITE, EXEC, UI, API, EGRESS}
VALID_SCOPES = {SCOPE_NONE, SCOPE_TENANT, SCOPE_ADMIN}


@dataclass(frozen=True)
class ToolPolicy:
    name: str
    scope: str
    kind: str
    approval: bool = False
    egress: bool = False


def _row(
    name: str,
    scope: str,
    kind: str,
    approval: bool = False,
    egress: bool = False,
) -> ToolPolicy:
    return ToolPolicy(name=name, scope=scope, kind=kind, approval=approval, egress=egress)


POLICY: Dict[str, ToolPolicy] = {
    "question": _row("question", SCOPE_NONE, UI),
    "panel_read": _row("panel_read", SCOPE_TENANT, UI),
    "panel_click": _row("panel_click", SCOPE_TENANT, UI),
    "panel_type": _row("panel_type", SCOPE_TENANT, UI),
    "panel_select": _row("panel_select", SCOPE_TENANT, UI),
    "panel_wait_for": _row("panel_wait_for", SCOPE_TENANT, UI),
    "panel_navigate": _row("panel_navigate", SCOPE_TENANT, UI),
    "ui_wait": _row("ui_wait", SCOPE_NONE, UI),
    "editor_read": _row("editor_read", SCOPE_TENANT, READ),
    "editor_selection": _row("editor_selection", SCOPE_TENANT, READ),
    "editor_preview_edit": _row("editor_preview_edit", SCOPE_TENANT, WRITE),
    "editor_replace_selection": _row("editor_replace_selection", SCOPE_TENANT, WRITE),
    "editor_write": _row("editor_write", SCOPE_TENANT, WRITE, approval=True),
    "editor_patch": _row("editor_patch", SCOPE_TENANT, WRITE, approval=True),
    "editor_save": _row("editor_save", SCOPE_TENANT, WRITE, approval=True),
    "terminal_run": _row("terminal_run", SCOPE_TENANT, EXEC, approval=True),
    "panel_api": _row("panel_api", SCOPE_TENANT, API, approval=True),
    "panel_file_list": _row("panel_file_list", SCOPE_TENANT, READ),
    "panel_file_read": _row("panel_file_read", SCOPE_TENANT, READ),
    "panel_file_write": _row("panel_file_write", SCOPE_TENANT, WRITE, approval=True),
    "panel_file_patch": _row("panel_file_patch", SCOPE_TENANT, WRITE, approval=True),
    "panel_file_delete": _row("panel_file_delete", SCOPE_TENANT, WRITE, approval=True),
    "panel_file_rename": _row("panel_file_rename", SCOPE_TENANT, WRITE, approval=True),
    "panel_file_mkdir": _row("panel_file_mkdir", SCOPE_TENANT, WRITE),
    "web_search": _row("web_search", SCOPE_NONE, EGRESS, egress=True),
    "web_open": _row("web_open", SCOPE_NONE, EGRESS, egress=True),
    "web_read": _row("web_read", SCOPE_NONE, EGRESS, egress=True),
    "web_click": _row("web_click", SCOPE_NONE, EGRESS, egress=True),
    "web_type": _row("web_type", SCOPE_NONE, EGRESS, egress=True),
    "web_screenshot": _row("web_screenshot", SCOPE_NONE, EGRESS, egress=True),
    "shell": _row("shell", SCOPE_NONE, EXEC, approval=True),
    "python": _row("python", SCOPE_NONE, EXEC, approval=True),
    "skill_read": _row("skill_read", SCOPE_NONE, READ),
    "read_file": _row("read_file", SCOPE_NONE, READ),
    "write_file": _row("write_file", SCOPE_NONE, WRITE, approval=True),
    "patch_file": _row("patch_file", SCOPE_NONE, WRITE, approval=True),
    "search_files": _row("search_files", SCOPE_NONE, READ),
    "delete_file": _row("delete_file", SCOPE_NONE, WRITE, approval=True),
    "move_file": _row("move_file", SCOPE_NONE, WRITE, approval=True),
    "make_dir": _row("make_dir", SCOPE_NONE, WRITE),
    "file_info": _row("file_info", SCOPE_NONE, READ),
    "zip_create": _row("zip_create", SCOPE_NONE, WRITE),
    "zip_extract": _row("zip_extract", SCOPE_NONE, WRITE, approval=True),
    "list_files": _row("list_files", SCOPE_NONE, READ),
    "server_list": _row("server_list", SCOPE_TENANT, READ),
    "server_status": _row("server_status", SCOPE_TENANT, READ),
    "server_logs": _row("server_logs", SCOPE_TENANT, READ),
    "server_scan_files": _row("server_scan_files", SCOPE_TENANT, READ),
    "server_security_audit": _row("server_security_audit", SCOPE_TENANT, READ),
    "remember": _row("remember", SCOPE_NONE, WRITE),
    "recall": _row("recall", SCOPE_NONE, READ),
}


def advertised_tool_names() -> List[str]:
    from . import tools

    return [entry["function"]["name"] for entry in tools.tool_definitions()]


def missing_tools() -> List[str]:
    return sorted(set(advertised_tool_names()) - set(POLICY))


def unadvertised_tools() -> List[str]:
    return sorted(set(POLICY) - set(advertised_tool_names()))


def classify(name: str) -> Optional[ToolPolicy]:
    return POLICY.get(name)


def requires_approval(name: str, arguments: Optional[Dict[str, Any]] = None) -> bool:
    policy = POLICY.get(name)
    if policy is None:
        return True
    if name == "panel_api":
        method = str((arguments or {}).get("method", "GET")).upper()
        return method != "GET"
    return policy.approval


def egress_tools() -> set[str]:
    return {row.name for row in POLICY.values() if row.egress}


def matrix() -> List[Dict[str, Any]]:
    return [
        {
            "name": row.name,
            "scope": row.scope,
            "kind": row.kind,
            "approval": row.approval,
            "egress": row.egress,
        }
        for row in sorted(POLICY.values(), key=lambda item: item.name)
    ]


def approval_question(tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "header": "Approval required",
        "question": f"Allow {tool_name}? {approval_summary(arguments)}",
        "type": "confirm",
        "required": True,
        "options": [
            {
                "label": "Approve once",
                "value": "approve_once",
                "description": "Run this exact tool call now. The approval is not reused.",
            },
            {
                "label": "Deny",
                "value": "deny",
                "description": "Do not run the tool call.",
            },
        ],
    }


def approval_summary(arguments: Optional[Dict[str, Any]]) -> str:
    if not arguments:
        return "(no arguments)"
    parts: List[str] = []
    for key in sorted(arguments):
        value = arguments[key]
        text = value if isinstance(value, str) else repr(value)
        if len(text) > 160:
            text = text[:160] + "..."
        parts.append(f"{key}={text}")
    rendered = "; ".join(parts)
    return rendered[:700] + ("..." if len(rendered) > 700 else "")


def approval_granted(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    answer = payload.get("answer")
    if isinstance(answer, str) and answer.strip().lower() in {"approve_once", "approve", "yes"}:
        return True
    for item in payload.get("answers") or []:
        if isinstance(item, dict):
            value = item.get("answer")
            if isinstance(value, str) and value.strip().lower() == "approve_once":
                return True
    return False
