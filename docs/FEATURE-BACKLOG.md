# Danex Feature Backlog

Generated 2026-11-28. This is a raw backlog, not a roadmap commitment. Each
idea names a concrete artifact and a first step that fits in one session.

The first five are the strongest next builds. The rest are grouped by operator
job so you can pick by pain instead of by novelty.

## Top 5 To Build Next

| Rank | Idea | Score | Why now | First step | Deliverable | Kill criterion |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **Freeze** | 4.60 | Action Guard now protects single actions, but there is no safe way to pause all automated enforcement during maintenance. | Add `/dev/shm/danex/freeze.json`, make `hexgr` and `challenge_guard` read it, and add a CLI with reason and expiry. | `scripts/danex_freeze.sh`, guard check, panel banner, tests for expiry and audit. | Abandon if the guard cannot see the freeze state without a restart. |
| 2 | **Evidence Pack** | 4.40 | Undo now writes a chained ledger, but evidence is still spread across nginx, fail2ban, systemd, and panel logs. | Build `scripts/evidence_pack.py --action-id <id>` that collects ledger rows, related logs, redacted config, and hashes. | Zip plus manifest plus SHA-256, with a verifier and a fixture test. | Abandon if the bundle cannot be reproduced byte-for-byte from the source logs. |
| 3 | **Canary** | 4.20 | Rule Test can replay offline, but there is no live promotion path from a candidate rule set to one node. | Build `scripts/config_canary.sh --target node:<id> --for 10m` that applies a bundle, watches health and 5xx, then promotes or rolls back. | State file, health gate, automatic rollback, and an audit entry. | Abandon if the health signal cannot separate canary noise from a real regression. |
| 4 | **Snapshot** | 4.15 | Pterodactyl backups exist, but they are user-triggered and not tied to destructive admin actions. Undo only restores one quarantined file. | Build `scripts/server_snapshot.sh --server <uuid>` that writes a volume archive plus a manifest before a guarded action. | Snapshot helper, retention policy, Action Guard hook, and a lab restore test. | Abandon if the snapshot cannot finish inside the maintenance window or doubles disk use. |
| 5 | **Timeline** | 4.15 | The incident runbook is static prose; there is no single ordered view of ledger, WAF, firewall, and service events. | Build `scripts/timeline.py` that ingests JSONL logs into SQLite and prints a time-sorted view with source labels. | SQLite schema, ingestors for three sources, CLI filters, and a fixture test. | Abandon if ingestion loses ordering or cannot handle a day of logs on this box. |

## Recovery and Change Safety

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **Freeze** | Pauses automated enforcement with a reason, expiry, and audit trail. | Add the freeze marker and guard check. | S |
| **Snapshot** | Takes a panel-aware server snapshot before a destructive action. | Write the snapshot helper and manifest format. | M |
| **Canary** | Applies a config bundle to one node or tenant, watches it, then promotes or rolls back. | Build the target selector and health gate. | M |
| **Rollback** | Restores the last known good nginx, fail2ban, systemd, and Danex config bundle. | Put `/etc/danex` under git and add `config_rollback.sh`. | S |
| **Timeline** | Merges ledger, WAF, firewall, and service events into one ordered view. | Build the SQLite schema and first two ingestors. | M |
| **Evidence Pack** | Exports a signed incident bundle with logs, config, ledger rows, and hashes. | Write the collector and manifest schema. | M |
| **Runbook** | Runs incident steps from YAML with dry-run, checks, and approvals. | Implement a runner and one challenge-outage runbook. | M |
| **Drill** | Runs scheduled game-day scenarios against a lab host and records pass/fail. | Add one scenario: block a node and verify alerts and recovery. | S |

