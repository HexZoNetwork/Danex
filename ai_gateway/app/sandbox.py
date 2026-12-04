import hashlib
import hmac
import time
from typing import Any, Dict, Optional

import httpx

from . import config


class SandboxError(Exception):
    pass


def _headers(user: str, path: str) -> Dict[str, str]:
    if not config.SANDBOX_SECRET:
        raise SandboxError("sandbox secret is not configured")
    timestamp = str(int(time.time()))
    signature = hmac.new(
        config.SANDBOX_SECRET.encode(),
        f"{user}|{timestamp}|POST|{path}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return {
        "Content-Type": "application/json",
        "X-HexAI-User": user,
        "X-HexAI-Ts": timestamp,
        "X-HexAI-Signature": signature,
    }


async def run(user: str, language: str, code: str, timeout: Optional[int] = None) -> Dict[str, Any]:
    if not config.ENABLE_SANDBOX:
        raise SandboxError("sandbox is disabled")
    if not code.strip():
        raise SandboxError("empty command")
    limit = max(5, min(config.SANDBOX_TIMEOUT, int(timeout or config.SANDBOX_TIMEOUT)))
    payload = {
        "user": user,
        "language": language,
        "code": code[:60000],
        "timeout": limit,
    }
    path = "/run"
    try:
        async with httpx.AsyncClient(timeout=limit + 30) as client:
            response = await client.post(
                config.SANDBOX_URL + path,
                headers=_headers(user, path),
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise SandboxError(f"sandbox runner unreachable: {type(exc).__name__}") from exc
    if response.status_code >= 400:
        raise SandboxError(f"sandbox runner error {response.status_code}: {response.text[:500]}")
    try:
        data = response.json()
    except ValueError as exc:
        raise SandboxError("sandbox runner returned invalid JSON") from exc
    return data
