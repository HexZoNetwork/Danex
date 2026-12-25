#!/usr/bin/env python3
"""Incrementally aggregate nginx access-log requests over a rolling window.

The host logger used to sample the last N lines of one access log. Under a
multi-thousand-request-per-second flood that sample covers a fraction of a
second, so no client ever reaches the per-window ban threshold. This helper
keeps a small per-IP/bucket state file and only parses newly appended lines,
covering a real time window (default 60 seconds) without re-reading the log.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
import time
from datetime import datetime
from typing import Dict, Iterable, Optional, Tuple

LINE_RE = re.compile(
    r'^(\S+)\s+\S+\s+\S+\s+\[([^\]]+)\]\s+"([^"]*)"\s+(\d{3})(?:\s|$)'
)
TS_FMT = "%d/%b/%Y:%H:%M:%S %z"
WARMUP_BYTES = 4 * 1024 * 1024
MAX_READ_BYTES = 32 * 1024 * 1024
LIMITER_STATUSES = {429, 461, 463}


def parse_ip(raw: str) -> str:
    value = raw.strip()
    if value.startswith("["):
        match = re.match(r"^\[([^\]]+)\](?::\d+)?$", value)
        if not match:
            return ""
        value = match.group(1)
    elif value.count(":") == 1:
        host, port = value.rsplit(":", 1)
        if port.isdigit():
            value = host
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return ""
    if addr.is_loopback or addr.is_unspecified or addr.is_multicast:
        return ""
    return str(addr)


def normalize_path(target: str) -> str:
    if target in ("", "-", "*"):
        return "/"
    if target.startswith("http://") or target.startswith("https://"):
        rest = target.split("://", 1)[1]
        slash = rest.find("/")
        target = rest[slash:] if slash >= 0 else "/"
    path = target.split("?", 1)[0] or "/"
    return re.sub(r"/+", "/", path)


def compile_regex(pattern: str) -> re.Pattern:
    if not pattern:
        return re.compile(r"(?!x)x")
    try:
        return re.compile(pattern)
    except re.error:
        return re.compile(r"(?!x)x")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--window", type=int, default=60)
    parser.add_argument("--bucket-sec", type=int, default=5)
    parser.add_argument("--max-ips", type=int, default=8000)
    parser.add_argument("--top", type=int, default=500)
    parser.add_argument("--accepted-ignore-regex", default="")
    parser.add_argument(
        "--overload-ignore-regex",
        default=r"^/locales/|^/assets/|^/favicon\.ico$|^/robots\.txt$|^/favicons/|^/storage/",
    )
    parser.add_argument("--limiter-ignore-regex", default="")
    return parser.parse_args()


def load_state(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "inode": 0, "offset": 0, "buckets": {}}


def save_json_atomic(path: str, payload: dict) -> None:
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"))
    os.replace(tmp, path)


def write_lines_atomic(path: str, rows: Iterable[Tuple[int, str]]) -> None:
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as handle:
        for count, ip in rows:
            handle.write(f"{count:8d} {ip}\n")
    os.replace(tmp, path)


def prune_buckets(buckets: Dict[str, Dict[str, list]], cutoff: int) -> None:
    for key in list(buckets.keys()):
        try:
            bucket = int(key)
        except (TypeError, ValueError):
            del buckets[key]
            continue
        if bucket < cutoff:
            del buckets[key]


def read_new_bytes(
    log_path: str, state: dict, window_sec: int
) -> Tuple[list[str], int, int, bool]:
    try:
        stat = os.stat(log_path)
    except OSError:
        return [], int(state.get("inode", 0)), int(state.get("offset", 0)), False

    inode = stat.st_ino
    size = stat.st_size
    offset = int(state.get("offset", 0) or 0)
    reset = False
    if int(state.get("inode", 0) or 0) != inode or offset > size or offset < 0:
        offset = max(0, size - WARMUP_BYTES)
        reset = True
    if size - offset > MAX_READ_BYTES:
        offset = size - MAX_READ_BYTES
    if offset == size:
        return [], inode, offset, reset

    try:
        with open(log_path, "rb") as handle:
            handle.seek(offset)
            if offset > 0:
                handle.seek(offset - 1)
                if handle.read(1) != b"\n":
                    handle.readline()
                    offset = handle.tell()
            if size - offset > MAX_READ_BYTES:
                handle.seek(size - MAX_READ_BYTES)
                offset = handle.tell()
                handle.readline()
                offset = handle.tell()
            raw = handle.read()
            new_offset = handle.tell()
    except OSError:
        return [], inode, offset, reset
    lines = raw.decode("utf-8", errors="replace").splitlines()
    return lines, inode, new_offset, reset


def parse_line(
    line: str, now: float, window_sec: int, bucket_sec: int
) -> Optional[Tuple[str, int, str, int]]:
    match = LINE_RE.match(line)
    if not match:
        return None
    ip = parse_ip(match.group(1))
    if not ip:
        return None
    try:
        ts = datetime.strptime(match.group(2), TS_FMT).timestamp()
    except ValueError:
        return None
    if ts > now + 300:
        ts = now
    if ts < now - window_sec - bucket_sec * 2:
        return None
    request = match.group(3)
    parts = request.split()
    if len(parts) < 2:
        return None
    path = normalize_path(parts[1])
    status = int(match.group(4))
    bucket = int(ts // bucket_sec) * bucket_sec
    return ip, bucket, path, status


def main() -> int:
    args = parse_args()
    window_sec = max(10, min(600, args.window))
    bucket_sec = max(1, min(60, args.bucket_sec))
    os.makedirs(args.out_dir, exist_ok=True)

    accepted_ignore = compile_regex(args.accepted_ignore_regex)
    overload_ignore = compile_regex(args.overload_ignore_regex)
    limiter_ignore = compile_regex(args.limiter_ignore_regex)

    state = load_state(args.state)
    buckets = state.get("buckets")
    if not isinstance(buckets, dict):
        buckets = {}

    lines, inode, new_offset, reset = read_new_bytes(args.log, state, window_sec)
    if reset:
        buckets = {}
    now = time.time()
    cutoff = (int((now - window_sec) // bucket_sec) * bucket_sec)

    for line in lines:
        parsed = parse_line(line, now, window_sec, bucket_sec)
        if parsed is None:
            continue
        ip, bucket, path, status = parsed
        if bucket < cutoff:
            continue
        bucket_key = str(bucket)
        bucket_map = buckets.get(bucket_key)
        if not isinstance(bucket_map, dict):
            bucket_map = {}
            buckets[bucket_key] = bucket_map
        if ip not in bucket_map and len(bucket_map) >= max(100, args.max_ips):
            continue
        entry = bucket_map.get(ip)
        if not isinstance(entry, list) or len(entry) != 3:
            entry = [0, 0, 0]
        if 200 <= status <= 399 and not accepted_ignore.search(path):
            entry[0] += 1
        if not (200 <= status <= 399) and not overload_ignore.search(path):
            entry[1] += 1
        if status in LIMITER_STATUSES and not limiter_ignore.search(path):
            entry[2] += 1
        bucket_map[ip] = entry

    prune_buckets(buckets, cutoff)

    totals = {
        "accepted": {},
        "overload": {},
        "limiter": {},
    }
    for bucket_map in buckets.values():
        if not isinstance(bucket_map, dict):
            continue
        for ip, entry in bucket_map.items():
            if not isinstance(entry, list) or len(entry) != 3:
                continue
            try:
                counts = [int(entry[0]), int(entry[1]), int(entry[2])]
            except (TypeError, ValueError):
                continue
            for index, name in enumerate(("accepted", "overload", "limiter")):
                if counts[index] > 0:
                    totals[name][ip] = totals[name].get(ip, 0) + counts[index]

    top_n = max(1, args.top)
    order = lambda target: sorted(
        ((count, ip) for ip, count in target.items()), key=lambda item: (-item[0], item[1])
    )[:top_n]
    accepted_rows = order(totals["accepted"])
    overload_rows = order(totals["overload"])
    limiter_rows = order(totals["limiter"])
    write_lines_atomic(os.path.join(args.out_dir, "accepted.txt"), accepted_rows)
    write_lines_atomic(os.path.join(args.out_dir, "overload.txt"), overload_rows)
    write_lines_atomic(os.path.join(args.out_dir, "limiter.txt"), limiter_rows)

    summary = {
        "version": 1,
        "window_sec": window_sec,
        "bucket_sec": bucket_sec,
        "generated_at": int(now),
        "lines_processed": len(lines),
        "accepted_total": sum(totals["accepted"].values()),
        "overload_total": sum(totals["overload"].values()),
        "limiter_total": sum(totals["limiter"].values()),
        "unique_ips": len(set(totals["accepted"]) | set(totals["overload"])),
        "top_accepted": accepted_rows[0][0] if accepted_rows else 0,
        "top_overload": overload_rows[0][0] if overload_rows else 0,
        "top_limiter": limiter_rows[0][0] if limiter_rows else 0,
    }
    save_json_atomic(os.path.join(args.out_dir, "summary.json"), summary)

    state = {
        "version": 1,
        "inode": inode,
        "offset": new_offset,
        "buckets": buckets,
    }
    save_json_atomic(args.state, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
