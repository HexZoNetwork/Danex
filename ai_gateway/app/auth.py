import hashlib
import hmac
import time
from typing import Optional

from fastapi import HTTPException, Request

from . import config


def signature(secret: str, user: str, timestamp: str, method: str, path: str) -> str:
    payload = f"{user}|{timestamp}|{method.upper()}|{path}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_request(request: Request, user: Optional[str] = None, path: Optional[str] = None) -> str:
    if not config.SHARED_SECRET:
        raise HTTPException(status_code=503, detail="gateway secret is not configured")

    header_user = request.headers.get("x-hexai-user", "")
    timestamp = request.headers.get("x-hexai-ts", "")
    supplied = request.headers.get("x-hexai-signature", "")
    if not header_user or not timestamp or not supplied:
        raise HTTPException(status_code=401, detail="missing gateway signature")

    if user is not None and header_user != user:
        raise HTTPException(status_code=403, detail="user mismatch")

    try:
        ts = int(timestamp)
    except ValueError:
        raise HTTPException(status_code=401, detail="bad gateway timestamp")

    if abs(time.time() - ts) > config.AUTH_WINDOW_SECONDS:
        raise HTTPException(status_code=401, detail="expired gateway signature")

    target = path if path is not None else request.url.path
    expected = signature(config.SHARED_SECRET, header_user, timestamp, request.method, target)
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=401, detail="bad gateway signature")

    return header_user


def signed_headers(user: str, method: str, path: str) -> dict:
    ts = str(int(time.time()))
    return {
        "x-hexai-user": user,
        "x-hexai-ts": ts,
        "x-hexai-signature": signature(config.SHARED_SECRET, user, ts, method, path),
    }
