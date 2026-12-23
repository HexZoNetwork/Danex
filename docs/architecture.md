# Architecture

```text
client
  │
  ▼
nginx  ──►  ModSecurity / CRS, rate limits, real-IP policy
  │  ╲
  │   ╲──►  challenge_guard  (PoW, browser proof, clearance cookie)
  │
  ▼
Pterodactyl panel (PHP-FPM)  ◄──►  MariaDB / MySQL
  │                                   ▲
  │                                   │
  └──►  Wings / game servers          │
                                      │
hexgr  ───────────────────────────────┘
  disk, file, CPU, RAM, network, Telegram alerts
```

## Protection layers

### 01 · Edge and HTTP

- nginx WAF, rate limiting, real-IP handling, and ModSecurity/CRS rules.
- A proof-of-work and browser challenge before suspicious clients reach the
  panel or the server WebSocket endpoints.
- Provider-token gating for cloud source ranges and an unblock portal for
  legitimate users.
- IPv4 and IPv6 parity for firewall, fail2ban, and rate-limit rules.

### 02 · Host and game servers

- `hexgr` watches disk, file-flood, CPU, RAM, and network abuse against
  Pterodactyl volumes, maps UUIDs to panel users and servers, logs violations,
  and can suspend a server through the panel database.
- `challenge_guard` is the standalone challenge and token service used by nginx
  `auth_request` flows.
- Runtime abuse, self-heal, resilience, node-agent, terminal-helper, and
  emergency-panel services run under systemd.
- Quarantine and destructive actions require repeated evidence; a single noisy
  signal does not suspend or delete a tenant.

### 03 · Panel

- Laravel middleware for session binding, restricted admin scope, client-server
  authorization, node file shielding, avatar upload limits, and security headers.
- A bundled React/Blade override set with the Danex monochrome design system.
- The `Freesir` role: a built-in role carrying the `free_panel.receive`
  permission, which grants the one-time create-panel entitlement. The same
  permission can be added to custom roles from Admin → Roles. It is not a
  surname and cannot be self-assigned through the profile API.
- The `Administrator` role is delegated: it manages only the servers it creates
  and the users it created, plus its own account. It can open Application API
  and mint keys, but the key resources stay capped by the role. The built-in
  `Co-Owner` role carries full admin access across the panel; host Protect and
  the root-admin flag stay primary-owner-only. Co-Owner is assignable by the
  Owner only.
- Application and client API transformers expose the role without exposing
  credentials or internal ownership data.

> [!NOTE]
> Supporting services: `pteroprotect-control-plane`, `pteroprotect-node-agent`,
> `pteroprotect-selfheal`, `pteroprotect-resilience`, `pteroprotect-abuse-guard`,
> `pteroprotect-log-watch`, `pteroprotect-unblock-portal`, and
> `pteroprotect-terminal`.
