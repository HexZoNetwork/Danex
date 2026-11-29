#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def main() -> int:
    rce = read("panel_overrides/resources/views/admin/protect/rce.blade.php")
    tabs = read("panel_overrides/resources/views/admin/protect/partials/tabs.blade.php")
    index = read("panel_overrides/resources/views/admin/protect/index.blade.php")
    setup = read("setup.sh")
    emergency = read("scripts/pteroprotect_emergency_panel.py")

    assert "break-glass" not in rce.lower(), "root terminal page must not use the old break-glass name"
    assert "Root Terminal" in rce, "root terminal page must use the new name"
    assert "asset('vendor/pteroprotect/xterm.css')" in rce, "root terminal must load the vendored xterm CSS"
    assert "asset('vendor/pteroprotect/xterm.js')" in rce, "root terminal must load the vendored xterm JS"
    assert "Break-glass" not in tabs, "root terminal tab must not use the old break-glass name"
    assert "Root Terminal" in tabs, "root terminal tab must use the new name"
    assert "Open Root Terminal" in index, "protect overview must link to the root terminal"
    assert "Open Break-glass Diagnostics" not in index, "protect overview must not use the old name"

    assert "install_terminal_assets()" in setup, "setup must install terminal assets independently of panel builds"
    assert "${override_source}/node_modules/xterm" in setup, "setup must use the override xterm install"
    assert "scripts/vendor/xterm" in setup, "setup must retain a bundled xterm fallback"
    assert 'install_terminal_assets "${PANEL_DIR}"' in setup, "setup must call the terminal asset installer"

    assert "loadScript('/vendor/xterm/xterm.min.js')" in emergency, "emergency panel must load bundled xterm first"
    assert "l.href='/vendor/xterm/xterm.min.css'" in emergency, "emergency panel must load bundled xterm CSS first"
    assert "Install local xterm assets under /assets/vendor/xterm/" not in emergency

    print("terminal assets and root terminal naming ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
