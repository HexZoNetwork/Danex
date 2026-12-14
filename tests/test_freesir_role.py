#!/usr/bin/env python3
"""Checks the Freesir role and free-panel receiver permission."""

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
    role = read("app/Roles/Role.php")
    entitlement = read("app/Support/Security/CreatePanelEntitlement.php")
    staff = read("app/Roles/Staff.php")
    two_factor = read("app/Roles/Http/RequireTwoFactorAuthentication.php")
    user_model = read("app/Models/User.php")
    app_tsx = read("resources/scripts/components/App.tsx")
    user_state = read("resources/scripts/state/user.ts")
    nav = read("resources/scripts/components/NavigationBar.tsx")
    migration = read("database/migrations/2026_12_14_000000_add_freesir_role_and_free_panel_permission.php")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    require("free panel permission constant", "FREE_PANEL_RECEIVE = 'free_panel.receive'" in permissions)
    require("free panel permission group", "'Free panels'" in permissions and "self::FREE_PANEL_RECEIVE" in permissions)
    require("freesir role alias", "FREESIR_ALIAS = 'freesir'" in role)
    require("freesir is not staff", "!$role->isFreesir()" in staff)
    require("freesir skips staff 2fa", "Staff::isStaff($user)" in two_factor)
    require("admin link backend flag", "can_access_admin" in user_model and "Permissions::admin()" in user_model)
    require("admin link state flag", "canAccessAdmin" in app_tsx and "canAccessAdmin" in user_state)
    require("admin link uses role flag", "canAccessAdmin &&" in nav)
    require("freesir migration role", "Role::FREESIR_ALIAS" in migration and "is_system" in migration)
    require("freesir migration permission", "Permissions::FREE_PANEL_RECEIVE" in migration)
    require("entitlement uses role permission", "Permissions::FREE_PANEL_RECEIVE" in entitlement and "Staff::can" in entitlement)
    require("readme documents permission", "free_panel.receive" in readme)

    print("freesir role checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
