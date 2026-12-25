#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re


ROOT = pathlib.Path(__file__).resolve().parents[1]
FILTER_DIR = ROOT / "host_overrides/fail2ban/filter.d"


CASES = {
    "pteroprotect-wings-api-abuse.conf": {
        "malicious": [
            '8.8.8.8 - - [17/May/2026:12:00:00 +0000] "GET /api/servers/abc/files/list HTTP/1.1" 401 12 "-" "curl"',
            '8.8.4.4 - - [17/May/2026:12:00:01 +0000] "POST /api/remote/servers/abc/install HTTP/1.1" 403 12 "-" "curl"',
        ],
        "benign": [
            '1.1.1.1 - - [17/May/2026:12:00:02 +0000] "GET /api/servers/abc/resources HTTP/1.1" 429 12 "-" "Wings"',
            '1.0.0.1 - - [17/May/2026:12:00:03 +0000] "GET /api/servers/abc/ws HTTP/1.1" 502 12 "-" "Wings"',
        ],
    },
    "pteroprotect-auth-abuse.conf": {
        "malicious": [
            '203.0.113.10 - - [17/May/2026:12:01:00 +0000] "POST /auth/login HTTP/1.1" 401 12 "-" "curl"',
            '203.0.113.11 - - [17/May/2026:12:01:01 +0000] "GET /auth/password/reset HTTP/1.1" 403 12 "-" "curl"',
        ],
        "benign": [
            '203.0.113.12 - - [17/May/2026:12:01:02 +0000] "GET /auth/login HTTP/1.1" 200 1200 "-" "Mozilla"',
            '203.0.113.13 - - [17/May/2026:12:01:03 +0000] "GET / HTTP/1.1" 404 12 "-" "curl"',
            '203.0.113.14 - - [17/May/2026:12:01:04 +0000] "POST /auth/login HTTP/1.1" 422 12 "-" "Mozilla"',
            '203.0.113.15 - - [17/May/2026:12:01:05 +0000] "GET /auth/password/reset HTTP/1.1" 419 12 "-" "Mozilla"',
        ],
    },
    "pteroprotect-nginx-sqli.conf": {
        "malicious": [
            '192.0.2.10 - - [17/May/2026:12:02:00 +0000] "GET /?q=UNION%20SELECT%20password%20FROM%20users HTTP/1.1" 403 12 "-" "sqlmap"',
            '192.0.2.11 - - [17/May/2026:12:02:01 +0000] "GET /?id=%27 OR 1=1 HTTP/1.1" 403 12 "-" "sqlmap"',
            '192.0.2.14 - - [17/May/2026:12:02:04 +0000] "GET /?id=1%27%20OR%20%271%27=%271 HTTP/2.0" 403 146 "-" "curl/8.5.0"',
            '192.0.2.15 - - [17/May/2026:12:02:05 +0000] "GET /?id=1%20and%20sleep%281%29 HTTP/1.1" 403 146 "-" "curl/8.5.0"',
        ],
        "benign": [
            '192.0.2.12 - - [17/May/2026:12:02:02 +0000] "GET /server/select-plan HTTP/1.1" 200 12 "-" "Mozilla"',
            '192.0.2.13 - - [17/May/2026:12:02:03 +0000] "GET /docs/from-backup HTTP/1.1" 200 12 "-" "Mozilla"',
        ],
    },
    "pteroprotect-ratelimit.conf": {
        "malicious": [
            '198.51.100.30 - - [17/May/2026:12:04:00 +0000] "GET /api/client/servers HTTP/1.1" 429 12 "-" "curl"',
            '198.51.100.31 - - [17/May/2026:12:04:01 +0000] "POST /__pteroprotect/challenge HTTP/2.0" 461 12 "-" "curl"',
            '198.51.100.32 - - [17/May/2026:12:04:02 +0000] "GET / HTTP/1.1" 463 12 "-" "curl"',
        ],
        "benign": [
            '198.51.100.33 - - [17/May/2026:12:04:03 +0000] "GET /api/client/servers HTTP/1.1" 403 12 "-" "curl"',
            '198.51.100.34 - - [17/May/2026:12:04:04 +0000] "GET / HTTP/1.1" 200 12 "-" "curl"',
        ],
    },
    "pteroprotect-waf-deny.conf": {
        "malicious": [
            '[2026-05-17 12:03:00] action=deny reason=signature ip=198.51.100.20 path=/bad',
            '[2026-05-17 12:03:01] action=deny reason=headless-stealth ip=198.51.100.21 path=/admin',
        ],
        "benign": [
            '[2026-05-17 12:03:02] action=deny reason=rate-limit ip=198.51.100.22 path=/api/client',
            '[2026-05-17 12:03:03] action=allow reason=signature ip=198.51.100.23 path=/ok',
        ],
    },
    "pteroprotect-challenge-abuse.conf": {
        "malicious": [
            '[2026-05-17 12:03:04] action=ban reason=challenge-abuse ip=198.51.100.40 duration=60 detail=new_churn',
            '[2026-05-17 12:03:05] action=ban reason=challenge-abuse ip=2001:db8::40 duration=120 detail=answer_wrong',
        ],
        "benign": [
            '[2026-05-17 12:03:06] action=allow reason=challenge-abuse ip=198.51.100.41 duration=60 detail=new_churn',
            '[2026-05-17 12:03:07] action=unban reason=challenge-abuse ip=198.51.100.42 duration=60 detail=new_churn',
        ],
    },
}


