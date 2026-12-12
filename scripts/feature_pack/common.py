"""Shared helpers for the Danex feature pack.

Every feature is a small, testable first slice. Commands that mutate state must
go through ``Context.guard_apply`` so the default is a plan, not an action.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


class FeatureError(RuntimeError):
    """A feature could not complete with the supplied inputs."""


def now() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now().isoformat(timespec="seconds")


def parse_duration(value: str | None, default: int = 0) -> int:
    if not value:
        return default
    text = str(value).strip().lower()
    if text.isdigit():
        return int(text)
    match = re.fullmatch(r"(\d+)\s*([smhdw])", text)
    if not match:
        raise FeatureError(f"invalid duration: {value!r}")
    amount = int(match.group(1))
    unit = match.group(2)
    return amount * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit]


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if text.isdigit():
        return datetime.fromtimestamp(int(text), tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise FeatureError(f"invalid timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def iso_after(seconds: int) -> str:
    return (now() + timedelta(seconds=seconds)).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hmac_hex(secret: str, message: str) -> str:
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def atomic_write(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = data.encode("utf-8") if isinstance(data, str) else data
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def read_text(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def read_json(path: str | Path) -> Any:
    return json.loads(read_text(path))


def write_json(path: str | Path, data: Any) -> None:
    atomic_write(Path(path), json.dumps(data, indent=2, sort_keys=True) + "\n")


@contextmanager
def state_lock(state_dir: str | Path):
    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / ".state.lock"
    with lock_path.open("a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(read_text(path).splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise FeatureError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise FeatureError(f"{path}:{line_number}: expected an object")
        rows.append(value)
    return rows


def append_jsonl(path: str | Path, data: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(data, sort_keys=True) + "\n")


def parse_csv_rows(path: str | Path) -> list[dict[str, str]]:
    import csv

    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path: str | Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "") for key in fields})
    atomic_write(Path(path), buffer.getvalue())


SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key|auth[_-]?key|authorization|bearer)"
    r"(\s*[:=]\s*)([^\s,;]+)"
)

JSON_SECRET_RE = re.compile(
    r'(?i)("(?:password|passwd|pwd|token|secret|api[_-]?key|auth[_-]?key|authorization)"\s*:\s*")([^"]*)(")'
)


def redact_text(text: str) -> str:
    text = SECRET_RE.sub(r"\1\2[REDACTED]", text)
    text = JSON_SECRET_RE.sub(r"\1[REDACTED]\3", text)
    text = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+=*", "Bearer [REDACTED]", text)
    return text


def run_process(command: str | list[str], timeout: int = 60, env: dict[str, str] | None = None) -> dict[str, Any]:
    shell = isinstance(command, str)
    try:
        result = subprocess.run(
            command,
            shell=shell,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, **(env or {})},
        )
    except FileNotFoundError as exc:
        raise FeatureError(f"command not found: {exc.filename}") from exc
    except subprocess.TimeoutExpired as exc:
        raise FeatureError(f"command timed out after {timeout}s") from exc
    return {
        "command": command if isinstance(command, str) else " ".join(command),
        "returncode": result.returncode,
        "stdout": result.stdout[-20000:],
        "stderr": result.stderr[-20000:],
    }


def http_request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 10,
    insecure: bool = False,
) -> dict[str, Any]:
    request = urllib.request.Request(url, data=body, method=method.upper())
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    context = ssl._create_unverified_context() if insecure else ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            payload = response.read(2 * 1024 * 1024)
            return {
                "status": response.status,
                "headers": dict(response.headers.items()),
                "body": payload.decode("utf-8", "replace"),
            }
    except urllib.error.HTTPError as exc:
        payload = exc.read(2 * 1024 * 1024)
        return {
            "status": exc.code,
            "headers": dict(exc.headers.items()) if exc.headers else {},
            "body": payload.decode("utf-8", "replace"),
        }
    except urllib.error.URLError as exc:
        raise FeatureError(f"request failed: {exc.reason}") from exc


def tls_certificate(host: str, port: int = 443, timeout: int = 5) -> dict[str, Any]:
    context = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as raw:
        with context.wrap_socket(raw, server_hostname=host) as tls:
            cert = tls.getpeercert()
            return {
                "host": host,
                "port": port,
                "subject": cert.get("subject", []),
                "issuer": cert.get("issuer", []),
                "not_before": cert.get("notBefore"),
                "not_after": cert.get("notAfter"),
                "san": cert.get("subjectAltName", []),
                "cipher": tls.cipher()[0] if tls.cipher() else "",
                "version": tls.version(),
            }


def format_bytes(value: int | float) -> str:
    amount = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(amount) < 1024 or unit == "TiB":
            return f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.1f} TiB"


def safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", value.strip())
    return cleaned.strip("-") or "item"


def require_input(ctx: "Context") -> str:
    if not ctx.input:
        raise FeatureError("--input is required")
    return ctx.input


def input_paths(ctx: "Context") -> list[Path]:
    raw = require_input(ctx)
    path = Path(raw)
    if path.is_dir():
        return sorted(item for item in path.rglob("*") if item.is_file())
    return [path]


def json_from_input(ctx: "Context", default: Any = None) -> Any:
    if ctx.input:
        return read_json(ctx.input)
    if default is not None:
        return default
    raise FeatureError("--input is required")


@dataclass
class Context:
    feature: str
    state_dir: Path
    apply: bool = False
    json_output: bool = False
    input: str | None = None
    output: str | None = None
    target: str | None = None
    value: str | None = None
    action: str | None = None
    format: str = "text"
    limit: int = 100
    since: str | None = None
    until: str | None = None
    expires: str | None = None

    def __post_init__(self) -> None:
        self.state_dir = Path(self.state_dir)

    def state_path(self, *parts: str) -> Path:
        return self.state_dir.joinpath(*parts)

    def load_state(self, name: str, default: Any = None) -> Any:
        path = self.state_path(name)
        if not path.exists():
            return default
        try:
            return read_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            raise FeatureError(f"state is unreadable: {path}: {exc}") from exc

    def save_state(self, name: str, data: Any) -> Path:
        path = self.state_path(name)
        with state_lock(self.state_dir):
            write_json(path, data)
        return path

    def update_state(self, name: str, default: Any, mutator: Any) -> Any:
        path = self.state_path(name)
        with state_lock(self.state_dir):
            current = default
            if path.exists():
                try:
                    current = read_json(path)
                except (OSError, json.JSONDecodeError) as exc:
                    raise FeatureError(f"state is unreadable: {path}: {exc}") from exc
            data = mutator(current)
            write_json(path, data)
            return data

    def audit(self, event: str, **data: Any) -> None:
        with state_lock(self.state_dir):
            append_jsonl(
                self.state_path("audit.jsonl"),
                {"ts": now_iso(), "feature": self.feature, "event": event, **data},
            )

    def result(self, message: str, **data: Any) -> dict[str, Any]:
        return {"ok": True, "feature": self.feature, "message": message, **data}

    def fail(self, message: str, **data: Any) -> dict[str, Any]:
        return {"ok": False, "feature": self.feature, "message": message, **data}

    def guard_apply(self, action: str) -> dict[str, Any] | None:
        if self.apply:
            return None
        return self.result(f"plan only: {action}", applied=False, dry_run=True)
