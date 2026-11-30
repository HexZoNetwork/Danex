#!/usr/bin/env python3
from __future__ import annotations

import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    files = {
        "src/config.cpp": ROOT / "src/config.cpp",
        "src/db_guard.cpp": ROOT / "src/db_guard.cpp",
        "include/config.h": ROOT / "include/config.h",
        "include/db_guard.h": ROOT / "include/db_guard.h",
        "src/challenge_guard.cpp": ROOT / "src/challenge_guard.cpp",
    }

    for name, path in files.items():
        source = path.read_text(encoding="utf-8")
        require(
            '"verify_ca"' not in source,
            f"{name} must not require TLS when the local MariaDB server does not support it",
        )
        require(
            '"preferred"' in source,
            f"{name} must default database TLS to preferred",
        )

    print("database tls defaults regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
