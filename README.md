<a id="readme-top"></a>

<div align="center">

<img src="asset/png/danex-badge-256.png" width="104" alt="Danex logo">

<h1>DANEX</h1>

<p><strong>Free Security Hardened and Theme</strong></p>

<p>
Native host guard&nbsp;·&nbsp;HTTP challenge daemon&nbsp;·&nbsp;nginx &amp; fail2ban policy&nbsp;·&nbsp;systemd services&nbsp;·&nbsp;patched panel frontend
</p>

<p>
<a href="https://github.com/HexZoNetwork/Danex/stargazers"><img src="https://img.shields.io/github/stars/HexZoNetwork/Danex?style=for-the-badge&labelColor=0a0908&color=1e1c18&logo=github&logoColor=f2eee6" alt="Stargazers"></a>
<a href="https://github.com/HexZoNetwork/Danex/network/members"><img src="https://img.shields.io/github/forks/HexZoNetwork/Danex?style=for-the-badge&labelColor=0a0908&color=1e1c18&logo=github&logoColor=f2eee6" alt="Forks"></a>
<a href="https://github.com/HexZoNetwork/Danex/issues"><img src="https://img.shields.io/github/issues/HexZoNetwork/Danex?style=for-the-badge&labelColor=0a0908&color=1e1c18&logo=github&logoColor=f2eee6" alt="Issues"></a>
<a href="https://github.com/HexZoNetwork/Danex/blob/main/LICENSE"><img src="https://img.shields.io/github/license/HexZoNetwork/Danex?style=for-the-badge&labelColor=0a0908&color=1e1c18&logo=opensourceinitiative&logoColor=f2eee6" alt="License"></a>
</p>

<p>
<a href="#about-the-project"><strong>Explore the docs »</strong></a>
&nbsp;·&nbsp;
<a href="https://github.com/HexZoNetwork/Danex/issues/new">Report bug</a>
&nbsp;·&nbsp;
<a href="https://github.com/HexZoNetwork/Danex/issues/new">Request feature</a>
</p>

</div>

---

<details>
  <summary><strong>Table of contents</strong></summary>

  <ol>
    <li>
      <a href="#about-the-project">About the project</a>
      <ul>
        <li><a href="#protection-layers">Protection layers</a></li>
        <li><a href="#built-with">Built with</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting started</a>
      <ul>
        <li><a href="#quick-start">Quick start</a></li>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#configuration">Configuration</a></li>
    <li>
      <a href="#usage">Usage</a>
      <ul>
        <li><a href="#architecture">Architecture</a></li>
        <li><a href="#documentation">Documentation</a></li>
      </ul>
    </li>
    <li>
      <a href="#development">Development</a>
      <ul>
        <li><a href="#repository-layout">Repository layout</a></li>
      </ul>
    </li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>

</details>

## About the project

Danex protects a Pterodactyl host at three layers: HTTP edge policy, the host
and game servers, and the panel itself. The v2 release is a security and design
upgrade: the panel and challenge pages use a restrained monochrome interface,
the `Freesir` role replaces the old `name_last` entitlement, and the repository
no longer ships lab, bypass, or test-login tooling.

### At a glance

| Component | Role |
| :-- | :-- |
| **Target** | Pterodactyl 1.15.x panel and Wings |
| **Host guard** | `hexgr` — disk, file, CPU, RAM, network, and Telegram alerts |
| **Challenge service** | `challenge_guard` — proof-of-work, browser proof, clearance cookie |
| **Edge** | nginx, ModSecurity/CRS, rate limits, real-IP policy, fail2ban |
| **Panel** | Laravel middleware plus a React/Blade override bundle |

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

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Built with

<p>
<img src="https://img.shields.io/badge/Pterodactyl-1e1c18?style=flat-square&labelColor=0a0908&logo=pterodactyl&logoColor=f2eee6" alt="Pterodactyl">
<img src="https://img.shields.io/badge/C%2B%2B_17-1e1c18?style=flat-square&labelColor=0a0908&logo=cplusplus&logoColor=f2eee6" alt="C++17">
<img src="https://img.shields.io/badge/Laravel-1e1c18?style=flat-square&labelColor=0a0908&logo=laravel&logoColor=f2eee6" alt="Laravel">
<img src="https://img.shields.io/badge/React-1e1c18?style=flat-square&labelColor=0a0908&logo=react&logoColor=f2eee6" alt="React">
<img src="https://img.shields.io/badge/nginx-1e1c18?style=flat-square&labelColor=0a0908&logo=nginx&logoColor=f2eee6" alt="nginx">
<img src="https://img.shields.io/badge/MariaDB-1e1c18?style=flat-square&labelColor=0a0908&logo=mariadb&logoColor=f2eee6" alt="MariaDB">
<img src="https://img.shields.io/badge/systemd-1e1c18?style=flat-square&labelColor=0a0908&logo=systemd&logoColor=f2eee6" alt="systemd">
</p>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Getting started

