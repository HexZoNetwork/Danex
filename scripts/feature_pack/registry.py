"""Danex feature pack command registry."""

from __future__ import annotations

import importlib

FEATURES: list[tuple[str, str, str, str, str]] = [
    ("freeze", "Freeze", "Recovery", "Pause automated enforcement with a reason and expiry.", "cli+guard"),
    ("snapshot", "Snapshot", "Recovery", "Take a server or directory snapshot with a verifiable manifest.", "cli"),
    ("canary", "Canary", "Recovery", "Apply a bundle to one target, run checks, then keep or roll back.", "cli"),
    ("rollback", "Rollback", "Recovery", "Restore a previous file or directory bundle.", "cli"),
    ("timeline", "Timeline", "Recovery", "Merge event JSONL into one ordered SQLite timeline.", "cli"),
    ("evidence-pack", "Evidence Pack", "Recovery", "Build a redacted evidence zip with per-file hashes.", "cli"),
    ("runbook", "Runbook", "Recovery", "Run a JSON runbook with dry-run and stop-on-failure.", "cli"),
    ("drill", "Drill", "Recovery", "Run a small scenario and record pass or fail evidence.", "cli"),
    ("passkey", "Passkey", "Identity", "Issue and verify a signed key challenge.", "cli"),
    ("session-guard", "Session Guard", "Identity", "Bind a session to an IP and user-agent fingerprint.", "cli"),
    ("access-review", "Access Review", "Identity", "Report admins, keys, roles, and stale access.", "cli"),
    ("two-person-rule", "Two-Person Rule", "Identity", "Require two distinct approvals for an action.", "cli"),
    ("impersonation-guard", "Impersonation Guard", "Identity", "Issue and verify time-limited impersonation grants.", "cli"),
    ("support-pin", "Support PIN", "Identity", "Issue and verify a short-lived support PIN.", "cli"),
    ("api-keys", "API Keys", "Identity", "Issue and verify scoped, expiring API keys.", "cli"),
    ("break-glass-audit", "Break-glass Audit", "Identity", "Record a transcript hash in a verifiable audit chain.", "cli"),
    ("proof", "Proof", "Abuse", "Issue and verify a hashcash-style proof of work.", "cli"),
    ("reputation", "Reputation", "Abuse", "Score IPs and ASNs with time decay.", "cli"),
    ("honeypot", "Honeypot", "Abuse", "Render decoy paths and scan logs for hits.", "cli"),
    ("tarpit", "Tarpit", "Abuse", "Render a fail2ban action that delays repeat offenders.", "cli"),
    ("allowlist", "Allowlist", "Abuse", "Issue signed, expiring allowlist entries.", "cli"),
    ("bot-pass", "Bot Pass", "Abuse", "Verify declared crawlers with forward-confirmed reverse DNS.", "cli"),
    ("rate-simulator", "Rate Simulator", "Abuse", "Replay request timestamps through a token bucket.", "cli"),
    ("waf-score", "WAF Score", "Abuse", "Report WAF rule coverage per route and method.", "cli"),
    ("node-drain", "Node Drain", "Node", "Plan and record a safe node drain.", "cli+network"),
    ("node-health", "Node Health", "Node", "Score Wings heartbeat, disk, version, and certificate.", "cli+network"),
    ("node-drift", "Node Drift", "Node", "Compare expected and actual node fingerprints.", "cli+network"),
    ("port-guard", "Port Guard", "Node", "Baseline listening ports and flag new ones.", "cli"),
    ("file-integrity", "File Integrity", "Node", "Baseline critical file hashes and flag changes.", "cli"),
    ("cert-guard", "Cert Guard", "Node", "Check certificate expiry, SANs, and issuer drift.", "cli+network"),
    ("egress-guard", "Egress Guard", "Node", "Find outbound top talkers and abuse spikes.", "cli"),
    ("container-escape-watch", "Container Escape Watch", "Node", "Flag privileged containers and host escapes.", "cli"),
    ("backup-verify", "Backup Verify", "Data", "Verify an archive checksum and test extraction.", "cli"),
    ("backup-vault", "Backup Vault", "Data", "Create an encrypted archive with a manifest.", "cli"),
    ("disk-forecast", "Disk Forecast", "Data", "Forecast volume exhaustion from size samples.", "cli"),
    ("retention", "Retention", "Data", "Apply age and count retention with a dry-run.", "cli"),
    ("audit-export", "Audit Export", "Data", "Ship JSONL audit events with a cursor.", "cli+network"),
    ("data-map", "Data Map", "Data", "Scan SQL schema for likely personal data.", "cli"),
    ("consent-log", "Consent Log", "Data", "Record and verify consent versions in a hash chain.", "cli"),
    ("restore-test", "Restore Test", "Data", "Extract a backup to a scratch path and verify it.", "cli"),
    ("tenant-portal", "Tenant Portal", "Panel", "Render a tenant usage and appeals page.", "cli+panel"),
    ("plan-builder", "Plan Builder", "Panel", "Validate and normalize a server plan.", "cli+panel"),
    ("trial-keys", "Trial Keys", "Panel", "Issue and verify expiring trial entitlements.", "cli+panel"),
    ("server-transfer", "Server Transfer", "Panel", "Plan and record an ownership transfer.", "cli+panel"),
    ("ownership-dispute", "Ownership Dispute", "Panel", "Track ownership evidence and a decision.", "cli+panel"),
    ("subuser-guard", "Subuser Guard", "Panel", "Flag risky subuser permission combinations.", "cli+panel"),
    ("status-page", "Status Page", "Panel", "Render panel, node, and challenge health.", "cli+panel"),
    ("extension-pack", "Extension Pack", "Panel", "Validate and package a Pterodactyl 2.x extension.", "cli+panel"),
    ("alert-router", "Alert Router", "Ops", "Deduplicate, group, and silence alerts.", "cli"),
    ("quiet-hours", "Quiet Hours", "Ops", "Suppress non-critical alerts in a time window.", "cli"),
    ("panel-health", "Panel Health", "Ops", "Check panel, queue, database, and storage health.", "cli+network"),
    ("queue-guard", "Queue Guard", "Ops", "Find failed or stuck queue jobs.", "cli"),
    ("scheduler-guard", "Scheduler Guard", "Ops", "Check a scheduler heartbeat for missed runs.", "cli"),
    ("db-guard", "DB Guard", "Ops", "Find slow queries and lock waits in a slow log.", "cli"),
    ("redis-guard", "Redis Guard", "Ops", "Check Redis memory, eviction, and latency.", "cli"),
    ("nginx-guard", "Nginx Guard", "Ops", "Check nginx stub status for saturation.", "cli"),
    ("sbom", "SBOM", "Supply", "Generate a CycloneDX software bill of materials.", "cli"),
    ("signed-release", "Signed Release", "Supply", "Sign and verify release artifacts.", "cli"),
    ("dependency-watch", "Dependency Watch", "Supply", "Match lockfile packages against advisories.", "cli"),
    ("secret-scan-ci", "Secret Scan CI", "Supply", "Run a CI-friendly secret and entropy scan.", "cli"),
    ("config-diff", "Config Diff", "Supply", "Show a deep diff between two JSON configs.", "cli"),
    ("policy-lint", "Policy Lint", "Supply", "Lint nginx, fail2ban, systemd, and Danex config.", "cli"),
    ("docker-cleanup", "Docker Cleanup", "Supply", "Plan or run a guarded Docker prune.", "cli"),
    ("image-guard", "Image Guard", "Supply", "Check image digests and privileged labels.", "cli"),
]

