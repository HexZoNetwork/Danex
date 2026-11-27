# Security Review Record

This file records security review scope, findings, and follow-up status. It is not a replacement for tests or the review checklist.

## Scope
- Included: `src/`, `include/`, `scripts/`, `systemd/`, `host_overrides/`, `panel_overrides/`, `setup.sh`, `check.sh`, `docs/`, `tests/`.
- Excluded by default: `.git/`, `.codespaces/`, `backups/`, generated assets, binary build outputs, caches.

## v2 release review
- Date: 2026-11-27
- Reviewer: Danex maintainers
- Branch: `main`
- Included: native daemons, host scripts, systemd units, nginx/fail2ban overlays, panel overrides, migrations, tests, and operator documentation.
- Excluded: `.git/`, `.codespaces/`, generated assets, build outputs, and local caches.
- Validation: `make -j2`, `php -l` over the override tree, the Python regression suite, `scripts/validate_all.sh`, and the secret scanner. See the individual review entries below for command-level evidence.
- Release changes: monochrome challenge redesign, Freesir role migration, delegated-admin ownership scoping, removal of lab/bypass tooling, history cleanup, and documentation consolidation.

## Review 2026-11-26 — Upstream alignment, panel authz fixes, repository slimming
- Upstream baseline: Pterodactyl panel `v1.15.2` (latest stable 1.x; `v2.0.0-beta.3` is the latest prerelease and is not the deployed line).
- Commands run: `php -l` over all 112 override PHP files; `for f in tests/test_*.py; do python3 "$f"; done` (16/16 pass); `bash scripts/validate_all.sh` (shell/Python/PHP stages pass; the systemd stage fails only because `/pteroprotect` is not installed on this checkout).
- Repository size: `.git` pack reduced from 114 MiB to 5.5 MiB by removing `.codespaces`, `panel_overrides/node_modules`, `obj/`, and generated `panel_overrides/public/assets/*.js(.map)` from history with `git filter-repo`, then `git gc --prune=now --aggressive`.
- Fixes applied this review: SEC-001 (replay/ticket/UA controls confirmed), SEC-005, SEC-006, SEC-007, SEC-008, SEC-010.
- Custom delegated-administrator API path (`isDelegatedApplicationApiRequest`) was re-checked: it is applied inside the `application-api` middleware group (`RouteServiceProvider` + `PteroProtectRestrictedApplicationApi`), which enforces root-admin status and resource ownership. Not a standalone ACL bypass. Tracked as SEC-009 (informational).

## Review 2026-11-26 — Anti-DDoS and wiring hardening
- Commands run: `python3` over all `tests/test_*.py` (17/17 pass, including the new `test_nginx_ddos_wiring.py`); `nginx -t` against a scratch config that includes `host_overrides/nginx/conf.d/pteroprotect_http_zones.conf`; live nginx run on `127.0.0.1` with `curl` probes; `bash scripts/validate_all.sh` (shell/Python/PHP stages pass; the systemd stage still fails only because `/pteroprotect` is not installed on this checkout).
- Functional evidence: `/?id=1+union+select+1` and `/?id=%27%20OR%201=1` return HTTP 403 and are written to `pteroprotect.sqli.log` in `combined` format; `/server/select-plan`, `/docs/from-backup`, and `/` return 200 and are not written to the sqli log. A full IPv6 address maps to its `/64` rate key; compressed IPv6 and IPv4 fall back to the exact address.
- Fixes applied this review: SEC-011, SEC-012, SEC-013, SEC-014, SEC-015.

## Review 2026-11-26 — Emergency control plane and authenticated API surface
- Reviewed: `scripts/pteroprotect_emergency_panel.py`, `scripts/unblock_portal.py`, `scripts/pteroprotect_terminal_helper.py`, `PublicChatController` (membership, moderation, sanitizers, upload), `DanexCoinController`, `RumIngestController`, `CreatePanelController`, `DanexCController`, `ApiKeyRevealController`, `AccountController`, `RegisterController` OTP flow, `PteroProtectWaf` trust/real-IP logic, `PteroProtectNodeFileShield`, `ProtectController` read/quarantine path checks, and C++ `challenge_guard` request parsing.
- Commands run: `tests/test_*.py` (18/18 pass, including the new `test_emergency_panel_ws_auth.py`); `python3 -m py_compile` on the changed script; `php -l` remains clean for the override tree.
- Fix applied this review: SEC-016.
- Notes: the break-glass `pteroprotect_terminal_helper.py` already requires a one-time ticket bound to IP and User-Agent, so it does not share the cookie-only WebSocket weakness. `challenge_guard` bounds headers to 32 KiB and requests to 128 KiB, clamps `Content-Length` to 64 KiB, parses with `std::string`, and wraps all integer conversions in `try/catch`.

## Review 2026-11-26 — Installer/runtime bundle wiring
- Reviewed: `setup.sh` bundle staging, systemd unit installation/rendering, panel-sync, `pteroprotect-adminctl` allowlist, and the systemd stage in `scripts/validate_all.sh`.
- Commands run: `bash -n setup.sh`; `python3 tests/test_setup_wiring.py`; a temp-prefix harness that executed the real `stage_runtime_bundle`/`install_rendered_systemd_unit` functions; `security_startup_policy.py --generate-missing` then `--enforce` against a temp config; `bash scripts/validate_all.sh`.
- Functional evidence: the staging harness produced `scripts/security_startup_policy.py`, executable `scripts/{watch,sync}_panel_overrides.sh`, a `panel_overrides/` mirror, and rendered units with the custom install/panel paths; `security_startup_policy --enforce` returned `ok`; `validate_all.sh` exited 0 with 19/19 Python tests.
- Fix applied this review: SEC-017.

