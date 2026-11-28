# Danex Feature Pack

The feature pack turns the 64 backlog ideas into one small, plan-first command surface: `scripts/danex_features.py`. It is deliberately not a second daemon. Each command is a working first slice that an operator can run from a shell, a runbook, or a cron job, and each one writes its state under `--state-dir` (default `/var/lib/danex/features`).

## Why this shape

- **Plan first.** Commands that change files, records, or services do nothing unless `--apply` is passed. The default is a plan with a `dry_run` marker.
- **Reads stay reads.** Status, list, and score commands use read-only state and never create an empty database; first-use signing keys are initialized only when `--apply` is present.
- **One state directory.** Baselines, approvals, keys, and audit rows stay in one place so backup and retention are obvious.
- **Small slices.** Every command answers one operator question. None of them silently starts a daemon, edits the panel, or opens a public port.
- **Machine readable.** `--json` returns a stable object with `ok`, `feature`, `message`, and command-specific fields.
- **Brainstormed per command.** Each category module starts with a short design note: problem, design, failure mode, and test. That note is the design record for the feature.

## Command index

### Recovery

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `freeze` | Freeze | `cli+guard` | Pause automated enforcement with a reason and expiry. |
| `snapshot` | Snapshot | `cli` | Take a server or directory snapshot with a verifiable manifest. |
| `canary` | Canary | `cli` | Apply a bundle to one target, run checks, then keep or roll back. |
| `rollback` | Rollback | `cli` | Restore a previous file or directory bundle. |
| `timeline` | Timeline | `cli` | Merge event JSONL into one ordered SQLite timeline. |
| `evidence-pack` | Evidence Pack | `cli` | Build a redacted evidence zip with per-file hashes. |
| `runbook` | Runbook | `cli` | Run a JSON runbook with dry-run and stop-on-failure. |
| `drill` | Drill | `cli` | Run a small scenario and record pass or fail evidence. |

### Identity

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `passkey` | Passkey | `cli` | Issue and verify a signed key challenge. |
| `session-guard` | Session Guard | `cli` | Bind a session to an IP and user-agent fingerprint. |
| `access-review` | Access Review | `cli` | Report admins, keys, roles, and stale access. |
| `two-person-rule` | Two-Person Rule | `cli` | Require two distinct approvals for an action. |
| `impersonation-guard` | Impersonation Guard | `cli` | Issue and verify time-limited impersonation grants. |
| `support-pin` | Support PIN | `cli` | Issue and verify a short-lived support PIN. |
| `api-keys` | API Keys | `cli` | Issue and verify scoped, expiring API keys. |
| `break-glass-audit` | Break-glass Audit | `cli` | Record a transcript hash in a verifiable audit chain. |

### Abuse

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `proof` | Proof | `cli` | Issue and verify a hashcash-style proof of work. |
| `reputation` | Reputation | `cli` | Score IPs and ASNs with time decay. |
| `honeypot` | Honeypot | `cli` | Render decoy paths and scan logs for hits. |
| `tarpit` | Tarpit | `cli` | Render a fail2ban action that delays repeat offenders. |
| `allowlist` | Allowlist | `cli` | Issue signed, expiring allowlist entries. |
| `bot-pass` | Bot Pass | `cli` | Verify declared crawlers with forward-confirmed reverse DNS. |
| `rate-simulator` | Rate Simulator | `cli` | Replay request timestamps through a token bucket. |
| `waf-score` | WAF Score | `cli` | Report WAF rule coverage per route and method. |

### Node

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `node-drain` | Node Drain | `cli+network` | Plan and record a safe node drain. |
| `node-health` | Node Health | `cli+network` | Score Wings heartbeat, disk, version, and certificate. |
| `node-drift` | Node Drift | `cli+network` | Compare expected and actual node fingerprints. |
| `port-guard` | Port Guard | `cli` | Baseline listening ports and flag new ones. |
| `file-integrity` | File Integrity | `cli` | Baseline critical file hashes and flag changes. |
| `cert-guard` | Cert Guard | `cli+network` | Check certificate expiry, SANs, and issuer drift. |
| `egress-guard` | Egress Guard | `cli` | Find outbound top talkers and abuse spikes. |
| `container-escape-watch` | Container Escape Watch | `cli` | Flag privileged containers and host escapes. |

