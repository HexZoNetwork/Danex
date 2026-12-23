# Development

## Native build

```sh
make -j2
make clean
```

## Regression tests

Python regression tests are plain scripts:

```sh
for f in tests/test_*.py; do python3 "$f"; done
python3 tests/test_challenge_guard_session.py
```

## Panel override build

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