## Finding Format
- ID: `SEC-###`
- Severity: Critical, High, Medium, Low
- Status: Open, In Progress, Fixed, Accepted Risk, Not Reproducible
- Affected paths:
- Threat actor:
- Exploitability:
- Impact:
- False-positive risk:
- Required fix:
- Verification:
- Owner:

## Findings

### SEC-001 Break-Glass Terminal Blast Radius
- Severity: Critical
- Status: Fixed (2026-11-26) — one-time tickets, SHA-256 ticket hash, User-Agent binding, replay cache, short TTL, and localhost-only bind are implemented and covered by `tests/test_terminal_helper.py`. The unit keeps `NoNewPrivileges=false` / `ProtectHome=false` because the feature is a root break-glass shell; that relaxation is accepted.
- Affected paths: `scripts/pteroprotect_terminal_helper.py`, `systemd/pteroprotect-terminal.service`, `panel_overrides/app/Http/Controllers/Admin/ProtectController.php`
- Threat actor: stolen admin token, compromised browser, local attacker
- Exploitability: high if terminal ticket or RCE unlock key leaks
- Impact: root shell on host
- False-positive risk: not applicable; this is privilege/blast-radius risk
- Required fix: one-time tickets, IP/UA binding, short TTL, replay cache, tighter systemd sandbox, tests
- Verification: terminal replay/IP/UA/expiry tests and systemd security check

### SEC-002 Provider Gate Degraded When CIDR Cache Is Empty
- Severity: High
- Status: Fixed (2026-11-27) — renderer reports `degraded`/`cache_stale`, writes a `DEGRADED` marker, `/health` exposes provider-gate state, and tests cover empty/stale/token-map cases.
- Affected paths: `src/challenge_guard.cpp`, `scripts/bootstrap_provider_cache.py`, `host_overrides/nginx/conf.d/pteroprotect_provider_gate.conf`, `config.example.json`
- Threat actor: cloud/VPS attacker
- Exploitability: medium when provider ranges are empty/stale
- Impact: provider-origin traffic may avoid intended token-only policy
- False-positive risk: overly broad CIDRs can challenge residential users
- Required fix: explicit degraded health state, freshness checks, provider-gate tests
- Verification: IPv4/IPv6 provider/residential/empty/stale cache tests

### SEC-003 Destructive Tenant Quarantine Needs Evidence Gate
- Severity: High
- Status: Fixed (2026-11-27) — tenant quarantine now requires a minimum unique-source count, repeated windows, and a windowed evidence file; `self_ddos_quarantine_dry_run` provides an observe-only mode. Raw DB suspension fallback and the madeinweb delete-on-suspend sweep were removed.
- Affected paths: `scripts/ddos_host_logger.sh`, `src/disk_protect.cpp`, `src/resource_monitor.cpp`, panel quarantine UI
- Threat actor: noisy benign tenant, attacker inducing victim traffic, false-positive detector
- Exploitability: medium
- Impact: legitimate server suspend/kill/quarantine/delete
- False-positive risk: high without multi-signal evidence
- Required fix: dry-run/evidence score, rollback path, benign corpus
- Verification: benign/malicious corpus and rollback tests

### SEC-004 CDN/Real-IP Misconfiguration Risk
- Severity: High
- Status: Fixed (2026-11-27) — real_ip rendering is a testable script; catch-all (`0.0.0.0/0`, `::/0`) and invalid CIDRs are rejected, disabled/empty config writes a degraded status file, and `tests/test_realip_trust_matrix.py` covers direct/CDN/spoof/missing-proxy cases.
- Affected paths: `host_overrides/nginx/conf.d/pteroprotect_realip.conf`, `src/challenge_guard.cpp`, WAF middleware, rate limits
- Threat actor: spoofed XFF attacker, CDN/CGNAT users
- Exploitability: medium
- Impact: bypass or mass false-positive blocks
- False-positive risk: high under CDN/CGNAT
- Required fix: trust matrix tests and explicit configuration health warnings
- Verification: direct/CDN/spoof/private/missing-proxy tests

### SEC-005 File Write Authorization Bypass (`file.create` used where `file.update` is required)
- Severity: High
- Status: Fixed (2026-11-26)
- Affected paths: `panel_overrides/app/Http/Requests/Api/Client/Servers/Files/WriteFileContentRequest.php`
- Threat actor: subuser granted `file.create` but explicitly denied `file.update`
- Exploitability: high; the write endpoint overwrites existing bytes
- Impact: overwrite `server.properties`, plugin jars, configs; server-side code/config tampering
- Required fix: require `Permission::ACTION_FILE_UPDATE` for content writes
- Verification: `php -l`; override deployed by `scripts/deploy_panel_overrides.sh` / `setup.sh`

