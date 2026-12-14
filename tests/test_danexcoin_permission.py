#!/usr/bin/env python3
"""Checks the DanexCoin access permission and its admin guards."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "panel_overrides"


def read(rel: str) -> str:
    return (OVERRIDES / rel).read_text(encoding="utf-8")


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


def main() -> int:
    permissions = read("app/Roles/Permissions.php")
    admin_auth = read("app/Roles/Http/AdminAuthenticate.php")
    controller = read("app/Http/Controllers/Admin/DanexCoinController.php")
    admin_layout = read("resources/views/layouts/admin.blade.php")
    user_model = read("app/Models/User.php")

    require("danexcoin permission constant", "DANEXCOIN_ACCESS = 'danexcoin.access'" in permissions)
    require("danexcoin permission group", "'DanexCoin'" in permissions and "self::DANEXCOIN_ACCESS" in permissions)
    for action in ("index", "adjust", "settings"):
        require(
            f"danexcoin route {action}",
            f"DanexCoinController::class . '@{action}' => self::DANEXCOIN_ACCESS" in permissions,
        )

    require(
        "danexcoin admin landing",
        "Permissions::DANEXCOIN_ACCESS => 'admin.management.danexcoin.index'" in admin_auth,
    )
    require(
        "danexcoin controller permission",
        "Staff::can($request->user(), Permissions::DANEXCOIN_ACCESS)" in controller,
    )
    require("danexcoin controller no admin-only check", "Staff::isAdministrator($request->user())" not in controller)
    require("danexcoin sidebar permission", "$adminCan('danexcoin.access')" in admin_layout)
    require("admin link includes danexcoin", "Permissions::admin()" in user_model)
    require(
        "admin helper excludes customer entitlement",
        "array_diff(self::all(), [self::FREE_PANEL_RECEIVE])" in permissions,
    )

    print("danexcoin permission checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
