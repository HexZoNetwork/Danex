# Secret Policy

Danex startup runs `scripts/security_startup_policy.py` before the main guard.

Default mode is warn-only to avoid taking production offline during rotation. Set `PTEROPROTECT_ENFORCE_STARTUP_SECRET_POLICY=1` in the service environment after rotating weak values to make startup fail closed.

Minimum live requirements:

- `network.waf_challenge_secret`: non-placeholder, at least 24 characters.
- `network.unblock_portal_token`: non-empty; short values are allowed, with portal per-IP rate limiting and bad-token bans providing brute-force protection.
- `network.rce_control_key`: non-placeholder, at least 24 characters.
- `network.emergency_control_token`: non-placeholder, at least 24 characters.
- `network.node_auth_key`: non-placeholder, at least 32 characters.
- `resilience.replay.hmac_secret`: non-placeholder, at least 32 characters when resilience replay is enabled.
- `database.password`: must not be a known weak/default value such as `admin001`, must be at least 16 characters, and must not be highly repetitive.
- `telegram.token`: if set, must match Telegram bot token format.
- Control secrets must be unique; reusing one value across two paths is a validation failure.
- `network.node_id` must not stay at the template value `node-local`; startup generation replaces it with the short hostname.
