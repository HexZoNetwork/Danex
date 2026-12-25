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
<a href="#getting-started"><strong>Get started »</strong></a>
&nbsp;·&nbsp;
<a href="https://github.com/HexZoNetwork/Danex/issues/new">Report bug</a>
&nbsp;·&nbsp;
<a href="https://github.com/HexZoNetwork/Danex/issues/new">Request feature</a>
</p>

</div>

---

## About the project

Danex protects a Pterodactyl host at three layers: HTTP edge policy, the host
and game servers, and the panel itself. The v2 release is a security and design
upgrade: the panel and challenge pages use a restrained monochrome interface,
the `Freesir` role replaces the old `name_last` entitlement, and the repository
no longer ships lab, bypass, or test-login tooling.

| Component | Role |
| :-- | :-- |
| **Target** | Pterodactyl 1.15.x panel and Wings |
| **Host guard** | `hexgr` — disk, file, CPU, RAM, network, and Telegram alerts |
| **Challenge service** | `challenge_guard` — proof-of-work, browser proof, clearance cookie |
| **Edge** | nginx, ModSecurity/CRS, rate limits, real-IP policy, fail2ban |
| **Panel** | Laravel middleware plus a React/Blade override bundle |

Protection is layered across nginx/fail2ban/WAF and real-IP policy, native
`hexgr`/`challenge_guard` services plus systemd runtime guards, and Laravel
authorization/middleware with the Danex panel theme. The `Freesir` role carries
the `free_panel.receive` permission and cannot be self-assigned. Detailed
topology and controls are in [docs/architecture.md](docs/architecture.md).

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

## Getting started

Danex runs against an existing Pterodactyl installation. It does not install
Pterodactyl itself — install the panel first, then run Danex against it.

### Quick start

```sh
git clone https://github.com/HexZoNetwork/Danex.git
cd Danex
make -j2
sudo bash setup.sh --config
```

`setup.sh --config` asks for the panel URL, external keys, database credentials
when needed, and every internal/shared secret. Press Enter to keep an existing
secret or auto-generate a strong value. Use `--h` or `field=--h` at any prompt
for help, or `--config-only` to write configuration without installing.

### Prerequisites

| Requirement | Notes |
| :-- | :-- |
| Pterodactyl 1.15.x | Panel at `/var/www/pterodactyl`. |
| Wings and Docker | Already installed for game servers. |
| Host stack | nginx, PHP-FPM, MariaDB/MySQL, systemd, and a C++ toolchain. |
| Node.js ≥ 22 | Only when rebuilding panel assets or using the preview. |
| Root access | Required for installation and service management. |

Full installation steps, wizard details, secret generation, and deployment
defaults are in [docs/installation.md](docs/installation.md).

### Cloudflare proxy (optional)

Cloudflare is optional. Danex runs directly against the origin without it.
Choose `cloudflare_proxy` = `no` for a direct-origin install; `auto` detects
and configures Cloudflare each run, while `yes` forces it. When Cloudflare's
proxy is enabled, nginx trusts `CF-Connecting-IP` only from configured
Cloudflare ranges and the panel refreshes the visitor IP with ipify every 30
seconds. Cloudflare Turnstile is separate and also optional.

The wizard first asks whether the panel is proxied by Cloudflare and, only when
that is yes, asks whether you control the whole domain in Cloudflare. If both
answers are yes it asks for a Zone ID plus a scoped API token (or account email
and Global API Key), stores them in `config.json`, and applies one narrow
Cloudflare skip rule for this panel host's `/.well-known/acme-challenge/` and
`/api/remote/` paths. If either answer is no, no Cloudflare API call is made;
real-IP trust alone is configured when only proxy mode is yes. Credentials are
never printed. Cloudflare proxy does not hide the origin by itself: restrict
direct origin access and note that SFTP 2022, control portals 18443/18447, and
game ports need Spectrum or stay direct. Re-run edge setup with
`python3 scripts/cloudflare_edge_setup.py --config-path /pteroprotect/config.json apply`.

Local firewall bans (`fail2ban` / `iptables` / `ipset`) cannot block a visitor
behind Cloudflare because the TCP source is a Cloudflare edge IP. Danex also
enforces an L7 site blacklist in nginx keyed on the real visitor IP, returning
an empty `470` response for banned IPv4 `/32` and IPv6 `/64` entries; see
[docs/installation.md](docs/installation.md) for configuration and management
details.

## Configuration

`config.json` is read from `/pteroprotect/config.json` by default. Set
`HEXGR_HOME` or `PTEROPROTECT_CONFIG_PATH` to use another location. It holds
`database`, `telegram`, `paths.volumes`, `runtime`, `limits`, and `network`
settings (challenge, WAF, rate limits, provider gate, control plane, and theme).
See [docs/configuration.md](docs/configuration.md) for keys and challenge theme
options.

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

## Development

```sh
make -j2                    # build native daemons
make clean
for f in tests/test_*.py; do python3 "$f"; done
cd panel_overrides && corepack yarn build:production
npm run dev                 # preview at http://127.0.0.1:5177
```

See [docs/development.md](docs/development.md) for tests, panel override build
steps, and the repository layout. Recent changes are tracked in
[changelog.md](changelog.md).

## Documentation

| Document | Use it for |
| :-- | :-- |
| [docs/installation.md](docs/installation.md) | Install, wizard, secrets, Cloudflare, control-plane ports. |
| [docs/configuration.md](docs/configuration.md) | Config sections, paths, and theme keys. |
| [docs/architecture.md](docs/architecture.md) | Services, request flow, and protection layers. |
| [docs/development.md](docs/development.md) | Build, panel assets, preview, and layout. |
| [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) | Assets, trust boundaries, and attacker model. |
| [docs/SECRET_POLICY.md](docs/SECRET_POLICY.md) | Secret handling and startup requirements. |
| [docs/SECRET_ROTATION.md](docs/SECRET_ROTATION.md) | Rotation procedure. |
| [docs/incident-response.md](docs/incident-response.md) | Containment and recovery. |
| [docs/resilience-operations.md](docs/resilience-operations.md) | Overload and resilience controls. |
| [docs/waf-architecture.md](docs/waf-architecture.md) | WAF, challenge, and rate-limit wiring. |
| [changelog.md](changelog.md) | Roadmap and recent changes. |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Build, review, and contribution rules. |
| [SECURITY.md](SECURITY.md) | Vulnerability reporting. |

## Contributing

Contributions are welcome. Fork the repository, create a feature branch, commit
your changes, and open a pull request. Read [CONTRIBUTING.md](CONTRIBUTING.md)
for the build, review, and security boundaries this project expects, and
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for community expectations.

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for more information.

## Contact

Project link: [https://github.com/HexZoNetwork/Danex](https://github.com/HexZoNetwork/Danex)

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## Acknowledgments

- [Pterodactyl Panel and Wings](https://pterodactyl.io)
- [Img Shields](https://shields.io)
- [Best-README-Template](https://github.com/othneildrew/Best-README-Template)
- [Choose an Open Source License](https://choosealicense.com)

<p align="right">(<a href="#readme-top">back to top</a>)</p>
