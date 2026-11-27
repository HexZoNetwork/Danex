#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PANEL_PATH = ROOT / "scripts" / "pteroprotect_emergency_panel.py"


def load_panel():
    spec = importlib.util.spec_from_file_location("pteroprotect_emergency_panel", PANEL_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("failed to load emergency panel")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    panel = load_panel()

    cases = [
        ("http://127.0.0.1:18447", "127.0.0.1:18447", True),
        ("https://127.0.0.1:18447", "127.0.0.1:18447", True),
        ("https://panel.example.com", "panel.example.com", True),
        ("https://panel.example.com", "Panel.Example.com", True),
        ("http://[::1]:18447", "[::1]:18447", True),
        ("http://evil.example", "127.0.0.1:18447", False),
        ("http://127.0.0.1:18447", "127.0.0.1:9999", False),
        ("null", "127.0.0.1:18447", False),
        ("file:///tmp/x", "127.0.0.1:18447", False),
        ("", "127.0.0.1:18447", False),
        ("http://127.0.0.1:18447", "", False),
    ]
    for origin, host, expected in cases:
        actual = panel.origin_matches_host(origin, host)
        assert actual is expected, f"origin={origin!r} host={host!r} expected={expected} got={actual}"

    source = PANEL_PATH.read_text(encoding="utf-8")
    assert "def _require_terminal" in source, "terminal websocket must use a dedicated auth gate"
    assert "origin_matches_host(self.headers.get(\"Origin\"" in source, "websocket must validate Origin"
    assert "safe_compare(csrf, session[\"csrf\"])" in source, "websocket must require the session CSRF token"
    assert "query.get(\"confirm\")" in source, "websocket must require server-side ROOT confirmation"
    assert "/api/terminal/ws?csrf=" in source, "terminal UI must send the CSRF token"
    assert "&confirm=ROOT" in source, "terminal UI must send the ROOT confirmation"

    terminal_block = source.split("def _terminal_ws", 1)[1].split("\n    def ", 1)[0]
    assert "self._require()" not in terminal_block, "terminal websocket must not rely on cookie-only GET auth"

    print("PASS test_emergency_panel_ws_auth")
    return 0


if __name__ == "__main__":
    sys.exit(main())
