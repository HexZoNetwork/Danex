"""Feature pack panel and tenant commands.

Brainstorm (problem -> design -> failure mode -> test) per command:

tenant-portal
    Problem: owners need one page for usage, limits, servers, and appeals.
    Design: read one JSON document, render self-contained HTML, and escape every
        interpolated value with ``html.escape`` before writing --output.
    Failure mode: a tenant name containing markup becomes stored XSS.
    Test: a ``<script>`` name appears escaped and the raw tag is absent.

plan-builder
    Problem: plans drift because CPU/RAM/disk/port/backup fields are free-form.
    Design: accept aliases, validate ranges, and return a normalized plan plus
        soft warnings (fractional CPU, disk smaller than RAM, no ports).
    Failure mode: a negative or non-numeric limit is accepted silently.
    Test: a good plan normalizes; bad values return ``ok=False`` with errors.

trial-keys
    Problem: trials must expire and must not leave usable keys in state.
    Design: issue an HMAC-SHA256 token over server/user/expiry metadata; persist
        only the token hash in JSONL. verify checks signature, expiry, and hash.
    Failure mode: a tampered, expired, or unregistered token is accepted.
    Test: issue/verify round-trip; tamper, expiry, and unknown state all fail.

server-transfer
    Problem: ownership changes need two approvals, state, and an audit trail.
    Design: validate server/from/to plus two distinct approvals; plan without
        --apply, and with --apply record the transfer and update owners.
    Failure mode: one approval or a self-transfer moves a server.
    Test: single/duplicate approvals fail; two approvals plan then apply.

ownership-dispute
    Problem: contested ownership needs evidence and a reasoned decision.
    Design: SQLite disputes with open/decide/list actions, evidence path hashes,
        and a stored decision reason. Mutations go through guard_apply.
    Failure mode: a second decision overwrites the first, or evidence vanishes.
    Test: open/list/decide flow, duplicate open, and double decide all covered.

subuser-guard
    Problem: risky permission combinations pass the panel form unnoticed.
    Design: normalize Pterodactyl permission keys and wildcards, then flag
        full control + file write + database access and related pairs.
    Failure mode: ``*`` or ``control.*`` plus write/database is treated as safe.
    Test: dangerous maps flag; a read-only map is clean.

status-page
    Problem: operators want panel, node, challenge, and DB health in one view.
    Design: render self-contained HTML from JSON checks with status, latency, and
        timestamp; overall status is the worst normalized check.
    Failure mode: one down check is hidden by healthy siblings.
    Test: one down check forces an overall down page; fields are escaped.

extension-pack
    Problem: extensions ship with broken or incomplete manifests.
    Design: read a directory with ``pterodactyl-extension.json``, validate the
        required name/version keys plus optional id, author, and panel range,
        then zip the manifest and files into a ``.pteroext`` --output.
    Failure mode: a manifest missing ``version`` still produces a package.
    Test: a valid directory packages with manifest and files; bad manifests fail.
"""

from __future__ import annotations

import base64
import hmac
import html
import json
import os
import re
import secrets
import sqlite3
import time
import zipfile
from pathlib import Path
from typing import Any

from .common import (
    Context,
    FeatureError,
    append_jsonl,
    atomic_write,
    hmac_hex,
    iso_after,
    now_iso,
    parse_duration,
    read_json,
    read_jsonl,
    require_input,
    safe_name,
    sha256_file,
    sha256_text,
    write_json,
)

TRIAL_PREFIX = "dnt1"
TRIAL_MIN_SECRET = 16
TRIAL_MAX_SECONDS = 90 * 86400


def _load_document(ctx: Context) -> dict[str, Any]:
    path = Path(require_input(ctx))
    if not path.is_file():
        raise FeatureError(f"input does not exist: {path}")
    try:
        document = read_json(path)
    except json.JSONDecodeError as exc:
        raise FeatureError(f"input is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise FeatureError(f"input is unreadable: {exc}") from exc
    if not isinstance(document, dict):
        raise FeatureError("input must be a JSON object")
    return document


def _as_int(value: Any, field: str, errors: list[str]) -> int | None:
    if isinstance(value, bool) or value is None:
        errors.append(f"{field} must be an integer")
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
        return int(value.strip())
    errors.append(f"{field} must be an integer, got {value!r}")
    return None


def _pick(source: dict[str, Any], names: tuple[str, ...]) -> tuple[str, Any] | tuple[None, None]:
    for name in names:
        if name in source:
            return name, source[name]
    return None, None


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _percent(used: Any, limit: Any) -> str:
    if isinstance(used, bool) or isinstance(limit, bool):
        return ""
    try:
        used_value = float(used)
        limit_value = float(limit)
    except (TypeError, ValueError):
        return ""
    if limit_value <= 0:
        return ""
    return f"{used_value / limit_value * 100:.1f}%"


def _html_page(title: str, body: str) -> str:
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{_esc(title)}</title>\n"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#111;}"
        "table{border-collapse:collapse;margin:1rem 0;}"
        "th,td{border:1px solid #ccc;padding:.4rem .7rem;text-align:left;}"
        "th{background:#f2f2f2;}.muted{color:#666;}"
        ".operational,.up{color:#0a7d32;}.degraded,.warn{color:#9a6700;}"
        ".down,.fail{color:#b42318;}.unknown{color:#555;}</style>\n"
        "</head>\n<body>\n"
        f"{body}\n"
        "</body>\n</html>\n"
    )