### SEC-006 SFTP Throttle Key Collapse
- Severity: Medium
- Status: Fixed (2026-11-26)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Remote/SftpAuthenticationController.php`
- Threat actor: any account on a shared server
- Exploitability: medium; upstream throttleKey uses only the server short id, so all accounts on one server share a per-IP failure bucket
- Impact: one tenant can lock other tenants out of SFTP (login DoS)
- Required fix: throttle on the full username (account + server) plus source IP
- Verification: `php -l`; behavior mirrored from upstream v1.15.2 with only `throttleKey()` changed

### SEC-007 Two-Factor Disable With Password Only
- Severity: Medium
- Status: Fixed (2026-11-26)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Client/TwoFactorController.php`
- Threat actor: holder of a stolen API key plus the account password
- Exploitability: medium; upstream `delete` only verifies the password
- Impact: second factor can be stripped, then the account re-logged in without TOTP
- Required fix: require a current TOTP code for token-authenticated callers; browser sessions keep password-only because they already passed the 2FA challenge at login
- Verification: `php -l`; `User` uses `HasAccessTokens` (Sanctum), so `currentAccessToken()` reliably distinguishes bearer-token calls from session calls

### SEC-008 Wings Console Output Leaks To Users Without `control.console`
- Severity: High
- Status: Fixed (patch provided; requires Wings deploy)
- Affected paths: `patches/wings-console-permission.patch` (upstream `wings/router/websocket/websocket.go`)
- Threat actor: subuser granted `websocket.connect` but denied `control.console`
- Exploitability: high; `SendJson` forwards `ConsoleOutputEvent` with no permission check while install/backup/transfer events are gated
- Impact: read full console stream (credentials, command output, startup errors)
- Required fix: gate `ConsoleOutputEvent` on `control.console`
- Verification: patch applies cleanly to wings `d99a777` (`git apply --check`), generated from the upstream tree and reverted after export

### SEC-009 Delegated Application API ACL Path
- Severity: Informational
- Status: Not a vulnerability (re-verified 2026-11-26)
- Affected paths: `panel_overrides/app/Http/Requests/Api/Application/ApplicationApiRequest.php`, `PteroProtectRestrictedApplicationApi.php`
- Notes: the custom `isDelegatedApplicationApiRequest()` shortcut is only reachable for `root_admin` users and is wrapped by the `application-api` middleware group, which rejects non-application tokens and enforces resource ownership. Behavior is intentional for the delegated-admin feature.

