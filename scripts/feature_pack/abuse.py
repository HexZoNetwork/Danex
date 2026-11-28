"""Abuse feature pack commands.

Brainstorm per command:

proof
    Problem: a challenge page needs a cheap, stateless proof that a client spent
    work. Design: issue a random nonce with a difficulty and expiry, then verify
    a sha256 prefix. Failure: missing, expired, replayed, or low-difficulty
    solutions fail. Test: solve one challenge, replay it, and try a wrong answer.

reputation
    Problem: one bad request should not permanently brand an IP. Design: store
    signed events in SQLite and decay them with a half-life. Failure: malformed
    events are rejected; old events fade. Test: add events, score, and list top.

honeypot
    Problem: scanners reveal themselves on paths that no real user needs.
    Design: render nginx decoy locations and scan access logs for hits. Failure:
    an empty log is not an incident. Test: render and scan a fake log.

tarpit
    Problem: repeated probes should cost time, not just return 404. Design:
    render a fail2ban action and summarize repeat offenders. Failure: a single
    request never becomes an offender. Test: render and scan a threshold fixture.

allowlist
    Problem: trusted scanners and partners need a narrow, expiring exception.
    Design: HMAC-signed entries plus an nginx geo snippet. Failure: a tampered or
    expired entry is rejected. Test: issue, verify, tamper, and render.

bot-pass
    Problem: declared crawlers should be verified, not trusted by user-agent.
    Design: forward-confirmed reverse DNS, with an explicit mapping for offline
    tests. Failure: a hostname outside the allowed suffixes is not a pass. Test:
    mapping hit, mapping miss, and missing input.

rate-simulator
    Problem: a rate limit is hard to tune without replaying real timestamps.
    Design: replay JSONL samples through a per-key token bucket. Failure: a
    malformed timestamp stops the replay with a clear error. Test: burst then
    refill.

waf-score
    Problem: a WAF can look complete while whole routes have no rule. Design:
    match rules to routes and methods and report coverage plus a score. Failure:
    a route with no method is treated as GET only. Test: covered and uncovered
    routes.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import socket
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import (
    Context,
    FeatureError,
    append_jsonl,
    hmac_hex,
    http_request,
    json_from_input,
    now_iso,
    parse_duration,
    read_json,
    read_jsonl,
    safe_name,
    sha256_text,
    write_json,
)

DECOYS = ("/.env", "/wp-login.php", "/phpmyadmin", "/.git/config", "/admin.php", "/xmlrpc.php")


def _state_secret(ctx: Context, name: str) -> str:
    path = ctx.state_path(name)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    secret = secrets.token_hex(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(secret + "\n", encoding="utf-8")
    return secret


def _doc(ctx: Context) -> dict[str, Any]:
    value = json_from_input(ctx, {})
    if not isinstance(value, dict):
        raise FeatureError("input must be a JSON object")
    return value


def cmd_proof(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "challenge").lower()
    if action == "challenge":
        difficulty = 3
        if ctx.value:
            try:
                difficulty = int(ctx.value)
            except ValueError as exc:
                raise FeatureError("--value must be a difficulty number") from exc
        difficulty = max(1, min(6, difficulty))
        plan = ctx.guard_apply(f"issue proof challenge at difficulty {difficulty}")
        if plan:
            return plan
        nonce = secrets.token_hex(16)
        seconds = parse_duration(ctx.expires or "5m", 300)
        record = {
            "nonce": nonce,
            "difficulty": difficulty,
            "expires_at": int(time.time()) + seconds,
            "created_at": now_iso(),
        }
        write_json(ctx.state_path("proofs", f"{nonce}.json"), record)
        return ctx.result("proof challenge issued", **record)
    if action != "verify":
        raise FeatureError("--action must be challenge or verify")
    document = _doc(ctx)
    nonce = str(document.get("nonce", ""))
    solution = str(document.get("solution", ""))
    if not nonce or not solution:
        raise FeatureError("nonce and solution are required")
    path = ctx.state_path("proofs", f"{nonce}.json")
    if not path.exists():
        return ctx.fail("unknown or already-used challenge", nonce=nonce)
    record = read_json(path)
    if int(record.get("expires_at", 0)) < int(time.time()):
        path.unlink(missing_ok=True)
        return ctx.fail("challenge expired", nonce=nonce)
    digest = hashlib.sha256(f"{nonce}:{solution}".encode("utf-8")).hexdigest()
    prefix = "0" * int(record.get("difficulty", 0))
    if not digest.startswith(prefix):
        return ctx.fail("proof does not meet difficulty", nonce=nonce, digest=digest)
    path.unlink(missing_ok=True)
    return ctx.result("proof verified", nonce=nonce, digest=digest)


def _reputation_db(ctx: Context, create: bool = True) -> sqlite3.Connection | None:
    path = ctx.state_path("reputation.db")
    if not path.exists() and not create:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ip TEXT, asn TEXT, delta REAL, ts REAL)"
    )
    return connection


def _decayed_score(rows: list[tuple[float, float]], half_life_days: float) -> float:
    now = time.time()
    total = 0.0
    for delta, ts in rows:
        age_days = max(0.0, (now - float(ts)) / 86400.0)
        total += float(delta) * (0.5 ** (age_days / max(0.1, half_life_days)))
    return round(total, 4)


def cmd_reputation(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "score").lower()
    half_life = 7.0
    if ctx.value:
        try:
            half_life = float(json.loads(ctx.value).get("half_life_days", half_life)) if ctx.value.strip().startswith("{") else float(ctx.value)
        except (ValueError, AttributeError, json.JSONDecodeError):
            half_life = 7.0
    connection = None
    if action == "add":
        document = _doc(ctx)
        ip = str(document.get("ip", ctx.target or ""))
        if not ip:
            raise FeatureError("ip is required")
        asn = str(document.get("asn", ""))
        delta = float(document.get("delta", 1))
        plan = ctx.guard_apply(f"record reputation event for {ip}")
        if plan:
            return plan
        connection = _reputation_db(ctx)
        assert connection is not None
        connection.execute("INSERT INTO events (ip, asn, delta, ts) VALUES (?, ?, ?, ?)", (ip, asn, delta, time.time()))
        connection.commit()
        connection.close()
        return ctx.result("reputation event added", ip=ip, asn=asn, delta=delta)
    if action not in {"score", "top"}:
        raise FeatureError("--action must be add, score, or top")
    connection = _reputation_db(ctx, create=False)
    if connection is None:
        if action == "top":
            return ctx.result("reputation ranking", scores=[])
        ip = ctx.target or str(_doc(ctx).get("ip", ""))
        if not ip:
            raise FeatureError("--target or input ip is required")
        return ctx.result("reputation score", ip=ip, score=0.0, events=0)
    assert connection is not None
    if action == "top":
        rows = connection.execute("SELECT ip, asn, delta, ts FROM events").fetchall()
        connection.close()
        grouped: dict[str, list[tuple[float, float]]] = {}
        for ip, _asn, delta, ts in rows:
            grouped.setdefault(ip, []).append((float(delta), float(ts)))
        ranked = sorted(
            ({"ip": ip, "score": _decayed_score(values, half_life)} for ip, values in grouped.items()),
            key=lambda item: item["score"],
            reverse=True,
        )
        return ctx.result("reputation ranking", scores=ranked[: max(1, ctx.limit)])
    if action != "score":
        raise FeatureError("--action must be add, score, or top")
    ip = ctx.target or str(_doc(ctx).get("ip", ""))
    if not ip:
        raise FeatureError("--target or input ip is required")
    rows = connection.execute("SELECT delta, ts FROM events WHERE ip = ?", (ip,)).fetchall()
    connection.close()
    return ctx.result("reputation score", ip=ip, score=_decayed_score(rows, half_life), events=len(rows))


def cmd_honeypot(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "render").lower()
    if action == "render":
        paths = [str(item) for item in (json.loads(ctx.value).get("paths", []) if ctx.value and ctx.value.strip().startswith("{") else DECOYS)]
        snippet = "\n".join(f"location = {path} {{ return 444; }}" for path in paths) + "\n"
        if ctx.output:
            plan = ctx.guard_apply(f"write honeypot snippet to {ctx.output}")
            if plan:
                return plan
            Path(ctx.output).parent.mkdir(parents=True, exist_ok=True)
            Path(ctx.output).write_text(snippet, encoding="utf-8")
        return ctx.result("honeypot snippet rendered", paths=paths, snippet=snippet, output=ctx.output)
    if action != "scan":
        raise FeatureError("--action must be render or scan")
    if not ctx.input:
        raise FeatureError("--input is required for scan")
    text = Path(ctx.input).read_text(encoding="utf-8", errors="replace")
    hits: list[dict[str, Any]] = []
    pattern = re.compile(r'^\S+ .*?"[A-Z]+ (\S+)')
    for line in text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        ip = line.split()[0]
        path = match.group(1)
        if path in DECOYS:
            hits.append({"ip": ip, "path": path})
    return ctx.result("honeypot scan complete", hits=hits, count=len(hits))


def cmd_tarpit(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "render").lower()
    if action == "render":
        snippet = (
            "[Definition]\n"
            "actionban = iptables -I INPUT -s <ip> -p tcp --dport 80 -m connlimit --connlimit-above 8 -j REJECT\n"
            "actionunban = iptables -D INPUT -s <ip> -p tcp --dport 80 -j REJECT\n"
            "\n[danex-tarpit]\n"
            "enabled = true\n"
            "filter = danex-tarpit\n"
            "logpath = /var/log/nginx/access.log\n"
            "maxretry = 6\n"
            "findtime = 300\n"
            "bantime = 1800\n"
        )
        if ctx.output:
            plan = ctx.guard_apply(f"write tarpit snippet to {ctx.output}")
            if plan:
                return plan
            Path(ctx.output).parent.mkdir(parents=True, exist_ok=True)
            Path(ctx.output).write_text(snippet, encoding="utf-8")
        return ctx.result("tarpit snippet rendered", snippet=snippet, output=ctx.output)
    if action != "scan":
        raise FeatureError("--action must be render or scan")
    if not ctx.input:
        raise FeatureError("--input is required for scan")
    threshold = 6
    if ctx.value:
        try:
            threshold = int(json.loads(ctx.value).get("maxretry", threshold)) if ctx.value.strip().startswith("{") else int(ctx.value)
        except (ValueError, AttributeError, json.JSONDecodeError):
            threshold = 6
    counts: dict[str, int] = {}
    pattern = re.compile(r'^\S+ .*?"[A-Z]+ (\S+)')
    for line in Path(ctx.input).read_text(encoding="utf-8", errors="replace").splitlines():
        match = pattern.match(line)
        if not match:
            continue
        path = match.group(1)
        if any(token in path for token in ("/wp-", "/.env", "/phpmyadmin", "/xmlrpc")):
            counts[line.split()[0]] = counts.get(line.split()[0], 0) + 1
    offenders = [{"ip": ip, "hits": hits} for ip, hits in counts.items() if hits >= threshold]
    return ctx.result("tarpit scan complete", offenders=offenders, count=len(offenders))


def _allowlist_secret(ctx: Context) -> str:
    return _state_secret(ctx, "allowlist.key")


def cmd_allowlist(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "render").lower()
    if action == "issue":
        document = _doc(ctx)
        cidr = str(document.get("cidr", ctx.target or ""))
        if not cidr:
            raise FeatureError("cidr or --target is required")
        plan = ctx.guard_apply(f"issue allowlist entry for {cidr}")
        if plan:
            return plan
        secret = _allowlist_secret(ctx)
        seconds = parse_duration(ctx.expires or "24h", 86400)
        payload = json.dumps({"cidr": cidr, "note": document.get("note", ""), "exp": int(time.time()) + seconds}, sort_keys=True)
        encoded = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")
        token = f"{encoded}.{hmac_hex(secret, encoded)}"
        append_jsonl(ctx.state_path("allowlist.jsonl"), {"cidr": cidr, "note": document.get("note", ""), "exp": int(time.time()) + seconds, "token": token})
        return ctx.result("allowlist entry issued", token=token, cidr=cidr)
    if action == "verify":
        token = ctx.value or str(_doc(ctx).get("token", ""))
        if "." not in token:
            return ctx.fail("malformed token")
        if not ctx.state_path("allowlist.key").exists():
            return ctx.fail("no allowlist signing key; issue an entry first")
        secret = _allowlist_secret(ctx)
        encoded, signature = token.rsplit(".", 1)
        if not hmac.compare_digest(hmac_hex(secret, encoded), signature):
            return ctx.fail("signature mismatch")
        try:
            payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        except (ValueError, json.JSONDecodeError):
            return ctx.fail("malformed payload")
        if int(payload.get("exp", 0)) < int(time.time()):
            return ctx.fail("entry expired", cidr=payload.get("cidr"))
        return ctx.result("allowlist entry valid", cidr=payload.get("cidr"), note=payload.get("note", ""))
    if action != "render":
        raise FeatureError("--action must be issue, verify, or render")
    entries: list[dict[str, Any]] = []
    path = ctx.state_path("allowlist.jsonl")
    if path.exists():
        for row in read_jsonl(path):
            if int(row.get("exp", 0)) >= int(time.time()):
                entries.append(row)
    snippet = "geo $danex_allow {\n    default 0;\n" + "".join(f"    {row['cidr']} 1;\n" for row in entries) + "}\n"
    if ctx.output:
        plan = ctx.guard_apply(f"write allowlist snippet to {ctx.output}")
        if plan:
            return plan
        Path(ctx.output).parent.mkdir(parents=True, exist_ok=True)
        Path(ctx.output).write_text(snippet, encoding="utf-8")
    return ctx.result("allowlist rendered", entries=len(entries), snippet=snippet, output=ctx.output)


def cmd_bot_pass(ctx: Context) -> dict[str, Any]:
    document = _doc(ctx)
    ip = str(document.get("ip", ctx.target or ""))
    if not ip:
        raise FeatureError("ip or --target is required")
    expected = document.get("expected") or (ctx.value or "googlebot.com,bingbot.com").split(",")
    if isinstance(expected, str):
        expected = [expected]
    suffixes = tuple(str(item).strip().lower() for item in expected if str(item).strip())
    mapping = document.get("mapping")
    hostname = str(document.get("hostname", ""))
    if isinstance(mapping, dict) and ip in mapping:
        hostname = str(mapping[ip])
    if not hostname:
        try:
            hostname = socket.gethostbyaddr(ip)[0]
        except (socket.herror, socket.gaierror, OSError):
            return ctx.fail("reverse DNS lookup failed", ip=ip)
    verified = any(hostname.lower() == suffix or hostname.lower().endswith("." + suffix) for suffix in suffixes)
    if verified and not isinstance(mapping, dict):
        try:
            resolved = socket.gethostbyname(hostname)
            verified = resolved == ip
        except (socket.gaierror, OSError):
            verified = False
    if not verified:
        return ctx.fail("crawler is not forward-confirmed", ip=ip, hostname=hostname, expected=list(suffixes))
    return ctx.result("crawler verified", ip=ip, hostname=hostname)


def _parse_ts(value: Any) -> float:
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


def cmd_rate_simulator(ctx: Context) -> dict[str, Any]:
    samples = read_jsonl(ctx.input) if ctx.input else []
    config: dict[str, Any] = {"rate": 1.0, "burst": 5.0}
    if ctx.value:
        try:
            config.update(json.loads(ctx.value))
        except json.JSONDecodeError as exc:
            raise FeatureError("--value must be a JSON object") from exc
    rate = max(0.0, float(config.get("rate", 1.0)))
    burst = max(1.0, float(config.get("burst", 5.0)))
    buckets: dict[str, tuple[float, float]] = {}
    allowed = 0
    blocked = 0
    violations: list[dict[str, Any]] = []
    for sample in sorted(samples, key=lambda row: _parse_ts(row.get("ts", 0))):
        key = str(sample.get("key", sample.get("ip", "default")))
        stamp = _parse_ts(sample.get("ts", 0))
        tokens, last = buckets.get(key, (burst, stamp))
        tokens = min(burst, tokens + max(0.0, stamp - last) * rate)
        if tokens >= 1.0:
            tokens -= 1.0
            allowed += 1
        else:
            blocked += 1
            if len(violations) < 20:
                violations.append({"key": key, "ts": stamp})
        buckets[key] = (tokens, stamp)
    return ctx.result("rate simulation complete", allowed=allowed, blocked=blocked, violations=violations, keys=len(buckets))


def cmd_waf_score(ctx: Context) -> dict[str, Any]:
    document = _doc(ctx)
    routes = document.get("routes", [])
    rules = document.get("rules", [])
    if not isinstance(routes, list) or not isinstance(rules, list):
        raise FeatureError("routes and rules must be lists")
    rows: list[dict[str, Any]] = []
    covered = 0
    total = 0
    for route in routes:
        path = str(route.get("path", "/"))
        methods = route.get("methods") or ["GET"]
        for method in methods:
            total += 1
            matched = []
            for rule in rules:
                rule_methods = rule.get("methods") or ["GET"]
                if method not in rule_methods and "*" not in rule_methods:
                    continue
                pattern = str(rule.get("path", ".*"))
                try:
                    if re.search(pattern, path):
                        matched.append(str(rule.get("id", pattern)))
                except re.error:
                    continue
            if matched:
                covered += 1
            rows.append({"path": path, "method": method, "covered": bool(matched), "rules": matched})
    score = round(100.0 * covered / total, 1) if total else 0.0
    return ctx.result("WAF coverage scored", score=score, covered=covered, total=total, rows=rows)


COMMANDS = {
    "proof": cmd_proof,
    "reputation": cmd_reputation,
    "honeypot": cmd_honeypot,
    "tarpit": cmd_tarpit,
    "allowlist": cmd_allowlist,
    "bot-pass": cmd_bot_pass,
    "rate-simulator": cmd_rate_simulator,
    "waf-score": cmd_waf_score,
}
