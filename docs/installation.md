# Installation

Danex runs against an existing Pterodactyl 1.15.x installation. It does not
install Pterodactyl itself — install the panel and Wings first, then run Danex
against them.

## Prerequisites

| Requirement | Notes |
| :-- | :-- |
| Pterodactyl 1.15.x | Panel at `/var/www/pterodactyl`. |
| Wings and Docker | Already installed for game servers. |
| Host stack | nginx, PHP-FPM, MariaDB/MySQL, systemd, and a C++ toolchain. |
| Node.js ≥ 22 | Only when rebuilding panel assets or using the preview. |
| Root access | Required for installation and service management. |

## Installation steps

**1. Clone the repository**

```sh
git clone https://github.com/HexZoNetwork/Danex.git
cd Danex
make -j2
```

**2. Run the configuration wizard.** `bash setup.sh --config` asks only for the
panel URL, external keys (PTLC, Telegram, AI, Turnstile), Redis URL, database
credentials when the panel `.env` is not found, and every internal/shared secret
(`waf_challenge_secret`, `unblock_portal_token`, `rce_control_key`,
`emergency_control_token`, `node_auth_key`, replay HMAC). Press Enter to keep an
existing secret or auto-generate a strong value for control secrets. It creates
`config.json` with safe defaults for everything else and continues the install.
Type `--h` or `field=--h` at any prompt for help. Use `--config-only` to write
the configuration without installing.

**3. Build and install**

```sh
make -j2
sudo make install
```

`make install` runs `setup.sh` with these defaults:

| Setting | Default |
| :-- | :-- |
| Install prefix | `/pteroprotect` |
| Panel directory | `/var/www/pterodactyl` |
| systemd units | `/etc/systemd/system` |
| nginx config | `/etc/nginx` |

Override them when needed:

```sh
sudo make install PREFIX=/opt/danex PANEL_DIR=/srv/pterodactyl
```

The installer copies binaries and runtime files, applies nginx/fail2ban/sysctl
overrides, writes and enables systemd units, applies panel overrides, runs
panel migrations, and builds frontend assets when Node is available.

## Cloudflare proxy (optional)

Cloudflare is optional. Danex runs directly against the origin without it.
For a direct-origin install answer `no` to `cloudflare_proxy`; no trusted proxy
ranges are written and nginx uses the direct client address.

When the panel is behind Cloudflare's proxy (orange cloud), nginx sees a
Cloudflare edge IP as `$remote_addr`. The real visitor IP is sent in
`CF-Connecting-IP` (and forwarding headers). Without trusted real-IP handling,
rate limits, logs, and the challenge see Cloudflare edge IPs instead of the
visitor.

Local firewall bans (`fail2ban` / `iptables` / `ipset`) cannot block a visitor
behind Cloudflare even with real-IP handling: the TCP source address is still a
Cloudflare edge IP, so a local rule matching the visitor's real IP never fires.
Use a Cloudflare WAF / IP Access rule for edge blocking if desired. Danex also
enforces its own L7 site blacklist in nginx using the real visitor IP
(`$remote_addr` after trusted real-IP processing), returning an empty `470`
response before the challenge or upstream for banned IPv4 `/32` and IPv6 `/64`
entries. Firewall-manager bans (including dynamic DDoS bans and unblock-portal
bans) automatically feed this store, so banned clients get the empty response
wherever they come from. Manage it with
`pteroprotect-firewall ban <ip> [ttl]` / `unban <ip>` or
`python3 /pteroprotect/scripts/pteroprotect_site_blacklist.py list`; state lives
in `/var/lib/pteroprotect/site_blacklist.json` and nginx reads
`/etc/nginx/pteroprotect/site_blacklist.inc`.

Networks in `network.essential_allowlist` are skipped when the blacklist is
rendered, and allowing or unblocking an IP (through the firewall manager or
unblock portal) also removes its site-blacklist entry. The nginx snippet is
included only by the `hx.govs.biz.id` panel vhost, so other vhosts (for example
`api.govs.biz.id`) are never affected. The emergency panel is token-gated and
public on port `18447` by default, while the unblock portal listens publicly on
`18443`; firewall rules accept and per-IP rate-limit both control-plane ports
before any ban drop, so a banned client can still reach them.

Setup handles this automatically:

- `setup.sh` probes the panel URL for Cloudflare response headers (`cf-ray`,
  `cf-cache-status`, or `server: cloudflare`) and auto-configures Cloudflare when it is
  detected.
- It fetches the current Cloudflare IPv4/IPv6 ranges and enables
  `network.real_ip_enabled=true`, `real_ip_header=CF-Connecting-IP`,
  `real_ip_recursive=true`, and `trusted_proxy_ipv4_cidrs` /
  `trusted_proxy_ipv6_cidrs`.
- The wizard shows the detected answer as the `cloudflare_proxy` default, but
  the choice remains optional: choose `no` to opt out. The choice is stored in
  `network.cloudflare_proxy` (`yes`, `no`, or `auto`; `auto` means detect and
  configure on each setup run).
- nginx trusts `CF-Connecting-IP` only from the configured Cloudflare ranges, so
  a direct client cannot spoof the header. If the range download fails, setup
  keeps existing CIDRs or falls back to the built-in range list and warns.
- Behind Cloudflare, the panel frontend checks the visitor's public IP with
  ipify every 30 seconds and on page load, so an IP change forces a fresh
  clearance check.
- Cloudflare Turnstile (`waf_turnstile_site_key` / `waf_turnstile_secret`) is
  separate and also optional; the built-in challenge works without it.

## Secrets and startup policy

The installer runs `security_startup_policy.py --generate-missing`, which
replaces missing or placeholder control secrets with unique random values:

- `network.waf_challenge_secret`
- `network.rce_control_key`
- `network.node_auth_key`
- `network.emergency_control_token`
- `resilience.replay.hmac_secret`

`network.unblock_portal_token` is exempt from the 24-character minimum. Set
it to any non-empty value you can remember. The unblock portal (`18443`) and
emergency panel (`18447`) listen publicly by default and require their tokens
at the application layer; both apply per-IP rate limits plus bad-token bans, so
a short unblock token is not treated as a startup-policy failure. Setup also
replaces the template `network.node_id` value (`node-local`) with the short
hostname so each node has a stable, unique identity.

> [!WARNING]
> Do not reuse the panel database password or a panel API key. The challenge
> secret must not be a plain hex string shorter than the startup policy
> accepts; prefix it with mixed-case letters, digits, and a symbol, for
> example `Aa1!` plus a 32-byte random hex value.

See [`SECRET_POLICY.md`](SECRET_POLICY.md) and [`SECRET_ROTATION.md`](SECRET_ROTATION.md)
for the full policy and rotation procedure.
