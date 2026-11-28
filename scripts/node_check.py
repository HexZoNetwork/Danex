#!/usr/bin/env python3
"""Verify that a Wings node is the one Danex expects.

The check compares a stable fingerprint of the node's reported system profile
against a fingerprint stored by the operator. It never prints the API token.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

FINGERPRINT_FIELDS = (
    "version",
    "system.os",
    "system.arch",
    "system.kernel_version",
    "docker.version",
)


class CheckError(RuntimeError):
    pass


def nested(document: dict[str, Any], path: str) -> Any:
    value: Any = document
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def fingerprint(document: dict[str, Any]) -> str:
    canonical = {field: nested(document, field) for field in FINGERPRINT_FIELDS}
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_token(args: argparse.Namespace) -> str:
    if args.token_file:
        try:
            return Path(args.token_file).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise CheckError(f"cannot read token file: {exc}") from exc
    token = os.environ.get("DANEX_NODE_TOKEN", "").strip()
    if token:
        return token
    raise CheckError("set DANEX_NODE_TOKEN or pass --token-file")


def fetch_system(url: str, token: str, timeout: float, insecure: bool) -> dict[str, Any]:
    endpoint = url.rstrip("/") + "/api/system"
    request = urllib.request.Request(endpoint, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "danex-node-check/1",
    })
    context = ssl._create_unverified_context() if insecure else ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            body = response.read(2 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        raise CheckError(f"node returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise CheckError(f"cannot reach node: {exc.reason}") from exc
    try:
        document = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CheckError("node returned invalid JSON") from exc
    if not isinstance(document, dict):
        raise CheckError("node returned a non-object response")
    return document


def verify(document: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    actual_fingerprint = fingerprint(document)
    actual_version = str(document.get("version", ""))
    actual_node = str(document.get("node_id") or document.get("node") or document.get("uuid") or "")
    problems: list[str] = []

    if args.expected_fingerprint and actual_fingerprint != args.expected_fingerprint.lower():
        problems.append("fingerprint mismatch")
    if args.expected_version and actual_version != args.expected_version:
        problems.append("version mismatch")
    if args.expected_node and actual_node and actual_node != args.expected_node:
        problems.append("node identity mismatch")
    if args.expected_node and not actual_node:
        problems.append("node did not report an identity")

    return {
        "ok": not problems,
        "problems": problems,
        "fingerprint": actual_fingerprint,
        "version": actual_version,
        "node": actual_node,
        "profile": {field: nested(document, field) for field in FINGERPRINT_FIELDS},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a Wings node against Danex expectations.")
    parser.add_argument("--url", required=True, help="Wings base URL, for example https://node.example:8443")
    parser.add_argument("--expected-fingerprint", default="", help="expected SHA-256 fingerprint")
    parser.add_argument("--expected-version", default="", help="expected Wings version")
    parser.add_argument("--expected-node", default="", help="expected node id/uuid reported by Wings")
    parser.add_argument("--token-file", default="", help="file containing the Wings API token")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--insecure", action="store_true", help="skip TLS verification (not recommended)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--print-fingerprint", action="store_true", help="print the current fingerprint and exit")
    args = parser.parse_args(argv)

    try:
        token = read_token(args)
        document = fetch_system(args.url, token, args.timeout, args.insecure)
        report = verify(document, args)
    except CheckError as exc:
        print(f"node_check: {exc}", file=sys.stderr)
        return 2

    if args.print_fingerprint:
        print(report["fingerprint"])
        return 0

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("Node Check")
        print(f"  node: {report['node'] or '-'}")
        print(f"  version: {report['version'] or '-'}")
        print(f"  fingerprint: {report['fingerprint']}")
        print(f"  status: {'OK' if report['ok'] else 'MISMATCH'}")
        for problem in report["problems"]:
            print(f"    - {problem}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
