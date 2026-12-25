#!/usr/bin/env python3
from __future__ import annotations

import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    source = (ROOT / "panel_overrides/app/Http/Middleware/Security/PteroProtectSessionBinding.php").read_text(encoding="utf-8")

    require(
        "$userId <= 0 && $ipChallengeKey !== null" in source,
        "an IP-wide challenge flag must only apply to guests, never an authenticated session",
    )
    require(
        "Cache::put($ipChallengeKey, true" not in source,
        "a per-session fingerprint mismatch must not force every session on the same IP to challenge",
    )
    require(
        "$rebindStillMatches" in source,
        "a valid session binding must clear a stale rebind flag instead of returning an API 403",
    )
    require(
        "api/client/rum" in source,
        "RUM telemetry must bypass browser session binding so beacons do not return 403",
    )

    print("session binding scope regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
