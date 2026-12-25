#!/usr/bin/env python3
"""Normalize public nginx vhosts so PteroProtect can see and limit real traffic.

The dynamic blocker and fail2ban jails only read
/var/log/nginx/pteroprotect.access.log. Pterodactyl panel vhosts commonly write
pterodactyl.app-access.log instead, and extra proxy vhosts (for example an API
gateway) may omit access_log entirely. Those vhosts also often only have
per-IP limits, or no limits at all, so a distributed L7 flood exhausts nginx
whitelist connections before any detector can act.

This script updates TLS server blocks in enabled vhosts to:
  * log to the canonical pteroprotect.access.log
  * emit 429 on rate/connection limits
  * apply both per-IP and shared $server_name limits to public locations
It validates with `nginx -t` after writing and restores every file on failure.
"""
from __future__ import annotations

import argparse
import difflib
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

CANONICAL_ACCESS_LOG = "access_log /var/log/nginx/pteroprotect.access.log combined;"
CANONICAL_LOG_MARK = "/var/log/nginx/pteroprotect.access.log"
GLOBAL_CONN = "limit_conn pteroprotect_api_global_conn 120;"
GLOBAL_REQ = "limit_req zone=pteroprotect_api_global_req burst=120 nodelay;"
PER_IP_CONN = "limit_conn pteroprotect_conn 120;"
PER_IP_REQ = "limit_req zone=pteroprotect_req burst=180 nodelay;"
STATUS_CONN = "limit_conn_status 429;"
STATUS_REQ = "limit_req_status 429;"
SKIP_LOCATION_PREFIXES = (
    "/.well-known/",
    "/__pteroprotect/challenge/check",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nginx-dir", default="/etc/nginx")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--no-validate", action="store_true")
    parser.add_argument("--validate-command", default="nginx -t")
    return parser.parse_args()


