#!/usr/bin/env python3
"""Regression checks for the application API key ACL bypass fix (2026-12-10)."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "panel_overrides"


def read(rel: str) -> str:
    return (OVERRIDES / rel).read_text(encoding="utf-8")


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def main() -> int:
    request = read("app/Http/Requests/Api/Application/ApplicationApiRequest.php")

    require(
        "delegated-admin ACL short-circuit removed",
        "isDelegatedApplicationApiRequest" not in request,
    )
    require(
        "AdminAcl still enforced for non-account keys",
        "AdminAcl::check($token, $this->resource, $this->permission)" in request,
    )
    require(
        "ACL check is the final authorization decision",
        request.rstrip().endswith("}") and request.index("AdminAcl::check") > request.index("TYPE_ACCOUNT"),
    )

    middleware = read("app/Http/Middleware/Security/PteroProtectRestrictedApplicationApi.php")
    require(
        "ownership scoping remains separate from ACL",
        "$this->ownership->isOwnedBy('users'" in middleware
        and "$this->ownership->isOwnedBy('servers'" in middleware,
    )

    print("Application API ACL regression checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
