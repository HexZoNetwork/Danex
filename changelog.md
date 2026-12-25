# Changelog

## Roadmap

- [x] Redesigned monochrome challenge page and panel theme
- [x] `Freesir` role replacing the legacy `name_last` entitlement
- [x] Delegated-admin ownership scoping for create, transfer, mounts, and runtime
- [x] Removed test-login, bypass, and lab harness tooling
- [x] Undo — append-only action ledger with safe quarantine restore
- [x] Rule Test — offline replay of recorded traffic against two WAF rule sets
- [x] Action Guard — reason, typed phrase, rate limit, and break-glass
- [x] Node Check — Wings fingerprint, version, and identity verifier
- [x] Panel Bridge — Pterodactyl 1.x/2.x detection and capability page
- [x] Feature Pack — 64 plan-first operator commands and Freeze support

See the [open issues](https://github.com/HexZoNetwork/Danex/issues) for proposed
features and known issues.

## Recent changes

- Put `/auth/login` and `/auth/` behind the browser challenge gate, and reject
  non-canonical `Host` headers (trailing dot, explicit port) with `421` in nginx.
- Fix file-manager routes returning 502 from a stale nginx PHP-FPM endpoint by keeping the server snippet and panel vhost aligned to the active pool (`127.0.0.1:18000` default), so direct deploys cannot drift back to a missing unix socket.
- Bypass browser session binding for `/api/client/rum` so RUM beacons cannot return 403 session-binding errors or trigger a challenge loop when a browser UA fingerprint changes.
- Provision token-gated unblock (`18443`) and emergency (`18447`) portals as
  public control-plane endpoints by default, with firewall accept and per-IP
  rate-limit rules applied before any ban drop.
- Add origin-side SYNPROXY, pre-SYNPROXY raw-table per-source/global
  connection caps for web, SSH, and control-plane ports, direct-origin HTTP
  guards, UDP/443 QUIC drop, Docker published-port flood limits, `/64` IPv6
  rate aggregation, and keep ModSecurity active on the provider API root and
  server-configuration routes.
- Fix the fail2ban SQLi filter to match URL-encoded whitespace, quote, and
  function syntax in logged probes.
- Add optional Cloudflare real-IP auto-detection and configuration, plus L7
  site-blacklist enforcement and essential-allowlist exemptions.
- Port hot log-window processing to Rust with a Python fallback.
- Add activity-page file-edit history diffing and desktop layout fixes.
