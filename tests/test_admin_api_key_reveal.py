#!/usr/bin/env python3
from __future__ import annotations

import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    controller = (ROOT / "panel_overrides/app/Http/Controllers/Admin/ApiController.php").read_text(encoding="utf-8")
    routes = (ROOT / "panel_overrides/routes/admin.php").read_text(encoding="utf-8")
    view = (ROOT / "panel_overrides/resources/views/admin/api/index.blade.php").read_text(encoding="utf-8")

    require("Hash::check($validated['password']" in controller, "reveal must confirm the account password")
    require("->where('user_id', $request->user()->id)" in controller, "reveal must be owner-scoped")
    require("ApiKey::TYPE_APPLICATION" in controller, "reveal must only expose application API keys")
    require("decrypt($key->token)" in controller, "reveal must decrypt the stored token")
    require("admin.api.reveal" in routes, "reveal route must be registered")
    require("data-action=\"reveal-key\"" in view, "admin API key list needs a reveal control")
    require("id=\"danexApiRevealModal\"" in view, "admin API key list needs a password confirmation modal")
    require("Only the owner of this key can reveal it." in view, "reveal modal must state the ownership rule")

    print("admin api key reveal regressions ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
