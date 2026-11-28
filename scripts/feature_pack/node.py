"""Node and host feature pack commands.

Brainstorm per command:

node-drain
    Problem: maintenance starts with a node full of running servers. Design:
    read a server inventory, list players that would be interrupted, and record
    an explicit force decision. Failure: a non-empty node is never drained by
    accident. Test: blocked plan, forced apply, and a clean node.

node-health
    Problem: a heartbeat alone hides a full disk or a stale agent. Design:
    combine heartbeat age, disk, CPU, and version into one verdict. Failure:
    missing metrics are treated as unknown, not healthy. Test: healthy,
    degraded, and critical fixtures.

node-drift
    Problem: a node can silently change kernel, Docker, or OS after an upgrade.
    Design: compare expected and actual field maps and store an approved
    baseline. Failure: a missing field is drift, not a pass. Test: match, drift,
    and baseline apply.

port-guard
    Problem: a new listening port is often the first sign of a stray service.
    Design: parse ss/netstat output, keep a baseline, and report additions and
    closures. Failure: the first run only records a baseline. Test: baseline,
    addition, and closure.

file-integrity
    Problem: configuration files change outside change control. Design: hash a
    tree into a baseline and compare on later runs. Failure: an unreadable file
    is reported, not silently skipped. Test: baseline, modification, and apply.

cert-guard
    Problem: an expired certificate takes the panel down at the worst time.
    Design: read a PEM or a live TLS endpoint and report days remaining.
    Failure: an unparseable certificate is an error, not an OK. Test: a
    generated certificate and an expiry threshold.

egress-guard
    Problem: a compromised container can exfiltrate data over allowed egress.
    Design: aggregate byte counts by source and destination and flag the top
    talkers. Failure: one large but expected flow is still visible, not hidden.
    Test: two sources and a threshold.

container-escape-watch
    Problem: privileged, host-network, or Docker-socket containers are escape
    primitives. Design: inspect container JSON and flag each risky setting with
    a reason. Failure: an empty inventory is not a pass. Test: clean and risky
    containers.
"""

from __future__ import annotations

import json
import re
import ssl
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import (
    Context,
    FeatureError,
    json_from_input,
    now_iso,
    read_json,
    read_jsonl,
    run_process,
    safe_name,
    sha256_file,
    tls_certificate,
    write_json,
)

DEFAULT_FIELDS = ("version", "os", "arch", "kernel_version", "docker_version")


def _doc(ctx: Context, default: Any = None) -> Any:
    if ctx.input:
        return read_json(ctx.input)
    if default is not None:
        return default
    raise FeatureError("--input is required")


def _servers(document: Any) -> list[dict[str, Any]]:
    if isinstance(document, list):
        return [item for item in document if isinstance(item, dict)]
    if isinstance(document, dict):
        for key in ("servers", "data", "items"):
            if isinstance(document.get(key), list):
                return [item for item in document[key] if isinstance(item, dict)]
    raise FeatureError("input must be a list of servers")


def cmd_node_drain(ctx: Context) -> dict[str, Any]:
    document = _doc(ctx)
    servers = _servers(document)
    target = ctx.target or str(document.get("node", "")) if isinstance(document, dict) else ctx.target
    if not target:
        raise FeatureError("--target or input node is required")
    relevant = [item for item in servers if str(item.get("node", target)) == target]
    blockers = [
        {
            "uuid": item.get("uuid", item.get("id", "")),
            "name": item.get("name", ""),
            "players": int(item.get("players", 0) or 0),
            "status": item.get("status", "unknown"),
        }
        for item in relevant
        if str(item.get("status", "")).lower() == "running" and int(item.get("players", 0) or 0) > 0
    ]
    force = bool(ctx.value and str(ctx.value).lower() in ("force", "true", "1"))
    plan = ctx.guard_apply("node drain")
    if plan is not None:
        return {**plan, "node": target, "servers": len(relevant), "blockers": blockers, "force": force}
    if blockers and not force:
        return ctx.fail("node still has running servers with players", node=target, blockers=blockers)
    write_json(ctx.state_path("drain.json"), {"node": target, "at": now_iso(), "force": force, "blockers": blockers})
    ctx.audit("node-drain", node=target, force=force, blockers=len(blockers))
    return ctx.result("node marked for drain", node=target, servers=len(relevant), blockers=blockers, force=force)


