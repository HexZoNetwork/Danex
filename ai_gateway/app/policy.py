"""Tool capability policy for the HexAI gateway.

Every tool advertised by ``tools.tool_definitions()`` must have a row here.
The agent loop refuses unknown tools and asks the user before running any tool
that deletes or moves. ``shell`` and ``python`` are inspected for destructive
commands, and ``panel_api`` is inspected by method and file endpoint. Other
writes, edits, and exec calls run without an approval prompt.
"""

from __future__ import annotations

import os
import re
import shlex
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
    "editor_write": _row("editor_write", SCOPE_TENANT, WRITE),
    "editor_patch": _row("editor_patch", SCOPE_TENANT, WRITE),
    "editor_save": _row("editor_save", SCOPE_TENANT, WRITE),
    "terminal_run": _row("terminal_run", SCOPE_TENANT, EXEC),
    "panel_api": _row("panel_api", SCOPE_TENANT, API, approval=True),
    "panel_file_list": _row("panel_file_list", SCOPE_TENANT, READ),
    "panel_file_read": _row("panel_file_read", SCOPE_TENANT, READ),
    "panel_file_write": _row("panel_file_write", SCOPE_TENANT, WRITE),
    "panel_file_patch": _row("panel_file_patch", SCOPE_TENANT, WRITE),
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
    "write_file": _row("write_file", SCOPE_NONE, WRITE),
    "patch_file": _row("patch_file", SCOPE_NONE, WRITE),
    "search_files": _row("search_files", SCOPE_NONE, READ),
    "delete_file": _row("delete_file", SCOPE_NONE, WRITE, approval=True),
    "move_file": _row("move_file", SCOPE_NONE, WRITE, approval=True),
    "make_dir": _row("make_dir", SCOPE_NONE, WRITE),
    "file_info": _row("file_info", SCOPE_NONE, READ),
    "zip_create": _row("zip_create", SCOPE_NONE, WRITE),
    "zip_extract": _row("zip_extract", SCOPE_NONE, WRITE),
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


