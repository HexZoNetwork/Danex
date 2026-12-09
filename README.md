<div align="center">

# Danex v2

**A hardened deployment layer for Pterodactyl 1.15.x.**

Native host guard · HTTP challenge daemon · nginx and fail2ban policy · systemd services · patched panel frontend — delivered as one installable stack.

[![Pterodactyl](https://img.shields.io/badge/Pterodactyl-1.15.x-4f8cff?style=flat-square)](https://pterodactyl.io)
[![Platform](https://img.shields.io/badge/platform-Linux-1f1f23?style=flat-square&logo=linux&logoColor=white)](#requirements)
[![C++](https://img.shields.io/badge/C%2B%2B-17-00599c?style=flat-square&logo=cplusplus&logoColor=white)](#development)
[![Node](https://img.shields.io/badge/node-%E2%89%A522-339933?style=flat-square&logo=nodedotjs&logoColor=white)](#development)
[![License](https://img.shields.io/badge/license-MIT-f2f0ea?style=flat-square)](#credits)

[Install](#install) · [Architecture](#architecture) · [Configuration](#configuration) · [Operations](#operations) · [Security](#security-notes)

</div>

---

## Table of contents

- [Overview](#overview)
- [Protection layers](#protection-layers)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Install](#install)
- [Configuration](#configuration)
- [Operations](#operations)
- [Development](#development)
- [Repository layout](#repository-layout)
- [Security notes](#security-notes)
- [Troubleshooting](#troubleshooting)
- [Credits](#credits)

## Overview

The v2 release is a security and design upgrade: the panel and challenge pages
use a restrained monochrome interface, the Freesir role replaces the old
`name_last` entitlement, and the repository no longer ships lab, bypass, or
test-login tooling.

| | |
| --- | --- |
| **Target** | Pterodactyl 1.15.x panel and Wings |
| **Host guard** | `hexgr` — disk, file, CPU, RAM, network, and Telegram alerts |
| **Challenge service** | `challenge_guard` — proof-of-work, browser proof, clearance cookie |
| **Edge** | nginx, ModSecurity/CRS, rate limits, real-IP policy, fail2ban |
| **Panel** | Laravel middleware plus a React/Blade override bundle |

## Protection layers

Danex protects a Pterodactyl host at three layers.

### Edge and HTTP

- nginx WAF, rate limiting, real-IP handling, and ModSecurity/CRS rules.
- A proof-of-work and browser challenge before suspicious clients reach the
  panel or the server WebSocket endpoints.
- Provider-token gating for cloud source ranges and an unblock portal for
  legitimate users.
- IPv4 and IPv6 parity for firewall, fail2ban, and rate-limit rules.

### Host and game servers

- `hexgr` watches disk, file-flood, CPU, RAM, and network abuse against
  Pterodactyl volumes, maps UUIDs to panel users and servers, logs violations,
  and can suspend a server through the panel database.
- `challenge_guard` is the standalone challenge and token service used by nginx
  `auth_request` flows.
- Runtime abuse, self-heal, resilience, node-agent, terminal-helper, and
  emergency-panel services run under systemd.
- Quarantine and destructive actions require repeated evidence; a single noisy
  signal does not suspend or delete a tenant.

### Panel

- Laravel middleware for session binding, restricted admin scope, client-server
  authorization, node file shielding, avatar upload limits, and security headers.
- A bundled React/Blade override set with the Danex monochrome design system.
- The `Freesir` role: a server-managed account role that grants the one-time
  create-panel entitlement. It is not a surname and cannot be self-assigned
  through the profile API.
- Application and client API transformers expose the role without exposing
  credentials or internal ownership data.

### What changed in v2

- Redesigned the anti-bot challenge page: warm graphite background, ivory text,
  hairline rules, ambient motion, a bottom-anchored human-verification control,
  and a single-column challenge layout. The old purple/cyan palette is gone.
- Added `waf_challenge_theme_*` defaults for the monochrome challenge theme.
- Added the `Freesir` role and migrated legacy `name_last = 'madeinweb'`
  accounts. The surname field is now optional and user-owned.
- Closed the delegated-admin ownership gaps: admin server creation, transfer,
  mount attachment, and client runtime access are scoped to the acting owner.
- Removed test-login, bypass, lab harness, and local benchmark units from the
  shipped tree.
- Purged committed secrets and reduced the Git history size.
- Added **Undo** (append-only action ledger with safe quarantine restore and
  automatic suspension reversal), **Rule Test** (offline replay of recorded
  traffic against two WAF rule sets before promotion), **Action Guard** (reason,
  typed phrase, rate limit, and optional break-glass before destructive actions),
  **Node Check** (Wings fingerprint, version, and identity verifier), and
  **Panel Bridge** (Pterodactyl 1.x/2.x detection and a capability page).
- Added the **Feature Pack**: 64 plan-first operator commands, a shared
  `feature-pack.json` manifest, a panel catalogue, and Freeze support in the
  native guard loops.
- Added a dependency-free panel preview (`npm run dev`).

## Architecture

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

Supporting services: `pteroprotect-control-plane`, `pteroprotect-node-agent`,
`pteroprotect-selfheal`, `pteroprotect-resilience`, `pteroprotect-abuse-guard`,
`pteroprotect-log-watch`, `pteroprotect-unblock-portal`, and
`pteroprotect-terminal`.

## Requirements

| Requirement | Notes |
| --- | --- |
| Pterodactyl 1.15.x | Panel at `/var/www/pterodactyl`. |
| Wings and Docker | Already installed for game servers. |
| Host stack | nginx, PHP-FPM, MariaDB/MySQL, systemd, and a C++ toolchain. |
| Node.js ≥ 22 | Only when rebuilding panel assets or using the preview. |
| Root access | Required for installation and service management. |

The installer does not install Pterodactyl itself. Install the panel first, then
run Danex against it.

## Install

```bash
git clone https://github.com/HexZoNetwork/Danex.git
cd Danex
cp config.example.json config.json
```

Edit `config.json` before installing. At minimum, set the database credentials
and Telegram values (or leave Telegram disabled). The installer runs
`security_startup_policy.py --generate-missing`, which replaces missing or
placeholder control secrets with unique random values:

- `network.waf_challenge_secret`
- `network.rce_control_key`
- `network.node_auth_key`
- `network.emergency_control_token`
- `resilience.replay.hmac_secret`

`network.unblock_portal_token` is exempt from the 24-character minimum. Set it
to any non-empty value you can remember. The portal is public on port `18443`
by default and applies a per-IP request limit plus a bad-token ban, so a short
token is not treated as a startup-policy failure. It also replaces the template
`network.node_id` value (`node-local`) with the short hostname so each node has
a stable, unique identity.

> Do not reuse the panel database password or a panel API key. The challenge
> secret must not be a plain hex string shorter than the startup policy accepts;
> prefix it with mixed-case letters, digits, and a symbol, for example `Aa1!`
> plus a 32-byte random hex value.

Build and install:

```bash
make -j2
sudo make install
```

`make install` runs `setup.sh` with these defaults:

| Setting | Default |
| --- | --- |
| Install prefix | `/pteroprotect` |
| Panel directory | `/var/www/pterodactyl` |
| systemd units | `/etc/systemd/system` |
| nginx config | `/etc/nginx` |

Override them when needed:

```bash
sudo make install PREFIX=/opt/danex PANEL_DIR=/srv/pterodactyl
```

The installer copies binaries and runtime files, applies nginx/fail2ban/sysctl
overrides, writes and enables systemd units, applies panel overrides, runs panel
migrations, and builds frontend assets when Node is available.

## Configuration

`config.json` is read from `/pteroprotect/config.json` by default. Set
`HEXGR_HOME` or `PTEROPROTECT_CONFIG_PATH` to use another location.

| Section | Purpose |
| --- | --- |
| `database` | Panel database connection used for UUID lookup, logging, and suspension. |
| `telegram` | Startup and incident notifications. Empty token disables delivery. |
| `paths.volumes` | Pterodactyl server volume root. |
| `runtime` | State and quarantine directories. |
| `limits` | Disk, file, CPU, and RAM thresholds. |
| `network` | Challenge, WAF, rate limit, provider gate, admin control plane, and theme settings. |

Challenge theme keys:

```json
"waf_challenge_theme_custom_enabled": false,
"waf_challenge_theme_gradient_start": "#08080a",
"waf_challenge_theme_gradient_end": "#111113",
"waf_challenge_theme_accent": "#f2f0ea"
```

Leave custom theming disabled to use the built-in monochrome page. If enabled,
the values are sanitized before they are inserted into the page CSS.

## Operations

```bash
# service status
systemctl status pteroprotect.service pteroprotect-challenge.service

# restart after a config change
sudo systemctl restart pteroprotect.service pteroprotect-challenge.service

# live status snapshot
sudo bash check.sh

# validation without changing the host
bash scripts/validate_all.sh

# include live nginx and fail2ban checks
sudo bash scripts/validate_all.sh --live

# build and validate C++
bash scripts/validate_all.sh --build
```

### Documentation

| Document | Use it for |
| --- | --- |
| [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md) | Assets, trust boundaries, and attacker model. |
| [`docs/SECRET_POLICY.md`](docs/SECRET_POLICY.md) | Secret handling and startup requirements. |
| [`docs/SECRET_ROTATION.md`](docs/SECRET_ROTATION.md) | Rotation procedure. |
| [`docs/incident-response.md`](docs/incident-response.md) | Containment and recovery. |
| [`docs/resilience-operations.md`](docs/resilience-operations.md) | Overload and resilience controls. |
| [`docs/waf-architecture.md`](docs/waf-architecture.md) | WAF, challenge, and rate-limit wiring. |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Build, review, and contribution rules. |
| [`SECURITY.md`](SECURITY.md) | Vulnerability reporting. |

## Development

Native build:

```bash
make -j2
make clean
```

Python regression tests are plain scripts:

```bash
for f in tests/test_*.py; do python3 "$f"; done
python3 tests/test_challenge_guard_session.py
```

Panel override build:

```bash
cd panel_overrides
corepack yarn install --frozen-lockfile
corepack yarn build:production
corepack yarn tsc
corepack yarn lint
corepack yarn test
```

Dependency-free panel preview, without installing Pterodactyl:

```bash
npm run dev
# http://127.0.0.1:5177
```

The preview lives in `panel_overrides/dev/` and is excluded from deployment. It
mirrors the production tokens and motion so layout changes can be reviewed
before a full panel build.

## Repository layout

```text
src/, include/          C++ guard and challenge daemons
scripts/                installers, sidecars, validators, host tooling
systemd/                service units
host_overrides/         nginx, fail2ban, sysctl, ModSecurity overlays
panel_overrides/        Laravel + React/Blade panel bundle
panel_overrides/dev/    design preview (not deployed)
tests/                  Python regression tests and fake fixtures
patches/                upstream panel patches applied by setup
docs/                   threat model, secrets, and operations runbooks
```

## Security notes

- `config.json` contains live secrets. Keep it out of Git and restrict it to
  root. Never paste tokens, database passwords, or panel API keys into issues.
- The control-plane, emergency-panel, and unblock endpoints bind to localhost by
  default. Do not expose them without a reviewed network design.
- Trusted proxy and real-IP behavior requires explicit CIDRs. Do not accept
  `X-Forwarded-For` from the public internet.
- Suspension, quarantine, delete, and firewall-block actions are intentionally
  conservative. Tune thresholds with evidence, not guesses.
- The challenge page is a bot filter, not a substitute for authentication,
  patching, or least privilege.
- Report vulnerabilities privately as described in [`SECURITY.md`](SECURITY.md).

## Troubleshooting

- **Challenge page loads but never clears** — check that nginx forwards
  `/__pteroprotect/challenge/` to `challenge_guard`, that the challenge secret
  matches, and that the client clock is correct for the proof-of-work TTL.
- **Telegram messages do not arrive** — verify the bot is a member of the target
  chat/channel, the chat ID is correct, and the bot has permission to post.
- **Panel shows stale assets** — rebuild with `yarn build:production`, clear the
  panel cache, and confirm `public/assets/manifest.json` was regenerated.
- **Node certificate errors** — issue a certificate for the node domain with
  certbot and make sure Wings trusts it.
- **Ports unreachable** — confirm the required panel and node ports are open in
  both IPv4 and IPv6 firewall rules.

## Credits

Danex is built on Pterodactyl Panel and Wings. Pterodactyl is licensed under the
MIT license; see the upstream project for its notices. Danex-specific code and
documentation are provided for the operator's own deployment.
