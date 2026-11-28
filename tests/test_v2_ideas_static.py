#!/usr/bin/env python3
"""Static checks for the five v2 ideas: Undo, Rule Test, Action Guard, Node Check, Panel Bridge."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "panel_overrides"


def read(rel: str) -> str:
    return (OVERRIDES / rel).read_text(encoding="utf-8")


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def main() -> int:
    guard = read("app/Services/PteroProtect/ActionGuardService.php")
    require("guard checks reason length", "mb_strlen($reason) < 10" in guard)
    require("guard compares phrase", "hash_equals($phrase, $provided)" in guard)
    require("guard supports break-glass", "guard_breakglass" in guard and "breakglass_code" in guard)
    require("guard rate limits", "RateLimiter::tooManyAttempts" in guard)

    config = read("config/pteroprotect.php")
    require("guard config exists", "'action_guard' =>" in config and "PTEROPROTECT_ACTION_GUARD_ENABLED" in config)

    controller = read("app/Http/Controllers/Admin/ProtectController.php")
    require("guard wired into quarantine delete", "actionGuardFailure($request, 'quarantine.delete'" in controller)
    require("guard wired into reboot", "actionGuardFailure($request, 'reboot'" in controller)
    require("guard wired into cleanup", "actionGuardFailure($request, 'cleanup'" in controller)
    require("bridge wired into controller", "PanelBridgeService $panelBridge" in controller and "function bridgeIndex" in controller)

    restore = read("app/Services/PteroProtect/ActionRestoreService.php")
    require("undo handles suspensions", "TYPE_SUSPEND" in restore and "guard-suspension" in restore)
    require("undo uses configured quarantine dir", "quarantine_dir_name" in restore)
    require("undo accepts only ledger paths", "isConfined($source, $quarantineRoot)" in restore)
    require("undo is append-only", "forceFill" not in restore and "reverses_action_id" in restore)
    require("actions view derives reversal state", "reversedActionIds" in controller and "isReversed" in read("resources/views/admin/protect/actions.blade.php"))

    db_guard = (ROOT / "src/db_guard.cpp").read_text(encoding="utf-8")
    require("guard suspension writes undo row", "log_action_ledger(" in db_guard and '"suspend", "applied"' in db_guard)

    bridge = read("app/Services/PteroProtect/PanelBridgeService.php")
    require("bridge detects legacy", "version_compare($version, '2.0.0', '<')" in bridge)
    require("bridge reads manifest", "pterodactyl-extension.json" in bridge)
    manifest = json.loads(read("pterodactyl-extension.json"))
    require("manifest id", manifest["id"] == "danex")
    require("manifest capabilities", "quarantine-ledger" in manifest["capabilities"])
    provider = read("app/Providers/PteroProtectBridgeServiceProvider.php")
    require("manifest provider exists", "class PteroProtectBridgeServiceProvider" in provider)

    routes = read("routes/admin.php")
    require("bridge route", "admin.protect.bridge" in routes)
    tabs = read("resources/views/admin/protect/partials/tabs.blade.php")
    require("bridge tab", "admin.protect.bridge" in tabs)

    rule_test = (ROOT / "scripts/rule_test.py").read_text(encoding="utf-8")
    require("rule test has shadow replay", "def replay" in rule_test and "--candidate" in rule_test)
    require("rule test has regression gate", "--fail-on-new-blocks" in rule_test)
    require("rule test never calls a node", "import urllib" not in rule_test and "import requests" not in rule_test)

    node_check = (ROOT / "scripts/node_check.py").read_text(encoding="utf-8")
    require("node check uses bearer token", "Authorization" in node_check and "Bearer" in node_check)
    require("node check verifies TLS by default", "create_default_context" in node_check)
    require("node check fingerprints", "FINGERPRINT_FIELDS" in node_check and "sha256" in node_check)

    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")
    require("setup installs rule test", "rule_test.py" in setup)
    require("setup installs node check", "node_check.py" in setup)
    require("setup installs restore helper", "action_restore.sh" in setup)

    print("v2 idea checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
