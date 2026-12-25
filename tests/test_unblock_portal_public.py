#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import pathlib
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/unblock_portal.py"


def load_module():
    spec = importlib.util.spec_from_file_location("unblock_portal", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("failed to load unblock portal")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    module = load_module()
    with tempfile.TemporaryDirectory() as tmp:
        config = pathlib.Path(tmp) / "config.json"
        config.write_text(json.dumps({
            "network": {
                "unblock_portal_bind": "0.0.0.0",
                "unblock_portal_port": 18443,
                "unblock_portal_token": "hexzo11",
                "unblock_portal_new_per_ip_per_min": 12,
                "unblock_portal_new_per_ip_burst": 24,
            }
        }), encoding="utf-8")
        setattr(module, "CONFIG_PATH", config)
        cfg = module.read_config()
        assert cfg["bind"] == "0.0.0.0"
        assert cfg["token"] == "hexzo11"
        assert cfg["rate_per_min"] == 12
        assert cfg["rate_burst"] == 24
        assert module._positive_int("bad", 9) == 9
        assert module._positive_int(0, 9) == 9

        calls = []
        originals = (module.apply_runtime_allow_rule, module.site_blacklist_action)
        module.apply_runtime_allow_rule = lambda ip: None
        module.site_blacklist_action = lambda action, ip=None: calls.append((action, ip)) or True
        try:
            added = module.add_essential_allowlist(["203.0.113.55"])
        finally:
            module.apply_runtime_allow_rule, module.site_blacklist_action = originals
        assert added == 1
        assert ("unban", "203.0.113.55") in calls

        calls.clear()
        originals = (
            module.firewall_action,
            module.site_blacklist_action,
            module.delete_nft_ban_members,
            module.run_cmd,
            module.subprocess.call,
            module.subprocess.check_output,
        )
        module.firewall_action = lambda *args, **kwargs: False
        module.site_blacklist_action = lambda action, ip=None: calls.append((action, ip)) or True
        module.delete_nft_ban_members = lambda ip: False
        module.run_cmd = lambda cmd: ""
        module.subprocess.call = lambda *args, **kwargs: 1
        module.subprocess.check_output = lambda *args, **kwargs: ""
        try:
            result = module.unblock_ip("203.0.113.56")
        finally:
            (
                module.firewall_action,
                module.site_blacklist_action,
                module.delete_nft_ban_members,
                module.run_cmd,
                module.subprocess.call,
                module.subprocess.check_output,
            ) = originals
        assert result["ok"] is True
        assert result["removed_site"] is True
        assert ("unban", "203.0.113.56") in calls

    print("unblock portal public/rate tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
