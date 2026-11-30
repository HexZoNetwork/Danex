#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re


ROOT = pathlib.Path(__file__).resolve().parents[1]


def block(text: str, selector: str) -> str:
    match = re.search(r"(?m)^\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", text)
    if not match:
        raise AssertionError(f"missing CSS selector {selector}")
    return match.group(1)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    layout = (ROOT / "panel_overrides/resources/views/layouts/admin.blade.php").read_text(encoding="utf-8")
    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")

    wrapper = block(layout, ".wrapper")
    require("z-index" not in wrapper, ".wrapper must not create a stacking context above Bootstrap modals")

    modal = block(layout, ".modal")
    backdrop = block(layout, ".modal-backdrop")
    modal_z = re.search(r"z-index:\s*(\d+)", modal)
    backdrop_z = re.search(r"z-index:\s*(\d+)", backdrop)
    if modal_z is None or backdrop_z is None:
        raise AssertionError(".modal and .modal-backdrop must define explicit z-index values")
    require(int(modal_z.group(1)) > int(backdrop_z.group(1)), ".modal must stack above .modal-backdrop")

    require(
        'sync_config_database_from_panel_env "${PROJECT_DIR}/config.json" "${PANEL_ENV_FILE}"' in setup,
        "setup must reconcile the project config database section from the panel .env",
    )
    require(
        'if "DB_PASSWORD" not in env:' in setup,
        "setup DB sync must copy an empty DB_PASSWORD instead of leaving a stale config value",
    )

    print("admin modal and DB sync regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