### SEC-010 Delegated Admin Can Create Servers For Unowned Users
- Severity: High
- Status: Fixed (2026-11-26)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Application/Servers/ServerController.php`, `panel_overrides/app/Http/Middleware/Security/PteroProtectRestrictedApplicationApi.php`
- Threat actor: delegated admin (root_admin, id != 1) with an application API key
- Exploitability: high; `POST /api/application/servers` only rejected owner id 1, then accepted any positive `user` id and recorded the new server as owned by the caller
- Impact: attach servers to users outside the caller's delegation (including other delegated admins' users) and gain management of the resulting server
- Required fix: for non-primary admins, require `user` to be the caller or a user the caller owns
- Verification: `php -l` on both files; ownership check mirrors `isOwnedBy('users', ...)` already used by the view/update/delete paths

### SEC-011 SQLi Probe Deny/Log/Jail Was Dead Wiring
- Severity: High
- Status: Fixed (2026-11-26)
- Affected paths: `host_overrides/nginx/conf.d/pteroprotect_http_zones.conf`, `host_overrides/nginx/snippets/pteroprotect_server.conf`, `host_overrides/fail2ban/jail.d/pteroprotect.local`, `scripts/ddos_host_logger.sh`
- Threat actor: SQL-injection scanner (sqlmap and similar)
- Exploitability: high; `$pteroprotect_sqli_probe` was hard-set to `0`, so the server-level `return 403` never fired, `pteroprotect.sqli.log` was always empty, and both the fail2ban sqli jail and `extract_sqli_probe_ip_counts`/`detect_sqli_probes` in the DDoS logger had no input
- Impact: one anti-DDoS layer was silently inactive; probes reached PHP/ModSecurity and repeat SQLi sources were never banned by that path
- False-positive risk: low; the map only flags high-confidence patterns (`union ... select`, `information_schema`, time/error functions, `into outfile`, quoted `OR/AND 1=1`) in the request URI
- Required fix: define the variable in the http context with `map $request_uri $pteroprotect_sqli_probe` and remove the hard `set` in the server snippet
- Verification: `nginx -t` on a scratch config; live nginx returned 403 for `/?id=1+union+select+1` and `/?id=%27%20OR%201=1`, 200 for `/server/select-plan`, `/docs/from-backup`, and `/`, and wrote only the probes to `pteroprotect.sqli.log` in `combined` format; `tests/test_nginx_ddos_wiring.py` covers the regression

### SEC-012 IPv6 Rate-Limit Key Not Masked To /64
- Severity: Medium
- Status: Fixed (2026-11-26)
- Affected paths: `host_overrides/nginx/conf.d/pteroprotect_http_zones.conf`
- Threat actor: IPv6 client rotating source addresses inside one allocation
- Exploitability: medium; the comment claimed /64 masking but the key was `$binary_remote_addr`, i.e. one bucket per exact address
- Impact: per-IP request/connection limits could be bypassed by cycling addresses inside a /64
- False-positive risk: none beyond normal /64 aggregation; compressed addresses and IPv4 fall back to the exact address instead of collapsing a wide prefix
- Required fix: replace the non-masking `geo` stub with a `map` that extracts the first four hextets when present
- Verification: live nginx key echo test (`2001:db8:abcd:1234:5678:...` -> `2001:db8:abcd:1234`; `2001:db8::1` and `1.2.3.4` fall back); `tests/test_nginx_ddos_wiring.py` covers the regression

### SEC-013 Sysctl Disabled CVE-2016-5696 Mitigation
- Severity: Medium
- Status: Fixed (2026-11-26)
- Affected paths: `host_overrides/sysctl/pteroprotect.conf`
- Threat actor: off-path attacker attempting blind TCP sequence inference
- Exploitability: low to medium; `tcp_challenge_ack_limit = 999999999` effectively disabled the kernel challenge-ACK rate limit
- Impact: weakens an existing kernel mitigation; ARP spoofing was also unhardened
- Required fix: restore `tcp_challenge_ack_limit = 1000` and add `arp_ignore = 1` / `arp_announce = 2`
- Verification: static assertions in `tests/test_nginx_ddos_wiring.py`; `sysctl --system` applies the file on deploy

### SEC-014 Fail2ban Repeat-Offender Escalation Disabled
- Severity: Low
- Status: Fixed (2026-11-26)
- Affected paths: `host_overrides/fail2ban/jail.d/pteroprotect.local`
- Threat actor: repeat scanner returning after a short ban
- Exploitability: high but low per-attempt impact; every jail inherited the 10-minute fail2ban default and `bantime.increment` was commented out
- Impact: repeated offenders returned quickly; WAF, sqli, auth, and Wings abusers shared no escalation
- False-positive risk: incremental bans raise repeat-ban duration, so NAT/mobile users are protected by the long existing `findtime`/`maxretry`; all-port `recidive` remains disabled by policy and by `tests/test_fail2ban_filters.py`
- Required fix: `bantime = 3600`, `bantime.increment = true`, `bantime.maxtime = 604800`; per-jail bans of 2h/2h/4h/48h for auth, WAF, Wings, and SQLi
- Verification: `tests/test_fail2ban_filters.py` and `tests/test_nginx_ddos_wiring.py` pass

### SEC-015 Cleartext HTTP Vhost Served The Panel And PHP
- Severity: Medium
- Status: Fixed in the sample vhost (2026-11-26); live hosts must align
- Affected paths: `host_overrides/nginx/sites-available/pterodactyl.conf`, `code.sh`, live `/etc/nginx/sites-available/pterodactyl.conf`
- Threat actor: on-path attacker during a first HTTP visit (SSL stripping / credential capture)
- Exploitability: medium; the port-80 server included the full app, a PHP-FPM handler, and the challenge gate instead of redirecting, so HSTS only helped after a successful HTTPS visit
- Impact: credentials, session cookies, and API tokens could cross the network in cleartext
- Required fix: port 80 serves only `/.well-known/acme-challenge/` and returns `301 https://$host$request_uri`; no PHP handler in the cleartext vhost
- Verification: `nginx -t` on the isolated vhost; `tests/test_nginx_ddos_wiring.py` asserts the redirect, the ACME lane, and a single PHP handler
- Residual risk: `code.sh` (the lab "real panel" installer) still creates an HTTP-only panel; keep it on localhost/lab networks and terminate TLS in front of it before exposing it

### SEC-016 Emergency Root PTY WebSocket Accepted Cookie-Only GETs Without Origin/CSRF Checks
- Severity: High
- Status: Fixed (2026-11-26)
- Affected paths: `scripts/pteroprotect_emergency_panel.py`, `systemd/pteroprotect-emergency-panel.service`
- Threat actor: a page served from another origin on the same host (any other localhost service, or a same-site/DNS-rebinding setup) or a compromised browser extension while an admin session is live
- Exploitability: medium-high; `/api/terminal/ws` authenticated with the `pp_emergency` cookie on a GET, never validated `Origin`, and did not require the session CSRF token, then ran `pty.fork()` + `/bin/bash -l` as root. `SameSite=Strict`/`HttpOnly` were the only barriers, and ports are not part of same-site, so any service on `127.0.0.1` shared the cookie; the "ROOT" prompt was client-side only.
- Impact: interactive root shell on the host
- False-positive risk: none; the bundled UI already sends `Origin`, and non-browser clients can use `X-Admin-Token`
- Required fix: dedicated `_require_terminal()` gate — `Origin` must be same-origin with `Host`, the session CSRF token must be supplied in the WebSocket query string, and `confirm=ROOT` must be present server-side; header-token clients are unchanged. The UI now appends `csrf` and `confirm`.
- Verification: `tests/test_emergency_panel_ws_auth.py` (origin matrix plus source wiring), `python3 -m py_compile`, and the full `tests/test_*.py` suite (18/18). Live gate check against an in-process panel: same-origin + CSRF + `confirm=ROOT` → `101 Switching Protocols`; wrong/missing `Origin`, missing/incorrect CSRF, and no cookie → `403`; missing `confirm` → `422`.

