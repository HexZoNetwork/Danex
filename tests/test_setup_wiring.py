#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SETUP = (ROOT / "setup.sh").read_text(encoding="utf-8")


def staged_scripts() -> set[str]:
    block = SETUP.split("for script in \\", 1)[1].split("do\n", 1)[0]
    return set(re.findall(r"([A-Za-z0-9_.-]+\.(?:py|sh))", block))


def main() -> int:
    staged = staged_scripts()

    assert "security_startup_policy.py" in staged, "setup must stage security_startup_policy.py"
    assert "sync_panel_overrides.sh" in staged, "setup must stage sync_panel_overrides.sh"
    assert "watch_panel_overrides.sh" in staged, "setup must stage watch_panel_overrides.sh"

    referenced: dict[str, set[str]] = {}
    for unit in sorted((ROOT / "systemd").glob("*.service")):
        text = unit.read_text(encoding="utf-8")
        names = set(re.findall(r"/pteroprotect/scripts/([A-Za-z0-9_.-]+\.(?:py|sh))", text))
        for name in names:
            referenced.setdefault(name, set()).add(unit.name)

    missing = sorted(name for name in referenced if name not in staged)
    assert not missing, f"unit-referenced scripts not staged: {missing}"

    direct = set()
    for unit in sorted((ROOT / "systemd").glob("*.service")):
        for line in unit.read_text(encoding="utf-8").splitlines():
            if not line.startswith("ExecStart="):
                continue
            if "python3" in line or "bash" in line or "env " in line:
                continue
            match = re.search(r"/pteroprotect/scripts/([A-Za-z0-9_.-]+\.(?:py|sh))", line)
            if match:
                direct.add(match.group(1))

    chmods = set(re.findall(r"chmod 755 \"\$\{INSTALL_DIR\}/scripts/([A-Za-z0-9_.-]+)\"", SETUP))
    not_exec = sorted(name for name in direct if name not in chmods)
    assert not not_exec, f"directly executed scripts without chmod 755: {not_exec}"
    for name in ("watch_panel_overrides.sh", "sync_panel_overrides.sh"):
        assert name in chmods, f"{name} must be installed executable"

    assert 'copy_tree "${PROJECT_DIR}/panel_overrides" "${INSTALL_DIR}/panel_overrides"' in SETUP, \
        "setup must install the panel_overrides mirror used by panel-sync"

    assert "--exclude='dev/'" in SETUP and "--exclude='./dev'" in SETUP, \
        "the local panel preview must never be deployed into the panel"

    assert 'updates["TRUSTED_PROXIES"] = "127.0.0.1,::1"' in SETUP, \
        "panel .env must trust the local nginx proxy so WAF sees real client IPs"

    assert 's#/var/www/pterodactyl#${PANEL_DIR}#g' in SETUP, \
        "rendered units must honor a custom --panel-dir"

    assert 'systemd/pteroprotect-control-plane.service" "${SYSTEMD_DIR}/pteroprotect-control-plane.service"' in SETUP, \
        "control plane unit must be installed"
    assert "systemctl enable pteroprotect-control-plane" in SETUP, \
        "control plane unit must be enabled"

    print("PASS test_setup_wiring")
    return 0


if __name__ == "__main__":
    sys.exit(main())
