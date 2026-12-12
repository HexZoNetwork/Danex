#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "waf_bypass_matrix.py"
NGINX = ROOT / "host_overrides" / "nginx" / "snippets" / "pteroprotect_server.conf"
PHP = ROOT / "panel_overrides" / "app" / "Http" / "Middleware" / "Security" / "PteroProtectWaf.php"


def run(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )


def remove_location(text: str, header: str) -> str:
    start = text.index(header)
    brace = text.index("{", start)
    depth = 0
    index = brace
    while index < len(text):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                break
        index += 1
    return text[:start] + text[index + 1 :]


def main() -> int:
    positive = run("--json")
    if positive.returncode != 0:
        raise SystemExit(f"FAIL positive matrix: {positive.stdout}\n{positive.stderr}")
    report = json.loads(positive.stdout)
    assert report["ok"] is True
    names = {row["name"] for row in report["bypasses"]}
    assert names == {"remote", "application"}, names
    for row in report["bypasses"]:
        assert row["covered"] is True, row
        assert row["locations"], row

    text = NGINX.read_text(encoding="utf-8")
    broken = remove_location(text, "location ^~ /api/remote/ {")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "broken.conf"
        path.write_text(broken, encoding="utf-8")
        negative = run("--nginx", str(path), "--json")
    if negative.returncode == 0:
        raise SystemExit("FAIL negative matrix: missing remote block was accepted")
    broken_report = json.loads(negative.stdout)
    remote = next(row for row in broken_report["bypasses"] if row["name"] == "remote")
    assert remote["covered"] is False, remote
    assert remote["reason"] == "no nginx location", remote

    assert PHP.is_file()
    print("waf bypass matrix ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
