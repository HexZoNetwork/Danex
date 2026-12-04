#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re


ROOT = pathlib.Path(__file__).resolve().parents[1]
ZONES = ROOT / "host_overrides/nginx/conf.d/pteroprotect_http_zones.conf"
SNIPPET = ROOT / "host_overrides/nginx/snippets/pteroprotect_server.conf"
SYSCTL = ROOT / "host_overrides/sysctl/pteroprotect.conf"
JAIL = ROOT / "host_overrides/fail2ban/jail.d/pteroprotect.local"
SITE = ROOT / "host_overrides/nginx/sites-available/pterodactyl.conf"


def assert_contains(text: str, needle: str, message: str) -> None:
    if needle not in text:
        raise AssertionError(message)


def assert_not_contains(text: str, needle: str, message: str) -> None:
    if needle in text:
        raise AssertionError(message)


def extract_map_regex(text: str, variable: str, result: str) -> re.Pattern[str]:
    match = re.search(
        rf"map \${re.escape(variable)} \${re.escape(result)} \{{\s*default\s+[^;]+;\s*\"(?P<regex>~[^\"]+)\"",
        text,
        re.DOTALL,
    )
    if not match:
        raise AssertionError(f"map {variable} -> {result} regex not found")
    raw = match.group("regex")
    if raw.startswith("~*"):
        return re.compile(raw[2:], re.IGNORECASE)
    if raw.startswith("~"):
        return re.compile(raw[1:])
    raise AssertionError(f"map {variable} regex must be a PCRE match")


def main() -> int:
    zones = ZONES.read_text(encoding="utf-8")
    snippet = SNIPPET.read_text(encoding="utf-8")
    sysctl = SYSCTL.read_text(encoding="utf-8")
    jail = JAIL.read_text(encoding="utf-8")
    site = SITE.read_text(encoding="utf-8")

    # The SQLi probe must be produced by an http-context map, not hard-set to 0
    # in the server snippet. A hard-set value made the deny, the sqli access log,
    # the fail2ban jail, and ddos_host_logger's sqli detector all dead wiring.
    assert_not_contains(snippet, "set $pteroprotect_sqli_probe 0;", "sqli probe must not be hard-set to 0")
    assert_contains(zones, "map $request_uri $pteroprotect_sqli_probe {", "sqli probe map missing from http zones")
    assert_contains(snippet, "if ($pteroprotect_sqli_probe) {", "sqli probe deny check missing")
    assert_contains(
        snippet,
        "access_log /var/log/nginx/pteroprotect.sqli.log combined if=$pteroprotect_sqli_probe;",
        "sqli log must use combined format because fail2ban and ddos_host_logger parse combined lines",
    )

    sqli = extract_map_regex(zones, "request_uri", "pteroprotect_sqli_probe")
    for probe in (
        "/?id=1+union+select+1",
        "/?q=UNION%20SELECT%20password%20FROM%20users",
        "/?id=%27%20OR%201=1",
        "/?q=1%27%20AND%20sleep(5)--",
    ):
        if not sqli.search(probe):
            raise AssertionError(f"sqli map must flag probe: {probe}")
    for benign in ("/", "/server/select-plan", "/docs/from-backup", "/api/client/servers/abc/resources"):
        if sqli.search(benign):
            raise AssertionError(f"sqli map must not flag benign path: {benign}")

    # The rate-limit key must bucket IPv6 clients by /64 where possible so an
    # attacker cannot rotate inside a single allocation.
    assert_not_contains(zones, "geo $pteroprotect_rate_key", "rate key must not use the non-masking geo stub")
    assert_contains(zones, "map $remote_addr $pteroprotect_rate_key {", "IPv6 /64 rate key map missing")
    rate = extract_map_regex(zones, "remote_addr", "pteroprotect_rate_key")
    full = rate.search("2001:db8:abcd:1234:5678:9abc:def0:1")
    if not full or full.group(1) != "2001:db8:abcd:1234":
        raise AssertionError("rate key must reduce a full IPv6 address to its /64 prefix")
    if rate.search("2001:db8::1") or rate.search("1.2.3.4"):
        raise AssertionError("rate key must fall back to the exact address for compressed IPv6 and IPv4")

    # CVE-2016-5696 mitigation: the challenge ACK limit must not be disabled.
    assert_contains(sysctl, "net.ipv4.tcp_challenge_ack_limit = 1000", "challenge ACK limit must stay at the mitigated value")
    assert_not_contains(sysctl, "tcp_challenge_ack_limit = 999999999", "challenge ACK limit must not be disabled")
    assert_contains(sysctl, "net.ipv4.conf.all.arp_ignore = 1", "ARP spoofing hardening missing")
    assert_contains(sysctl, "net.ipv4.conf.all.arp_announce = 2", "ARP spoofing hardening missing")

    # The probe endpoints must use a real content handler so limit_req/limit_conn
    # run before the response; `return 200` short-circuits nginx before preaccess.
    probe_file = ROOT / "panel_overrides/public/__pteroprotect/unknown.txt"
    if not probe_file.is_file():
        raise AssertionError("probe response file missing")
    for probe in ("/ip", "/whoami", "/origin-ip", "/myip"):
        line = next((ln for ln in snippet.splitlines() if ln.startswith(f"location = {probe} ")), "")
        if not line:
            raise AssertionError(f"probe location missing: {probe}")
        assert_contains(line, "try_files /__pteroprotect/unknown.txt =404;", f"{probe} must serve a file so limits apply")
        assert_not_contains(line, "return 200", f"{probe} must not short-circuit rate limits with return")

    # Repeat offenders should escalate, but all-port recidive bans stay opt-in.
    assert_contains(jail, "bantime.increment = true", "fail2ban ban escalation missing")
    assert_contains(jail, "bantime.maxtime = 604800", "fail2ban max ban window missing")
    if not re.search(r"\[recidive\]\s+enabled = false", jail, re.MULTILINE):
        raise AssertionError("recidive all-port bans must stay disabled by default")
    assert_contains(jail, "bantime = 172800", "sqli jail must ban for two days")
    assert_contains(jail, "bantime = 14400", "wings API abuse jail must ban for four hours")

    # The cleartext vhost must never serve the panel or PHP.
    assert_contains(site, "return 301 https://$host$request_uri;", "HTTP vhost must force HTTPS")
    assert_contains(site, "location ^~ /.well-known/acme-challenge/", "HTTP vhost must keep ACME renewals reachable")
    if site.count("location ~ \\.php$") != 1:
        raise AssertionError("PHP handler must only exist in the TLS vhost")
    if site.count("listen 80 default_server;") != 1:
        raise AssertionError("expected exactly one cleartext vhost")

    print("nginx ddos wiring tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
