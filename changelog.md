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

- Provision token-gated unblock (`18443`) and emergency (`18447`) portals as
  public control-plane endpoints by default, with firewall accept and per-IP
  rate-limit rules applied before any ban drop.
- Add optional Cloudflare real-IP auto-detection and configuration, plus L7
  site-blacklist enforcement and essential-allowlist exemptions.
- Port hot log-window processing to Rust with a Python fallback.
- Add activity-page file-edit history diffing and desktop layout fixes.