FEATURE_IDS = [entry[0] for entry in FEATURES]

MODULES = {
    "recovery": "scripts.feature_pack.recovery",
    "identity": "scripts.feature_pack.identity",
    "abuse": "scripts.feature_pack.abuse",
    "node": "scripts.feature_pack.node",
    "data": "scripts.feature_pack.data",
    "panel": "scripts.feature_pack.panel",
    "ops": "scripts.feature_pack.ops",
    "supply": "scripts.feature_pack.supply",
}

CATEGORY_MODULES = {
    "Recovery": "recovery",
    "Identity": "identity",
    "Abuse": "abuse",
    "Node": "node",
    "Data": "data",
    "Panel": "panel",
    "Ops": "ops",
    "Supply": "supply",
}


def metadata() -> list[dict[str, str]]:
    return [
        {
            "id": feature_id,
            "name": name,
            "category": category,
            "description": description,
            "mode": mode,
        }
        for feature_id, name, category, description, mode in FEATURES
    ]


def load_commands() -> dict[str, object]:
    commands: dict[str, object] = {}
    errors: list[str] = []
    for module_name in MODULES.values():
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            errors.append(f"{module_name}: {exc}")
            continue
        commands.update(getattr(module, "COMMANDS", {}))
    missing = [feature_id for feature_id in FEATURE_IDS if feature_id not in commands]
    if missing:
        errors.append("missing commands: " + ", ".join(missing))
    if errors:
        raise RuntimeError("; ".join(errors))
    return commands
