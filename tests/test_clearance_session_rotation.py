#!/usr/bin/env python3
from __future__ import annotations

import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    clearance = (ROOT / "panel_overrides/app/Support/Security/PteroProtectClearanceToken.php").read_text(encoding="utf-8")
    guard = (ROOT / "src/challenge_guard.cpp").read_text(encoding="utf-8")

    require(
        "return self::result(false, 'session_mismatch'" not in clearance,
        "clearance validation must not reject a valid token when Laravel rotates the session id at login",
    )
    require(
        "sid_fp" in guard,
        "challenge guard may keep the session fingerprint claim for audit",
    )
    require(
        'return fail("session_mismatch")' not in guard,
        "challenge guard must not reject a signed clearance solely on session id rotation",
    )
    require(
        "ip_in_same_prefix(token_ip, ip" in guard,
        "challenge guard must keep IP-prefix binding",
    )
    require(
        "token_ua == ua_fp" in guard,
        "challenge guard must keep user-agent binding",
    )

    print("clearance session rotation regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