### SEC-017 Setup Omitted Startup Policy And Panel-Sync Scripts
- Severity: High
- Status: Fixed (2026-11-26)
- Affected paths: `setup.sh` (`stage_runtime_bundle`, chmod block, systemd install/start), `systemd/pteroprotect-*.service`, `scripts/validate_all.sh`
- Threat actor: operator deploying from this repository; this is a fail-closed/availability defect, not a remote exploit
- Exploitability: guaranteed; nine units run `ExecStartPre=security_startup_policy.py`, which was never copied into `/pteroprotect/scripts`. `pteroprotect.service`, `pteroprotect-challenge`, and `pteroprotect-unblock-portal` then fail their active checks and `setup.sh` exits 1. Separately, `pteroprotect-panel-sync` executed `watch_panel_overrides.sh` installed as 0644, referenced an absent `sync_panel_overrides.sh`, and pointed at a `/pteroprotect/panel_overrides` directory the installer never created.
- Impact: installation aborts; guard, challenge, unblock, control-plane, emergency, resilience, self-heal, and abuse-guard units cannot start; panel override sync is permanently dead.
- Required fix: stage `security_startup_policy.py` and `sync_panel_overrides.sh`; `chmod 755` both panel-sync scripts; install the `panel_overrides` mirror; render `PANEL_DIR` into units so `--panel-dir` is honored; install and start `pteroprotect-control-plane`; allow it in the `pteroprotect-adminctl` unit allowlist; make `validate_all.sh` stub-verify uninstalled `ExecStart` paths instead of failing.
- Verification: `bash -n setup.sh`; `tests/test_setup_wiring.py`; temp-prefix execution of the real staging functions produced the expected files, modes, mirror, and rendered paths; `security_startup_policy.py --enforce` returned `ok`; `bash scripts/validate_all.sh` exited 0 with 19/19 Python tests.

### SEC-018 Registration Stored Reversible Passwords
- Severity: High
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Auth/RegisterController.php`
- Threat actor: anyone who can read the `registration_otp_requests` table (SQL injection, backup leak, read-only DB compromise) or the application encryption key
- Exploitability: medium; `start()` wrote `Crypt::encryptString($password)` for up to ten minutes, so a DB leak plus `APP_KEY` recovered every in-flight plaintext password; the row also held the email, username, and Telegram ID
- Impact: credential disclosure for accounts that were still completing registration
- False-positive risk: none; registration behaviour is unchanged from the user's perspective
- Required fix: persist `Hash::make($password)` instead of an encrypted copy; on verify, accept an existing password hash directly and upgrade legacy encrypted rows to a hash once. The column name is retained for migration compatibility.
- Verification: `tests/test_registration_password_storage.py`; `php -l` on the controller; `bash scripts/validate_all.sh` exits 0 with 20/20 Python tests.

## Review 2026-11-27 — Panel authorization and abuse-surface completion pass
- Reviewed: registration/OTP flow, remote SFTP auth, delegated-admin client API boundaries, Wings file proxying/pull, private chat storage and moderation, avatar/profile update, reCAPTCHA, node file shield limits, create-panel entitlement, clearance-token session binding, and image processing.
- Commands run: targeted source inspection across `panel_overrides/app`, `panel_overrides/routes`, and the pinned upstream tree in `.hermes/cache/scratch/ptero-v1152`; `bash scripts/validate_all.sh` and the full Python test suite remain green after the SEC-018 change.
- Findings added this review: SEC-019 through SEC-030. Total documented findings: 30.

### SEC-019 Delegated Administrator SFTP Containment Bypass
- Severity: Medium
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Remote/SftpAuthenticationController.php:146-154`; core route `/api/remote/sftp/auth`; `PteroProtectRestrictedClientServerAccess`
- Threat actor: any delegated `root_admin` account
- Exploitability: high for an existing delegated admin; the bypass is unconditional in `validateSftpAccess()`, which skips the owner/subuser permission check whenever `$user->root_admin` is true
- Impact: SFTP authentication to servers owned by other tenants, granting file read/write on their volumes outside the panel, API, and WebSocket containment enforced elsewhere
- False-positive risk: user id 1 must retain global SFTP access; only delegated admins need restriction
- Required fix: allow unconditional bypass only for user id 1; for other root admins require `owner_id === user.id` or an explicit `file.sftp` subuser permission, matching `PteroProtectRestrictedClientServerAccess`
- Verification: authenticate as a delegated admin against a server owned by a different user and confirm rejection; repeat for the owner and for user id 1

### SEC-020 Server-Controlled File Pull Allows Node-Side SSRF
- Severity: High
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Client/Servers/FileController.php:421-432`; upstream `PullFileRequest` validates only `required|string|url`
- Threat actor: any server user holding `file.create`
- Exploitability: high; `url` is forwarded unchanged to Wings, which fetches it from the node’s network position
- Impact: the node can be made to request loopback services, RFC1918 hosts, Docker bridges, and cloud metadata endpoints; responses may be written into the server volume and then downloaded
- False-positive risk: legitimate pulls from public HTTP(S) hosts must continue to work; redirects and DNS rebinding need revalidation
- Required fix: allow only `http`/`https`, resolve the host and reject private, loopback, link-local, and reserved ranges for IPv4 and IPv6, block metadata addresses explicitly, revalidate every redirect, and add an optional host allowlist
- Verification: unit-test the URL policy with public, RFC1918, loopback, IPv6 ULA, and metadata targets; confirm a denied pull returns 422 before Wings is called

### SEC-021 Private Chat Attachments Are Publicly Readable
- Severity: Medium
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Client/PublicChatController.php:861-863`
- Threat actor: anyone who obtains or guesses an attachment URL, including unauthenticated users
- Exploitability: medium; `storePublicly()` writes under the public disk and the direct URL is returned in message payloads, so conversation membership is never checked when the file is fetched
- Impact: disclosure of private-chat images and files; the path also exposes conversation and user identifiers
- False-positive risk: public/global chat media can remain public if explicitly separated
- Required fix: store private-conversation uploads on a private disk and stream them through an authenticated controller that calls `conversationForUser()`; use short-lived signed URLs for global chat if needed
- Verification: upload to a private conversation, log out, request the URL directly, and confirm 401/403; confirm a participant can still download

