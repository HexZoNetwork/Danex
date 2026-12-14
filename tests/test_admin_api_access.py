#!/usr/bin/env python3
"""Checks that admin-panel staff can mint role-scoped application API keys."""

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
    controller = read("app/Http/Controllers/Admin/ApiController.php")
    admin_layout = read("resources/views/layouts/admin.blade.php")

    require(
        "application API route open to admin-panel staff",
        "isApplicationApiAction($action)" in permissions and "return self::admin();" in permissions,
    )
    require(
        "application API action helper",
        "Admin\\ApiController::class . '@'" in permissions,
    )
    for permission in ("api.view", "api.create", "api.delete"):
        require(
            f"application API landing for {permission}",
            f"'{permission}' => 'admin.api.index'" in admin_auth,
        )
    require(
        "application API sidebar follows admin access",
        "$adminCan(...\\Pterodactyl\\Roles\\Permissions::admin())" in admin_layout,
    )
    require(
        "key options come from the role",
        "Permissions::apiResources($user)" in controller,
    )
    require(
        "disallowed key resources are hidden",
        "!== AdminAcl::NONE" in controller,
    )
    require(
        "delegated admin cannot mint an unrestricted key",
        "Your staff role cannot create administrator API keys." in controller,
    )

    print("admin API access and role-scoped key checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
