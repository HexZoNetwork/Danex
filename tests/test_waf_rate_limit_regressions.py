#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re


ROOT = pathlib.Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    source = (ROOT / "panel_overrides/app/Http/Middleware/Security/PteroProtectWaf.php").read_text(encoding="utf-8")
    match = re.search(
        r"private function subjectLimitForCategory\(.*?\n    \}",
        source,
        flags=re.S,
    )
    if match is None:
        raise AssertionError("subjectLimitForCategory must exist")
    body = match.group(0)

    require(
        "default => 0," in body,
        "auth intentionally has no subject budget",
    )
    require(
        "if ($limit <= 0) {\n            return 0;\n        }" in body,
        "a zero subject budget must stay disabled instead of being coerced to one request",
    )
    require(
        body.index("if ($limit <= 0)") < body.index("return max(1"),
        "zero-budget guard must run before the minimum-one clamp",
    )

    print("waf rate limit regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