### SEC-022 Avatar Upload Deletes Arbitrary Public Storage Paths
- Severity: Medium
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Client/AccountController.php:151-156`; `UpdateProfileRequest.php:48`
- Threat actor: any authenticated user
- Exploitability: medium; the user first sets `avatar_url` to a chosen `/storage/profile-avatars/...` URL through profile update, then uploads an avatar, and the regex-captured path is deleted without an ownership check
- Impact: deletion of another user’s avatar or any public-disk file reachable under the captured prefix; traversal components are preserved by the `.+` capture
- False-positive risk: none; the legitimate old avatar always lives under the caller’s own UUID directory
- Required fix: derive the deletable path from the authenticated user’s UUID prefix, reject `..` and absolute components, and never trust the stored `avatar_url` for file deletion
- Verification: set `avatar_url` to another user’s path, upload, and confirm the other file survives; confirm the caller’s previous avatar is removed

### SEC-023 Unauthenticated Registration Metadata Triggers Telegram API Calls
- Severity: Medium
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/routes/auth.php:26`; `panel_overrides/app/Http/Controllers/Auth/RegisterController.php:23-39,215-252`
- Threat actor: unauthenticated remote client
- Exploitability: high; `/auth/register/meta` is outside the `throttle:authentication` group and `resolveTelegramBotIdentity()` performs `getMe` for every configured token on every request, uncached, with 2s connect and 4s timeout per candidate
- Impact: PHP worker exhaustion and Telegram bot API quota exhaustion, which also blocks legitimate registration and OTP delivery
- False-positive risk: bot identity changes rarely; a short cache is safe
- Required fix: cache the resolved bot identity for several minutes, use one configured token, and apply a dedicated per-IP throttle to the meta endpoint
- Verification: issue repeated meta requests and confirm Telegram is called once per cache window; confirm throttling returns 429

### SEC-024 Registration OTP Rows Can Be Deleted Across Identities
- Severity: Low
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Auth/RegisterController.php:76-80`
- Threat actor: unauthenticated remote client
- Exploitability: high; `start()` deletes rows where `email` OR `username` OR `telegram_id` matches attacker-supplied values
- Impact: denial of registration for a victim whose email, username, or Telegram ID is known, by continuously clearing their pending OTP row
- False-positive risk: a legitimate retry must still replace that user’s previous request
- Required fix: delete only an exact identity tuple (email + username + telegram_id) or scope deletion to a request/session token; do not OR across identifiers
- Verification: create a pending request, submit `start` with the victim email but a different username/Telegram ID, and confirm the victim row remains

### SEC-025 reCAPTCHA Domain Check Trusts the Request Host Header
- Severity: Medium
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Middleware/VerifyReCaptcha.php:48-55`
- Threat actor: remote automated client
- Exploitability: medium; `isResponseVerified()` compares the token hostname to `parse_url($request->url())`, which derives the host from the client-supplied `Host` header; the WAF only rejects malformed hosts, not unknown ones
- Impact: an attacker who holds a valid reCAPTCHA token for their own domain can pass `verify_domain` by sending a matching Host header, weakening login and registration anti-automation
- False-positive risk: deployments behind a trusted proxy must use the configured public host, not the forwarded client host
- Required fix: compare against the host in `config('app.url')` or an explicit trusted-host list, validate action/score where applicable, and add a Guzzle timeout
- Verification: send a token issued for an unrelated domain with a forged `Host` and confirm rejection

### SEC-026 Node File Batch Guard Omits `copy` and Keys IP Limits on User-Agent
- Severity: Low
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Middleware/Security/PteroProtectNodeFileShield.php:24,206-213,248-264`
- Threat actor: authenticated server user with file permissions
- Exploitability: medium; `copy` has a per-action rate but is absent from `guardBatchOperation()`, so one request can carry an unbounded file list; IP throttling hashes IP plus User-Agent, so rotating the UA resets the per-IP bucket
- Impact: node I/O amplification and per-IP rate-limit evasion
- False-positive risk: legitimate bulk copies below the cap must still work
- Required fix: include `copy` in the batch cap and key IP limits on the resolved client IP alone (or a normalized UA family only for burst detection)
- Verification: send a copy request with more than `MAX_FILES_PER_BATCH` entries and confirm 422; repeat a limited request with rotating UAs and confirm the IP budget still applies

### SEC-027 Create-Panel Entitlement Uses a Mutable Display Name
- Severity: High when `network.create_panel_web_enabled` is true; otherwise Low
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Client/CreatePanelController.php:38,122,257-259`; `UpdateProfileRequest.php:47`; `RegisterController.php:61,87,170`; migration `2026_03_26_060000_add_madeinweb_and_telegram_fields.php:26`; `Api/Application/Users/UserController.php:118`
- Threat actor: any authenticated user
- Exploitability: high; `isMadeInWeb()` checks `name_last === 'madeinweb'`, but registration and the migration default set that value for every account and the profile API lets the user edit `name_last` (`UpdateProfileRequest.php:47`)
- Impact: when the feature is enabled, every registered user can provision a free server, exhausting allocations, RAM, and disk; the same mutable field also makes every registered user undeletable through the Application API because `UserController::delete()` rejects `madeinweb`
- False-positive risk: the owner may intend the brand label for all users; entitlement must then be separated from the display field
- Required fix: replace the name check with an immutable entitlement (explicit user-id allowlist or a dedicated boolean set only by user id 1), and stop using `name_last` as a deletion guard; migrate the blanket default
- Verification: change `name_last` on a normal account, call `/api/client/create-panel/options`, and confirm 403; confirm an allowlisted account still succeeds and that ordinary users remain deletable

