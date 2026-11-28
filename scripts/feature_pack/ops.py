"""Operations feature pack commands.

Brainstorm per command:

alert-router
    Problem: one incident produces a burst of duplicate pages. Design: route
    alerts through a key and a time window, with explicit silences. Failure: a
    critical alert is not hidden by a low-severity silence. Test: duplicate,
    silence, and fresh alert.

quiet-hours
    Problem: non-urgent pages at 03:00 burn out the operator. Design: suppress
    non-critical alerts inside a local-time window, with critical always
    passing. Failure: a wrapped window (22:00-06:00) still works. Test: inside,
    outside, and critical.

panel-health
    Problem: the panel can be up but unusable. Design: run named HTTP checks
    with expected status and latency. Failure: a timeout is a failed check, not
    a crash. Test: a local server with one good and one bad status.

queue-guard
    Problem: a stuck worker silently grows a queue. Design: summarize pending,
    failed, and jobs older than a threshold. Failure: an empty queue is healthy,
    not unknown. Test: one stuck and one fresh job.

scheduler-guard
    Problem: a scheduler that stops running looks like a quiet system. Design:
    compare the heartbeat age to a maximum. Failure: a missing heartbeat file is
    unhealthy. Test: fresh and stale heartbeats.

db-guard
    Problem: one slow query can exhaust the database. Design: parse MySQL slow
    log entries and flag query and lock times above a threshold. Failure: a log
    with no slow entries is healthy. Test: one slow and one fast entry.

redis-guard
    Problem: eviction and memory pressure degrade every panel request. Design:
    parse INFO counters and compare memory to maxmemory. Failure: maxmemory=0
    means no limit, not 100% full. Test: healthy and evicting fixtures.

nginx-guard
    Problem: waiting connections reveal an upstream bottleneck. Design: parse
    stub_status and compare active/waiting to thresholds. Failure: a malformed
    status page is an error. Test: healthy and saturated fixtures.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .common import (
    Context,
    FeatureError,
    http_request,
    json_from_input,
    now_iso,
    read_json,
    read_jsonl,
    write_json,
)


def _rows(ctx: Context) -> list[dict[str, Any]]:
    if not ctx.input:
        raise FeatureError("--input is required")
    text = Path(ctx.input).read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return []
    if text.startswith("["):
        document = json.loads(text)
        return [item for item in document if isinstance(item, dict)]
    return read_jsonl(ctx.input)


def _parse_stamp(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    try:
        return float(text)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError as exc:
        raise FeatureError(f"invalid timestamp: {value!r}") from exc


def _config(ctx: Context, defaults: dict[str, Any]) -> dict[str, Any]:
    config = dict(defaults)
    if ctx.value:
        try:
            config.update(json.loads(ctx.value))
        except json.JSONDecodeError as exc:
            raise FeatureError("--value must be a JSON object") from exc
    return config


def cmd_alert_router(ctx: Context) -> dict[str, Any]:
    alerts = _rows(ctx)
    config = _config(ctx, {"window_sec": 300, "silences": []})
    window = float(config.get("window_sec", 300))
    now = time.time()
    silences = []
    for item in config.get("silences", []):
        if not isinstance(item, dict):
            continue
        until = _parse_stamp(item.get("until", 0))
        if until > now:
            silences.append({"key": str(item.get("key", "")), "until": until})
    last_seen: dict[str, float] = {}
    routed: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    for alert in alerts:
        key = str(alert.get("key", alert.get("service", "unknown")))
        severity = str(alert.get("severity", "warning")).lower()
        stamp = _parse_stamp(alert.get("ts", now))
        silence = next((item for item in silences if item["key"] == key), None)
        if silence and severity != "critical":
            suppressed.append({"key": key, "reason": "silenced", "until": silence["until"]})
            continue
        if key in last_seen and stamp - last_seen[key] < window:
            suppressed.append({"key": key, "reason": "duplicate", "age_sec": round(stamp - last_seen[key], 2)})
            continue
        last_seen[key] = stamp
        routed.append({"key": key, "severity": severity, "message": alert.get("message", ""), "ts": stamp})
    return ctx.result("alerts routed", routed=routed, suppressed=suppressed, count=len(routed))


def cmd_quiet_hours(ctx: Context) -> dict[str, Any]:
    alerts = _rows(ctx)
    config = _config(ctx, {"start_hour": 22, "end_hour": 7, "timezone": "UTC"})
    start = int(config.get("start_hour", 22))
    end = int(config.get("end_hour", 7))
    try:
        zone = ZoneInfo(str(config.get("timezone", "UTC")))
    except Exception as exc:
        raise FeatureError(f"unknown timezone: {config.get('timezone')}") from exc
    kept: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    for alert in alerts:
        stamp = _parse_stamp(alert.get("ts", time.time()))
        hour = datetime.fromtimestamp(stamp, zone).hour
        inside = start <= hour or hour < end if start > end else start <= hour < end
        severity = str(alert.get("severity", "warning")).lower()
        if inside and severity != "critical":
            suppressed.append({"key": alert.get("key", alert.get("service", "")), "hour": hour})
        else:
            kept.append(alert)
    return ctx.result("quiet hours applied", kept=kept, suppressed=suppressed, count=len(kept))


def cmd_panel_health(ctx: Context) -> dict[str, Any]:
    config = _config(ctx, {"max_ms": 2000})
    checks: list[dict[str, Any]] = []
    if ctx.input:
        document = json_from_input(ctx, {})
        if isinstance(document, dict):
            checks = document.get("checks", [])
        elif isinstance(document, list):
            checks = document
    if ctx.target and not checks:
        checks = [{"name": "target", "url": ctx.target}]
    if not checks:
        raise FeatureError("--input checks or --target URL is required")
    results = []
    healthy = True
    for check in checks:
        url = str(check.get("url", ""))
        if not url:
            results.append({"name": check.get("name", url), "ok": False, "error": "missing url"})
            healthy = False
            continue
        started = time.monotonic()
        try:
            response = http_request(url, timeout=int(check.get("timeout", 5)))
            elapsed = round((time.monotonic() - started) * 1000, 1)
            expected = int(check.get("expect_status", 200))
            ok = response.get("status") == expected and elapsed <= float(config.get("max_ms", 2000))
            results.append({"name": check.get("name", url), "url": url, "status": response.get("status"), "expected": expected, "ms": elapsed, "ok": ok})
            healthy = healthy and ok
        except FeatureError as exc:
            results.append({"name": check.get("name", url), "url": url, "ok": False, "error": str(exc)})
            healthy = False
    return ctx.result("panel health checked", healthy=healthy, checks=results)


def cmd_queue_guard(ctx: Context) -> dict[str, Any]:
    document = json_from_input(ctx, {}) if ctx.input else {}
    if isinstance(document, list):
        jobs = document
    elif isinstance(document, dict):
        jobs = document.get("jobs", document.get("failed", []) + document.get("pending", []))
    else:
        raise FeatureError("input must be an object or list")
    config = _config(ctx, {"stuck_sec": 900})
    threshold = float(config.get("stuck_sec", 900))
    now = time.time()
    pending = []
    failed = []
    stuck = []
    for job in jobs:
        if not isinstance(job, dict):
            continue
        status = str(job.get("status", "pending")).lower()
        if status in ("failed", "error"):
            failed.append(job)
        else:
            pending.append(job)
        created = _parse_stamp(job.get("created_at", job.get("ts", now)))
        if status not in ("done", "complete", "failed") and now - created > threshold:
            stuck.append({"id": job.get("id", ""), "status": status, "age_sec": round(now - created, 1)})
    return ctx.result("queue checked", pending=len(pending), failed=len(failed), stuck=stuck, healthy=not stuck and not failed)


def cmd_scheduler_guard(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input heartbeat file is required")
    path = Path(ctx.input)
    if not path.exists():
        return ctx.fail("scheduler heartbeat is missing", input=str(path))
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return ctx.fail("scheduler heartbeat is empty")
    stamp = _parse_stamp(text.splitlines()[0])
    config = _config(ctx, {"max_age_sec": 300})
    max_age = float(config.get("max_age_sec", 300))
    age = max(0.0, time.time() - stamp)
    healthy = age <= max_age
    if not healthy:
        if ctx.apply:
            write_json(ctx.state_path("scheduler.json"), {"at": now_iso(), "age_sec": round(age, 1), "healthy": False})
        return ctx.fail("scheduler heartbeat is stale", age_sec=round(age, 1), max_age_sec=max_age)
    plan = ctx.guard_apply("record scheduler check")
    if plan is not None:
        return {**plan, "age_sec": round(age, 1), "healthy": healthy}
    write_json(ctx.state_path("scheduler.json"), {"at": now_iso(), "age_sec": round(age, 1), "healthy": healthy})
    return ctx.result("scheduler heartbeat is fresh", age_sec=round(age, 1), max_age_sec=max_age, healthy=True)


def cmd_db_guard(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input slow log is required")
    text = Path(ctx.input).read_text(encoding="utf-8", errors="replace")
    config = _config(ctx, {"query_seconds": 1.0, "lock_seconds": 0.5})
    query_limit = float(config.get("query_seconds", 1.0))
    lock_limit = float(config.get("lock_seconds", 0.5))
    entries = []
    for match in re.finditer(r"# Query_time:\s*([0-9.]+)\s+Lock_time:\s*([0-9.]+)\s+Rows_sent:\s*(\d+)\s+Rows_examined:\s*(\d+)", text):
        query_time, lock_time, rows_sent, rows_examined = match.groups()
        entry = {
            "query_time": float(query_time),
            "lock_time": float(lock_time),
            "rows_sent": int(rows_sent),
            "rows_examined": int(rows_examined),
        }
        if entry["query_time"] >= query_limit or entry["lock_time"] >= lock_limit:
            entries.append(entry)
    worst = max(entries, key=lambda item: item["query_time"]) if entries else None
    return ctx.result("slow log checked", slow=len(entries), worst=worst, healthy=not entries)


def cmd_redis_guard(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input INFO output is required")
    values: dict[str, str] = {}
    for line in Path(ctx.input).read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" in line and not line.startswith("#"):
            key, _, value = line.partition(":")
            values[key.strip()] = value.strip()
    used = int(values.get("used_memory", "0") or 0)
    maximum = int(values.get("maxmemory", "0") or 0)
    evicted = int(values.get("evicted_keys", "0") or 0)
    ratio = used / maximum if maximum else 0.0
    status = "ok"
    reasons = []
    if evicted > 0:
        status = "critical"
        reasons.append(f"{evicted} keys evicted")
    if maximum and ratio >= 0.9:
        status = "critical"
        reasons.append(f"memory at {ratio:.0%} of maxmemory")
    elif maximum and ratio >= 0.75 and status == "ok":
        status = "degraded"
        reasons.append(f"memory at {ratio:.0%} of maxmemory")
    return ctx.result("redis checked", status=status, reasons=reasons, used_memory=used, maxmemory=maximum, ratio=round(ratio, 4), evicted_keys=evicted)


def cmd_nginx_guard(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input stub_status is required")
    text = Path(ctx.input).read_text(encoding="utf-8", errors="replace")
    active = re.search(r"Active connections:\s*(\d+)", text)
    reading = re.search(r"Reading:\s*(\d+)\s+Writing:\s*(\d+)\s+Waiting:\s*(\d+)", text)
    if not active or not reading:
        raise FeatureError("stub_status output is malformed")
    values = {
        "active": int(active.group(1)),
        "reading": int(reading.group(1)),
        "writing": int(reading.group(2)),
        "waiting": int(reading.group(3)),
    }
    config = _config(ctx, {"max_active": 500, "max_waiting": 200})
    status = "ok"
    reasons = []
    if values["active"] >= int(config.get("max_active", 500)):
        status = "critical"
        reasons.append("active connections above limit")
    if values["waiting"] >= int(config.get("max_waiting", 200)):
        status = "critical" if status == "critical" else "degraded"
        reasons.append("waiting connections above limit")
    return ctx.result("nginx checked", status=status, reasons=reasons, **values)


COMMANDS = {
    "alert-router": cmd_alert_router,
    "quiet-hours": cmd_quiet_hours,
    "panel-health": cmd_panel_health,
    "queue-guard": cmd_queue_guard,
    "scheduler-guard": cmd_scheduler_guard,
    "db-guard": cmd_db_guard,
    "redis-guard": cmd_redis_guard,
    "nginx-guard": cmd_nginx_guard,
}