## Identity and Access

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **Passkey** | Adds WebAuthn login and step-up for admin accounts. | Add the Laravel WebAuthn package, migration, and enrollment screen. | M |
| **Session Guard** | Binds admin sessions to an IP and user-agent fingerprint and asks for step-up on change. | Add middleware and a session-risk log. | S |
| **Access Review** | Produces a periodic report of admins, API keys, node keys, roles, and last use. | Add `php artisan danex:access-review` and CSV output. | S |
| **Two-Person Rule** | Requires two admin approvals for reboot, delete, and firewall changes. | Add `action_approvals` and gate one action end to end. | M |
| **Impersonation Guard** | Makes admin impersonation time-limited, reason-bound, and visibly audited. | Add middleware, banner, and audit row. | S |
| **Support PIN** | Issues a short-lived PIN so support can verify a user without asking for a password. | Add `support_pins`, generate and verify actions. | S |
| **API Keys** | Adds scoped, expiring API keys for the Danex admin and control APIs. | Add key table, middleware, and one read-only scope. | M |
| **Break-glass Audit** | Records break-glass terminal sessions with a hash and retention policy. | Wrap the terminal helper with a transcript recorder. | S |

## Abuse and WAF

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **Proof** | Adds an optional proof-of-work challenge for suspicious browser or API traffic. | Add `/pow` issue and verify endpoints plus a JS worker. | M |
| **Reputation** | Scores IPs and ASNs from WAF, rate-limit, login, and fail2ban events with decay. | Build a JSON score file and a decay job. | M |
| **Honeypot** | Exposes fake admin paths and tokens that only scanners touch. | Add nginx locations, logging, and one alert rule. | S |
| **Tarpit** | Slows repeat offenders instead of blocking them immediately. | Add a fail2ban action that delays instead of drops. | S |
| **Allowlist** | Issues signed, expiring allowlist entries with a reason and owner. | Add a token format and nginx map renderer. | S |
| **Bot Pass** | Verifies declared crawlers with forward-confirmed reverse DNS. | Write the verifier, cache, and nginx map. | M |
| **Rate Simulator** | Tests rate-limit policies against recorded traffic before rollout. | Extend Rule Test with token-bucket rules. | M |
| **WAF Score** | Reports rule coverage per route and method. | Build a route inventory and a coverage matrix. | S |

## Node and Host

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **Node Drain** | Drains a node before maintenance and checks server migration first. | Add a CLI that sets maintenance and lists blocked servers. | M |
| **Node Health** | Combines heartbeat, disk, CPU, certificate, and version into one score. | Extend the node agent collector and print a score. | M |
| **Node Drift** | Shows expected versus actual node fingerprints in the panel. | Store the fingerprint on the node record and add a table. | S |
| **Port Guard** | Baselines listening ports and alerts on new ones. | Add `ss` collection, baseline file, and timer. | S |
| **File Integrity** | Baselines critical panel and host files and alerts on change. | Hash the file list and compare on a timer. | S |
| **Cert Guard** | Checks panel and node certificates for expiry, SAN, and issuer drift. | Write a Python TLS checker and alert hook. | S |
| **Egress Guard** | Detects outbound abuse such as mining, spam, or DDoS traffic. | Parse conntrack or logs for outbound spikes and top talkers. | M |
| **Container Escape Watch** | Flags privileged containers, host mounts, and Docker socket exposure. | Inspect containers through the Docker API and alert. | S |

## Backups and Data

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **Backup Verify** | Restores a random backup into a scratch volume and verifies checksums. | Write the restore-and-verify helper for one backup. | M |
| **Backup Vault** | Adds encrypted offsite backups with retention and legal hold. | Wrap restic and add a policy file. | M |
| **Disk Forecast** | Predicts volume exhaustion from daily size samples. | Collect sizes and fit a simple trend line. | S |
| **Retention** | Applies retention and legal hold to logs, ledger rows, and backups. | Add a policy table and one cleanup job. | M |
| **Audit Export** | Ships ledger and audit events to syslog or an HTTP collector. | Add a JSONL shipper with retry and cursor state. | S |
| **Data Map** | Inventories where personal data lives and how long it is kept. | Scan schema and write the first data map. | S |
| **Consent Log** | Records terms and privacy policy versions accepted by each user. | Add a consent table and registration hook. | S |
| **Restore Test** | Runs a scheduled restore drill and reports RTO and RPO. | Reuse Backup Verify and write a report. | M |