### SEC-028 Clearance Tokens Lose Session Binding When the Cookie Is Renamed
- Severity: Low
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Support/Security/PteroProtectClearanceToken.php:391`
- Threat actor: attacker holding a clearance token after a cookie-name change or cookie theft
- Exploitability: low; `requestSessionFingerprint()` always reads `pterodactyl_session` instead of `config('session.cookie')`, so a deployment that renames the session cookie produces an empty fingerprint and the validator silently skips the `sid_fp` check
- Impact: WAF clearance tokens become portable across sessions for their lifetime
- False-positive risk: none; the configured cookie name is authoritative
- Required fix: read the configured session cookie name and fail closed when a fingerprint was expected but cannot be computed
- Verification: rename `SESSION_COOKIE`, issue a clearance token, reuse it from a different session, and confirm `session_mismatch`

### SEC-029 Global Chat Mutation and Moderation Use Different Authorization
- Severity: Low
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Client/PublicChatController.php:779-784,1951-1961`
- Threat actor: delegated `root_admin`
- Exploitability: high for any delegated admin; `canMutateMessage()` returns true for every root admin, while `canModerateConversation()` reserves global moderation to user id 1
- Impact: a delegated admin can edit or delete global chat messages even though the intended moderation model restricts global actions to the primary admin
- False-positive risk: user id 1 must retain global override
- Required fix: use the same `canModerateConversation()` policy for message mutation, with user id 1 as the explicit global override
- Verification: as a delegated admin, attempt to delete a global message and confirm 403; confirm the same action succeeds for user id 1

### SEC-030 Avatar Decode Is Unbounded After the Upload Byte Cap
- Severity: Medium
- Status: Fixed (2026-11-27)
- Affected paths: `panel_overrides/app/Http/Controllers/Api/Client/AccountController.php:115-125`
- Threat actor: any authenticated user
- Exploitability: medium; the 5 MiB upload cap and `getimagesizefromstring()` do not bound decoded dimensions, and `imagecreatefromstring()` allocates the full pixel buffer before the 1024-edge resize
- Impact: a small compressed image with extreme dimensions can exhaust PHP memory and terminate the worker, repeatedly
- False-positive risk: normal avatars are far below any reasonable pixel cap
- Required fix: reject images above maximum width, height, and total pixel count before decoding, and handle decode failures without allocating the full bitmap
- Verification: build a highly compressed image above the pixel cap, upload it, and confirm 422 without a memory-limit fatal; confirm a normal avatar still resizes

## Remediation 2026-11-27 — SEC-002, SEC-003, SEC-004

