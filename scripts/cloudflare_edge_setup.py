#!/usr/bin/env python3
"""Apply the narrow Cloudflare edge rules PteroProtect needs.

Only runs when the operator explicitly enabled Cloudflare proxy mode, confirmed
full domain control, and stored a zone ID plus API credentials in config.json.
Credentials are read from the config file and never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DESCRIPTION = "PteroProtect reserve: ACME HTTP-01 and Wings remote API"
ZONE_ID_RE = re.compile(r"^[0-9a-fA-F]{32}$")
API_BASE = os.environ.get(
    "PTEROPROTECT_CLOUDFLARE_API_BASE",
    "https://api.cloudflare.com/client/v4",
).rstrip("/")


class CloudflareError(RuntimeError):
    pass


def load_config(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot read {path}: {exc}")
    if not isinstance(data, dict):
        raise SystemExit(f"{path} does not contain a JSON object")
    return data


def network_section(cfg: dict[str, Any]) -> dict[str, Any]:
    section = cfg.get("network")
    if not isinstance(section, dict):
        raise SystemExit("config.json has no network object")
    return section


def panel_host(cfg: dict[str, Any]) -> str:
    monitor = cfg.get("monitor") if isinstance(cfg.get("monitor"), dict) else {}
    ptlc = cfg.get("ptlc") if isinstance(cfg.get("ptlc"), dict) else {}
    for candidate in (monitor.get("external_url"), ptlc.get("url")):
        if isinstance(candidate, str) and candidate.strip():
            host = (urlparse(candidate.strip()).hostname or "").lower().rstrip(".")
            if host:
                return host
    raise CloudflareError("config.json has no monitor.external_url or ptlc.url hostname")


def auth_headers(network: dict[str, Any]) -> dict[str, str]:
    token = str(network.get("cloudflare_api_token") or "").strip()
    email = str(network.get("cloudflare_api_email") or "").strip()
    key = str(network.get("cloudflare_api_key") or "").strip()
    if token:
        return {"Authorization": f"Bearer {token}"}
    if email and key:
        return {"X-Auth-Email": email, "X-Auth-Key": key}
    raise CloudflareError("missing Cloudflare API token or email + API key")


def api_request(
    method: str,
    path: str,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = API_BASE + path
    body = None
    request_headers = {"Accept": "application/json", "User-Agent": "PteroProtect-cloudflare-edge/1.0"}
    request_headers.update(headers)
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        detail = ""
        try:
            parsed = json.loads(raw)
            errors = parsed.get("errors") or []
            if errors and isinstance(errors[0], dict):
                detail = str(errors[0].get("message") or "")
            else:
                detail = str(parsed.get("message") or "")
        except ValueError:
            detail = raw[:200]
        raise CloudflareError(f"{method} {path} failed: HTTP {exc.code} {detail}".strip())
    except (OSError, ValueError) as exc:
        raise CloudflareError(f"{method} {path} failed: {exc}")
    if not isinstance(parsed, dict) or not parsed.get("success"):
        raise CloudflareError(f"{method} {path} did not return success=true")
    return parsed


def validate_zone(zone_id: str, host: str, headers: dict[str, str]) -> str:
    if not ZONE_ID_RE.match(zone_id):
        raise CloudflareError("zone ID must be 32 hexadecimal characters")
    payload = api_request("GET", f"/zones/{zone_id}", headers)
    result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
    name = str(result.get("name") or "").lower().rstrip(".")
    if not name:
        raise CloudflareError("Cloudflare zone response did not include a zone name")
    if host != name and not host.endswith("." + name):
        raise CloudflareError(f"panel host {host} is not inside Cloudflare zone {name}")
    return name


def desired_rule(host: str) -> dict[str, Any]:
    if any(ch in host for ch in ('"', "\\", "\n", "\r")):
        raise CloudflareError("panel hostname contains unsupported characters")
    return {
        "description": DESCRIPTION,
        "expression": (
            f'(http.host eq "{host}" and '
            '(starts_with(http.request.uri.path, "/.well-known/acme-challenge/") '
            'or starts_with(http.request.uri.path, "/api/remote/")))'
        ),
        "action": "skip",
        "action_parameters": {
            "ruleset": "current",
            "phases": ["http_request_firewall_managed", "http_ratelimit"],
        },
        "enabled": True,
    }


def rule_matches(existing: dict[str, Any], wanted: dict[str, Any]) -> bool:
    if str(existing.get("description") or "") != wanted["description"]:
        return False
    if str(existing.get("expression") or "") != wanted["expression"]:
        return False
    if str(existing.get("action") or "") != wanted["action"]:
        return False
    if bool(existing.get("enabled")) != bool(wanted["enabled"]):
        return False
    current = existing.get("action_parameters")
    if not isinstance(current, dict):
        return False
    if str(current.get("ruleset") or "") != wanted["action_parameters"]["ruleset"]:
        return False
    current_phases = current.get("phases")
    if not isinstance(current_phases, list):
        return False
    return set(str(item) for item in current_phases) == set(wanted["action_parameters"]["phases"])


def ensure_skip_rule(zone_id: str, wanted: dict[str, Any], headers: dict[str, str]) -> str:
    entry_path = f"/zones/{zone_id}/rulesets/phases/http_request_firewall_custom/entrypoint"
    try:
        payload = api_request("GET", entry_path, headers)
    except CloudflareError as exc:
        if "HTTP 404" not in str(exc):
            raise
        payload = {"result": {}}
    ruleset = payload.get("result") if isinstance(payload.get("result"), dict) else {}
    ruleset_id = str(ruleset.get("id") or "")
    rules = ruleset.get("rules") if isinstance(ruleset.get("rules"), list) else []
    existing = None
    for rule in rules:
        if isinstance(rule, dict) and str(rule.get("description") or "") == DESCRIPTION:
            existing = rule
            break
    if existing is not None and rule_matches(existing, wanted):
        return "unchanged"
    if existing is not None and ruleset_id:
        rule_id = str(existing.get("id") or "")
        if rule_id:
            api_request("PUT", f"/zones/{zone_id}/rulesets/{ruleset_id}/rules/{rule_id}", headers, wanted)
            return "updated"
    if ruleset_id:
        api_request("POST", f"/zones/{zone_id}/rulesets/{ruleset_id}/rules", headers, wanted)
        return "created"
    api_request("PUT", entry_path, headers, {"rules": [wanted]})
    return "created"


def apply(config_path: Path) -> int:
    cfg = load_config(config_path)
    network = network_section(cfg)
    if str(network.get("cloudflare_proxy") or "").strip().lower() != "yes":
        raise SystemExit("cloudflare_proxy is not enabled; refusing to change Cloudflare")
    if str(network.get("cloudflare_domain_control") or "").strip().lower() != "yes":
        raise SystemExit("cloudflare_domain_control is not yes; refusing to change Cloudflare")
    zone_id = str(network.get("cloudflare_zone_id") or "").strip()
    if not zone_id:
        raise SystemExit("network.cloudflare_zone_id is empty")
    headers = auth_headers(network)
    host = panel_host(cfg)
    zone_name = validate_zone(zone_id, host, headers)
    wanted = desired_rule(host)
    outcome = ensure_skip_rule(zone_id, wanted, headers)
    print(
        f"[cloudflare] zone {zone_name} ({zone_id}): skip rule for {host} "
        f"ACME + /api/remote/ is {outcome}."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Configure narrow PteroProtect Cloudflare edge rules")
    parser.add_argument("--config-path", default="/pteroprotect/config.json")
    parser.add_argument("action", choices=["apply", "status"], nargs="?", default="apply")
    args = parser.parse_args(argv)
    try:
        if args.action == "status":
            cfg = load_config(Path(args.config_path))
            network = network_section(cfg)
            enabled = (
                str(network.get("cloudflare_proxy") or "").lower() == "yes"
                and str(network.get("cloudflare_domain_control") or "").lower() == "yes"
                and bool(str(network.get("cloudflare_zone_id") or "").strip())
                and (bool(str(network.get("cloudflare_api_token") or "").strip()) or (bool(str(network.get("cloudflare_api_email") or "").strip()) and bool(str(network.get("cloudflare_api_key") or "").strip())))
            )
            print(f"[cloudflare] edge rule setup: {'configured' if enabled else 'disabled'}")
            return 0
        return apply(Path(args.config_path))
    except CloudflareError as exc:
        print(f"[cloudflare] error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
