#!/usr/bin/env python3
"""Regression checks for HexAI gateway server-tool tenant isolation (2026-12-10)."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = ROOT / "ai_gateway"


def read(rel: str) -> str:
    return (GATEWAY / rel).read_text(encoding="utf-8")


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def main() -> int:
    tools = read("app/tools.py")
    security = read("app/security.py")

    require("panel scope helper present", "async def _panel_scope(" in tools)
    require("scope check helper present", "def _scope_allows(" in tools)
    require(
        "every server tool is scope-gated",
        tools.count("scope = await _panel_scope(panel_token)") >= 5,
    )
    require("server list filtered by scope", "if _scope_allows(scope, str(row.get(\"uuid\", \"\")))" in tools)
    require("server logs deny path", "\"server not found or access denied\"" in tools)
    require(
        "container resolution is exact and uuid-bound",
        "name.startswith(wanted)" not in security and "invalid server uuid" in security,
    )

    store = read("app/store.py")
    main = read("app/main.py")

    require(
        "pending questions are resolved per user",
        "def resolve_pending_question(call_id: str, user: Optional[str] = None) -> bool:" in store
        and "resolve_pending_question(body.call_id, user)" in main,
    )
    require(
        "expired questions default to deny, not model-chosen approval",
        '"timed_out": True' in main
        and "default deny" in main
        and "auto-selected after 18h" not in main,
    )

    probe = subprocess.run(
        [sys.executable, "-c", "import httpx"],
        capture_output=True,
    )
    if probe.returncode != 0:
        print("httpx unavailable; behavioral tenant-isolation check skipped")
        print("HexAI server scope static checks passed")
        return 0

    poc = ROOT / "poc" / "ai_gateway_tenant_isolation_poc.py"
    result = subprocess.run(
        [sys.executable, str(poc), "--expect", "fixed"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise AssertionError("gateway still leaks cross-tenant server data")

    print("HexAI server tool tenant-isolation checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