def _write_output(ctx: Context, default_parts: tuple[str, ...], page: str) -> Path:
    output = Path(ctx.output) if ctx.output else ctx.state_path(*default_parts)
    atomic_write(output, page)
    return output


def cmd_tenant_portal(ctx: Context) -> dict[str, Any]:
    document = _load_document(ctx)
    tenant = document.get("tenant", "tenant")
    if isinstance(tenant, dict):
        tenant_name = str(tenant.get("name") or tenant.get("id") or "tenant")
        tenant_id = str(tenant.get("id") or "")
    else:
        tenant_name = str(tenant)
        tenant_id = ""
    servers = document.get("servers", []) or []
    usage = document.get("usage", {}) or {}
    limits = document.get("limits", {}) or {}
    appeals = document.get("appeals", []) or []
    if not isinstance(servers, list):
        raise FeatureError("servers must be a list")
    if not isinstance(appeals, list):
        raise FeatureError("appeals must be a list")
    if not isinstance(usage, dict) or not isinstance(limits, dict):
        raise FeatureError("usage and limits must be objects")

    usage_rows = []
    for key in sorted(set(usage) | set(limits)):
        usage_rows.append(
            "<tr>"
            f"<td>{_esc(key)}</td>"
            f"<td>{_esc(usage.get(key, ''))}</td>"
            f"<td>{_esc(limits.get(key, ''))}</td>"
            f"<td>{_esc(_percent(usage.get(key), limits.get(key)))}</td>"
            "</tr>"
        )
    usage_table = (
        "<table><thead><tr><th>Metric</th><th>Used</th><th>Limit</th><th>%</th>"
        "</tr></thead><tbody>" + "".join(usage_rows) + "</tbody></table>"
    )

    server_rows = []
    for item in servers:
        if not isinstance(item, dict):
            raise FeatureError("each server must be an object")
        server_rows.append(
            "<tr>"
            f"<td>{_esc(item.get('name', 'server'))}</td>"
            f"<td>{_esc(item.get('uuid', ''))}</td>"
            f"<td>{_esc(item.get('status', ''))}</td>"
            "</tr>"
        )
    servers_table = (
        "<table><thead><tr><th>Name</th><th>UUID</th><th>Status</th></tr></thead>"
        "<tbody>" + "".join(server_rows) + "</tbody></table>"
    )

    appeal_rows = []
    for item in appeals:
        if not isinstance(item, dict):
            raise FeatureError("each appeal must be an object")
        appeal_rows.append(
            "<tr>"
            f"<td>{_esc(item.get('id', ''))}</td>"
            f"<td>{_esc(item.get('subject', item.get('reason', '')))}</td>"
            f"<td>{_esc(item.get('status', 'open'))}</td>"
            f"<td>{_esc(item.get('opened_at', ''))}</td>"
            "</tr>"
        )
    appeals_table = (
        "<table><thead><tr><th>ID</th><th>Subject</th><th>Status</th><th>Opened</th>"
        "</tr></thead><tbody>" + "".join(appeal_rows) + "</tbody></table>"
    )

    identity = f" <span class=\"muted\">({_esc(tenant_id)})</span>" if tenant_id else ""
    body = (
        f"<h1>Tenant portal: {_esc(tenant_name)}{identity}</h1>\n"
        "<h2>Usage and limits</h2>\n" + usage_table + "\n"
        "<h2>Servers</h2>\n" + servers_table + "\n"
        "<h2>Appeals</h2>\n" + appeals_table + "\n"
        f"<p class=\"muted\">Generated {_esc(now_iso())}</p>"
    )
    page = _html_page(f"Tenant portal: {tenant_name}", body)
    plan = ctx.guard_apply(f"write tenant portal for {tenant_name}")
    if plan:
        return plan
    output = _write_output(ctx, ("portal", f"{safe_name(tenant_name)}.html"), page)
    ctx.audit("tenant-portal.render", output=str(output), servers=len(servers), appeals=len(appeals))
    return ctx.result(
        "tenant portal rendered",
        output=str(output),
        tenant=tenant_name,
        servers=len(servers),
        appeals=len(appeals),
        bytes=len(page.encode("utf-8")),
    )


PLAN_FIELDS = {
    "cpu": ("cpu", "cpu_limit", "cores", "cpu_percent"),
    "memory": ("memory", "ram", "ram_mb", "memory_mb", "memory_limit"),
    "disk": ("disk", "disk_mb", "storage", "disk_space"),
    "ports": ("ports", "allocations", "port_limit", "port_allocations"),
    "backups": ("backups", "backup_limit", "backup_slots"),
}