### Data

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `backup-verify` | Backup Verify | `cli` | Verify an archive checksum and test extraction. |
| `backup-vault` | Backup Vault | `cli` | Create an encrypted archive with a manifest. |
| `disk-forecast` | Disk Forecast | `cli` | Forecast volume exhaustion from size samples. |
| `retention` | Retention | `cli` | Apply age and count retention with a dry-run. |
| `audit-export` | Audit Export | `cli+network` | Ship JSONL audit events with a cursor. |
| `data-map` | Data Map | `cli` | Scan SQL schema for likely personal data. |
| `consent-log` | Consent Log | `cli` | Record and verify consent versions in a hash chain. |
| `restore-test` | Restore Test | `cli` | Extract a backup to a scratch path and verify it. |

### Panel

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `tenant-portal` | Tenant Portal | `cli+panel` | Render a tenant usage and appeals page. |
| `plan-builder` | Plan Builder | `cli+panel` | Validate and normalize a server plan. |
| `trial-keys` | Trial Keys | `cli+panel` | Issue and verify expiring trial entitlements. |
| `server-transfer` | Server Transfer | `cli+panel` | Plan and record an ownership transfer. |
| `ownership-dispute` | Ownership Dispute | `cli+panel` | Track ownership evidence and a decision. |
| `subuser-guard` | Subuser Guard | `cli+panel` | Flag risky subuser permission combinations. |
| `status-page` | Status Page | `cli+panel` | Render panel, node, and challenge health. |
| `extension-pack` | Extension Pack | `cli+panel` | Validate and package a Pterodactyl 2.x extension. |

### Ops

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `alert-router` | Alert Router | `cli` | Deduplicate, group, and silence alerts. |
| `quiet-hours` | Quiet Hours | `cli` | Suppress non-critical alerts in a time window. |
| `panel-health` | Panel Health | `cli+network` | Check panel, queue, database, and storage health. |
| `queue-guard` | Queue Guard | `cli` | Find failed or stuck queue jobs. |
| `scheduler-guard` | Scheduler Guard | `cli` | Check a scheduler heartbeat for missed runs. |
| `db-guard` | DB Guard | `cli` | Find slow queries and lock waits in a slow log. |
| `redis-guard` | Redis Guard | `cli` | Check Redis memory, eviction, and latency. |
| `nginx-guard` | Nginx Guard | `cli` | Check nginx stub status for saturation. |

### Supply

| Command | Name | Mode | What it does |
| --- | --- | --- | --- |
| `sbom` | SBOM | `cli` | Generate a CycloneDX software bill of materials. |
| `signed-release` | Signed Release | `cli` | Sign and verify release artifacts. |
| `dependency-watch` | Dependency Watch | `cli` | Match lockfile packages against advisories. |
| `secret-scan-ci` | Secret Scan CI | `cli` | Run a CI-friendly secret and entropy scan. |
| `config-diff` | Config Diff | `cli` | Show a deep diff between two JSON configs. |
| `policy-lint` | Policy Lint | `cli` | Lint nginx, fail2ban, systemd, and Danex config. |
| `docker-cleanup` | Docker Cleanup | `cli` | Plan or run a guarded Docker prune. |
| `image-guard` | Image Guard | `cli` | Check image digests and privileged labels. |

## Design record by category

### Recovery

**Problem.** An operator needs to pause enforcement, capture state, try a change, and get back without improvising under pressure.

**Design.** Freeze is a marker file read by the C++ guard loops. Snapshot is a tar plus a SHA-256 manifest. Canary copies a candidate, runs explicit checks, and restores the previous copy on failure. Rollback moves the old target aside before copying. Timeline is SQLite. Evidence Pack redacts text and hashes every member. Runbook and Drill only execute commands when `--apply` is present.

**Failure mode.** A malformed freeze marker is ignored rather than freezing forever; a failed canary restores the previous copy; a missing source aborts before touching the target.

**Test.** `tests/test_feature_pack_recovery.py` exercises every command, including plan-only paths, redaction, and a failing check.

### Identity

**Problem.** Shared admin accounts, stale keys, and emergency access are hard to reason about after the fact.

**Design.** Challenges, HMAC fingerprints, hashed PINs, hashed API keys, SQLite approvals, and a hash-chained break-glass log. Nothing stores a plaintext secret.

**Failure mode.** Expired grants fail closed; a second approval from the same actor does not count; a broken chain reports the first bad row.

**Test.** The identity test covers issue/verify, expiry, duplicate approval, and chain verification.

### Abuse

**Problem.** WAF rules and anti-bot controls are easy to add and hard to tune without evidence.

**Design.** Proof is hashcash; reputation is time-decayed SQLite events; honeypot and tarpit render nginx/fail2ban snippets; allowlist entries are HMAC-signed; bot-pass uses forward-confirmed reverse DNS with an offline mapping for tests; rate-simulator replays timestamps through a token bucket; WAF Score reports coverage per route and method.

**Failure mode.** A bad proof fails verification; an unsigned allowlist entry is rejected; a DNS mismatch is not a pass.

