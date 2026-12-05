# Contributing to Danex

Danex is a hardened deployment stack for Pterodactyl 1.15.x. A change here can
affect a live panel, the host firewall, tenant containers, and the game servers
running inside them. Contributions are reviewed with production risk in mind,
not only with "does it compile".

## Read first

- `docs/THREAT_MODEL.md` — what the stack assumes and defends against.
- `docs/REVIEW_CHECKLIST.md` — the review gates a security-sensitive change has
  to pass.
- `docs/SECRET_POLICY.md` and `docs/SECRET_ROTATION.md` — which values are live
  secrets and where they may never appear.
- `CLAUDE.md` — repository layout, build targets, and the security boundaries
  the design depends on.

## Ground rules

- Never commit secrets, live `/pteroprotect/config.json`, customer data,
  production logs, or real panel sessions. Test fixtures belong under
  `tests/security/` and must be fake and local.
- Do not hand-edit `panel_overrides/public/assets/`. Edit the source under
  `panel_overrides/resources/`, rebuild, and keep `manifest.json` consistent.
- Do not widen a bypass to make a test pass. If a bypass is genuinely required,
  inventory the affected routes and document why the scope is narrow.
- Keep IPv4 and IPv6 behaviour identical for firewall, fail2ban, rate-limit, and
  host-protection changes.
- Destructive actions (suspend, kill, quarantine, delete, reboot, firewall block)
  must not be reachable from a single noisy signal.

## Build

```bash
make                         # builds ./hexgr and ./challenge_guard
make -j2                     # low-parallelism build on small hosts
corepack yarn install --frozen-lockfile   # inside panel_overrides/
corepack yarn build          # panel frontend assets
```

Node `>=22` is required by `panel_overrides/package.json`.

## Validate before opening a pull request

```bash
bash scripts/validate_all.sh                 # static, non-destructive
bash scripts/validate_all.sh --build         # includes the C++ build
for f in tests/test_*.py; do python3 "$f"; done
python3 scripts/security_secret_scan.py --self-test
bash -n scripts/install_host_protection.sh
systemd-analyze verify systemd/*.service
corepack yarn lint && corepack yarn tsc      # inside panel_overrides/
```

`scripts/validate_all.sh --live` also checks host-local nginx and fail2ban
configuration. Run the `--live` variant only on a host you own; it reads live
configuration and must not be pointed at someone else's deployment.

## Security-sensitive changes

For anything touching the WAF, challenge service, firewall, panel middleware, or
authentication flow, include in the pull request body:

1. Changed files and the trust boundary they sit on.
2. The validation commands you actually ran, with their result.
3. Security impact: what is newly allowed or newly blocked.
4. False-positive impact: which legitimate clients could now be challenged,
   rate-limited, or suspended.
5. Rollback path.
6. Residual risk.

## Pull requests

- One concern per pull request. Do not mix a refactor with a security fix.
- Use the pull request template; an incomplete evidence section is a review
  blocker, not a nit.
- Commit messages follow the existing history: `fix(security): …`,
  `feat(portal): …`, `fix(panel): …`.
- Include a regression test under `tests/test_*.py` for behaviour fixes. Tests
  are plain scripts run with `python3`, not pytest.

## Conduct

Participation is covered by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