def run_case(name: str, lines: list[str]) -> int:
    text = (FILTER_DIR / name).read_text(encoding="utf-8")
    raw = ""
    for line in text.splitlines():
        if line.startswith("failregex = "):
            raw = line.split("=", 1)[1].strip()
            break
    if not raw:
        raise AssertionError(f"{name}: failregex not found")
    pattern = raw.replace("%%", "%").replace("<HOST>", r"(?P<host>\d{1,3}(?:\.\d{1,3}){3}|[0-9A-Fa-f:.]+)")
    regex = re.compile(pattern)
    matched = 0
    for line in lines:
        without_date = re.sub(r"\[[^\]]+\]\s*", "", line, count=1)
        if regex.search(without_date):
            matched += 1
    return matched


def main() -> int:
    jail = (ROOT / "host_overrides/fail2ban/jail.d/pteroprotect.local").read_text(encoding="utf-8")
    installer = (ROOT / "scripts/install_fail2ban.sh").read_text(encoding="utf-8")
    if "touch /var/log/pteroprotect/challenge-abuse.log" not in installer:
        raise AssertionError("fail2ban installer must pre-create the challenge abuse log")
    if not re.search(r"\[recidive\]\s+enabled = false", jail, re.MULTILINE):
        raise AssertionError("recidive all-port bans must be disabled by default")
    waf_filter = (FILTER_DIR / "pteroprotect-waf-deny.conf").read_text(encoding="utf-8")
    challenge_filter = (FILTER_DIR / "pteroprotect-challenge-abuse.conf").read_text(encoding="utf-8")
    datepattern_line = r"datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]"
    if datepattern_line not in waf_filter:
        raise AssertionError("WAF deny filter must parse bracketed WAF log timestamps")
    if datepattern_line not in challenge_filter:
        raise AssertionError("challenge abuse filter must parse bracketed timestamps")
    for section in (
        "pteroprotect-waf-deny",
        "pteroprotect-challenge-abuse",
        "pteroprotect-nginx-sqli",
        "pteroprotect-auth-abuse",
        "pteroprotect-wings-api-abuse",
        "pteroprotect-ratelimit-abuse",
    ):
        block = re.search(rf"\[{re.escape(section)}\](?:(?!\n\[).)*", jail, re.DOTALL)
        if not block:
            raise AssertionError(f"missing jail section {section}")
        action = re.search(
            r'^action\s*=\s*pteroprotect-site-blacklist\[ttl=([0-9]+)\]',
            block.group(0),
            re.MULTILINE,
        )
        if not action:
            raise AssertionError(f"{section} must use the L7 site-blacklist action")
    action_file = ROOT / "host_overrides/fail2ban/action.d/pteroprotect-site-blacklist.conf"
    if not action_file.is_file():
        raise AssertionError("missing fail2ban site-blacklist action")
    action_text = action_file.read_text(encoding="utf-8")
    if "pteroprotect_site_blacklist.py ban <ip> <ttl>" not in action_text:
        raise AssertionError("fail2ban action must ban through the L7 site blacklist")
    if "pteroprotect_site_blacklist.py unban <ip>" not in action_text:
        raise AssertionError("fail2ban action must unban through the L7 site blacklist")
    installer_text = (ROOT / "scripts/install_fail2ban.sh").read_text(encoding="utf-8")
    if "host_overrides/fail2ban/action.d" not in installer_text:
        raise AssertionError("fail2ban installer must install action.d overrides")
    if "2606:4700::/32" not in jail:
        raise AssertionError("fail2ban ignoreip must include Cloudflare edge ranges")
    if not re.search(r"\[pteroprotect-auth-abuse\].*?findtime = 600.*?maxretry = 40", jail, re.DOTALL):
        raise AssertionError("auth jail must be NAT/mobile tolerant")
    if not re.search(r"\[pteroprotect-waf-deny\].*?logpath = /var/log/pteroprotect/waf\.log.*?maxretry = 8.*?bantime = 7200", jail, re.DOTALL):
        raise AssertionError("WAF deny jail must watch persistent log and ban high-confidence repeats")
    if not re.search(r"\[pteroprotect-challenge-abuse\].*?logpath = /var/log/pteroprotect/challenge-abuse\.log.*?maxretry = 1.*?bantime = 1800", jail, re.DOTALL):
        raise AssertionError("challenge abuse jail must watch the guard abuse log")
    for section in ("pteroprotect-auth-abuse", "pteroprotect-wings-api-abuse", "pteroprotect-ratelimit-abuse"):
        if not re.search(rf"\[{re.escape(section)}\](?:(?!\n\[).)*?logpath = /var/log/nginx/pteroprotect\.access\.log", jail, re.DOTALL):
            raise AssertionError(f"{section} jail must watch the canonical pteroprotect access log")

    for name, case in CASES.items():
        malicious_matches = run_case(name, case["malicious"])
        benign_matches = run_case(name, case["benign"])
        if malicious_matches != len(case["malicious"]):
            raise AssertionError(f"{name}: expected {len(case['malicious'])} malicious matches, got {malicious_matches}")
        if benign_matches != 0:
            raise AssertionError(f"{name}: expected 0 benign matches, got {benign_matches}")
    print("fail2ban filter tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
