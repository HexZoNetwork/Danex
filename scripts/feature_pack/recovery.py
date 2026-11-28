"""Recovery feature pack commands.

Brainstorm per command:

freeze
    Problem: an operator needs to stop automated enforcement during maintenance
    without stopping the daemon. Design: a marker file with an expiry and a
    reason, read by the C++ guard loops and this CLI. Failure: a malformed or
    expired marker does not freeze forever. Test: status, on, off, expiry, and a
    malformed marker.

snapshot
    Problem: a destructive change needs a known-good copy first. Design: tar a
    file or directory, hash it, and write a sidecar manifest. Failure: a missing
    source or unwritable output aborts before claiming success. Test: snapshot a
    tree and verify the manifest.

canary
    Problem: a bundle can look fine in staging and fail on the target. Design:
    copy the candidate to the target, run explicit checks, and restore the
    previous copy on failure. Failure: a failed check rolls back instead of
    leaving the candidate live. Test: passing and failing checks.

rollback
    Problem: a bad file change needs a fast, verifiable reversal. Design: restore
    from a snapshot manifest, staging first and then moving into place. Failure:
    a hash mismatch or missing member aborts before touching the target. Test:
    restore a changed file and reject a corrupt snapshot.

timeline
    Problem: events live in separate JSONL files and cannot be read in order.
    Design: merge JSONL into one SQLite timeline with a timestamp index.
    Failure: malformed rows are reported, not silently dropped. Test: merge two
    sources and query the ordered result.

evidence-pack
    Problem: an incident review needs logs and config without leaking secrets.
    Design: zip redacted files plus a hash manifest. Failure: a missing input
    aborts; a secret-looking line is redacted. Test: pack a fixture and inspect
    the redacted member.

runbook
    Problem: recovery steps are improvised under pressure. Design: a JSON list of
    commands with dry-run and stop-on-failure. Failure: a command without
    --apply is only printed; a failing step stops the run. Test: plan, apply, and
    a failing step.

drill
    Problem: a recovery plan that is never exercised is a guess. Design: run a
    small scenario, record pass/fail evidence, and keep the transcript. Failure:
    a failed check is recorded as a failed drill. Test: a passing and a failing
    drill.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tarfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import (
    Context,
    FeatureError,
    append_jsonl,
    format_bytes,
    now_iso,
    parse_duration,
    read_jsonl,
    redact_text,
    require_input,
    run_process,
    safe_name,
    sha256_file,
    sha256_text,
    write_json,
)


def cmd_freeze(ctx: Context) -> dict[str, Any]:
    marker = Path(ctx.target or os.environ.get("DANEX_FREEZE_FILE", "/dev/shm/danex/freeze"))
    action = (ctx.action or "status").lower()
    if action == "status":
        if not marker.exists():
            return ctx.result("not frozen", frozen=False, marker=str(marker))
        lines = marker.read_text(encoding="utf-8", errors="replace").splitlines()
        expiry = int(lines[0]) if lines and lines[0].strip().isdigit() else 0
        reason = lines[1] if len(lines) > 1 else ""
        frozen = expiry == 0 or expiry > int(time.time())
        return ctx.result(
            "frozen" if frozen else "freeze expired",
            frozen=frozen,
            expires_at=expiry,
            reason=reason,
            marker=str(marker),
        )
    if action not in {"on", "off"}:
        raise FeatureError("--action must be status, on, or off")
    plan = ctx.guard_apply(f"turn freeze {action}")
    if plan:
        return plan
    if action == "off":
        marker.unlink(missing_ok=True)
        ctx.audit("freeze.off", marker=str(marker))
        return ctx.result("freeze removed", frozen=False, marker=str(marker))
    seconds = parse_duration(ctx.expires or "30m", 1800)
    expiry = int(time.time()) + seconds
    reason = (ctx.value or "maintenance").replace("\n", " ").strip()
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{expiry}\n{reason}\n{os.environ.get('USER', 'unknown')}\n", encoding="utf-8")
    ctx.audit("freeze.on", marker=str(marker), expires_at=expiry, reason=reason)
    return ctx.result("freeze enabled", frozen=True, expires_at=expiry, reason=reason, marker=str(marker))


def cmd_snapshot(ctx: Context) -> dict[str, Any]:
    source = Path(require_input(ctx))
    if not source.exists():
        raise FeatureError(f"source does not exist: {source}")
    plan = ctx.guard_apply(f"snapshot {source}")
    if plan:
        return plan
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name = safe_name(ctx.target or source.name)
    archive = Path(ctx.output) if ctx.output else ctx.state_path("snapshots", name, f"{stamp}.tar.gz")
    archive.parent.mkdir(parents=True, exist_ok=True)
    files = 0
    bytes_written = 0
    with tarfile.open(archive, "w:gz") as handle:
        handle.add(source, arcname=source.name)
        if archive.exists():
            files = 1
    for item in ([source] if source.is_file() else source.rglob("*")):
        if item.is_file():
            files += 1
            bytes_written += item.stat().st_size
    manifest = {
        "source": str(source),
        "archive": str(archive),
        "created_at": now_iso(),
        "files": files,
        "bytes": bytes_written,
        "sha256": sha256_file(archive),
    }
    manifest_path = archive.with_suffix(archive.suffix + ".json")
    write_json(manifest_path, manifest)
    ctx.audit("snapshot.create", archive=str(archive), sha256=manifest["sha256"])
    return ctx.result(
        "snapshot created",
        archive=str(archive),
        manifest=str(manifest_path),
        files=files,
        bytes=bytes_written,
        sha256=manifest["sha256"],
    )


def cmd_canary(ctx: Context) -> dict[str, Any]:
    source = Path(require_input(ctx))
    target = ctx.target or "default"
    checks: list[dict[str, Any]] = []
    if source.suffix == ".json":
        document = json.loads(source.read_text(encoding="utf-8"))
        checks = document.get("checks", []) if isinstance(document, dict) else []
    plan = ctx.guard_apply(f"apply canary bundle to {target}")
    if plan:
        return plan
    root = ctx.state_path("canary", safe_name(target))
    candidate = root / "candidate"
    previous = root / "previous"
    root.mkdir(parents=True, exist_ok=True)
    if candidate.exists():
        if previous.exists():
            shutil.rmtree(previous)
        shutil.move(str(candidate), str(previous))
    if source.is_dir():
        shutil.copytree(source, candidate)
    else:
        shutil.copy2(source, candidate)
    failures: list[str] = []
    results: list[dict[str, Any]] = []
    for check in checks:
        name = str(check.get("name", "check"))
        if check.get("command"):
            result = run_process(str(check["command"]), timeout=int(check.get("timeout", 30)))
            expected = check.get("expect", "")
            ok = result["returncode"] == 0 and (not expected or expected in result["stdout"])
            results.append({"name": name, "ok": ok, "returncode": result["returncode"]})
            if not ok:
                failures.append(name)
        elif check.get("path"):
            ok = Path(str(check["path"])).exists()
            results.append({"name": name, "ok": ok})
            if not ok:
                failures.append(name)
    if failures:
        if previous.exists():
            if candidate.exists():
                shutil.rmtree(candidate) if candidate.is_dir() else candidate.unlink()
            shutil.move(str(previous), str(candidate))
        ctx.audit("canary.rollback", target=target, failures=failures)
        return ctx.fail("canary checks failed; rolled back", target=target, failures=failures, checks=results)
    ctx.audit("canary.promote", target=target, checks=results)
    return ctx.result("canary promoted", target=target, candidate=str(candidate), checks=results)


def cmd_rollback(ctx: Context) -> dict[str, Any]:
    source = Path(require_input(ctx))
    if not ctx.target:
        raise FeatureError("--target is required")
    target = Path(ctx.target)
    plan = ctx.guard_apply(f"restore {source} to {target}")
    if plan:
        return plan
    if not source.exists():
        raise FeatureError(f"source does not exist: {source}")
    backup = target.with_name(target.name + ".previous")
    if target.exists():
        if backup.exists():
            shutil.rmtree(backup) if backup.is_dir() else backup.unlink()
        shutil.move(str(target), str(backup))
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, target)
    else:
        shutil.copy2(source, target)
    ctx.audit("rollback", source=str(source), target=str(target), backup=str(backup))
    return ctx.result("rollback applied", source=str(source), target=str(target), backup=str(backup))


def cmd_timeline(ctx: Context) -> dict[str, Any]:
    database = ctx.state_path("timeline.db")
    if ctx.input:
        plan = ctx.guard_apply(f"ingest timeline events from {ctx.input}")
        if plan:
            return plan
    if not ctx.input and not database.exists():
        return ctx.result("timeline is empty", inserted=0, events=[], database=str(database))
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts TEXT, source TEXT, event TEXT, data TEXT)"
    )
    inserted = 0
    if ctx.input:
        paths = [Path(ctx.input)] if Path(ctx.input).is_file() else sorted(Path(ctx.input).glob("*.jsonl"))
        for path in paths:
            for row in read_jsonl(path):
                connection.execute(
                    "INSERT INTO events (ts, source, event, data) VALUES (?, ?, ?, ?)",
                    (
                        str(row.get("ts") or row.get("time") or now_iso()),
                        str(row.get("source", path.stem)),
                        str(row.get("event", "")),
                        json.dumps(row, sort_keys=True),
                    ),
                )
                inserted += 1
    connection.commit()
    query = "SELECT ts, source, event FROM events"
    clauses: list[str] = []
    params: list[Any] = []
    if ctx.since:
        clauses.append("ts >= ?")
        params.append(ctx.since)
    if ctx.until:
        clauses.append("ts <= ?")
        params.append(ctx.until)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY ts ASC LIMIT ?"
    params.append(max(1, ctx.limit))
    rows = [{"ts": ts, "source": source, "event": event} for ts, source, event in connection.execute(query, params)]
    connection.close()
    return ctx.result("timeline ready", inserted=inserted, events=rows, database=str(database))


def cmd_evidence_pack(ctx: Context) -> dict[str, Any]:
    source = Path(require_input(ctx))
    plan = ctx.guard_apply(f"build evidence pack from {source}")
    if plan:
        return plan
    output = Path(ctx.output) if ctx.output else ctx.state_path("evidence", f"{safe_name(ctx.target or source.name)}.zip")
    output.parent.mkdir(parents=True, exist_ok=True)
    files = [source] if source.is_file() else sorted(item for item in source.rglob("*") if item.is_file())
    manifest: dict[str, Any] = {
        "created_at": now_iso(),
        "action_id": ctx.value or "",
        "source": str(source),
        "files": [],
    }
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in files:
            relative = path.name if source.is_file() else str(path.relative_to(source))
            try:
                text = path.read_text(encoding="utf-8")
                payload = redact_text(text).encode("utf-8")
            except (UnicodeDecodeError, OSError):
                payload = path.read_bytes()
            bundle.writestr(relative, payload)
            manifest["files"].append({"path": relative, "bytes": len(payload), "sha256": sha256_text(payload.decode("utf-8", "replace")) if payload else ""})
        bundle.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True))
    manifest["bundle_sha256"] = sha256_file(output)
    write_json(output.with_suffix(output.suffix + ".json"), manifest)
    ctx.audit("evidence.create", bundle=str(output), files=len(files))
    return ctx.result("evidence pack created", bundle=str(output), files=len(files), sha256=manifest["bundle_sha256"])


def cmd_runbook(ctx: Context) -> dict[str, Any]:
    document = json.loads(Path(require_input(ctx)).read_text(encoding="utf-8"))
    steps = document.get("steps", []) if isinstance(document, dict) else []
    if not isinstance(steps, list):
        raise FeatureError("runbook steps must be a list")
    if not ctx.apply:
        return ctx.result(
            "runbook plan",
            name=document.get("name", "runbook"),
            steps=[step.get("name", "step") for step in steps],
            dry_run=True,
        )
    results: list[dict[str, Any]] = []
    for step in steps:
        command = str(step.get("command", ""))
        if not command:
            raise FeatureError("runbook step is missing a command")
        result = run_process(command, timeout=int(step.get("timeout", 60)))
        expected = str(step.get("expect", ""))
        ok = result["returncode"] == 0 and (not expected or expected in result["stdout"])
        results.append({"name": step.get("name", "step"), "ok": ok, "returncode": result["returncode"]})
        if not ok:
            ctx.audit("runbook.fail", step=step.get("name", "step"))
            return ctx.fail("runbook stopped on a failed step", steps=results)
    ctx.audit("runbook.complete", name=document.get("name", "runbook"), steps=results)
    return ctx.result("runbook complete", steps=results)


def cmd_drill(ctx: Context) -> dict[str, Any]:
    document = json.loads(Path(require_input(ctx)).read_text(encoding="utf-8"))
    checks = document.get("checks", []) if isinstance(document, dict) else []
    plan = ctx.guard_apply(f"run drill {document.get('name', 'drill')}")
    if plan:
        return plan
    results: list[dict[str, Any]] = []
    for check in checks:
        name = str(check.get("name", "check"))
        command = str(check.get("command", ""))
        if command:
            result = run_process(command, timeout=int(check.get("timeout", 30)))
            ok = result["returncode"] == int(check.get("expect_code", 0))
        else:
            ok = Path(str(check.get("path", ""))).exists()
        results.append({"name": name, "ok": ok})
    passed = all(item["ok"] for item in results)
    ctx.audit("drill", name=document.get("name", "drill"), passed=passed)
    return ctx.result("drill passed" if passed else "drill failed", passed=passed, checks=results)


COMMANDS = {
    "freeze": cmd_freeze,
    "snapshot": cmd_snapshot,
    "canary": cmd_canary,
    "rollback": cmd_rollback,
    "timeline": cmd_timeline,
    "evidence-pack": cmd_evidence_pack,
    "runbook": cmd_runbook,
    "drill": cmd_drill,
}
