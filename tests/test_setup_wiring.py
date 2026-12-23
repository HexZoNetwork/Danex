#!/usr/bin/env python3
from __future__ import annotations

import json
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

    example = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    network = example["network"]
    assert network["unblock_portal_bind"] == "0.0.0.0", "unblock portal must listen publicly"
    assert network["emergency_control_bind"] == "0.0.0.0", "emergency panel must listen publicly"
    ports = {part.strip() for part in network["public_tcp_ports"].split(",")}
    assert {"18443", "18447"} <= ports, "public firewall ports must include both token portals"
    assert '$j->{network}{unblock_portal_bind} = "0.0.0.0"' in SETUP, "setup must default unblock portal public"
    assert '$j->{network}{emergency_control_bind} = "0.0.0.0"' in SETUP, "setup must default emergency panel public"
    host_guard = (ROOT / "scripts/install_host_protection.sh").read_text(encoding="utf-8")
    assert 'ensure_unblock_portal_accept_rule_v4 "${EMERGENCY_CONTROL_PORT}" "pteroprotect_emergency_v4"' in host_guard, \
        "host firewall must accept token emergency port before bans"
    ddos_logger = (ROOT / "scripts/ddos_host_logger.sh").read_text(encoding="utf-8")
    assert 'ensure_unblock_portal_accept_rule_v4 "${emergency_port}" "pteroprotect_emergency_v4"' in ddos_logger, \
        "ddos blocker must exempt token emergency port from bans"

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

    assert 'if [[ -f "${PROJECT_DIR}/config.json" && "$(readlink -f "${PROJECT_DIR}/config.json")" != "${INSTALL_DIR}/config.json" ]]; then' in SETUP, \
        "setup must not chmod the installed runtime config back to 600 when run in place"

    assert "'version' => 'canary'" not in (ROOT / "panel_overrides/config/app.php").read_text(encoding="utf-8"), \
        "override config must not force the panel version to canary"
    assert "panel_config_version" in SETUP and "PANEL_VERSION_BEFORE" in SETUP, \
        "setup must preserve the installed panel version when copying config/app.php"

    print("PASS test_setup_wiring")
    return 0


if __name__ == "__main__":
    sys.exit(main())