def cmd_plan_builder(ctx: Context) -> dict[str, Any]:
    document = _load_document(ctx)
    source = document.get("plan") if isinstance(document.get("plan"), dict) else document
    if not isinstance(source, dict):
        raise FeatureError("plan must be an object")
    name = str(source.get("name") or document.get("name") or ctx.target or "plan").strip() or "plan"

    errors: list[str] = []
    warnings: list[str] = []
    values: dict[str, int | None] = {}
    for field, aliases in PLAN_FIELDS.items():
        _, raw = _pick(source, aliases)
        if raw is None:
            if field in {"cpu", "memory", "disk"}:
                errors.append(f"{field} is required")
                values[field] = None
            else:
                values[field] = 0
                warnings.append(f"{field} not set; defaulting to 0")
            continue
        values[field] = _as_int(raw, field, errors)

    cpu, memory, disk = values["cpu"], values["memory"], values["disk"]
    ports, backups = values["ports"], values["backups"]
    if cpu is not None and cpu <= 0:
        errors.append("cpu must be greater than zero")
    if memory is not None and memory <= 0:
        errors.append("memory must be greater than zero")
    if disk is not None and disk <= 0:
        errors.append("disk must be greater than zero")
    if ports is not None and ports < 0:
        errors.append("ports must not be negative")
    if backups is not None and backups < 0:
        errors.append("backups must not be negative")

    if cpu is not None and 0 < cpu <= 6400:
        if cpu % 100:
            warnings.append("cpu is not a multiple of 100; cores will be fractional")
        if cpu > 1600:
            warnings.append("cpu exceeds 16 cores")
    elif cpu is not None and cpu > 6400:
        errors.append("cpu exceeds 6400 (64 cores)")
    if memory is not None and 0 < memory <= 1048576:
        if memory % 128:
            warnings.append("memory is not a multiple of 128 MiB")
        if memory > 32768:
            warnings.append("memory exceeds 32 GiB")
    elif memory is not None and memory > 1048576:
        errors.append("memory exceeds 1048576 MiB")
    if disk is not None and 0 < disk <= 10485760:
        if memory is not None and memory > 0 and disk < memory:
            warnings.append("disk is smaller than memory; servers may fail to start")
        if disk > 1048576:
            warnings.append("disk exceeds 1 TiB")
    elif disk is not None and disk > 10485760:
        errors.append("disk exceeds 10485760 MiB")
    if ports is not None:
        if ports > 256:
            errors.append("ports exceeds 256")
        elif ports == 0:
            warnings.append("ports is 0; the server cannot accept connections")
    if backups is not None and backups > 128:
        errors.append("backups exceeds 128")

    if errors:
        return ctx.fail("plan invalid", name=name, errors=errors, warnings=warnings)

    normalized = {
        "name": name,
        "cpu": cpu,
        "memory": memory,
        "disk": disk,
        "ports": ports,
        "backups": backups,
    }
    output = None
    if ctx.output:
        plan = ctx.guard_apply(f"write plan to {ctx.output}")
        if plan:
            return plan
        output = str(Path(ctx.output))
        write_json(output, {"plan": normalized, "warnings": warnings, "validated_at": now_iso()})
    ctx.audit("plan-builder.validate", name=name, warnings=len(warnings))
    return ctx.result("plan validated", plan=normalized, warnings=warnings, output=output)