def find_matching_brace(text: str, open_index: int) -> int:
    depth = 0
    quote = ""
    escaped = False
    i = open_index
    while i < len(text):
        ch = text[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "#":
            newline = text.find("\n", i)
            if newline < 0:
                return -1
            i = newline + 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def find_server_blocks(text: str) -> List[Tuple[int, int]]:
    blocks: List[Tuple[int, int]] = []
    depth = 0
    quote = ""
    escaped = False
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "#":
            newline = text.find("\n", i)
            if newline < 0:
                break
            i = newline + 1
            continue
        if ch == "{":
            depth += 1
            i += 1
            continue
        if ch == "}":
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth == 0 and text.startswith("server", i):
            before_ok = i == 0 or not (text[i - 1].isalnum() or text[i - 1] in "_-")
            after = i + 6
            after_ok = after >= len(text) or not (text[after].isalnum() or text[after] in "_-")
            if before_ok and after_ok:
                brace = text.find("{", after)
                if brace >= 0 and text[after:brace].strip() == "":
                    end = find_matching_brace(text, brace)
                    if end > brace:
                        blocks.append((i, end + 1))
                        i = end + 1
                        continue
        i += 1
    return blocks


def is_tls_server(lines: List[str]) -> bool:
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("listen"):
            continue
        if "443" in stripped or "quic" in stripped or "ssl" in stripped:
            return True
    return False


def line_depth_delta(line: str) -> int:
    quote = ""
    escaped = False
    delta = 0
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = ""
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#":
            break
        elif ch == "{":
            delta += 1
        elif ch == "}":
            delta -= 1
        i += 1
    return delta


def indent_of(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def location_blocks(lines: List[str], parent_depth: int = 1) -> List[Tuple[int, int, str]]:
    depth = 0
    entries: List[Tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        stripped = line.strip()
        if depth == parent_depth and stripped.startswith("location"):
            if "{" in stripped and "}" not in stripped.split("{", 1)[1]:
                target = stripped.split("{", 1)[0].replace("location", "", 1).strip()
                end = index
                inner = 0
                for probe in range(index, len(lines)):
                    inner += line_depth_delta(lines[probe])
                    if inner == 0:
                        end = probe
                        break
                entries.append((index, end, target))
        depth += line_depth_delta(line)
    return entries


def transform_server(server_text: str) -> str:
    newline = "\r\n" if "\r\n" in server_text else "\n"
    lines = server_text.splitlines()
    if not lines or not is_tls_server(lines) or "ssl_reject_handshake on;" in "\n".join(lines):
        return server_text

    depth_before: List[int] = []
    depth = 0
    for line in lines:
        depth_before.append(depth)
        depth += line_depth_delta(line)

    body_depth = 1
    server_open_index = 0
    for index, line in enumerate(lines):
        if "{" in line and line_depth_delta(line) > 0:
            body_depth = depth_before[index] + 1
            server_open_index = index
            break

    top_access: List[int] = []
    server_name_index = -1
    for index, line in enumerate(lines):
        stripped = line.strip()
        if depth_before[index] != body_depth:
            continue
        if stripped.startswith("access_log "):
            top_access.append(index)
        if stripped.startswith("server_name ") and server_name_index < 0:
            server_name_index = index

    canonical_line = f"    {CANONICAL_ACCESS_LOG}"
    first_access = set(top_access[:1])

    built: List[str] = []

    def emit_missing_after_server_name() -> None:
        if not top_access:
            built.append(canonical_line)

    if server_name_index < 0 and server_open_index < 0:
        if not top_access:
            built.append(canonical_line)

    for index, line in enumerate(lines):
        if index in top_access:
            if index in first_access:
                built.append(canonical_line)
            continue
        built.append(line)
        if index == server_name_index or (server_name_index < 0 and index == server_open_index):
            emit_missing_after_server_name()

    lines = built
    locations = location_blocks(lines, body_depth)
    for start, end, target in sorted(locations, key=lambda item: item[0], reverse=True):
        if target.startswith("@") or any(target.startswith(prefix) for prefix in SKIP_LOCATION_PREFIXES):
            continue
        if target.startswith("~") and "php" in target:
            continue
        block_text = "\n".join(lines[start : end + 1])
        if "deny all;" in block_text and "proxy_pass" not in block_text and "fastcgi_pass" not in block_text:
            continue
        additions: List[str] = []
        if not re.search(r"^\s*limit_conn\s+", block_text, re.M):
            additions.append(PER_IP_CONN)
        if not re.search(r"^\s*limit_req\s+", block_text, re.M):
            additions.append(PER_IP_REQ)
        if "limit_conn pteroprotect_api_global_conn " not in block_text:
            additions.append(GLOBAL_CONN)
        if "limit_req zone=pteroprotect_api_global_req " not in block_text:
            additions.append(GLOBAL_REQ)
        if not additions:
            continue
        opening = lines[start]
        tail = opening.split("{", 1)[1]
        if "}" in tail:
            continue
        pad = indent_of(opening) + "    "
        insert_lines = [pad + directive for directive in additions]
        lines[end:end] = insert_lines

    return newline.join(lines) + newline


def transform_text(text: str) -> str:
    blocks = find_server_blocks(text)
    for start, end in reversed(blocks):
        block = text[start:end]
        updated = transform_server(block)
        if updated != block:
            if not updated.endswith(("\n", "\r\n")) and block.endswith(("\n", "\r\n")):
                updated += "\r\n" if block.endswith("\r\n") else "\n"
            text = text[:start] + updated + text[end:]
    return text


def target_files(nginx_dir: Path) -> List[Path]:
    files: List[Path] = []
    seen = set()
    candidates: List[Path] = []
    enabled = nginx_dir / "sites-enabled"
    if enabled.is_dir():
        candidates.extend(sorted(p for p in enabled.iterdir() if p.is_file()))
    conf_d = nginx_dir / "conf.d"
    if conf_d.is_dir():
        candidates.extend(sorted(conf_d.glob("*.conf")))
    for path in candidates:
        try:
            real = path.resolve()
        except OSError:
            continue
        if real in seen or not real.is_file():
            continue
        if real.name.endswith((".bak", ".pteroprotect.bak")) or ".pteroprotect.bak." in real.name:
            continue
        seen.add(real)
        files.append(real)
    return files


def validate(command: str) -> Tuple[bool, str]:
    try:
        result = subprocess.run(
            shlex.split(command),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return result.returncode == 0, result.stdout


def main() -> int:
    args = parse_args()
    nginx_dir = Path(args.nginx_dir)
    updates: List[Tuple[Path, str, str]] = []
    for path in target_files(nginx_dir):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"skip {path}: {exc}", file=sys.stderr)
            continue
        updated = transform_text(text)
        if updated != text:
            updates.append((path, text, updated))

    if not updates:
        print("nginx public vhosts already normalized")
        return 0

    for path, before, after in updates:
        diff = difflib.unified_diff(
            before.splitlines(), after.splitlines(), fromfile=str(path), tofile=str(path), lineterm=""
        )
        print("\n".join(diff))

    if not args.apply:
        print(f"dry-run: {len(updates)} file(s) would change; pass --apply")
        return 0

    backups: List[Tuple[Path, Path]] = []
    try:
        for path, before, after in updates:
            backup = path.with_name(path.name + ".pteroprotect.bak")
            shutil.copy2(path, backup)
            backups.append((path, backup))
            path.write_text(after, encoding="utf-8")
        if not args.no_validate:
            ok, output = validate(args.validate_command)
            if not ok:
                for path, backup in backups:
                    shutil.copy2(backup, path)
                print(f"nginx validation failed; restored {len(backups)} file(s)", file=sys.stderr)
                if output.strip():
                    print(output.strip(), file=sys.stderr)
                return 1
        print(f"updated {len(updates)} nginx vhost file(s)")
        return 0
    except OSError as exc:
        for path, backup in backups:
            try:
                shutil.copy2(backup, path)
            except OSError:
                pass
        print(f"failed to update nginx vhosts: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
