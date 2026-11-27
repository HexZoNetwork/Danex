#!/usr/bin/env python3
"""Render nginx real_ip trust configuration with explicit health reporting."""
from __future__ import annotations

import ipaddress
import json
import pathlib
import sys


ALLOWED_HEADERS = {"CF-Connecting-IP", "X-Forwarded-For", "X-Real-IP", "True-Client-IP"}
BLOCKED_CIDRS = {"0.0.0.0/0", "::/0"}


def as_bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def parse_csv(value: str):
    return [item.strip() for item in str(value).split(",") if item.strip()]


def normalize_cidrs(raw_list, version: int):
    normalized = []
    rejected = []
    seen = set()
    for item in raw_list:
        try:
            net = ipaddress.ip_network(item, strict=False)
        except Exception:
            rejected.append(str(item))
            continue
        if net.version != version:
            rejected.append(str(item))
            continue
        text = net.with_prefixlen
        if text in BLOCKED_CIDRS:
            rejected.append(text)
            continue
        if text not in seen:
            seen.add(text)
            normalized.append(text)
    return normalized, rejected


def render(path, enabled, header, recursive, v4_raw, v6_raw):
    path = pathlib.Path(path)
    header = str(header).strip()
    warnings = []
    if header not in ALLOWED_HEADERS:
        warnings.append(f"unsupported real_ip_header {header!r}; using CF-Connecting-IP")
        header = "CF-Connecting-IP"

    v4, rejected_v4 = normalize_cidrs(parse_csv(v4_raw), 4)
    v6, rejected_v6 = normalize_cidrs(parse_csv(v6_raw), 6)
    cidrs = v4 + v6
    enabled = as_bool(enabled)
    recursive = as_bool(recursive)

    if rejected_v4 or rejected_v6:
        warnings.append(
            "rejected invalid or catch-all trusted proxy CIDRs: "
            + ", ".join(rejected_v4 + rejected_v6)
        )

    degraded = bool(enabled and not cidrs)
    if degraded:
        warnings.append(
            "real_ip_enabled is true but no trusted proxy CIDRs were configured; "
            "client-supplied forwarding headers are ignored"
        )

    lines = [
        "# managed by pteroprotect setup.sh",
        "# real_ip trust chain for CDN / reverse proxy edges",
    ]
    if enabled and cidrs:
        lines.append(f"real_ip_header {header};")
        lines.append(f"real_ip_recursive {'on' if recursive else 'off'};")
        for cidr in v4:
            lines.append(f"set_real_ip_from {cidr};")
        for cidr in v6:
            lines.append(f"set_real_ip_from {cidr};")
    else:
        lines.extend(
            [
                "# real_ip disabled (set network.real_ip_enabled=true and provide trusted_proxy_*_cidrs)",
                "# no set_real_ip_from entries were applied",
            ]
        )
    if degraded:
        lines.append("# DEGRADED: real_ip enabled without trusted proxy CIDRs")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    status = {
        "enabled": enabled,
        "header": header,
        "recursive": recursive,
        "cidr_count": len(cidrs),
        "cidrs": cidrs,
        "rejected_cidrs": rejected_v4 + rejected_v6,
        "degraded": degraded,
        "warnings": warnings,
    }
    status_path = path.parent / "pteroprotect_realip.status.json"
    status_path.write_text(json.dumps(status, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return status


def main(argv):
    if len(argv) != 7:
        print(
            "usage: render_realip.py OUTPUT ENABLED HEADER RECURSIVE V4_CIDRS V6_CIDRS",
            file=sys.stderr,
        )
        return 2
    render(argv[1], argv[2], argv[3], argv[4], argv[5], argv[6])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