- SEC-002: `scripts/render_provider_gate.py` now reports `cache_present`, `cache_age_sec`, `cache_stale`, and `degraded`, writes status JSON and a `DEGRADED` nginx marker, and `src/challenge_guard.cpp` exposes the same block at `/health`. `provider_token_cache_max_age_sec` is validated and plumbed through `setup.sh`/`config.example.json`. `tests/test_provider_gate_render.py` covers empty, stale, and token-map trust cases.
- SEC-003: `scripts/ddos_host_logger.sh` requires `self_ddos_quarantine_min_unique_ips`, `self_ddos_quarantine_min_windows`, `self_ddos_quarantine_min_span_sec`, and `self_ddos_quarantine_window_sec` before tenant/owner quarantine. Evidence is stored in `/dev/shm/pteroprotect/tenant_quarantine_evidence.tsv`; `self_ddos_quarantine_dry_run=1` logs only and never arms real evidence. The raw `UPDATE servers SET status='suspended'` fallback and the madeinweb delete-on-suspend sweep were removed. `tests/test_ddos_quarantine_evidence.py` exercises the gate and asserts the fallback is absent.
- SEC-004: `scripts/render_realip.py` rejects `0.0.0.0/0`, `::/0`, invalid and cross-family CIDRs, writes `pteroprotect_realip.status.json`, and records degraded state when `real_ip_enabled` has no trusted proxies. `setup.sh` calls the script. `tests/test_realip_trust_matrix.py` covers catch-all, valid CDN, explicit private proxy, disabled, and unsupported-header cases.
- SEC-027 follow-up: entitlement moved to `Pterodactyl\Support\Security\CreatePanelEntitlement`, exposed to the UI as `can_create_panel`; the dashboard, Create Panel page, and Users page no longer read the self-editable `name_last` field. Accounts that used to be tagged by `name_last = 'madeinweb'` are migrated to the server-managed `Freesir` role (`users.role = 'freesir'`), which grants the same one-time entitlement without a user-editable field.
- SEC-031 follow-up: `PteroProtectSessionBinding` no longer bypasses clearance binding for `api/client/servers/{uuid}/resources` or `/activity`; only the non-sensitive ads poll and machine-only application API remain exempt. `tests/test_security_remediation_20261127.py` guards the removal.
- SEC-032 follow-up: `setup.sh` writes `TRUSTED_PROXIES=127.0.0.1,::1` to the panel `.env`, so Laravel resolves the real client IP from nginx instead of treating every request as loopback. Without this, `PteroProtectWaf::isTrustedIp()` would bypass anti-flood controls for all traffic. `tests/test_setup_wiring.py` guards the setting.
- SEC-033 follow-up: delegated application API requests that change a server owner (`PATCH /api/application/servers/{id}/details`) are now checked against the same ownership scope as server creation; transfers to user 1 or to unowned accounts are rejected. `tests/test_security_remediation_20261127.py` guards the check.
- SEC-035 follow-up: the admin web flow now applies the same owner scope as the application API. A delegated admin cannot create a server for user 1 or an unowned account (`POST /admin/servers/new`) and cannot transfer an owned server to those owners (`PATCH /admin/servers/view/{id}/details`). `tests/test_security_remediation_20261127.py` guards both checks.
- SEC-036 follow-up: delegated admins can no longer attach mounts to their servers (`POST /admin/servers/view/{id}/mounts`). Mounts map host paths into the container, so allowing a non-primary admin to choose any mount would expose other server volumes and host files. `tests/test_security_remediation_20261127.py` guards the block.
- SEC-037 follow-up: delegated admins can only read client-API runtime state (`resources`, `activity`) for servers they own. The previous read-only exception let a delegated admin query another tenant's usage and audit data when the server UUID was known. `tests/test_security_remediation_20261127.py` guards the removal.
- Repository hygiene: removed the hardcoded `/root/porn` and `/root/Danex` config fallbacks, tracked `__pycache__` artifacts, the production-installed `pteroprotect_lab.py` regression lab plus its symlink, and the development-only `code.sh`, `scripts/x/`, `scripts/test_session_mismatch.sh`, `scripts/sync_feature_judi.sh`, and `scripts/resilience_test_harness.py` harness (including its installer symlink and docs section).

## Remediation 2026-11-27 — SEC-019 through SEC-030
All twelve findings in the 2026-11-27 review were fixed in this pass. Status lines above were updated to `Fixed (2026-11-27)`.

- SEC-019: `SftpAuthenticationController::validateSftpAccess()` now reserves the unconditional bypass for user id 1 and the server owner; all other users, including delegated `root_admin` accounts, must hold `file.sftp` on that server.
- SEC-020: `FileController::pull()` validates the pull URL before calling Wings: http/https only, standard 80/443 ports, no embedded credentials, DNS resolution required, and IPv4/IPv6 private, loopback, link-local, CGNAT, documentation, multicast, and reserved ranges rejected.
- SEC-021: Chat uploads move to the private `local` disk. The upload response returns an authenticated `/api/client/chat/media/{token}` URL; the new `media()` endpoint re-checks conversation membership before streaming the file. Direct public URLs are no longer issued.
- SEC-022: Avatar cleanup only deletes files under `profile-avatars/{authenticated-user-uuid}/`, with a bounded filename pattern instead of `/storage/(.+)`.
- SEC-023: Telegram bot profile lookups are cached for ten minutes per token and `/auth/register/meta` has a 30/minute IP throttle, removing the uncached per-request Telegram call.
- SEC-024: OTP cleanup now requires email, username, and Telegram id to all match before deleting a pending row.
- SEC-025: reCAPTCHA verification compares the token hostname to `config('app.url')`, uses `hash_equals`, fails closed on missing hosts, and sets Guzzle connect/total timeouts.
- SEC-026: `copy` participates in the node file batch guard, and the IP rate-limit key is derived from the source IP only, so User-Agent rotation cannot reset it.
- SEC-027: Create-panel entitlement now reads the immutable `network.create_panel_allowed_user_ids` allowlist; user deletion protects the primary administrator id instead of the editable `name_last` value.
- SEC-028: Clearance-token session fingerprints read `config('session.cookie')`; `challenge_guard` reads `network.session_cookie_name`, so a renamed session cookie remains bound.
- SEC-029: Chat message mutations now use `canModerateConversation()` for non-authors; only user id 1 can moderate the global room, while group owners/admins retain group moderation.
- SEC-030: Avatar upload rejects source images above 12,000 px on either edge or 24 megapixels before `imagecreatefromstring()`, and chat image uploads enforce the same bounds.

Validation after remediation: all modified PHP files pass `php -l`; `make -j2` builds both native binaries; `bash scripts/validate_all.sh` and the Python regression suite are run as the final gate.

## Reviewed With No Finding
- Wings guard certificate selection fixed and validated for `nodes.el7.web.id` on 2026-05-17.
- DDoS logger systemd log-readability fixed and validated active after setup on 2026-05-17.

## Not Yet Reviewed
- Full frontend social/chat/DanexCoin feature set.
- Complete line-by-line review of every panel override controller and React component.
- Full destructive quarantine rollback behavior.