Danex runs against an existing Pterodactyl installation. It does not install
Pterodactyl itself — install the panel first, then run Danex against it.

### Quick start

```sh
git clone https://github.com/HexZoNetwork/Danex.git
cd Danex
cp config.example.json config.json   # set database + Telegram (or disable)
make -j2
sudo make install
```

### Prerequisites

| Requirement | Notes |
| :-- | :-- |
| Pterodactyl 1.15.x | Panel at `/var/www/pterodactyl`. |
| Wings and Docker | Already installed for game servers. |
| Host stack | nginx, PHP-FPM, MariaDB/MySQL, systemd, and a C++ toolchain. |
| Node.js ≥ 22 | Only when rebuilding panel assets or using the preview. |
| Root access | Required for installation and service management. |

### Installation

**1. Clone the repository**

```sh
git clone https://github.com/HexZoNetwork/Danex.git
cd Danex
cp config.example.json config.json
```

**2. Edit `config.json` before installing.** At minimum, set the database
credentials and Telegram values (or leave Telegram disabled).

The installer runs `security_startup_policy.py --generate-missing`, which
replaces missing or placeholder control secrets with unique random values:

- `network.waf_challenge_secret`
- `network.rce_control_key`
- `network.node_auth_key`
- `network.emergency_control_token`
- `resilience.replay.hmac_secret`

`network.unblock_portal_token` is exempt from the 24-character minimum. Set
it to any non-empty value you can remember. The portal is public on port
`18443` by default and applies a per-IP request limit plus a bad-token ban,
so a short token is not treated as a startup-policy failure. It also
replaces the template `network.node_id` value (`node-local`) with the short
hostname so each node has a stable, unique identity.

> [!WARNING]
> Do not reuse the panel database password or a panel API key. The challenge
> secret must not be a plain hex string shorter than the startup policy
> accepts; prefix it with mixed-case letters, digits, and a symbol, for
> example `Aa1!` plus a 32-byte random hex value.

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

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Configuration

`config.json` is read from `/pteroprotect/config.json` by default. Set
`HEXGR_HOME` or `PTEROPROTECT_CONFIG_PATH` to use another location.

| Section | Purpose |
| :-- | :-- |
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

> [!TIP]
> Leave custom theming disabled to use the built-in monochrome page. If enabled,
> the values are sanitized before they are inserted into the page CSS.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Usage

```sh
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

### Architecture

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

### Documentation

| Document | Use it for |
| :-- | :-- |
| [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md) | Assets, trust boundaries, and attacker model. |
| [`docs/SECRET_POLICY.md`](docs/SECRET_POLICY.md) | Secret handling and startup requirements. |
| [`docs/SECRET_ROTATION.md`](docs/SECRET_ROTATION.md) | Rotation procedure. |
| [`docs/incident-response.md`](docs/incident-response.md) | Containment and recovery. |
| [`docs/resilience-operations.md`](docs/resilience-operations.md) | Overload and resilience controls. |
| [`docs/waf-architecture.md`](docs/waf-architecture.md) | WAF, challenge, and rate-limit wiring. |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Build, review, and contribution rules. |
| [`SECURITY.md`](SECURITY.md) | Vulnerability reporting. |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Development

Native build:

```sh
make -j2
make clean
```

Python regression tests are plain scripts:

```sh
for f in tests/test_*.py; do python3 "$f"; done
python3 tests/test_challenge_guard_session.py
```

Panel override build:

```sh
cd panel_overrides
corepack yarn install --frozen-lockfile
corepack yarn build:production
corepack yarn tsc
corepack yarn lint
corepack yarn test
```

Dependency-free panel preview, without installing Pterodactyl:

```sh
npm run dev
# http://127.0.0.1:5177
```

> [!NOTE]
> The preview lives in `panel_overrides/dev/` and is excluded from deployment.
> It mirrors the production tokens and motion so layout changes can be reviewed
> before a full panel build.

### Repository layout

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

<p align="right">(<a href="#readme-top">back to top</a>)</p>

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

See the [open issues](https://github.com/HexZoNetwork/Danex/issues) for a full
list of proposed features and known issues.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Contributing

Contributions are what make the open source community an amazing place to
learn, inspire, and create. Any contributions you make are **greatly
appreciated**.

If you have a suggestion that would make this better, please fork the repo and
create a pull request. You can also open an issue with the tag "enhancement".

1. Fork the project
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a pull request

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for the build, review, and security
boundaries this project expects, and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)
for community expectations.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for more
information.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Contact

Project link: [https://github.com/HexZoNetwork/Danex](https://github.com/HexZoNetwork/Danex)

Report vulnerabilities privately as described in [`SECURITY.md`](SECURITY.md).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Acknowledgments

- [Pterodactyl Panel and Wings](https://pterodactyl.io)
- [Img Shields](https://shields.io)
- [Best-README-Template](https://github.com/othneildrew/Best-README-Template)
- [Choose an Open Source License](https://choosealicense.com)

<p align="right">(<a href="#readme-top">back to top</a>)</p>
