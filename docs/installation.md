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

## Additional node VPS

One panel can manage servers on multiple node VPSes. Each node VPS needs its
own Docker, Wings, and game-port firewall access; the panel does not proxy
game traffic.

1. Create the node under **Admin → Nodes** with a public FQDN that resolves to
   the node VPS, the daemon port (`8080` or the auto-configure selected port),
   SFTP port `2022`, and the required allocations.
2. Keep the node FQDN **DNS-only** in Cloudflare (grey cloud). An orange-cloud
   proxy only supports HTTP/HTTPS and `8080` WebSockets; it breaks Wings daemon
   TLS ports, SFTP, and game ports. Cloudflare should only front the panel.
3. Open **Auto Configure** for the node, enter the node IP, SSH user/password,
   and the SSH host key's `SHA256:` fingerprint from
   `ssh-keyscan -t ed25519 <node-fqdn> | ssh-keygen -lf -`. The fingerprint must
   match before any password is sent.
4. Leave **Wings Exposure Mode** on **Direct Wings** for a clean remote VPS.
   Direct mode binds Wings on the node's public daemon port with TLS, obtains a
   Let's Encrypt certificate for the node FQDN when missing (HTTP-01 standalone
   needs port 80 free), opens that port in the host firewall, updates the node
   to `https`, and verifies panel-to-node reachability.
5. Use **Protected via Danex nginx guard** only when the node VPS already runs
   the Danex stack (nginx, a certificate matching the node FQDN, and
   `pteroprotect-challenge`). Protected mode binds Wings to `127.0.0.1:18080`
   behind that nginx guard; it fails preflight on a plain Pterodactyl node.

After auto-configure, the panel CSP automatically includes each configured
node's HTTP/WebSocket origin, and hostguard discovers panel node FQDNs in
addition to `network.trusted_hosts`. Existing manually configured nodes keep
working; add their hostnames to **Allowed Wings Hosts** only if they must reach
protected panel ports without rate limits.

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
- If `cloudflare_proxy` is yes, the wizard asks `cloudflare_domain_control`
  (do you control the whole domain in Cloudflare). Only when both are yes does
  it ask for `cloudflare_zone_id` and either a scoped `cloudflare_api_token`
  (recommended: Zone:Read + Zone WAF:Edit) or `cloudflare_api_email` +
  `cloudflare_api_key`. It then calls `scripts/cloudflare_edge_setup.py` to
  create or update one narrow custom-rule skip for this panel host's
  `/.well-known/acme-challenge/` and `/api/remote/` paths, skipping WAF managed
  rules and rate limiting only for those paths. If domain control is no, no
  Cloudflare API request is made. If either answer is no, Cloudflare
  credentials are cleared from `config.json`. Secrets are never printed.
  Manual rerun: `python3 scripts/cloudflare_edge_setup.py --config-path
  /pteroprotect/config.json apply` (use `status` to check whether fields are
  present without calling Cloudflare).
- nginx trusts `CF-Connecting-IP` only from the configured Cloudflare ranges, so
  a direct client cannot spoof the header. If the range download fails, setup
  keeps existing CIDRs or falls back to the built-in range list and warns.
- Behind Cloudflare, the panel frontend checks the visitor's public IP with
  ipify every 30 seconds and on page load, so an IP change forces a fresh
  clearance check.
- Cloudflare Turnstile (`waf_turnstile_site_key` / `waf_turnstile_secret`) is
  separate and also optional; the built-in challenge works without it.
- Cloudflare proxy only protects traffic that reaches Cloudflare. The origin
  `79.182.32.209` remains directly reachable unless locked down (firewall allow
  Cloudflare ranges or Tunnel); rotate the origin IP after enabling the proxy.
  The proxy covers HTTP/HTTPS and 8080 WebSockets, while SFTP 2022, control
  portals 18443/18447, and game ports need Cloudflare Spectrum or stay direct.
  Avoid broad Cloudflare `Allow`/`Skip` rules; they bypass WAF and rate limits.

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
