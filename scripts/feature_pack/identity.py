"""Identity feature pack commands.

Brainstorm per command: problem, design, failure mode, test.

passkey
    Problem: admins need a phishing-resistant step-up without storing passwords
    in Danex. Design: issue a random challenge into state, then verify a base64
    signature over that exact challenge with ``openssl dgst -sha256 -verify``.
    Failure: missing/expired challenge, bad base64, missing key, or a signature
    that does not verify returns ``ok=False``. Test: RSA sign/verify plus a
    tampered signature and a dry-run challenge.

session-guard
    Problem: a stolen admin cookie works from any address. Design: HMAC the IP
    and user-agent with a per-state secret and compare fingerprints in constant
    time. Failure: a changed IP or user-agent produces a different HMAC and a
    mismatch result. Test: same inputs match, changed IP fails, secret persists.

access-review
    Problem: admins and API keys accumulate without periodic review. Design:
    flatten users and keys into CSV rows with stale-use and risk notes. Failure:
    malformed input is rejected; unparseable timestamps become review risks.
    Test: admin, key, stale row, and risk text all appear in the CSV.

two-person-rule
    Problem: one compromised admin can reboot or delete alone. Design: SQLite
    requests plus distinct approver votes, with an expiry on every request.
    Failure: self-approval, duplicate approval, missing request, and expired
    requests are refused. Test: request, one vote, duplicate, second vote,
    status, and an immediately expired request.

impersonation-guard
    Problem: admin impersonation is often unbounded and unaudited. Design:
    HMAC-signed tokens carrying subject, actor, reason, and expiry. Failure:
    malformed, tampered, or expired tokens fail verification. Test: issue,
    verify, tamper, expire, and dry-run issue.

support-pin
    Problem: support staff ask users for passwords to prove identity. Design:
    a six-digit PIN stored only as a salted PBKDF2 hash with expiry, attempt
    count, and lockout. Failure: wrong PIN consumes an attempt, expiry and
    lockout refuse even a correct PIN. Test: issue, wrong, right, replay,
    expiry, and lockout.

api-keys
    Problem: the admin and control APIs need scoped, expiring machine keys.
    Design: ``dnx_<id>_<secret>`` keys where state stores only the secret hash
    and metadata. Failure: malformed, tampered, expired, unknown, or
    under-scoped keys fail. Test: issue, verify, scope denial, tamper, list
    without hashes, expiry, and dry-run issue.

break-glass-audit
    Problem: break-glass terminal sessions are not tamper-evident. Design:
    append transcript hashes to a hash-chained JSONL ledger in state. Failure:
    a changed record, broken prev link, or bad sequence fails verification.
    Test: record two transcripts, verify, tamper one row, verify fails.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from .common import (
    Context,
    FeatureError,
    append_jsonl,
    atomic_write,
    hmac_hex,
    iso_after,
    now,
    now_iso,
    parse_duration,
    parse_time,
    read_json,
    read_jsonl,
    require_input,
    run_process,
    sha256_file,
    sha256_text,
    write_csv_rows,
)

ADMIN_ROLES = {"admin", "administrator", "owner", "root", "superuser", "super-admin"}
STALE_DAYS = 90


def _input_json(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        return {}
    data = read_json(ctx.input)
    if not isinstance(data, dict):
        raise FeatureError("input JSON must be an object")
    return data


def _ensure_state_dir(ctx: Context) -> Path:
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    return ctx.state_dir


def _state_secret(ctx: Context, name: str) -> str:
    path = ctx.state_path(name)
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = secrets.token_hex(32)
    atomic_write(path, value + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return value


def _is_expired(value: str | None) -> bool:
    if not value:
        return False
    try:
        parsed = parse_time(value)
    except FeatureError:
        return True
    return parsed is None or parsed <= now()


def _expiry_iso(ctx: Context, data: dict[str, Any], default_seconds: int) -> str:
    raw = ctx.expires if ctx.expires is not None else data.get("expires", data.get("expires_at"))
    if raw is None or str(raw).strip() == "":
        return iso_after(default_seconds)
    text = str(raw).strip()
    if "T" in text or text.count("-") >= 2:
        target = parse_time(text)
        seconds = int((target - now()).total_seconds()) if target else 0
    else:
        seconds = parse_duration(text, default_seconds)
    return iso_after(max(0, seconds))


def _b64url_encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _decode_signature(value: str) -> bytes:
    text = "".join(value.split())
    try:
        return base64.b64decode(text, validate=True)
    except Exception:
        try:
            return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
        except Exception as exc:
            raise FeatureError(f"invalid base64 signature: {exc}") from exc


def cmd_passkey(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "challenge").lower()
    data = _input_json(ctx)
    if action == "challenge":
        plan = ctx.guard_apply("issue passkey challenge")
        if plan:
            return plan
        record = {
            "challenge": secrets.token_urlsafe(32),
            "subject": str(data.get("subject") or ctx.target or "unknown"),
            "created_at": now_iso(),
            "expires_at": _expiry_iso(ctx, data, 300),
        }
        path = ctx.save_state("passkey_challenge.json", record)
        ctx.audit("passkey.challenge", subject=record["subject"])
        return ctx.result(
            "passkey challenge issued",
            challenge=record["challenge"],
            subject=record["subject"],
            expires_at=record["expires_at"],
            state=str(path),
        )
    if action != "verify":
        raise FeatureError("--action must be challenge or verify")
    record = ctx.load_state("passkey_challenge.json")
    if not isinstance(record, dict) or not record.get("challenge"):
        return ctx.fail("no active passkey challenge", verified=False)
    if _is_expired(record.get("expires_at")):
        return ctx.fail("passkey challenge expired", verified=False, expired=True)
    public_key = (
        data.get("public_key")
        or data.get("public_key_path")
        or data.get("public_key_file")
        or data.get("pubkey")
        or data.get("pubkey_path")
        or data.get("key")
    )
    signature = (
        data.get("signature")
        or data.get("signature_b64")
        or data.get("signature_base64")
        or data.get("sig")
    )
    if ctx.value:
        try:
            value_is_path = Path(ctx.value).exists()
        except OSError:
            value_is_path = False
        if not public_key:
            if value_is_path:
                public_key = ctx.value
            elif not signature:
                signature = ctx.value
            else:
                public_key = ctx.value
        elif not signature and not value_is_path:
            signature = ctx.value
    if not public_key:
        raise FeatureError("public key path is required (input JSON public_key or --value)")
    if not signature:
        raise FeatureError("signature is required (input JSON signature or --value)")
    key_path = Path(str(public_key))
    if not key_path.is_file():
        return ctx.fail(f"public key not found: {key_path}", verified=False)
    try:
        signature_bytes = _decode_signature(str(signature))
    except FeatureError as exc:
        return ctx.fail(str(exc), verified=False)
    _ensure_state_dir(ctx)
    with tempfile.TemporaryDirectory(prefix="passkey-", dir=str(ctx.state_dir)) as tmp:
        signature_path = Path(tmp) / "signature.bin"
        signature_path.write_bytes(signature_bytes)
        challenge_path = Path(tmp) / "challenge.txt"
        challenge_path.write_bytes(record["challenge"].encode("utf-8"))
        result = run_process(
            [
                "openssl",
                "dgst",
                "-sha256",
                "-verify",
                str(key_path),
                "-signature",
                str(signature_path),
                str(challenge_path),
            ],
            timeout=30,
        )
    if result["returncode"] != 0:
        detail = (result["stderr"] or result["stdout"]).strip()
        return ctx.fail("signature verification failed", verified=False, reason=detail)
    ctx.state_path("passkey_challenge.json").unlink(missing_ok=True)
    ctx.audit("passkey.verify", subject=record.get("subject"))
    return ctx.result("passkey verified", verified=True, subject=record.get("subject"))


def cmd_session_guard(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "fingerprint").lower()
    data = _input_json(ctx)
    ip = str(data.get("ip") or data.get("remote_addr") or "").strip()
    user_agent = str(data.get("user_agent") or data.get("ua") or "").strip()
    if not ip:
        raise FeatureError("ip is required")
    if not user_agent:
        raise FeatureError("user_agent is required")
    if action not in {"fingerprint", "verify"}:
        raise FeatureError("--action must be fingerprint or verify")
    if not ctx.state_path("session_guard.secret").exists():
        plan = ctx.guard_apply("initialize session guard secret")
        if plan:
            return plan
    secret = _state_secret(ctx, "session_guard.secret")
    fingerprint = hmac_hex(secret, f"{ip}\n{user_agent}")
    if action == "fingerprint":
        return ctx.result(
            "session fingerprint",
            ip=ip,
            user_agent=user_agent,
            fingerprint=fingerprint,
        )
    supplied = str(data.get("fingerprint") or ctx.value or "").strip()
    if not supplied:
        raise FeatureError("fingerprint is required")
    if not hmac.compare_digest(supplied, fingerprint):
        ctx.audit("session.mismatch", ip=ip, user_agent=user_agent)
        return ctx.fail("session fingerprint mismatch", matched=False, ip=ip)
    return ctx.result("session fingerprint matched", matched=True, ip=ip)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [value]


def _first(item: dict[str, Any], *names: str) -> str:
    for name in names:
        value = item.get(name)
        if value not in (None, ""):
            return str(value)
    return ""


def _parse_used(value: str) -> tuple[str, int | None]:
    if not value:
        return "", None
    try:
        used = parse_time(value)
    except FeatureError:
        return value, None
    if used is None:
        return value, None
    days = int((now() - used).total_seconds() // 86400)
    return value, days


def _normalize_users(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, dict):
        items = []
        for key, value in raw.items():
            if isinstance(value, dict):
                items.append({"name": key, **value})
            elif isinstance(value, str):
                items.append({"name": key, "role": value})
            else:
                items.append({"name": key})
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        raise FeatureError("users must be a list or object")
    users: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict):
            users.append(item)
        elif isinstance(item, str):
            users.append({"name": item})
    return users


def _normalize_keys(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, dict):
        items = []
        for key, value in raw.items():
            if isinstance(value, dict):
                items.append({"id": key, **value})
            elif isinstance(value, str):
                items.append({"id": key, "scopes": value})
            else:
                items.append({"id": key})
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        raise FeatureError("keys must be a list or object")
    return [item for item in items if isinstance(item, dict)]


def cmd_access_review(ctx: Context) -> dict[str, Any]:
    data = _input_json(ctx)
    users = _normalize_users(data.get("users")) + _normalize_users(data.get("admins"))
    keys = (
        _normalize_keys(data.get("keys"))
        + _normalize_keys(data.get("api_keys"))
        + _normalize_keys(data.get("node_keys"))
    )
    try:
        stale_days = int(data.get("stale_days") or STALE_DAYS)
    except (TypeError, ValueError) as exc:
        raise FeatureError("stale_days must be an integer") from exc
    rows: list[dict[str, Any]] = []
    stale_count = 0
    admin_count = 0
    for user in users:
        subject = _first(user, "name", "username", "email", "user", "id") or "unknown"
        roles = [str(role).lower() for role in _as_list(user.get("roles") or user.get("role"))]
        admin = any(role in ADMIN_ROLES for role in roles) or bool(user.get("is_admin") or user.get("admin"))
        last_used, days = _parse_used(_first(user, "last_used", "last_login", "last_active", "last_seen"))
        risks: list[str] = []
        if admin:
            admin_count += 1
            if not (user.get("mfa") or user.get("two_factor") or user.get("totp")):
                risks.append("admin without MFA")
        if not last_used:
            risks.append("no recorded last use")
            stale = True
        elif days is not None and days > stale_days:
            risks.append(f"stale last_used ({days}d)")
            stale = True
        elif days is None:
            risks.append("unparseable last_used")
            stale = False
        else:
            stale = False
        if stale:
            stale_count += 1
        rows.append(
            {
                "type": "admin" if admin else "user",
                "subject": subject,
                "role": ",".join(roles),
                "last_used": last_used,
                "days_stale": "" if days is None else str(days),
                "scopes": "",
                "expires": _first(user, "expires", "expires_at"),
                "risk": "; ".join(risks),
            }
        )
    for key in keys:
        subject = _first(key, "owner", "subject", "user", "name", "id") or "unknown"
        scopes = [str(scope).lower() for scope in _as_list(key.get("scopes") or key.get("scope"))]
        last_used, days = _parse_used(_first(key, "last_used", "last_login", "last_active", "last_seen"))
        expires = _first(key, "expires", "expires_at")
        risks = []
        if "*" in scopes or "admin" in scopes:
            risks.append("broad scope")
        if not expires:
            risks.append("key without expiry")
        elif _is_expired(expires):
            risks.append("expired key still present")
        if not last_used:
            risks.append("key never used")
            stale = True
        elif days is not None and days > stale_days:
            risks.append(f"stale key last_used ({days}d)")
            stale = True
        elif days is None:
            risks.append("unparseable last_used")
            stale = False
        else:
            stale = False
        if stale:
            stale_count += 1
        rows.append(
            {
                "type": "key",
                "subject": subject,
                "role": "",
                "last_used": last_used,
                "days_stale": "" if days is None else str(days),
                "scopes": ",".join(scopes),
                "expires": expires,
                "risk": "; ".join(risks),
            }
        )
    fields = ["type", "subject", "role", "last_used", "days_stale", "scopes", "expires", "risk"]
    if ctx.output:
        plan = ctx.guard_apply(f"write access review to {ctx.output}")
        if plan:
            return plan
        write_csv_rows(ctx.output, rows, fields)
    ctx.audit("access_review", admins=admin_count, keys=len(keys), stale=stale_count, output=ctx.output or "")
    return ctx.result(
        "access review ready",
        admins=admin_count,
        keys=len(keys),
        stale=stale_count,
        rows=rows,
        output=ctx.output or "",
    )


def _approvals_connection(ctx: Context, create: bool = True) -> sqlite3.Connection | None:
    path = ctx.state_path("approvals.db")
    if not path.exists() and not create:
        return None
    _ensure_state_dir(ctx)
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS requests (
            id TEXT PRIMARY KEY,
            action TEXT NOT NULL,
            subject TEXT,
            requester TEXT,
            reason TEXT,
            created_at TEXT,
            expires_at TEXT,
            status TEXT
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS votes (
            request_id TEXT NOT NULL,
            approver TEXT NOT NULL,
            created_at TEXT,
            UNIQUE(request_id, approver)
        )
        """
    )
    return connection