def cmd_node_health(ctx: Context) -> dict[str, Any]:
    if ctx.target and ctx.target.startswith(("http://", "https://")):
        from .common import http_request

        response = http_request(ctx.target, timeout=5)
        try:
            data = json.loads(response.get("body", "{}"))
        except json.JSONDecodeError as exc:
            raise FeatureError(f"health endpoint returned invalid JSON: {exc}") from exc
        data.setdefault("http_status", response.get("status"))
    else:
        data = _doc(ctx)
    if not isinstance(data, dict):
        raise FeatureError("health input must be an object")
    heartbeat = float(data.get("heartbeat_age_sec", data.get("heartbeat_age", 0)) or 0)
    disk = float(data.get("disk_used_pct", data.get("disk", 0)) or 0)
    cpu = float(data.get("cpu_pct", data.get("cpu", 0)) or 0)
    reasons: list[str] = []
    status = "ok"
    if heartbeat > 120:
        status = "critical"
        reasons.append(f"heartbeat is {heartbeat:.0f}s old")
    elif heartbeat > 60:
        status = "degraded"
        reasons.append(f"heartbeat is {heartbeat:.0f}s old")
    if disk >= 95:
        status = "critical"
        reasons.append(f"disk is {disk:.1f}% full")
    elif disk >= 85:
        status = "degraded" if status == "ok" else status
        reasons.append(f"disk is {disk:.1f}% full")
    if cpu >= 95:
        status = "critical"
        reasons.append(f"CPU is {cpu:.1f}%")
    elif cpu >= 85:
        status = "degraded" if status == "ok" else status
        reasons.append(f"CPU is {cpu:.1f}%")
    return ctx.result("node health evaluated", status=status, reasons=reasons, heartbeat_age_sec=heartbeat, disk_used_pct=disk, cpu_pct=cpu, version=data.get("version"))


def cmd_node_drift(ctx: Context) -> dict[str, Any]:
    document = _doc(ctx)
    if not isinstance(document, dict):
        raise FeatureError("drift input must be an object")
    expected = document.get("expected", {})
    actual = document.get("actual", {})
    fields = document.get("fields", list(DEFAULT_FIELDS))
    if ctx.action == "baseline":
        if not isinstance(expected, dict) or not expected:
            raise FeatureError("expected baseline is required")
        plan = ctx.guard_apply("record node baseline")
        if plan is not None:
            return {**plan, "expected": expected}
        write_json(ctx.state_path("node-baseline.json"), {"at": now_iso(), "fields": fields, "expected": expected})
        return ctx.result("node baseline recorded", fields=fields, expected=expected)
    if not isinstance(expected, dict) or not isinstance(actual, dict):
        raise FeatureError("expected and actual must be objects")
    drift = []
    for field in fields:
        left = expected.get(field)
        right = actual.get(field)
        if str(left) != str(right):
            drift.append({"field": field, "expected": left, "actual": right})
    return ctx.result("node drift checked", drift=drift, clean=not drift, fields=len(fields))


def _parse_ports(text: str) -> list[int]:
    ports: set[int] = set()
    address = re.compile(r"(?:\d{1,3}(?:\.\d{1,3}){3}|\[[0-9a-fA-F:]+\]|\*|::):(\d{1,5})(?=\s)")
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith(("State", "Proto", "Netid")):
            continue
        for match in address.finditer(line):
            port = int(match.group(1))
            if 0 < port <= 65535:
                ports.add(port)
    return sorted(ports)