## Panel and Tenant

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **Tenant Portal** | Gives owners one page for usage, limits, appeals, and backups. | Add routes and a read-only usage view. | M |
| **Plan Builder** | Defines CPU, RAM, disk, port, and backup plans and enforces them. | Add a config schema and validation command. | M |
| **Trial Keys** | Issues time-limited trial servers that expire cleanly. | Add an entitlement and a scheduler cleanup. | S |
| **Server Transfer** | Transfers ownership with approval, audit, and rollback. | Add a service and one admin action. | M |
| **Ownership Dispute** | Tracks contested server ownership with evidence and a decision. | Add a dispute table and admin view. | M |
| **Subuser Guard** | Flags risky subuser permission combinations before save. | Add a policy check and warning in the form. | S |
| **Status Page** | Shows panel, node, challenge, and database health in one place. | Add a health aggregator and static page. | S |
| **Extension Pack** | Builds a real `.pteroext` package for Pterodactyl 2.x. | Convert the manifest into a package and test on a 2.x checkout. | L |

## Operations and Observability

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **Alert Router** | Deduplicates, groups, and silences alerts by service and severity. | Add a rule file and one dedupe key. | S |
| **Quiet Hours** | Suppresses non-critical alerts during set windows. | Add a schedule to the router. | S |
| **Panel Health** | Checks queue, scheduler, database, storage, and cache in one command. | Add `php artisan danex:health` and a widget. | S |
| **Queue Guard** | Detects stuck or failed jobs and retries safely. | Export failed-job metrics and add an alert. | S |
| **Scheduler Guard** | Detects missed cron and Laravel schedule runs. | Add a heartbeat file and timer check. | S |
| **DB Guard** | Watches slow queries, locks, and deadlocks. | Read performance_schema and alert on thresholds. | M |
| **Redis Guard** | Watches memory, eviction, and latency. | Parse `INFO` and expose a health endpoint. | S |
| **Nginx Guard** | Watches upstream latency, 5xx rate, and connection saturation. | Read stub_status and add one alert. | S |

## Supply Chain and Release

| Idea | What it does | First step | Effort |
| --- | --- | --- | --- |
| **SBOM** | Generates a signed software bill of materials for each release. | Run syft or cyclonedx on the build and attach it. | S |
| **Signed Release** | Signs binaries and config bundles and verifies them at install. | Add minisign or cosign and a setup check. | M |
| **Dependency Watch** | Watches Composer, npm, and C++ dependencies for known CVEs. | Parse lockfiles and query one advisory source. | M |
| **Secret Scan CI** | Runs the existing secret scanner in CI with an allowlist. | Add the CI job and a reviewed allowlist file. | S |
| **Config Diff** | Shows effective config versus the example and flags drift. | Write a parser and diff command. | S |
| **Policy Lint** | Lints nginx, fail2ban, systemd, and Danex config for unsafe patterns. | Add three rules and a CI check. | S |
| **Docker Cleanup** | Prunes unused images, containers, and volumes with dry-run and approval. | Add a dry-run script and Action Guard wiring. | S |
| **Image Guard** | Verifies container image signatures and allowlists. | Add cosign verification to the node agent. | M |

## Parked On Purpose

These are real but not first-slice material yet:

- **Ban Undo** and **Firewall Undo** need a safe reverse model for ipset and
  nftables state. Add them after Undo handles snapshots.
- **Attack Map** needs geo data and a privacy review.
- **Threat Feed** needs a trusted feed, TTL rules, and a false-positive budget.
- **AI Triage** is deliberately excluded until the deterministic timeline and
  evidence pack exist.

## Next Step

Pick one of the top five, write the first-step artifact, and run it against the
local lab. The fastest confidence win is **Freeze**: it is small, it removes a
real maintenance hazard, and it touches the guard paths already under test.
