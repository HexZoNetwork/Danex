# Security policy

Danex sits in front of a Pterodactyl panel and the hosts running tenant game
servers, so a defect here is a defect in someone's public attack surface. Please
report problems privately and give the fix a chance to land first.

## Supported versions

| Version | Supported |
| --- | --- |
| `main` (latest commit) | Yes |
| latest tagged v2 release | Yes |
| anything older | No |

Danex targets Pterodactyl 1.15.x. Findings that only reproduce on an End-of-Life
Pterodactyl, nginx, or fail2ban build are out of scope until the target is
upgraded.

## Reporting a vulnerability

Do **not** open a public issue for a vulnerability.

Use GitHub private vulnerability reporting:

<https://github.com/HexZoNetwork/Danex/security/advisories/new>

A useful report contains:

- the component affected: `hexgr`, `challenge_guard`, an nginx/fail2ban override,
  `scripts/install_host_protection.sh`, a systemd unit, or a panel override;
- the commit, tag, or release you tested;
- reproduction steps, and whether they need a pre-existing account, an admin
  session, or only unauthenticated network access;
- impact: bypass, privilege escalation, secret exposure, cross-tenant access,
  denial of service, and whether it survives a restart;
- redacted evidence. Never paste live tokens, database passwords, Telegram bot
  tokens, PTLC keys, or customer data.

## What to expect

- Acknowledgement within 5 business days.
- Triage with a severity assessment, and a fix or mitigation plan for anything
  accepted.
- Credit in the advisory if you want it, silence if you do not.
- Coordinated disclosure: 90 days from the report, or earlier by agreement once
  a fixed release is out. There is no bug bounty.

## Scope

In scope:

- `src/`, `include/` — `hexgr` and shared native modules;
- `src/challenge_guard.cpp` — the challenge and token service;
- `host_overrides/` — nginx, fail2ban, sysctl, and firewall policy;
- `scripts/install_host_protection.sh` and `setup.sh` — installation and
  bootstrap paths;
- `systemd/` — unit hardening and privilege boundaries;
- `panel_overrides/` — Laravel middleware, routes, migrations, and frontend
  source.

Out of scope:

- Pterodactyl Panel and Wings upstream code — report those to
  <https://github.com/pterodactyl/panel/security> and
  <https://github.com/pterodactyl/wings/security>;
- third-party Yarn/PHP dependencies — report upstream, though a note here is
  welcome so the pin can move;
- findings that require an already-compromised root host, a hostile admin, or a
  deliberately misconfigured `config.json` that the secret policy already warns
  about;
- missing hardening headers on a deployment that intentionally disabled them.

## Operator hygiene

- Keep the live `/pteroprotect/config.json` at mode `0600`, owned by root, and
  never in version control.
- Rotate exposed credentials following `docs/SECRET_ROTATION.md`; treat
  `network.waf_challenge_secret`, `network.unblock_portal_token`,
  `network.rce_control_key`, `network.node_auth_key`, the database password, the
  Telegram token, and the PTLC key as live secrets.
- Keep challenge and control-plane endpoints bound to localhost unless a design
  change explicitly moves them.
- Maintain firewall, fail2ban, and rate-limit parity between IPv4 and IPv6.

See `docs/THREAT_MODEL.md` for the full assumption list and
`docs/incident-response.md` for what to do after a suspected compromise.
