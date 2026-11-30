#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")
    marker = 'python3 - "${config_file}" "${env_file}" <<\'PY\''
    start = setup.index(marker) + len(marker)
    end = setup.index("\nPY\n", start)
    script = setup[start:end].lstrip("\n")

    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        cfg = base / "config.json"
        env = base / ".env"
        cfg.write_text(json.dumps({"database": {"host": "stale", "name": "stale", "user": "stale", "password": "stale", "port": 1}}))
        env.write_text(
            "DB_HOST=127.0.0.1\n"
            "DB_PORT=3307\n"
            "DB_DATABASE=pterodactyl\n"
            "DB_USERNAME=pterodactyl\n"
            "DB_PASSWORD=\"panel pass with spaces\"\n"
        )
        result = subprocess.run(
            [sys.executable, "-", str(cfg), str(env)],
            input=script,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            raise SystemExit(f"sync script failed: {result.stderr}")
        db = json.loads(cfg.read_text())["database"]

    expected = {
        "host": "127.0.0.1",
        "name": "pterodactyl",
        "user": "pterodactyl",
        "password": "panel pass with spaces",
        "port": 3307,
    }
    for key, value in expected.items():
        if db.get(key) != value:
            raise AssertionError(f"database.{key} = {db.get(key)!r}, expected {value!r}")

    print("setup panel database env sync ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
