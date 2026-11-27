#!/usr/bin/env python3
"""Regression checks for the SEC-019 through SEC-030 remediation pass."""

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
    sftp = read("app/Http/Controllers/Api/Remote/SftpAuthenticationController.php")
    require("SEC-019 primary-admin/owner bypass", "(int) $user->id !== 1" in sftp)
    require("SEC-019 explicit subuser lookup", "$server->subusers()" in sftp)
    require("SEC-019 no root_admin blanket bypass", "!$user->root_admin &&" not in sftp)

    files = read("app/Http/Controllers/Api/Client/Servers/FileController.php")
    require("SEC-020 pull URL validation", "assertAllowedPullUrl" in files)
    require("SEC-020 private IPv4 ranges", "169.254.0.0" in files and "127.0.0.0" in files)
    require("SEC-020 IPv6 resolution", "DNS_AAAA" in files)
    require("SEC-020 scheme restriction", "Only http and https pull URLs are allowed." in files)

    chat = read("app/Http/Controllers/Api/Client/PublicChatController.php")
    require("SEC-021 no public chat storage", "storePublicly('chat-media" not in chat)
    require("SEC-021 private media endpoint", "public function media(Request $request, string $media)" in chat)
    require("SEC-021 membership recheck", "conversationForUser($user, $conversationId)" in chat)
    require("SEC-021 durable message media", "PRIVATE_MEDIA_PREFIX" in chat and "publicMediaUrl" in chat)
    require("SEC-029 global moderator is user 1", "if ((int) $user->id === 1) {\n            return true;\n        }" in chat)
    require("SEC-029 mutation uses moderation policy", "canModerateConversation((int) $message->conversation_id" in chat)

    account = read("app/Http/Controllers/Api/Client/AccountController.php")
    require("SEC-022 own-uuid avatar deletion", "$expectedPrefix = 'profile-avatars/'" in account)
    require("SEC-022 no broad storage regex", "#/storage/(profile-avatars/.+)$#" not in account)
    require("SEC-030 avatar pixel cap", "24000000" in account and "Image dimensions are too large." in account)

    recaptcha = read("app/Http/Middleware/VerifyReCaptcha.php")
    require("SEC-025 configured host", "config->get('app.url')" in recaptcha)
    require("SEC-025 constant-time host compare", "hash_equals" in recaptcha)
    require("SEC-025 request timeout", "'connect_timeout' => 3" in recaptcha)

    register = read("app/Http/Controllers/Auth/RegisterController.php")
    require("SEC-023 cached telegram profile", "Cache::remember(" in register)
    require("SEC-023 no OR cleanup", "->orWhere('username'" not in register)
    require("SEC-024 exact-triple cleanup", "->where('telegram_id', $telegramId)" in register)

    shield = read("app/Http/Middleware/Security/PteroProtectNodeFileShield.php")
    require("SEC-026 copy batch guard", "'chmod', 'copy']" in shield)
    require("SEC-026 IP-only rate key", "hash('sha256', $ip)" in shield)

    create_panel = read("app/Http/Controllers/Api/Client/CreatePanelController.php")
    entitlement = read("app/Support/Security/CreatePanelEntitlement.php")
    require("SEC-027 immutable allowlist", "create_panel_allowed_user_ids" in entitlement)
    require("SEC-027 no mutable name entitlement", "isMadeInWeb(" not in create_panel)
    require("SEC-027 controller delegates", "CreatePanelEntitlement::isEntitled" in create_panel)
    router = read("resources/scripts/routers/DashboardRouter.tsx")
    require("SEC-027 UI uses server flag", "canCreatePanel" in router and "lastName" not in router)

    user_model = read("app/Models/User.php")
    role_migration = read("database/migrations/2026_11_27_000000_add_freesir_role_to_users.php")
    require("SEC-034 Freesir role entitlement", "User::ROLE_FREESIR" in entitlement)
    require("SEC-034 Freesir role constant", "ROLE_FREESIR = 'freesir'" in user_model)
    require("SEC-034 role migration", "role" in role_migration and "freesir" in role_migration)
    require("SEC-034 registration assigns Freesir", "User::ROLE_FREESIR" in register)
    require("SEC-034 no madeinweb surname tag", "name_last = 'madeinweb'" not in register)

    clearance = read("app/Support/Security/PteroProtectClearanceToken.php")
    require("SEC-028 configured session cookie", "config('session.cookie'" in clearance)

    restricted = read("app/Http/Middleware/Security/PteroProtectRestrictedApplicationApi.php")
    require("SEC-033 server owner transfer is scoped", "Cannot transfer resources to the primary admin." in restricted)
    require("SEC-033 details route is checked", "servers/\\d+/details" in restricted)

    restricted_admin = read("app/Http/Middleware/Security/PteroProtectRestrictedAdmin.php")
    require("SEC-035 admin server creation is owner-scoped", "admin/servers/new" in restricted_admin)
    require("SEC-035 admin owner transfer is scoped", "admin/servers/view/\\d+/details" in restricted_admin)
    require("SEC-035 admin owner scope rejects primary admin", "Cannot create or modify resources owned by primary admin." in restricted_admin)
    require("SEC-036 delegated admins cannot attach mounts", "Server mounts can only be attached by the primary admin." in restricted_admin)

    client_access = read("app/Http/Middleware/Security/PteroProtectRestrictedClientServerAccess.php")
    require("SEC-037 delegated admins cannot read other server runtime state", "(resources|activity)" not in client_access and "Delegated admin cannot access server runtime resources." in client_access)

    binding = read("app/Http/Middleware/Security/PteroProtectSessionBinding.php")
    require("SEC-031 no resource/activity binding bypass", "(resources|activity)" not in binding)
    require("SEC-031 application API stays machine-only", "api/application/" in binding)
    require("SEC-031 ads polling bypass remains narrow", "api/client/ads" in binding)

    guard = (ROOT / "src/challenge_guard.cpp").read_text(encoding="utf-8")
    require("SEC-028 C++ session cookie config", "session_cookie_name" in guard)
    require("SEC-028 C++ cookie lookup", "read_cookie(cookie, s.session_cookie_name)" in guard)

    routes = read("routes/api-client.php")
    require("SEC-021 media route", "Route::get('/media/{media}'" in routes)

    print("SEC remediation regression checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
