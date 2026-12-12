#!/usr/bin/env python3
"""Prove every PHP WAF bypass still has an equivalent nginx control."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_NGINX = ROOT / "host_overrides/nginx/snippets/pteroprotect_server.conf"
DEFAULT_PHP = ROOT / "panel_overrides/app/Http/Middleware/Security/PteroProtectWaf.php"

BYPASSES = {
    "remote": "isRemoteApiPath",
    "application": "isApplicationApiPath",
}


def php_bypasses(text: str) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for name, function in BYPASSES.items():
        body = re.search(
            rf"function\s+{function}\s*\([^)]*\)\s*:\s*bool\s*\{{(.*?)\n\s*\}}",
            text,
            re.S,
        )
        if not body:
            raise SystemExit(f"could not find {function} in the WAF middleware")
        match = re.search(r"preg_match\(\s*(['\"])(.*?)\1", body.group(1), re.S)
        if not match:
            raise SystemExit(f"could not find the preg_match pattern in {function}")
        raw = match.group(2)
        inner = raw[1 : raw.rfind(raw[0])] if len(raw) > 1 and raw[0] in "#/~" else raw
        inner = inner.strip("^$")
        inner = re.sub(r"\(\?:/\|\$\)", "", inner)
        inner = inner.strip("/")
        found[name] = {
            "function": function,
            "php_pattern": raw,
            "prefix": inner,
        }
    return found


def parse_locations(text: str) -> list[dict[str, str]]:
    locations: list[dict[str, str]] = []
    for match in re.finditer(r"(?m)^\s*location\s+([^{]+?)\s*\{", text):
        start = match.end() - 1
        depth = 0
        quote: str | None = None
        comment = False
        index = start
        while index < len(text):
            char = text[index]
            if comment:
                if char == "\n":
                    comment = False
            elif quote:
                if char == quote and text[index - 1] != "\\":
                    quote = None
            elif char == "#":
                comment = True
            elif char in "\"'":
                quote = char
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        locations.append({"pattern": match.group(1), "body": text[start + 1 : index]})
    return locations


def normalize(pattern: str) -> str:
    text = pattern.strip()
    text = re.sub(r"^(?:\^~\s*|=\s*|~\*\s*|~\s*)", "", text)
    text = text.strip("\"'")
    text = text.lstrip("^").rstrip("$")
    if len(text) > 1:
        text = text.rstrip("/")
    return text


def controls(body: str) -> set[str]:
    found: set[str] = set()
    if re.search(r"(?m)^\s*auth_request\s+", body):
        found.add("provider_gate")
    if re.search(r"(?m)^\s*limit_req\s+", body):
        found.add("rate_limit")
    if re.search(r"(?m)^\s*limit_conn\s+", body):
        found.add("connection_limit")
    return found


def documented(body: str) -> bool:
    return bool(re.search(r"(?i)skip|laravel|machine auth|browser session", body))


def evaluate(
    bypasses: dict[str, dict[str, str]],
    locations: list[dict[str, str]],
) -> dict[str, Any]:
    rows = []
    ok = True
    for name, info in bypasses.items():
        prefix = "/" + info["prefix"].strip("/")
        matched = []
        for location in locations:
            if normalize(location["pattern"]) == prefix or normalize(location["pattern"]).startswith(prefix + "/"):
                matched.append(
                    {
                        "location": location["pattern"].strip(),
                        "controls": sorted(controls(location["body"])),
                        "documented": documented(location["body"]),
                    }
                )
        provider = any("provider_gate" in row["controls"] for row in matched)
        compensating = any(
            row["documented"]
            and ("rate_limit" in row["controls"] or "connection_limit" in row["controls"])
            for row in matched
        )
        covered = provider or compensating
        reason = "provider gate" if provider else ("documented compensating control" if compensating else "no equivalent nginx control")
        if not matched:
            reason = "no nginx location"
        if not covered:
            ok = False
        rows.append(
            {
                "name": name,
                "php_pattern": info["php_pattern"],
                "prefix": prefix,
                "locations": matched,
                "covered": covered,
                "reason": reason,
            }
        )
    return {"ok": ok, "bypasses": rows}


def render(report: dict[str, Any]) -> str:
    lines = []
    for row in report["bypasses"]:
        state = "PASS" if row["covered"] else "FAIL"
        lines.append(f"{state}  {row['name']:<12} {row['prefix']:<24} {row['reason']}")
        for location in row["locations"]:
            lines.append(
                f"      {location['location']}  controls={','.join(location['controls']) or '-'}"
            )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nginx", default=str(DEFAULT_NGINX))
    parser.add_argument("--php", default=str(DEFAULT_PHP))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        php_text = Path(args.php).read_text(encoding="utf-8")
        nginx_text = Path(args.nginx).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"waf bypass matrix: {exc}", file=sys.stderr)
        return 2

    report = evaluate(php_bypasses(php_text), parse_locations(nginx_text))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