def _trial_secret(ctx: Context, create: bool = False) -> str | None:
    env_secret = os.environ.get("DANEX_TRIAL_SECRET", "").strip()
    if env_secret:
        if len(env_secret) < TRIAL_MIN_SECRET:
            raise FeatureError("DANEX_TRIAL_SECRET must be at least 16 characters")
        return env_secret
    path = ctx.state_path("trial-secret")
    if path.exists():
        secret = path.read_text(encoding="utf-8").strip()
        if len(secret) < TRIAL_MIN_SECRET:
            raise FeatureError("trial secret state is invalid")
        return secret
    if not create:
        return None
    secret = secrets.token_hex(32)
    atomic_write(path, secret + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return secret


def _b64encode(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def _b64decode(text: str) -> str:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding).decode("utf-8")


def _build_trial_token(secret: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    encoded = _b64encode(body)
    signature = hmac_hex(secret, encoded)
    return f"{TRIAL_PREFIX}.{encoded}.{signature}"


def _token_from_ctx(ctx: Context) -> str:
    if ctx.value:
        return ctx.value.strip()
    if not ctx.input:
        raise FeatureError("--value or --input is required to verify a trial key")
    path = Path(ctx.input)
    if not path.is_file():
        raise FeatureError(f"input does not exist: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("{"):
        try:
            document = json.loads(text)
        except json.JSONDecodeError as exc:
            raise FeatureError(f"input is not valid JSON: {exc}") from exc
        if isinstance(document, dict):
            token = document.get("token") or document.get("key")
            if token:
                return str(token).strip()
    if not text:
        raise FeatureError("trial key is empty")
    return text


def _issue_trial(ctx: Context) -> dict[str, Any]:
    document = _load_document(ctx) if ctx.input else {}
    server = str(document.get("server") or ctx.target or "").strip()
    user = str(document.get("user") or ctx.value or "").strip()
    if not server:
        raise FeatureError("a trial key needs a server (input.server or --target)")
    if not user:
        raise FeatureError("a trial key needs a user (input.user or --value)")
    expiry_text = document.get("expires") or document.get("ttl") or ctx.expires or "7d"
    seconds = parse_duration(str(expiry_text), 7 * 86400)
    if seconds <= 0 or seconds > TRIAL_MAX_SECONDS:
        raise FeatureError("trial expiry must be between 1 second and 90 days")

    plan = ctx.guard_apply(f"issue trial key for {server}/{user}")
    if plan:
        plan.update({"server": server, "user": user, "expires_in": seconds})
        return plan

    secret = _trial_secret(ctx, create=True)
    assert secret is not None
    issued = int(time.time())
    expires = issued + seconds
    payload = {
        "server": server,
        "user": user,
        "iat": issued,
        "exp": expires,
        "nonce": secrets.token_hex(8),
    }
    token = _build_trial_token(secret, payload)
    token_hash = sha256_text(token)
    record = {
        "token_hash": token_hash,
        "server": server,
        "user": user,
        "issued_at": now_iso(),
        "expires_at": iso_after(seconds),
        "iat": issued,
        "exp": expires,
        "nonce": payload["nonce"],
        "status": "active",
    }
    append_jsonl(ctx.state_path("trial_keys.jsonl"), record)
    ctx.audit("trial-keys.issue", server=server, user=user, token_hash=token_hash, expires_at=record["expires_at"])
    return ctx.result(
        "trial key issued",
        token=token,
        key=token,
        token_hash=token_hash,
        server=server,
        user=user,
        expires_at=record["expires_at"],
        expires_in=seconds,
    )


def _verify_trial(ctx: Context, token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != TRIAL_PREFIX:
        return ctx.fail("trial key is malformed")
    encoded, signature = parts[1], parts[2]
    secret = _trial_secret(ctx, create=False)
    if secret is None:
        return ctx.fail("trial key rejected", reason="no trial secret configured")
    expected = hmac_hex(secret, encoded)
    if not hmac.compare_digest(expected, signature):
        return ctx.fail("trial key signature mismatch")
    try:
        payload = json.loads(_b64decode(encoded))
    except (ValueError, json.JSONDecodeError):
        return ctx.fail("trial key payload is unreadable")
    if not isinstance(payload, dict):
        return ctx.fail("trial key payload is unreadable")
    expires = payload.get("exp")
    if not isinstance(expires, int) or isinstance(expires, bool):
        return ctx.fail("trial key has no expiry")
    if expires <= int(time.time()):
        return ctx.fail("trial key expired", expires_at=payload.get("expires_at") or expires)
    token_hash = sha256_text(token)
    ledger = ctx.state_path("trial_keys.jsonl")
    record = None
    if ledger.exists():
        for row in read_jsonl(ledger):
            if row.get("token_hash") == token_hash:
                record = row
                break
    if record is None:
        return ctx.fail("trial key is not registered", token_hash=token_hash)
    if record.get("status") != "active":
        return ctx.fail("trial key is not active", status=record.get("status"))
    if record.get("server") != payload.get("server") or record.get("user") != payload.get("user"):
        return ctx.fail("trial key metadata mismatch")
    document = _load_document(ctx) if ctx.input and Path(ctx.input).is_file() and Path(ctx.input).suffix == ".json" else {}
    if document:
        if document.get("server") and str(document["server"]) != payload.get("server"):
            return ctx.fail("trial key server mismatch", server=payload.get("server"))
        if document.get("user") and str(document["user"]) != payload.get("user"):
            return ctx.fail("trial key user mismatch", user=payload.get("user"))
    remaining = expires - int(time.time())
    return ctx.result(
        "trial key valid",
        server=payload.get("server"),
        user=payload.get("user"),
        expires_at=record.get("expires_at"),
        seconds_remaining=max(0, remaining),
        token_hash=token_hash,
        known=True,
    )


def cmd_trial_keys(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "issue").strip().lower()
    if action == "issue":
        return _issue_trial(ctx)
    if action == "verify":
        return _verify_trial(ctx, _token_from_ctx(ctx))
    raise FeatureError("--action must be issue or verify")


def _approval_names(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    names: list[str] = []
    for item in raw:
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            name = str(
                item.get("by")
                or item.get("approver")
                or item.get("user")
                or item.get("name")
                or ""
            ).strip()
        else:
            name = ""
        if name and name.casefold() not in {existing.casefold() for existing in names}:
            names.append(name)
    return names


def cmd_server_transfer(ctx: Context) -> dict[str, Any]:
    document = _load_document(ctx)
    server = str(document.get("server") or "").strip()
    source = str(document.get("from") or "").strip()
    destination = str(document.get("to") or "").strip()
    approvals = _approval_names(document.get("approvals"))
    errors: list[str] = []
    if not server:
        errors.append("server is required")
    if not source:
        errors.append("from owner is required")
    if not destination:
        errors.append("to owner is required")
    if source and destination and source.casefold() == destination.casefold():
        errors.append("from and to owners must differ")
    if len(approvals) < 2:
        errors.append("two distinct approvals are required")
    if destination and any(name.casefold() == destination.casefold() for name in approvals):
        errors.append("the receiving owner cannot approve their own transfer")
    if errors:
        return ctx.fail("transfer rejected", errors=errors, approvals=approvals)

    store = ctx.load_state("transfers.json", {}) or {}
    if not isinstance(store, dict):
        store = {}
    owners: dict[str, Any] = store["owners"] if isinstance(store.get("owners"), dict) else {}
    transfers: list[dict[str, Any]] = store["transfers"] if isinstance(store.get("transfers"), list) else []
    current_owner = owners.get(server)
    if current_owner and str(current_owner).casefold() != source.casefold():
        return ctx.fail(
            "current owner mismatch",
            server=server,
            expected=str(current_owner),
            supplied=source,
        )

    plan = ctx.guard_apply(f"transfer server {server} from {source} to {destination}")
    if plan:
        plan.update(
            {
                "server": server,
                "from": source,
                "to": destination,
                "approvals": approvals,
                "would_update_owner": destination,
            }
        )
        return plan

    record = {
        "id": f"xfer-{sha256_text(f'{server}|{source}|{destination}|{now_iso()}')[:12]}",
        "server": server,
        "from": source,
        "to": destination,
        "approvals": approvals,
        "reason": str(document.get("reason") or ""),
        "actor": str(document.get("actor") or ctx.value or "operator"),
        "status": "completed",
        "completed_at": now_iso(),
    }
    owners[server] = destination
    transfers.append(record)
    store["owners"] = owners
    store["transfers"] = transfers
    state_path = ctx.save_state("transfers.json", store)
    ctx.audit(
        "server-transfer.apply",
        transfer_id=record["id"],
        server=server,
        previous_owner=source,
        new_owner=destination,
        approvals=approvals,
    )
    return ctx.result(
        "server transfer completed",
        transfer_id=record["id"],
        server=server,
        **{"from": source, "to": destination},
        previous_owner=current_owner or source,
        approvals=approvals,
        status="completed",
        state=str(state_path),
    )


def _dispute_db(ctx: Context, create: bool = True, readonly: bool = False) -> sqlite3.Connection | None:
    database = ctx.state_path("disputes.db")
    if not database.exists() and not create:
        return None
    if readonly and database.exists():
        return sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS disputes ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "server TEXT NOT NULL,"
        "claimant TEXT NOT NULL,"
        "opened_by TEXT NOT NULL,"
        "status TEXT NOT NULL,"
        "evidence TEXT NOT NULL,"
        "decision TEXT NOT NULL DEFAULT '',"
        "reason TEXT NOT NULL DEFAULT '',"
        "opened_at TEXT NOT NULL,"
        "decided_at TEXT NOT NULL DEFAULT '')"
    )
    connection.commit()
    return connection


def _evidence_entries(raw: Any, errors: list[str]) -> list[dict[str, Any]]:
    if raw is None:
        raw = []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        errors.append("evidence must be a list of paths")
        return []
    entries: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, dict):
            path_text = str(item.get("path") or item.get("file") or "").strip()
            note = str(item.get("note") or "")
        else:
            path_text = str(item).strip()
            note = ""
        if not path_text:
            errors.append("evidence paths must not be empty")
            continue
        path = Path(path_text)
        entry = {
            "path": path_text,
            "note": note,
            "exists": path.exists(),
            "sha256": sha256_file(path) if path.is_file() else "",
        }
        entries.append(entry)
    if not entries and not errors:
        errors.append("at least one evidence path is required")
    return entries


def _dispute_row(row: Any) -> dict[str, Any]:
    try:
        evidence = json.loads(row[5]) if row[5] else []
    except json.JSONDecodeError:
        evidence = []
    return {
        "id": row[0],
        "server": row[1],
        "claimant": row[2],
        "opened_by": row[3],
        "status": row[4],
        "evidence": evidence,
        "decision": row[6],
        "reason": row[7],
        "opened_at": row[8],
        "decided_at": row[9],
    }


DISPUTE_COLUMNS = "id, server, claimant, opened_by, status, evidence, decision, reason, opened_at, decided_at"


def cmd_ownership_dispute(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "list").strip().lower()
    if action not in {"open", "decide", "list"}:
        raise FeatureError("--action must be open, decide, or list")
    connection = _dispute_db(ctx, create=False, readonly=True)
    if action == "list" and connection is None:
        return ctx.result(
            "disputes listed",
            count=0,
            disputes=[],
            database=str(ctx.state_path("disputes.db")),
        )
    try:
        if action == "open":
            document = _load_document(ctx)
            server = str(document.get("server") or ctx.target or "").strip()
            claimant = str(document.get("claimant") or "").strip()
            errors: list[str] = []
            if not server:
                errors.append("server is required")
            if not claimant:
                errors.append("claimant is required")
            evidence = _evidence_entries(document.get("evidence"), errors)
            if errors:
                return ctx.fail("dispute rejected", errors=errors)
            existing = None
            if connection is not None:
                existing = connection.execute(
                    "SELECT id FROM disputes WHERE server = ? AND status = 'open'", (server,)
                ).fetchone()
            if existing is not None:
                return ctx.fail("an open dispute already exists for this server", dispute_id=existing[0], server=server)

            plan = ctx.guard_apply(f"open ownership dispute for {server}")
            if plan:
                plan.update({"server": server, "claimant": claimant, "evidence": evidence})
                return plan

            if connection is not None:
                connection.close()
            connection = _dispute_db(ctx)
            assert connection is not None
            cursor = connection.execute(
                "INSERT INTO disputes (server, claimant, opened_by, status, evidence, opened_at)"
                " VALUES (?, ?, ?, 'open', ?, ?)",
                (
                    server,
                    claimant,
                    str(document.get("opened_by") or document.get("actor") or "operator"),
                    json.dumps(evidence, sort_keys=True),
                    now_iso(),
                ),
            )
            connection.commit()
            dispute_id = cursor.lastrowid
            ctx.audit("ownership-dispute.open", dispute_id=dispute_id, server=server, claimant=claimant)
            return ctx.result(
                "dispute opened",
                dispute_id=dispute_id,
                server=server,
                claimant=claimant,
                status="open",
                evidence=evidence,
                missing_evidence=[entry["path"] for entry in evidence if not entry["exists"]],
            )

        if action == "decide":
            document = _load_document(ctx)
            errors = []
            raw_id = document.get("id", ctx.target)
            dispute_id = _as_int(raw_id, "id", errors)
            decision = str(document.get("decision") or ctx.value or "").strip()
            reason = str(document.get("reason") or document.get("decision_reason") or "").strip()
            if not decision:
                errors.append("decision is required")
            if not reason:
                errors.append("decision reason is required")
            if errors:
                return ctx.fail("dispute decision rejected", errors=errors)
            if connection is None:
                return ctx.fail("dispute not found", dispute_id=dispute_id)
            row = connection.execute(
                f"SELECT {DISPUTE_COLUMNS} FROM disputes WHERE id = ?", (dispute_id,)
            ).fetchone()
            if row is None:
                return ctx.fail("dispute not found", dispute_id=dispute_id)
            if row[4] != "open":
                return ctx.fail("dispute is already decided", dispute_id=dispute_id, status=row[4])

            plan = ctx.guard_apply(f"decide ownership dispute {dispute_id}")
            if plan:
                plan.update({"dispute_id": dispute_id, "decision": decision})
                return plan

            connection.close()
            connection = _dispute_db(ctx)
            assert connection is not None
            decided_at = now_iso()
            connection.execute(
                "UPDATE disputes SET status = 'decided', decision = ?, reason = ?, decided_at = ?"
                " WHERE id = ?",
                (decision, reason, decided_at, dispute_id),
            )
            connection.commit()
            ctx.audit(
                "ownership-dispute.decide",
                dispute_id=dispute_id,
                decision=decision,
                decided_by=str(document.get("decided_by") or document.get("actor") or "operator"),
            )
            updated = connection.execute(
                f"SELECT {DISPUTE_COLUMNS} FROM disputes WHERE id = ?", (dispute_id,)
            ).fetchone()
            assert updated is not None
            return ctx.result("dispute decided", dispute=_dispute_row(updated), dispute_id=dispute_id, decision=decision, reason=reason)

        assert connection is not None
        query = f"SELECT {DISPUTE_COLUMNS} FROM disputes"
        params: list[Any] = []
        if ctx.target:
            query += " WHERE server = ?"
            params.append(ctx.target)
        query += " ORDER BY id ASC LIMIT ?"
        params.append(max(1, ctx.limit))
        rows = [_dispute_row(row) for row in connection.execute(query, params)]
        return ctx.result(
            "disputes listed",
            count=len(rows),
            disputes=rows,
            database=str(ctx.state_path("disputes.db")),
        )
    finally:
        if connection is not None:
            connection.close()


CONTROL_ACTIONS = {
    "control.console",
    "control.start",
    "control.stop",
    "control.restart",
    "control.kill",
}
FILE_WRITE = {
    "file.write",
    "file.update",
    "file.create",
    "file.delete",
    "file.archive",
    "file.sftp",
    "file.*",
}


def _flatten_permissions(raw: Any, prefix: str = "") -> set[str]:
    if isinstance(raw, dict):
        result: set[str] = set()
        for key, value in raw.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, dict):
                result |= _flatten_permissions(value, name)
            elif value:
                result.add(name.strip().lower())
        return result
    if isinstance(raw, list):
        return {str(item).strip().lower() for item in raw if str(item).strip()}
    raise FeatureError("permissions must be an object or a list")


def _permission_set(document: dict[str, Any]) -> set[str]:
    raw = document.get("permissions", document.get("permission", document))
    return _flatten_permissions(raw)


def _subuser_flags(permissions: set[str]) -> dict[str, bool]:
    wildcard = bool(permissions & {"*", "all", "all.*"})
    full_control = wildcard or "control.*" in permissions or "control.full" in permissions or CONTROL_ACTIONS <= permissions
    file_write = wildcard or bool(permissions & FILE_WRITE)
    database = wildcard or any(item == "database" or item.startswith("database.") for item in permissions)
    backup = wildcard or any(item == "backup" or item.startswith("backup.") for item in permissions)
    return {
        "wildcard": wildcard,
        "full_control": full_control,
        "file_write": file_write,
        "database": database,
        "backup": backup,
    }


def cmd_subuser_guard(ctx: Context) -> dict[str, Any]:
    document = _load_document(ctx)
    permissions = _permission_set(document)
    flags = _subuser_flags(permissions)
    findings: list[dict[str, Any]] = []

    def add(finding_id: str, severity: str, label: str) -> None:
        findings.append({"id": finding_id, "severity": severity, "label": label})

    if flags["full_control"] and flags["file_write"] and flags["database"]:
        add(
            "full-file-database",
            "high",
            "full control plus file write plus database access enables code and credential theft",
        )
    if flags["full_control"] and flags["file_write"]:
        add("full-file", "high", "full control plus file write allows arbitrary code changes")
    if flags["database"] and flags["file_write"]:
        add("database-file", "medium", "database access plus file write can exfiltrate credentials")
    if flags["full_control"] and flags["backup"]:
        add("full-backup", "medium", "full control plus backups allows restoring attacker data")
    if flags["wildcard"]:
        add("wildcard", "medium", "wildcard permission grants every panel capability")

    risky = bool(findings)
    if risky:
        ctx.audit("subuser-guard.flag", findings=[finding["id"] for finding in findings])
    return ctx.result(
        "subuser permissions are risky" if risky else "subuser permissions look safe",
        risky=risky,
        permissions=sorted(permissions),
        findings=findings,
    )


STATUS_ALIASES = {
    "operational": "operational",
    "ok": "operational",
    "up": "operational",
    "healthy": "operational",
    "pass": "operational",
    "degraded": "degraded",
    "warn": "degraded",
    "warning": "degraded",
    "partial": "degraded",
    "unknown": "unknown",
    "maintenance": "unknown",
    "down": "down",
    "fail": "down",
    "failed": "down",
    "offline": "down",
    "outage": "down",
    "error": "down",
}
STATUS_RANK = {"operational": 0, "degraded": 1, "unknown": 2, "down": 3}


def cmd_status_page(ctx: Context) -> dict[str, Any]:
    document = _load_document(ctx)
    checks = document.get("checks", [])
    if not isinstance(checks, list):
        raise FeatureError("checks must be a list")
    if not checks:
        return ctx.fail("at least one check is required")

    title = str(document.get("title") or "Service status")
    rows: list[str] = []
    counts = {"operational": 0, "degraded": 0, "unknown": 0, "down": 0}
    worst = "operational"
    for check in checks:
        if not isinstance(check, dict):
            raise FeatureError("each check must be an object")
        name = str(check.get("name") or "check")
        raw_status = str(check.get("status") or "unknown").strip().lower()
        status = STATUS_ALIASES.get(raw_status)
        if status is None:
            return ctx.fail("invalid status", check=name, status=raw_status)
        counts[status] += 1
        if STATUS_RANK[status] > STATUS_RANK[worst]:
            worst = status
        latency = check.get("latency_ms", check.get("latency", ""))
        timestamp = str(check.get("timestamp") or check.get("ts") or now_iso())
        detail = str(check.get("detail") or "")
        rows.append(
            "<tr>"
            f"<td>{_esc(name)}</td>"
            f"<td class=\"{status}\">{_esc(status)}</td>"
            f"<td>{_esc(latency)}</td>"
            f"<td>{_esc(timestamp)}</td>"
            f"<td>{_esc(detail)}</td>"
            "</tr>"
        )
    table = (
        "<table><thead><tr><th>Check</th><th>Status</th><th>Latency (ms)</th>"
        "<th>Timestamp</th><th>Detail</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )
    body = (
        f"<h1>{_esc(title)}</h1>\n"
        f"<p>Overall status: <strong class=\"{worst}\">{worst}</strong></p>\n"
        f"<p class=\"muted\">{counts['operational']} operational, {counts['degraded']} degraded, "
        f"{counts['unknown']} unknown, {counts['down']} down</p>\n"
        + table
        + f"\n<p class=\"muted\">Generated {_esc(now_iso())}</p>"
    )
    page = _html_page(title, body)
    plan = ctx.guard_apply(f"write status page {title}")
    if plan:
        return plan
    output = _write_output(ctx, ("status", "status.html"), page)
    ctx.audit("status-page.render", output=str(output), overall=worst, checks=len(checks))
    return ctx.result(
        "status page rendered",
        output=str(output),
        overall=worst,
        checks=len(checks),
        counts=counts,
    )


EXTENSION_MANIFEST = "pterodactyl-extension.json"
EXTENSION_PACKAGE_MANIFEST = "package-manifest.json"
EXTENSION_RESERVED = {EXTENSION_MANIFEST, EXTENSION_PACKAGE_MANIFEST}
EXTENSION_REQUIRED = ("name", "version")
EXTENSION_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
EXTENSION_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")


def _extension_author(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or value.get("email") or "").strip()
    return str(value or "").strip()


def _extension_files(source: Path, manifest: dict[str, Any], output: Path, errors: list[str]) -> list[Path]:
    root = source.resolve()
    declared = manifest.get("files")
    if declared is not None:
        if not isinstance(declared, list) or not declared:
            errors.append("files must be a non-empty list when provided")
            return []
        selected: list[Path] = []
        for entry in declared:
            text = str(entry).strip()
            if not text:
                errors.append("file entries must not be empty")
                continue
            relative = Path(text)
            if relative.is_absolute() or ".." in relative.parts:
                errors.append(f"file path escapes the extension directory: {text}")
                continue
            if relative.as_posix() in EXTENSION_RESERVED:
                errors.append(f"file path is reserved: {text}")
                continue
            original = root / relative
            if original.is_symlink():
                errors.append(f"symlinks are not allowed: {text}")
                continue
            candidate = original.resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                errors.append(f"file path escapes the extension directory: {text}")
                continue
            if not candidate.is_file():
                errors.append(f"file does not exist: {text}")
                continue
            selected.append(candidate)
        return selected

    selected = []
    for candidate in sorted(source.rglob("*")):
        if not candidate.is_file():
            continue
        relative = candidate.relative_to(source).as_posix()
        if relative in EXTENSION_RESERVED:
            continue
        if candidate.resolve() == output.resolve():
            continue
        if candidate.is_symlink():
            continue
        selected.append(candidate.resolve())
    return selected


def cmd_extension_pack(ctx: Context) -> dict[str, Any]:
    source = Path(require_input(ctx))
    if source.is_file() and source.name == EXTENSION_MANIFEST:
        source = source.parent
    if not source.is_dir():
        raise FeatureError(f"input must be a directory: {source}")
    manifest_path = source / EXTENSION_MANIFEST
    if not manifest_path.is_file():
        return ctx.fail("extension manifest is missing", manifest=str(manifest_path))
    try:
        manifest = read_json(manifest_path)
    except json.JSONDecodeError as exc:
        return ctx.fail("extension manifest is not valid JSON", error=str(exc))
    if not isinstance(manifest, dict):
        return ctx.fail("extension manifest must be an object")

    errors: list[str] = []
    missing = [key for key in EXTENSION_REQUIRED if not str(manifest.get(key, "")).strip()]
    if missing:
        errors.append("missing required keys: " + ", ".join(missing))
    identifier = str(manifest.get("id", "")).strip()
    if identifier and not EXTENSION_ID_RE.fullmatch(identifier):
        errors.append("id must be a lowercase slug (2-64 characters)")
    version = str(manifest.get("version", "")).strip()
    if version and not EXTENSION_VERSION_RE.fullmatch(version):
        errors.append("version must look like 1.2.3")
    if "author" in manifest and not _extension_author(manifest.get("author")):
        errors.append("author must be a non-empty string or object with a name")
    compatibility = manifest.get("panel", manifest.get("pterodactyl"))
    warnings: list[str] = []
    if compatibility is not None:
        minimum = compatibility.get("min") if isinstance(compatibility, dict) else compatibility
        match = re.search(r"\d+", str(minimum or ""))
        if match and int(match.group(0)) < 2:
            warnings.append("extension targets Pterodactyl 1.x; the pack is for 2.x")

    package = Path(ctx.output) if ctx.output else ctx.state_path(
        "extensions", f"{safe_name(identifier or str(manifest.get('name', 'extension')))}-{version or '0.0.0'}.pteroext"
    )
    if package.suffix.lower() != ".pteroext":
        package = Path(str(package) + ".pteroext")
    files = _extension_files(source, manifest, package, errors)
    if not files and not errors:
        errors.append("no files to package")
    if errors:
        return ctx.fail("extension manifest is invalid", errors=errors, warnings=warnings)

    plan = ctx.guard_apply(f"build extension {identifier}")
    if plan:
        return plan
    package.parent.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr(
            EXTENSION_MANIFEST,
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        )
        for path in files:
            relative = path.relative_to(source.resolve()).as_posix()
            payload = path.read_bytes()
            bundle.writestr(relative, payload)
            entries.append(
                {
                    "path": relative,
                    "bytes": len(payload),
                    "sha256": sha256_file(path),
                }
            )
        bundle.writestr(
            EXTENSION_PACKAGE_MANIFEST,
            json.dumps(
                {
                    "id": identifier,
                    "name": manifest.get("name"),
                    "version": version,
                    "built_at": now_iso(),
                    "files": entries,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
        )
    digest = sha256_file(package)
    ctx.audit("extension-pack.build", package=str(package), id=identifier, version=version, files=len(files))
    return ctx.result(
        "extension packaged",
        output=str(package),
        id=identifier,
        name=manifest.get("name"),
        version=version,
        files=len(files),
        bytes=package.stat().st_size,
        sha256=digest,
        warnings=warnings,
    )


COMMANDS = {
    "tenant-portal": cmd_tenant_portal,
    "plan-builder": cmd_plan_builder,
    "trial-keys": cmd_trial_keys,
    "server-transfer": cmd_server_transfer,
    "ownership-dispute": cmd_ownership_dispute,
    "subuser-guard": cmd_subuser_guard,
    "status-page": cmd_status_page,
    "extension-pack": cmd_extension_pack,
}