def _approval_votes(connection: sqlite3.Connection, request_id: str) -> list[str]:
    return [
        row[0]
        for row in connection.execute(
            "SELECT approver FROM votes WHERE request_id = ? ORDER BY rowid",
            (request_id,),
        )
    ]


def _approval_summary(row: tuple[Any, ...], votes: list[str]) -> dict[str, Any]:
    return {
        "id": row[0],
        "request_id": row[0],
        "action": row[1],
        "subject": row[2],
        "requester": row[3],
        "reason": row[4],
        "created_at": row[5],
        "expires_at": row[6],
        "status": row[7],
        "approvals": votes,
        "approvers": votes,
        "approval_count": len(votes),
        "required": 2,
        "remaining": max(0, 2 - len(votes)),
    }


def cmd_two_person_rule(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "status").lower()
    data = _input_json(ctx)
    if action == "request":
        plan = ctx.guard_apply("create two-person approval request")
        if plan:
            return plan
        request_id = str(data.get("id") or data.get("request_id") or secrets.token_hex(8))
        request_action = str(
            data.get("action") or data.get("request_action") or data.get("name") or "unspecified"
        )
        subject = str(data.get("subject") or ctx.target or "unspecified")
        requester = str(
            data.get("requester") or data.get("actor") or os.environ.get("USER") or "unknown"
        )
        reason = str(data.get("reason") or ctx.value or "")
        created_at = now_iso()
        expires_at = _expiry_iso(ctx, data, 86400)
        connection = _approvals_connection(ctx)
        assert connection is not None
        try:
            connection.execute(
                "INSERT INTO requests (id, action, subject, requester, reason, created_at, expires_at, status)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (request_id, request_action, subject, requester, reason, created_at, expires_at, "pending"),
            )
            connection.commit()
        except sqlite3.IntegrityError:
            connection.close()
            return ctx.fail(f"approval request already exists: {request_id}", id=request_id)
        connection.close()
        ctx.audit("two_person.request", id=request_id, action=request_action, subject=subject, requester=requester)
        return ctx.result(
            "approval requested",
            id=request_id,
            request_id=request_id,
            action=request_action,
            subject=subject,
            requester=requester,
            reason=reason,
            expires_at=expires_at,
            status="pending",
            approvals=[],
            approvers=[],
            approval_count=0,
            required=2,
            remaining=2,
        )
    if action == "approve":
        request_id = str(data.get("id") or data.get("request_id") or ctx.target or "")
        approver = str(data.get("approver") or data.get("actor") or ctx.value or "")
        if not request_id:
            raise FeatureError("request id is required (--target or input id)")
        if not approver:
            raise FeatureError("approver is required")
        plan = ctx.guard_apply(f"approve request {request_id}")
        if plan:
            return plan
        connection = _approvals_connection(ctx)
        assert connection is not None
        row = connection.execute(
            "SELECT id, action, subject, requester, reason, created_at, expires_at, status"
            " FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if row is None:
            connection.close()
            return ctx.fail("approval request not found", id=request_id)
        if row[7] == "approved":
            votes = _approval_votes(connection, request_id)
            connection.close()
            return ctx.fail("approval request already approved", id=request_id, approvals=votes)
        if _is_expired(row[6]):
            connection.execute("UPDATE requests SET status = 'expired' WHERE id = ?", (request_id,))
            connection.commit()
            votes = _approval_votes(connection, request_id)
            connection.close()
            return ctx.fail("approval request expired", id=request_id, expires_at=row[6], approvals=votes)
        if approver == row[3]:
            votes = _approval_votes(connection, request_id)
            connection.close()
            return ctx.fail("requester cannot approve their own request", id=request_id, approvals=votes)
        try:
            connection.execute(
                "INSERT INTO votes (request_id, approver, created_at) VALUES (?, ?, ?)",
                (request_id, approver, now_iso()),
            )
        except sqlite3.IntegrityError:
            votes = _approval_votes(connection, request_id)
            connection.close()
            return ctx.fail("approver already recorded", id=request_id, approver=approver, approvals=votes)
        votes = _approval_votes(connection, request_id)
        status = "approved" if len(votes) >= 2 else "pending"
        connection.execute("UPDATE requests SET status = ? WHERE id = ?", (status, request_id))
        connection.commit()
        row = connection.execute(
            "SELECT id, action, subject, requester, reason, created_at, expires_at, status"
            " FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        connection.close()
        summary = _approval_summary(row, votes)
        ctx.audit("two_person.approve", id=request_id, approver=approver, status=status)
        message = "approval complete" if status == "approved" else "approval recorded"
        return ctx.result(message, **summary)
    if action != "status":
        raise FeatureError("--action must be request, approve, or status")
    request_id = str(data.get("id") or data.get("request_id") or ctx.target or "")
    connection = _approvals_connection(ctx, create=False)
    if connection is None:
        if request_id:
            return ctx.fail("approval request not found", id=request_id)
        return ctx.result("approval requests listed", requests=[], count=0)
    assert connection is not None
    if request_id:
        row = connection.execute(
            "SELECT id, action, subject, requester, reason, created_at, expires_at, status"
            " FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if row is None:
            connection.close()
            return ctx.fail("approval request not found", id=request_id)
        votes = _approval_votes(connection, request_id)
        connection.close()
        summary = _approval_summary(row, votes)
        if _is_expired(row[6]) and summary["status"] == "pending":
            summary["status"] = "expired"
        return ctx.result("approval status", **summary)
    rows = connection.execute(
        "SELECT id, action, subject, requester, reason, created_at, expires_at, status"
        " FROM requests ORDER BY created_at DESC LIMIT ?",
        (max(1, ctx.limit),),
    ).fetchall()
    requests = []
    for row in rows:
        summary = _approval_summary(row, _approval_votes(connection, row[0]))
        if _is_expired(row[6]) and summary["status"] == "pending":
            summary["status"] = "expired"
        requests.append(summary)
    connection.close()
    return ctx.result("approval requests listed", requests=requests, count=len(requests))


def _impersonation_secret(ctx: Context) -> str:
    return _state_secret(ctx, "impersonation.secret")


def cmd_impersonation_guard(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "verify").lower()
    data = _input_json(ctx)
    if action == "issue":
        plan = ctx.guard_apply("issue impersonation token")
        if plan:
            return plan
        subject = str(data.get("subject") or ctx.target or "")
        if not subject:
            raise FeatureError("subject is required (--target or input subject)")
        secret = _impersonation_secret(ctx)
        actor = str(data.get("actor") or data.get("admin") or os.environ.get("USER") or "unknown")
        reason = str(data.get("reason") or ctx.value or "unspecified")
        expires_at = _expiry_iso(ctx, data, 1800)
        payload = {
            "subject": subject,
            "sub": subject,
            "actor": actor,
            "reason": reason,
            "expiry": expires_at,
            "exp": expires_at,
            "iat": now_iso(),
            "nonce": secrets.token_hex(8),
        }
        encoded = _b64url_encode(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        token = f"dnx_imp.{encoded}.{hmac_hex(secret, encoded)}"
        ctx.audit("impersonation.issue", subject=subject, actor=actor, reason=reason, expires_at=expires_at)
        return ctx.result(
            "impersonation token issued",
            token=token,
            subject=subject,
            actor=actor,
            reason=reason,
            expires_at=expires_at,
        )
    if action != "verify":
        raise FeatureError("--action must be issue or verify")
    token = str(data.get("token") or ctx.value or "")
    if not token:
        raise FeatureError("token is required (--value or input token)")
    if not ctx.state_path("impersonation.secret").exists():
        return ctx.fail("no impersonation signing key; issue a token first", valid=False)
    secret = _impersonation_secret(ctx)
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "dnx_imp":
        return ctx.fail("malformed impersonation token", valid=False)
    encoded, signature = parts[1], parts[2]
    if not hmac.compare_digest(signature, hmac_hex(secret, encoded)):
        return ctx.fail("invalid impersonation token signature", valid=False)
    try:
        payload = json.loads(_b64url_decode(encoded).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        return ctx.fail(f"malformed impersonation token payload: {exc}", valid=False)
    if not isinstance(payload, dict):
        return ctx.fail("malformed impersonation token payload", valid=False)
    subject = payload.get("subject") or payload.get("sub")
    expires_at = payload.get("expiry") or payload.get("exp")
    if not subject:
        return ctx.fail("impersonation token is missing a subject", valid=False)
    if not expires_at:
        return ctx.fail("impersonation token is missing an expiry", valid=False)
    if _is_expired(str(expires_at)):
        return ctx.fail("impersonation token expired", valid=False, expired=True)
    return ctx.result(
        "impersonation token valid",
        valid=True,
        subject=subject,
        actor=payload.get("actor"),
        reason=payload.get("reason"),
        expires_at=expires_at,
    )


def _pin_hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()


def _support_pins(ctx: Context) -> dict[str, dict[str, Any]]:
    pins = ctx.load_state("support_pins.json", {})
    if not isinstance(pins, dict):
        raise FeatureError("support PIN state is corrupt")
    return pins


def cmd_support_pin(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "verify").lower()
    data = _input_json(ctx)
    if action == "issue":
        plan = ctx.guard_apply("issue support PIN")
        if plan:
            return plan
        subject = str(data.get("subject") or ctx.target or "default")
        pin = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(16)
        try:
            max_attempts = int(data.get("max_attempts") or 5)
        except (TypeError, ValueError) as exc:
            raise FeatureError("max_attempts must be an integer") from exc
        record = {
            "subject": subject,
            "salt": salt,
            "hash": _pin_hash(pin, salt),
            "attempts": 0,
            "max_attempts": max(1, max_attempts),
            "created_at": now_iso(),
            "expires_at": _expiry_iso(ctx, data, 900),
        }
        pins = _support_pins(ctx)
        pins[subject] = record
        ctx.save_state("support_pins.json", pins)
        ctx.audit("support_pin.issue", subject=subject, expires_at=record["expires_at"])
        return ctx.result(
            "support PIN issued",
            pin=pin,
            subject=subject,
            expires_at=record["expires_at"],
            attempts_remaining=record["max_attempts"],
        )
    if action != "verify":
        raise FeatureError("--action must be issue or verify")
    pin = str(data.get("pin") or ctx.value or "").strip()
    if not pin:
        raise FeatureError("pin is required (--value or input pin)")
    pins = _support_pins(ctx)
    subject = str(data.get("subject") or ctx.target or "")
    if subject:
        record = pins.get(subject)
    elif len(pins) == 1:
        subject, record = next(iter(pins.items()))
    else:
        raise FeatureError("subject is required when multiple support PINs exist")
    if not isinstance(record, dict):
        return ctx.fail("no active support PIN for subject", verified=False, subject=subject)
    if _is_expired(record.get("expires_at")):
        pins.pop(subject, None)
        ctx.save_state("support_pins.json", pins)
        return ctx.fail("support PIN expired", verified=False, expired=True, subject=subject)
    max_attempts = int(record.get("max_attempts") or 5)
    attempts = int(record.get("attempts") or 0)
    if attempts >= max_attempts:
        return ctx.fail("support PIN locked", verified=False, locked=True, subject=subject)
    if not hmac.compare_digest(_pin_hash(pin, str(record.get("salt") or "")), str(record.get("hash") or "")):
        attempts += 1
        record["attempts"] = attempts
        if attempts >= max_attempts:
            record["locked_at"] = now_iso()
        pins[subject] = record
        ctx.save_state("support_pins.json", pins)
        locked = attempts >= max_attempts
        ctx.audit("support_pin.fail", subject=subject, attempts=attempts, locked=locked)
        return ctx.fail(
            "support PIN locked" if locked else "invalid support PIN",
            verified=False,
            subject=subject,
            attempts_remaining=max(0, max_attempts - attempts),
            locked=locked,
        )
    pins.pop(subject, None)
    ctx.save_state("support_pins.json", pins)
    ctx.audit("support_pin.verify", subject=subject)
    return ctx.result("support PIN verified", verified=True, subject=subject)


API_KEY_ID_RE = re.compile(r"^[0-9a-f]{6,32}$")


def _parse_api_key(key: str) -> tuple[str, str] | None:
    if not key.startswith("dnx_"):
        return None
    key_id, separator, secret = key[4:].partition("_")
    if not separator or not secret or not API_KEY_ID_RE.fullmatch(key_id):
        return None
    return key_id, secret


def _scopes(value: Any) -> list[str]:
    scopes = [str(scope).strip().lower() for scope in _as_list(value) if str(scope).strip()]
    return scopes or ["read"]


def _scope_allows(scopes: list[str], required: str) -> bool:
    wanted = required.strip().lower()
    for scope in scopes:
        if scope == "*" or scope == wanted:
            return True
        if scope.endswith("*") and wanted.startswith(scope[:-1]):
            return True
    return False


def _api_keys(ctx: Context) -> list[dict[str, Any]]:
    keys = ctx.load_state("api_keys.json", [])
    if not isinstance(keys, list):
        raise FeatureError("API key state is corrupt")
    return [key for key in keys if isinstance(key, dict)]


def cmd_api_keys(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "list").lower()
    data = _input_json(ctx)
    if action == "issue":
        plan = ctx.guard_apply("issue API key")
        if plan:
            return plan
        key_id = secrets.token_hex(6)
        secret = secrets.token_urlsafe(24)
        scope_source = data.get("scopes") or data.get("scope")
        name_source = data.get("name") or data.get("label")
        if not scope_source and ctx.value:
            candidate = str(ctx.value).strip()
            tokens = [token.strip().lower() for token in candidate.replace(" ", ",").split(",") if token.strip()]
            known = {"read", "write", "admin", "*"}
            if tokens and all(token in known or token.endswith("*") for token in tokens):
                scope_source = candidate
            elif not name_source:
                name_source = candidate
        scopes = _scopes(scope_source or ["read"])
        subject = str(data.get("subject") or data.get("owner") or ctx.target or "unknown")
        name = str(name_source or key_id)
        record = {
            "id": key_id,
            "name": name,
            "subject": subject,
            "scopes": scopes,
            "hash": sha256_text(secret),
            "created_at": now_iso(),
            "expires_at": _expiry_iso(ctx, data, 30 * 86400),
        }
        keys = _api_keys(ctx)
        keys.append(record)
        ctx.save_state("api_keys.json", keys)
        ctx.audit("api_key.issue", id=key_id, subject=subject, scopes=scopes)
        return ctx.result(
            "API key issued",
            key=f"dnx_{key_id}_{secret}",
            id=key_id,
            name=name,
            subject=subject,
            scopes=scopes,
            expires_at=record["expires_at"],
        )
    if action == "verify":
        key = str(data.get("key") or data.get("api_key") or ctx.value or "").strip()
        if not key:
            raise FeatureError("API key is required (--value or input key)")
        match = _parse_api_key(key)
        if match is None:
            return ctx.fail("malformed API key", valid=False)
        key_id, secret = match
        record = next((item for item in _api_keys(ctx) if item.get("id") == key_id), None)
        if record is None:
            return ctx.fail("API key not found", valid=False)
        if _is_expired(str(record.get("expires_at") or "")):
            return ctx.fail("API key expired", valid=False, expired=True)
        if not hmac.compare_digest(sha256_text(secret), str(record.get("hash") or "")):
            return ctx.fail("invalid API key", valid=False)
        required_scopes = _as_list(
            data.get("required_scope") or data.get("scope") or data.get("scopes")
        )
        scopes = [str(scope) for scope in record.get("scopes") or []]
        for required in required_scopes:
            wanted = str(required).strip()
            if wanted and not _scope_allows(scopes, wanted):
                return ctx.fail(
                    f"API key is missing scope: {wanted}",
                    valid=False,
                    missing_scope=wanted,
                    scopes=scopes,
                )
        return ctx.result(
            "API key valid",
            valid=True,
            id=key_id,
            name=record.get("name"),
            subject=record.get("subject"),
            scopes=scopes,
            expires_at=record.get("expires_at"),
        )
    if action != "list":
        raise FeatureError("--action must be issue, verify, or list")
    subject = str(data.get("subject") or ctx.target or "")
    rows = []
    for record in _api_keys(ctx):
        if subject and record.get("subject") != subject:
            continue
        row = {
            "id": record.get("id"),
            "name": record.get("name"),
            "subject": record.get("subject"),
            "scopes": record.get("scopes") or [],
            "created_at": record.get("created_at"),
            "expires_at": record.get("expires_at"),
            "expired": _is_expired(str(record.get("expires_at") or "")),
        }
        rows.append(row)
    rows.sort(key=lambda item: str(item.get("created_at") or ""))
    return ctx.result("API keys listed", keys=rows[: max(1, ctx.limit)], count=len(rows))


def _chain_hash(record: dict[str, Any]) -> str:
    body = {key: value for key, value in record.items() if key != "hash"}
    return sha256_text(json.dumps(body, sort_keys=True, separators=(",", ":")))


def cmd_break_glass_audit(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "verify").lower()
    chain_path = ctx.state_path("break_glass_chain.jsonl")
    if action == "record":
        transcript = Path(require_input(ctx))
        if not transcript.is_file():
            raise FeatureError(f"transcript does not exist: {transcript}")
        plan = ctx.guard_apply(f"record break-glass transcript {transcript.name}")
        if plan:
            return plan
        records = read_jsonl(chain_path) if chain_path.exists() else []
        previous = str(records[-1].get("hash") or "") if records else ""
        record = {
            "seq": len(records),
            "ts": now_iso(),
            "actor": os.environ.get("USER", "unknown"),
            "subject": str(ctx.target or transcript.stem),
            "reason": str(ctx.value or "break-glass"),
            "transcript": str(transcript),
            "transcript_sha256": sha256_file(transcript),
            "prev": previous,
        }
        record["hash"] = _chain_hash(record)
        append_jsonl(chain_path, record)
        ctx.audit("break_glass.record", seq=record["seq"], hash=record["hash"], transcript=str(transcript))
        return ctx.result(
            "break-glass transcript recorded",
            seq=record["seq"],
            hash=record["hash"],
            prev=record["prev"],
            transcript=str(transcript),
            transcript_sha256=record["transcript_sha256"],
            chain=str(chain_path),
        )
    if action != "verify":
        raise FeatureError("--action must be record or verify")
    try:
        records = read_jsonl(chain_path) if chain_path.exists() else []
    except FeatureError as exc:
        return ctx.fail(f"break-glass chain is unreadable: {exc}", valid=False)
    previous = ""
    for index, record in enumerate(records):
        if record.get("prev") != previous:
            return ctx.fail(
                f"break-glass chain broken at record {index}: prev hash mismatch",
                valid=False,
                broken_at=index,
                reason="prev mismatch",
            )
        try:
            sequence = int(record.get("seq", index))
        except (TypeError, ValueError):
            sequence = -1
        if sequence != index:
            return ctx.fail(
                f"break-glass chain broken at record {index}: sequence mismatch",
                valid=False,
                broken_at=index,
                reason="sequence mismatch",
            )
        expected = _chain_hash(record)
        if not hmac.compare_digest(str(record.get("hash") or ""), expected):
            return ctx.fail(
                f"break-glass chain broken at record {index}: hash mismatch",
                valid=False,
                broken_at=index,
                reason="hash mismatch",
            )
        previous = expected
    return ctx.result(
        "break-glass chain verified",
        valid=True,
        records=len(records),
        head=previous,
        chain=str(chain_path),
    )


COMMANDS = {
    "passkey": cmd_passkey,
    "session-guard": cmd_session_guard,
    "access-review": cmd_access_review,
    "two-person-rule": cmd_two_person_rule,
    "impersonation-guard": cmd_impersonation_guard,
    "support-pin": cmd_support_pin,
    "api-keys": cmd_api_keys,
    "break-glass-audit": cmd_break_glass_audit,
}