_ENV_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_DELETE_MOVE_COMMANDS = frozenset({"rm", "rmdir", "unlink", "mv", "shred", "truncate", "dd"})
_SHELL_INTERPRETERS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "fish"})
_SCRIPT_INTERPRETERS = frozenset({"python", "python2", "python3", "perl", "ruby", "node", "nodejs"})
_SHELL_SEPARATORS = frozenset({";", "&&", "||", "|", "&", "\n", "(", ")"})
_WRAPPERS = frozenset(
    {
        "sudo",
        "doas",
        "command",
        "builtin",
        "nohup",
        "time",
        "nice",
        "ionice",
        "setsid",
        "stdbuf",
        "unbuffer",
        "chrt",
        "taskset",
        "env",
        "timeout",
        "xargs",
        "watch",
    }
)
_WRAPPER_OPTIONS = {
    "sudo": frozenset({"-u", "-g", "-p", "-C", "-T", "-r", "-t", "-U", "-h"}),
    "doas": frozenset({"-u", "-C"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "ionice": frozenset({"-c", "-n", "-p", "-P", "-u"}),
    "stdbuf": frozenset({"-i", "-o", "-e"}),
    "chrt": frozenset({"-p", "-P", "-T", "-D", "-R", "-b", "-d", "-f", "-i", "-o", "-r"}),
    "taskset": frozenset({"-p", "-c"}),
    "time": frozenset({"-f", "-o", "-p"}),
    "env": frozenset({"-u", "-C", "-S"}),
    "timeout": frozenset({"-s", "-k", "--signal", "--kill-after"}),
    "xargs": frozenset({"-I", "-n", "-P", "-s", "-L", "-d", "-E", "-a", "-e", "-l", "-i", "-J"}),
    "watch": frozenset({"-n", "-d", "-q", "-t"}),
}
_PYTHON_DELETE_MOVE_RE = re.compile(
    r"(?:\bos\.(?:remove|unlink|rmdir|removedirs|rename|replace)\s*\(|"
    r"\bshutil\.(?:rmtree|move)\s*\(|"
    r"\.unlink\s*\(|\.rmdir\s*\(|\.rename\s*\()"
)
_PYTHON_SHELL_CALL_RE = re.compile(
    r"\b(?:subprocess\.(?:run|call|Popen|check_call|check_output)|os\.(?:system|popen)|pty\.spawn)\b"
)
_DESTRUCTIVE_WORD_RE = re.compile(r"\b(?:rm|rmdir|unlink|mv|shred|truncate|dd)\b")
_PANEL_FILE_DELETE_MOVE_RE = re.compile(r"/files/(?:delete|rename|move)(?:/|$)")


def _shell_tokens(command: str) -> List[str]:
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        return list(lexer)
    except ValueError:
        return command.split()


def _shell_segments(tokens: List[str]) -> List[List[str]]:
    segments: List[List[str]] = []
    current: List[str] = []
    for token in tokens:
        if token in _SHELL_SEPARATORS:
            if current:
                segments.append(current)
                current = []
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


def _is_redirection(token: str) -> bool:
    return token.startswith((">", "<", "&>", "1>", "2>")) or token in {"<<<", ">&"}


def _wrapper_command_index(tokens: List[str], index: int, wrapper: str) -> int:
    j = index + 1
    options_with_args = _WRAPPER_OPTIONS.get(wrapper, frozenset())
    while j < len(tokens):
        token = tokens[j]
        if token == "--":
            return j + 1
        if token.startswith("-") and token != "-":
            j += 2 if token in options_with_args and j + 1 < len(tokens) else 1
            continue
        if wrapper in {"env", "sudo", "doas"} and _ENV_ASSIGNMENT_RE.match(token):
            j += 1
            continue
        break
    if wrapper == "timeout" and j < len(tokens):
        j += 1
    return j


def _shell_command_is_destructive(tokens: List[str]) -> bool:
    tokens = [token for token in tokens if token not in {"(", ")"}]
    if not tokens:
        return False
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if _is_redirection(token):
            return False
        if _ENV_ASSIGNMENT_RE.match(token):
            index += 1
            continue
        break
    if index >= len(tokens):
        return False

    command = os.path.basename(tokens[index])
    args = tokens[index + 1 :]
    if command in _DELETE_MOVE_COMMANDS:
        return True
    if command == "find":
        if "-delete" in args:
            return True
        for offset, token in enumerate(args):
            if token in {"-exec", "-execdir", "-ok", "-okdir"}:
                return _shell_command_is_destructive(args[offset + 1 :])
        return False
    if command == "git":
        positional = [token for token in args if not token.startswith("-")]
        return bool(positional and positional[0] in {"rm", "mv"})
    if command == "rsync":
        return any(
            token in {"--delete", "--delete-before", "--delete-during", "--delete-after", "--remove-source-files"}
            for token in args
        )
    if command == "tar":
        return "--delete" in args
    if command in _SHELL_INTERPRETERS:
        for offset, token in enumerate(args[:-1]):
            if token in {"-c", "--command"}:
                return _shell_is_destructive(args[offset + 1])
        return False
    if command in _SCRIPT_INTERPRETERS:
        for offset, token in enumerate(args[:-1]):
            if token in {"-c", "-e", "--eval"}:
                code = args[offset + 1]
                return _python_is_destructive(code) or _shell_is_destructive(code)
        return False
    if command == "eval":
        return _shell_is_destructive(" ".join(args))
    if command == "command" and any(token in {"-v", "-V"} for token in args[:2]):
        return False
    if command in _WRAPPERS:
        next_index = _wrapper_command_index(tokens, index, command)
        if next_index >= len(tokens):
            return False
        return _shell_command_is_destructive(tokens[next_index:])
    return False


def _shell_is_destructive(command: str) -> bool:
    for line in command.splitlines():
        for segment in _shell_segments(_shell_tokens(line)):
            if _shell_command_is_destructive(segment):
                return True
    return False


def _python_is_destructive(code: str) -> bool:
    if not code:
        return False
    if _PYTHON_DELETE_MOVE_RE.search(code):
        return True
    return bool(_PYTHON_SHELL_CALL_RE.search(code) and _DESTRUCTIVE_WORD_RE.search(code))


def _panel_api_is_destructive(arguments: Optional[Dict[str, Any]]) -> bool:
    payload = arguments or {}
    method = str(payload.get("method", "GET")).upper()
    if method == "GET":
        return False
    if method == "DELETE":
        return True
    path = str(payload.get("path", "")).split("?", 1)[0].rstrip("/").lower()
    return bool(_PANEL_FILE_DELETE_MOVE_RE.search(path))


def requires_approval(name: str, arguments: Optional[Dict[str, Any]] = None) -> bool:
    policy = POLICY.get(name)
    if policy is None:
        return True
    if name == "panel_api":
        return _panel_api_is_destructive(arguments)
    if name == "shell":
        return _shell_is_destructive(str((arguments or {}).get("command", "")))
    if name == "python":
        return _python_is_destructive(str((arguments or {}).get("code", "")))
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