**Test.** The abuse test uses fixed nonces, local mappings, and JSONL fixtures only.

### Node

**Problem.** A node can drift, fill up, or expose a port without the panel noticing.

**Design.** Drain plans list blocking servers before recording state; health turns heartbeat, disk, CPU, version, and certificate fields into a verdict; drift compares a canonical fingerprint; port and file baselines live in state; cert checks use a PEM or a localhost TLS stub; egress reports top talkers; container watch flags privileged and host-mounted containers.

**Failure mode.** A missing baseline creates one instead of inventing drift; a failed check is reported, not hidden; live network paths are opt-in via `--target`.

**Test.** The node test uses local fixtures and a localhost stub.

### Data

**Problem.** Backups are only useful if someone verifies them, and retention is only safe if the plan is visible first.

**Design.** Verify reads the archive and optional manifest; Vault encrypts with a passphrase from the environment; Forecast fits a simple trend; Retention is dry-run by default; Audit Export keeps a cursor; Data Map flags likely PII columns; Consent Log is a hash chain; Restore Test extracts to a temp directory.

**Failure mode.** A checksum mismatch fails before extraction; a missing passphrase fails without printing it; retention never deletes in plan mode.

**Test.** The data test builds tar.gz fixtures and checks both success and failure paths.

### Panel

**Problem.** Tenant, plan, transfer, and subuser decisions are scattered across panel screens and ad-hoc notes.

**Design.** Tenant Portal and Status Page render self-contained HTML with escaped values; Plan Builder normalizes limits; Trial Keys are expiring HMAC keys; Server Transfer requires two approvals; Ownership Dispute is SQLite; Subuser Guard flags dangerous permission combinations; Extension Pack validates a Pterodactyl 2.x manifest and zips it.

**Failure mode.** Unescaped HTML is never trusted; a transfer without two approvals stays a plan; an invalid extension manifest fails before packaging.

**Test.** The panel test renders pages with hostile strings and exercises the approval and packaging paths.

### Ops

**Problem.** Alert noise and shallow health checks hide the one signal that matters.

**Design.** Alert Router dedupes and groups; Quiet Hours suppresses only non-critical alerts; Panel Health performs short HTTP checks; Queue, Scheduler, DB, Redis, and Nginx guards parse the native text formats and return a verdict.

**Failure mode.** A malformed input returns a clear failure instead of a false healthy; a quiet-hours window does not suppress critical alerts.

**Test.** The ops test uses localhost stubs and fixed text fixtures.

### Supply

**Problem.** Releases and images need evidence, not a checklist that lives in someone's head.

**Design.** SBOM emits CycloneDX JSON; Signed Release uses OpenSSL; Dependency Watch matches lockfile packages to advisories; Secret Scan CI returns a non-zero result on findings; Config Diff is a deep JSON diff; Policy Lint checks unsafe patterns; Docker Cleanup is plan-only unless explicitly confirmed; Image Guard checks digests and allowlists.

**Failure mode.** A missing key fails signing; a finding makes the CI command fail; Docker Cleanup refuses to run without the exact confirmation value.

**Test.** The supply test uses temporary keys and lockfile fixtures; it never prunes a real Docker host.

## Running it

```
python3 scripts/danex_features.py list
python3 scripts/danex_features.py freeze --action status
python3 scripts/danex_features.py freeze --action on --expires 30m --value maintenance --apply
python3 scripts/danex_features.py snapshot --input /var/lib/pterodactyl/volumes/<uuid> --output /var/backups/danex/<uuid>.tar.gz
python3 scripts/danex_features.py evidence-pack --input /var/log/danex --output /tmp/evidence.zip
python3 scripts/danex_features.py waf-score --input routes.json --json
```

The panel exposes the same manifest at **Admin → Protect → Feature Pack**. The manifest lives at `feature-pack.json` and is copied to `panel_overrides/feature-pack.json` so a panel deployment can read it without the repository checkout.

## Adding a command

1. Add the id, plain name, category, description, and mode to `scripts/feature_pack/registry.py`.
2. Implement the function in the category module and add it to `COMMANDS`.
3. Write the design note in the module docstring and a test that exercises both the plan and apply paths.
4. Regenerate `feature-pack.json` with `python3 scripts/danex_features.py manifest > feature-pack.json`, copy it to `panel_overrides/feature-pack.json`, then run `python3 tests/test_feature_pack_static.py` and the full `scripts/validate_all.sh`.

## Boundaries

These commands are operator tools for Danex-managed hosts. They do not scan or change third-party systems, and the network-aware commands require an explicit `--target` or `--input` supplied by the operator.

