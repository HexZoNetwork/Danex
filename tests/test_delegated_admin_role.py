#!/usr/bin/env python3
"""Checks the delegated Administrator role and the unrestricted Co-Owner role."""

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
    role = read("app/Roles/Role.php")
    staff = read("app/Roles/Staff.php")
    permissions = read("app/Roles/Permissions.php")
    admin_auth = read("app/Roles/Http/AdminAuthenticate.php")
    roles_controller = read("app/Roles/Http/RolesController.php")
    restricted = read("app/Http/Middleware/Security/PteroProtectRestrictedAdmin.php")
    server_form = read("app/Http/Requests/Admin/ServerFormRequest.php")
    user_controller = read("app/Http/Controllers/Admin/UserController.php")
    server_controller = read("app/Http/Controllers/Admin/Servers/ServerController.php")
    migration = read("database/migrations/2026_12_14_120000_add_co_owner_role_and_scope_administrator.php")

    require("co-owner role alias", "CO_OWNER_ALIAS = 'co-owner'" in role)
    require("co-owner role helper", "public function isCoOwner(): bool" in role)
    require("co-owner is protected", "$role->isCoOwner()" in role or "isCoOwner()" in role)
    require("owner and co-owner bypass", "isUnrestrictedAdmin" in staff and "$role->isCoOwner()" in staff)
    require("administrator is delegated", "return $user->root_admin || self::isUnrestrictedAdmin($user);" in staff)
    require("role visibility uses admin check", "if (Staff::isAdministrator($actor))" in role)

    delegated = permissions.split("public static function delegatedAdministrator", 1)[1]
    delegated = delegated.split("public static function forRequest", 1)[0]
    for key in (
        "users.view",
        "users.create",
        "users.update",
        "users.delete",
        "servers.view",
        "servers.create",
        "servers.details",
        "servers.delete",
    ):
        require(f"delegated permission {key}", f"'{key}'" in delegated)
    for key in (
        "client.servers.control",
        "client.servers.view",
        "nodes.view",
        "settings.update",
        "roles.assign",
        "danexcoin.access",
    ):
        require(f"delegated permission excludes {key}", f"'{key}'" not in delegated)

    require("admin middleware keeps co-owner bypass", "Staff::isAdministrator($user)" in admin_auth)
    require("restricted admin no administrator bypass", "role($user)?->isAdministrator()" not in restricted)
    require("restricted admin co-owner bypass", "Staff::isUnrestrictedAdmin($user)" in restricted)
    require("restricted admin user ownership", "You do not own this user resource." in restricted)
    require("restricted admin server ownership", "You do not own this server resource." in restricted)

    require("server create owner scope", "Staff::isUnrestrictedAdmin($user)" in server_form)
    require("server create scope is not root-only", "!$user->root_admin" not in server_form)

    require("user list scoped for delegated admin", "Staff::isUnrestrictedAdmin($request->user())" in user_controller)
    require("user ownership check", "denyIfNotOwned" in user_controller)
    require("server list scoped for delegated admin", "Staff::isUnrestrictedAdmin($request->user())" in server_controller)

    require("co-owner name reserved", "not_in:Owner,Co-Owner,Administrator" in roles_controller)
    require("co-owner alias reserved", "Role::CO_OWNER_ALIAS" in roles_controller)

    require("migration creates co-owner", "Role::CO_OWNER_ALIAS" in migration)
    require("migration delegates administrator", "Permissions::delegatedAdministrator()" in migration)
    require("migration co-owner rank", "'rank' => 254" in migration)
    require("migration administrator rank", "'rank' => 253" in migration)

    print("delegated admin role checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
