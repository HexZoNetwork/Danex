#!/usr/bin/env python3
"""Static and behavioral checks for the Danex Undo action ledger."""

from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "panel_overrides"


def read(rel: str) -> str:
    return (OVERRIDES / rel).read_text(encoding="utf-8")


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def check_static() -> None:
    migration = read("database/migrations/2026_11_28_000000_create_action_ledger_table.php")
    for token in ["action_ledger", "action_id", "entry_hash", "prev_hash", "reverses_action_id", "expires_at", "quarantine_path"]:
        require(f"migration contains {token}", token in migration)
    require("unique()" in migration, "action id must be unique")

    model = read("app/Models/ActionLedger.php")
    for token in ["TYPE_QUARANTINE", "TYPE_RESTORE", "STATUS_APPLIED", "STATUS_REVERSED", "protected $table = 'action_ledger'"]:
        require(f"model contains {token}", token in model)

    service = read("app/Services/PteroProtect/ActionLedgerService.php")
    require("GET_LOCK('danex_action_ledger', 5)" in service, "ledger write must take a named lock")
    require("RELEASE_LOCK" in service, "ledger write must release the named lock")
    require("hash('sha256', implode('|', $fields))" in service, "ledger hash must be sha256 over canonical fields")
    require("verifyChain" in service, "ledger service must verify the chain")

    restore = read("app/Services/PteroProtect/ActionRestoreService.php")
    require("restore must reject non-quarantine rows", "Only applied quarantine or suspension actions can be reversed." in restore)
    require("restore must enforce expiry", "The restore window for this action has expired." in restore)
    require("restore must confine and normalize paths", "isConfined" in restore and "str_contains($source, '..')" in restore)
    require("restore must append a reversal entry", "ActionLedger::TYPE_RESTORE" in restore)
    require("restore must stay append-only", "forceFill" not in restore and "->save()" not in restore)
    require("restore must detect an existing reversal", "where('reverses_action_id', $entry->action_id)" in restore)

    routes = read("routes/admin.php")
    require("admin.protect.actions" in routes and "admin.protect.actions.restore" in routes, "actions routes must exist")

    controller = read("app/Http/Controllers/Admin/ProtectController.php")
    require("function actionsIndex" in controller, "actions index method must exist")
    require("function actionRestore" in controller, "restore method must exist")
    require("hash_equals(strtolower($validated['action_id'])" in controller, "restore confirmation must be exact and constant-time")
    require("ActionLedgerService $actionLedger" in controller and "ActionRestoreService $actionRestore" in controller, "controller must inject ledger services")

    view = (OVERRIDES / "resources/views/admin/protect/actions.blade.php").read_text(encoding="utf-8")
    require("Chain Check" in view and "Restore File" in view, "actions view must show chain state and restore form")
    tabs = read("resources/views/admin/protect/partials/tabs.blade.php")
    require("admin.protect.actions" in tabs, "Protect tabs must link the ledger")

    helper = (ROOT / "scripts/action_restore.sh").read_text(encoding="utf-8")
    for token in ["realpath -e", "realpath -m", "sha256sum", "stat -c '%d'", "ln --", "target already exists", "source is not a regular file"]:
        require(f"restore helper contains {token}", token in helper)

    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")
    require("action_restore.sh" in setup and "chmod 0755 \"${INSTALL_DIR}/scripts/action_restore.sh\"" in setup, "setup must install executable restore helper")

    header = (ROOT / "include/db_guard.h").read_text(encoding="utf-8")
    cpp = (ROOT / "src/db_guard.cpp").read_text(encoding="utf-8")
    disk = (ROOT / "src/disk_protect.cpp").read_text(encoding="utf-8")
    require("log_action_ledger" in header and "log_action_ledger" in cpp, "C++ guard must expose ledger writes")
    require("GET_LOCK('danex_action_ledger', 5)" in cpp, "C++ ledger writes must take the named lock")
    require("log_action_ledger(" in disk and '"quarantine", "applied"' in disk, "quarantine must append a ledger row")


def check_helper_behavior() -> None:
    base = Path(tempfile.mkdtemp(prefix="danex-ledger-"))
    try:
        volume = base / "volumes"
        uuid = "11111111-2222-3333-4444-555555555555"
        quarantine = volume / uuid / ".dann_quarantine"
        target = volume / uuid / "restored" / "payload.bin"
        quarantine.mkdir(parents=True)
        source = quarantine / "payload.bin.karantina"
        payload = b"danex restore helper probe\n" * 4
        source.write_bytes(payload)
        os.chmod(source, 0o000)
        digest = hashlib.sha256(payload).hexdigest()

        helper = ROOT / "scripts/action_restore.sh"
        command = [
            "bash", str(helper),
            "--source", str(source),
            "--target", str(target),
            "--volume-root", str(volume),
            "--quarantine-root", str(quarantine),
            "--expected-size", str(len(payload)),
            "--expected-sha256", digest,
        ]
        result = subprocess.run(command, text=True, capture_output=True)
        require(f"helper restore succeeds: {result.stderr}", result.returncode == 0)
        require("helper restored exact bytes", target.read_bytes() == payload)
        require("helper removed source", not source.exists())

        source.write_bytes(payload)
        os.chmod(source, 0o000)
        second = subprocess.run(command, text=True, capture_output=True)
        require("helper refuses overwrite", second.returncode != 0 and "target already exists" in second.stderr)

        bad = quarantine / "bad.bin.karantina"
        bad.write_bytes(b"wrong")
        bad_command = list(command)
        bad_command[bad_command.index(str(source))] = str(bad)
        bad_command[bad_command.index(str(target))] = str(volume / uuid / "bad-restored.bin")
        result = subprocess.run(bad_command, text=True, capture_output=True)
        require("helper rejects hash mismatch", result.returncode != 0 and "does not match ledger" in result.stderr)

        escape = list(command)
        escape[escape.index(str(source))] = str(base / "outside.bin")
        (base / "outside.bin").write_bytes(payload)
        result = subprocess.run(escape, text=True, capture_output=True)
        require("helper rejects source outside quarantine", result.returncode != 0 and "outside quarantine root" in result.stderr)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main() -> int:
    check_static()
    check_helper_behavior()
    print("Action ledger checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