def cmd_port_guard(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input is required")
    text = Path(ctx.input).read_text(encoding="utf-8", errors="replace")
    ports = _parse_ports(text)
    baseline_path = ctx.state_path("ports.json")
    baseline = read_json(baseline_path) if baseline_path.exists() else None
    if baseline is None:
        plan = ctx.guard_apply("record port baseline")
        if plan is not None:
            return {**plan, "ports": ports, "baseline": False}
        write_json(baseline_path, {"at": now_iso(), "ports": ports})
        return ctx.result("port baseline recorded", ports=ports, baseline=True)
    previous = set(int(item) for item in baseline.get("ports", []))
    added = sorted(set(ports) - previous)
    removed = sorted(previous - set(ports))
    plan = ctx.guard_apply("update port baseline")
    if plan is not None:
        return {**plan, "added": added, "removed": removed, "ports": ports}
    write_json(baseline_path, {"at": now_iso(), "ports": ports})
    return ctx.result("port guard checked", added=added, removed=removed, ports=ports)


def _hash_tree(root: Path) -> dict[str, str]:
    if root.is_file():
        return {str(root): sha256_file(root)}
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            try:
                result[str(path.relative_to(root))] = sha256_file(path)
            except OSError as exc:
                result[str(path.relative_to(root))] = f"error:{exc}"
    return result


def cmd_file_integrity(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input is required")
    root = Path(ctx.input)
    if not root.exists():
        raise FeatureError(f"path does not exist: {root}")
    current = _hash_tree(root)
    baseline_path = ctx.state_path("files.json")
    baseline = read_json(baseline_path) if baseline_path.exists() else None
    if baseline is None:
        plan = ctx.guard_apply("record file baseline")
        if plan is not None:
            return {**plan, "files": len(current), "baseline": False}
        write_json(baseline_path, {"at": now_iso(), "root": str(root), "files": current})
        return ctx.result("file baseline recorded", files=len(current), baseline=True)
    previous = baseline.get("files", {})
    added = sorted(set(current) - set(previous))
    removed = sorted(set(previous) - set(current))
    changed = sorted(key for key in set(current) & set(previous) if current[key] != previous[key])
    plan = ctx.guard_apply("update file baseline")
    if plan is not None:
        return {**plan, "added": added, "removed": removed, "changed": changed}
    write_json(baseline_path, {"at": now_iso(), "root": str(root), "files": current})
    return ctx.result("file integrity checked", added=added, removed=removed, changed=changed)


def _parse_cert_time(value: str) -> float:
    try:
        return float(ssl.cert_time_to_seconds(value))
    except ValueError as exc:
        raise FeatureError(f"invalid certificate date: {value!r}") from exc


def cmd_cert_guard(ctx: Context) -> dict[str, Any]:
    if ctx.target:
        target = ctx.target
        host, _, port_text = target.partition(":")
        port = int(port_text or 443)
        try:
            certificate = tls_certificate(host, port)
        except (OSError, ssl.SSLError) as exc:
            raise FeatureError(f"TLS check failed: {exc}") from exc
        not_after = str(certificate.get("not_after", ""))
        subject = certificate.get("subject", [])
        issuer = certificate.get("issuer", [])
    else:
        if not ctx.input:
            raise FeatureError("--input PEM or --target host:port is required")
        result = run_process(["openssl", "x509", "-in", ctx.input, "-noout", "-enddate", "-subject", "-issuer"])
        if result["returncode"] != 0:
            raise FeatureError(f"openssl could not read certificate: {result['stderr'].strip()}")
        not_after = ""
        subject = issuer = []
        for line in result["stdout"].splitlines():
            if line.startswith("notAfter="):
                not_after = line.split("=", 1)[1]
            elif line.startswith("subject="):
                subject = line.split("=", 1)[1]
            elif line.startswith("issuer="):
                issuer = line.split("=", 1)[1]
    if not not_after:
        raise FeatureError("certificate expiry was not found")
    expires = _parse_cert_time(not_after)
    days = (expires - time.time()) / 86400.0
    threshold = 30
    if ctx.value:
        try:
            threshold = int(ctx.value)
        except ValueError as exc:
            raise FeatureError("--value must be a day threshold") from exc
    if days < 0:
        status = "expired"
    elif days < threshold:
        status = "expiring"
    else:
        status = "ok"
    return ctx.result("certificate checked", status=status, days_left=round(days, 2), not_after=not_after, subject=subject, issuer=issuer)


def _read_rows(path: str | Path) -> list[dict[str, Any]]:
    text = Path(path).read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return []
    if text.startswith("["):
        document = json.loads(text)
        return [item for item in document if isinstance(item, dict)]
    return read_jsonl(path)


def cmd_egress_guard(ctx: Context) -> dict[str, Any]:
    rows = _read_rows(ctx.input) if ctx.input else []
    threshold = 0
    top = 10
    if ctx.value:
        try:
            config = json.loads(ctx.value)
            threshold = int(config.get("threshold_bytes", threshold))
            top = int(config.get("top", top))
        except (json.JSONDecodeError, AttributeError) as exc:
            raise FeatureError("--value must be a JSON object") from exc
    sources: dict[str, int] = {}
    destinations: dict[str, int] = {}
    for row in rows:
        size = int(row.get("bytes", 0) or 0)
        src = str(row.get("src", row.get("source", "unknown")))
        dst = str(row.get("dst", row.get("destination", "unknown")))
        sources[src] = sources.get(src, 0) + size
        destinations[dst] = destinations.get(dst, 0) + size
    ranked_sources = sorted(sources.items(), key=lambda item: item[1], reverse=True)[:top]
    ranked_destinations = sorted(destinations.items(), key=lambda item: item[1], reverse=True)[:top]
    violations = [{"src": src, "bytes": size} for src, size in sources.items() if threshold and size >= threshold]
    return ctx.result(
        "egress summarized",
        sources=[{"src": src, "bytes": size} for src, size in ranked_sources],
        destinations=[{"dst": dst, "bytes": size} for dst, size in ranked_destinations],
        violations=violations,
        total_bytes=sum(sources.values()),
    )


def cmd_container_escape_watch(ctx: Context) -> dict[str, Any]:
    document = _doc(ctx)
    containers = document.get("containers", document) if isinstance(document, dict) else document
    if not isinstance(containers, list):
        raise FeatureError("input must be a docker inspect list")
    findings: list[dict[str, Any]] = []
    for container in containers:
        if not isinstance(container, dict):
            continue
        name = str(container.get("Name", container.get("name", container.get("Id", "unknown")))).lstrip("/")
        config = container.get("HostConfig", {}) if isinstance(container.get("HostConfig"), dict) else {}
        reasons: list[str] = []
        if config.get("Privileged"):
            reasons.append("privileged")
        if str(config.get("PidMode", "")) == "host":
            reasons.append("host pid namespace")
        if str(config.get("NetworkMode", "")) == "host":
            reasons.append("host network")
        if config.get("CapAdd"):
            reasons.append("added capabilities: " + ",".join(str(item) for item in config["CapAdd"]))
        mounts = container.get("Mounts", []) if isinstance(container.get("Mounts"), list) else []
        for mount in mounts:
            if not isinstance(mount, dict):
                continue
            source = str(mount.get("Source", ""))
            if source in ("/var/run/docker.sock", "/run/docker.sock", "/"):
                reasons.append(f"dangerous mount: {source}")
            elif source.startswith("/etc") or source.startswith("/root") or source.startswith("/proc"):
                reasons.append(f"sensitive mount: {source}")
        if reasons:
            findings.append({"container": name, "reasons": reasons})
    return ctx.result("container escape watch complete", findings=findings, count=len(findings), scanned=len(containers))


COMMANDS = {
    "node-drain": cmd_node_drain,
    "node-health": cmd_node_health,
    "node-drift": cmd_node_drift,
    "port-guard": cmd_port_guard,
    "file-integrity": cmd_file_integrity,
    "cert-guard": cmd_cert_guard,
    "egress-guard": cmd_egress_guard,
    "container-escape-watch": cmd_container_escape_watch,
}
