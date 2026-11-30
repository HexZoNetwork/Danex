#!/usr/bin/env python3
from __future__ import annotations

import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    source = (ROOT / "panel_overrides/app/Http/Controllers/Admin/NodeAutoDeployController.php").read_text(encoding="utf-8")

    require(
        "Crypt::decrypt((string) $node->daemon_token)" in source,
        "node daemon tokens are serialized by Laravel encrypt(), so decrypt() must unwrap them",
    )
    require(
        "decryptString" not in source,
        "decryptString() leaves the PHP s:64:\"...\"; wrapper in the Wings token",
    )

    print("node deploy token regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
