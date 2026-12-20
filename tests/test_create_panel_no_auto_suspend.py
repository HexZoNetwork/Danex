#!/usr/bin/env python3
"""Ensures Create Panel has no auto-suspend behavior or setting."""

import json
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
    controller = read("app/Http/Controllers/Api/Client/CreatePanelController.php")
    protect = read("app/Http/Controllers/Admin/ProtectController.php")
    routes = read("routes/admin.php")
    blade = read("resources/views/admin/protect/index.blade.php")
    example = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))

    require("no create panel suspension import", "SuspensionService" not in controller)
    require("no auto suspend option field", "auto_suspend_enabled" not in controller)
    require("no auto suspended create field", "auto_suspended" not in controller)
    require("no create panel auto suspend helper", "AutoSuspend" not in controller)
    require("no admin auto suspend toggle", "toggleCreatePanelAutoSuspend" not in protect)
    require("no admin auto suspend view flag", "createPanelAutoSuspendEnabled" not in protect)
    require("no admin auto suspend route", "create-panel-auto-suspend" not in routes)
    require("no admin auto suspend form", "create_panel_auto_suspend_enabled" not in blade)
    require("no admin auto suspend label", "Create Panel Auto Suspend" not in blade)
    require("no example config auto suspend key", "create_panel_auto_suspend_enabled" not in example.get("network", {}))

    print("create panel no-auto-suspend checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
