# Danex Ideas

Five v2 features, all kept. Simple names, plain descriptions, and a suggested build order.

| # | Name | What it does | Score |
| --- | --- | --- | --- |
| 1 | **Undo** | Safely reverse a quarantine, suspension, or ban. | 4.40 |
| 2 | **Rule Test** | Try WAF changes on recorded traffic before they go live. | 4.00 |
| 3 | **Action Guard** | Add a second check before destructive admin actions. | 3.55 |
| 4 | **Node Check** | Verify a Wings node is the one you expect and has not drifted. | 3.70 |
| 5 | **Panel Bridge** | Keep Danex working when Pterodactyl 2.0 replaces panel overrides. | 3.80 |

Suggested build order: **Undo -> Rule Test -> Action Guard -> Node Check -> Panel Bridge**.

All five have a working first slice in this repository. Status lines below say
what is built and what remains.

## 1. Undo

**Status:** working for quarantine restore and automatic suspension reverse | **Score:** 4.40/5

**One line:** Danex can take things away; Undo puts them back safely.

**Why it matters:**
- Danex can quarantine a file, suspend a server, or ban an IP, but those actions are one-way.
- `SECURITY_REVIEW.md` lists "Full destructive quarantine rollback behavior" as not reviewed.
- The panel can download, edit, rename, or delete a quarantined file, but it cannot restore one.
- The guard keeps the original path only in memory, so a restart loses the restore recipe.
- Other tools offer file-level restore; Undo goes further by covering suspension and bans too.

**What it does:**
- Records every automatic and admin action in one append-only list.
- Stores the evidence: what was acted on, why, when, by whom, and how to reverse it.
- Adds an **Actions** tab in Protect with review and restore buttons.
- Lets a primary admin restore a quarantined file, unsuspend a server, or remove a ban.
- Expires old actions and keeps an audit trail instead of silently deleting evidence.

**How it stays safe:**
- The restore request uses only an action ID. The server looks up every path from the stored record, never from user input.
- The record lives outside the tenant volume, owned by root, readable only by root.
- Each record is signed and chained to the previous one, so tampering is detectable.
- Restore checks the file hash, the server owner, the volume boundary, symlinks, and whether the target already exists.
- High-risk files restore to a staging folder first; a second explicit step is needed to put them back live.
- After restore, Danex scans the file again. If it is still bad, it goes back into quarantine.
- Only the primary admin can restore by default. The action needs re-authentication, a typed confirmation, a rate limit, and a Telegram alert.

**How you run it:**
- New **Actions** tab with filters for type, status, server, actor, and date.
- Detail view shows the evidence and the exact reverse step.
- Delegated admins see only actions for servers they own.
- Retention: 30 days hot, 1 year cold, with a legal-hold flag.
- Metrics: actions per day, restore rate, restore failures, median time to restore, repeat quarantine rate, false-positive ratio.
- Runbook covers false-positive restore, confirmed malware, a corrupt record, key rotation, and restore during a panel outage.

**Built in this repo:** `action_ledger` migration, `ActionLedger` model and service, C++ ledger writer for quarantine and automatic suspension, `ActionRestoreService`, `scripts/action_restore.sh`, the Actions tab, and `tests/test_action_ledger_static.py`.

**Stop if:** A safe restore cannot be built without opening or running the quarantined file, or the volume boundary cannot be trusted across supported Pterodactyl layouts. In that case, ship export-only and drop restore.

**What you get:** migration, `ActionLedger` service, C++ writer, Actions tab, regression tests, runbook, and metrics.

**Scores:** specificity 5 - why-now 4 - novelty 4 - feasibility 4 - leverage 5 - fit 5

### What it stores

`action_ledger`:
`id`, `action_id`, `action_type` (`quarantine|restore|suspend|ban|firewall`), `status` (`applied|expired|failed`), `reverses_action_id`, `server_id`, `server_uuid`, `user_id`, `source_path`, `quarantine_path`, `file_name`, `sha256`, `size_bytes`, `reason`, `policy_version`, `actor_type`, `actor_id`, `evidence_json`, `prev_hash`, `entry_hash`, `created_at`, `expires_at`, `reversed_at`, `reversal_reason`, `restored_path`, `restored_by`.

Reversal is append-only: the original row is never edited. A `restore` row with `reverses_action_id` marks it reversed, and the Actions view derives that state from the reversal row.

### What to test

- Path tricks: `../`, absolute paths, symlinks, hardlinks, Unicode normalization.
- Wrong hash, stale action, expired action, double restore, cross-tenant restore.
- Two restores at the same time; target created between check and move.
- Tampered record and missing record.
- Database down or ledger write failure.
- Primary admin, delegated admin, and unauthenticated access.
- Static test that every destructive controller action writes a ledger row.

## 2. Rule Test

**Status:** working offline replay CLI | **Score:** 4.00/5

**One line:** Try new WAF rules on recorded traffic before they touch real users.

**Why it matters:**
- One nginx, ModSecurity, or Laravel WAF change can lock out real users or silently drop coverage.
- OWASP CRS documents false-positive tuning as an ongoing cost of higher paranoia levels.
- Project Seaweed's 2026-08-17 note found 100 false positives caused by testing a current corpus against a stale CRS 4.1.0 stack; matching the ruleset to the corpus reduced them to 0.
- Pterodactyl CVE-2026-61609 was a global auth rate-limit bucket that let one IP lock out the whole panel.
- Danex already has `scripts/defense_scorecard.sh` and layered WAF tests, but no pre-apply diff for candidate rules.

**What it does:**
- Captures a small, redacted sample of real requests.
- Replays the sample against a candidate policy in detection-only mode.
- Shows a before/after diff: allow, challenge, or block.
- Promotes the policy only after review.
- Keeps the corpus and the diff with the policy version.

**How it stays safe:**
- Redacts cookies, tokens, passwords, API keys, and personal data before storage.
- Replays against a staging vhost, never the live panel.
- Uses `SecRuleEngine DetectionOnly` so the candidate cannot block production traffic.
- Refuses to promote if redaction or replay coverage is incomplete.
- Keeps the previous policy bundle for one-click rollback.

**How you run it:**
- Run `rule_test.py` before a rule change.
- Review the diff and the redaction report.
- Approve promotion; keep the old bundle until the next change.
- Watch block rate, challenge rate, and error rate after promotion.
- Run it on a schedule to catch drift.

**Built in this repo:** `scripts/rule_test.py` reads a JSONL corpus, replays baseline and candidate rules offline, and emits a JSON or text diff of `allow|challenge|block`. `tests/test_rule_test.py` covers the replay and exit codes.

**Stop if:** Redaction cannot reliably remove credentials or session data, or replay cannot reproduce production decisions. In that case, keep manual staging only.

**What you get:** script, corpus schema, CI test, policy bundle format, and runbook.

**Scores:** specificity 5 - why-now 4 - novelty 4 - feasibility 3 - leverage 4 - fit 5

## 3. Action Guard

**Status:** working reason + typed phrase + rate limit + break-glass | **Score:** 3.55/5

**One line:** Add a second check before reboot, delete, suspend, quarantine, or terminal commands.

**Why it matters:**
- These actions have a large blast radius and are easy to trigger from one stolen session.
- Pterodactyl CVE-2026-86177 let a subuser with only `schedule.update` run console commands.
- Staff delegation addons are appearing for 1.15.x, so more non-root actors can trigger destructive operations.
- Danex already has a verified-admin gate and an RCE unlock, but no per-action approval or delay.

**What it does:**
- Classifies admin actions into low, medium, and high risk.
- High-risk actions need a second confirmation or a short delay.
- Sends the approval request through an out-of-band channel.
- Keeps an emergency override with a mandatory reason.
- Writes every approval and override to the audit log.

**How it stays safe:**
- Approval tokens are signed, time-limited, and tied to one action and one target.
- The token cannot be reused or moved to another action.
- The emergency override still needs re-authentication and leaves a loud audit entry.
- A stolen session alone cannot reboot or delete a server.
- Failed approvals are rate-limited and alerted.

**How you run it:**
- Policy table maps each route to a risk level.
- Low risk: normal confirmation.
- Medium risk: typed confirmation plus delay.
- High risk: out-of-band approval or emergency override.
- Review approvals and overrides weekly.

**Built in this repo:** `ActionGuardService` enforces a configurable risky-action list, a per-actor/action/target rate limit, a reason of at least 10 characters, a typed confirmation phrase, and an optional break-glass code. It is wired into quarantine delete, reboot, and cleanup; `tests/test_v2_ideas_static.py` checks the wiring.

**Stop if:** Approval adds enough friction that operators disable it, or no secure out-of-band channel exists. In that case, keep the existing step-up gate.

**What you get:** policy table, middleware, approval UI, audit events, and emergency-override runbook.

**Scores:** specificity 4 - why-now 4 - novelty 3 - feasibility 3 - leverage 4 - fit 4

## 4. Node Check

**Status:** working CLI fingerprint and drift check | **Score:** 3.70/5

**One line:** Check that a Wings node is the one you expect and that its config has not drifted.

**Why it matters:**
- Pterodactyl nodes trust a reusable daemon token stored in plaintext.
- Wings advisories on 2026-11-15 covered configuration binding, server UUID path handling, and forged running state.
- CVE-2026-26016 showed a node token could read other nodes' server data.
- CVE-2026-52855 exposed the daemon token through egg templating.
- Danex already manages `network.node_auth_key` and Wings allowlists, but has no node fingerprint.

**What it does:**
- Uses a one-time join token instead of a reusable secret where possible.
- Records the expected Wings version, config hash, certificate fingerprint, and token fingerprint.
- Compares the live node against the record.
- Reports drift before it becomes a fleet-wide problem.
- Supports token rotation with a clear runbook.

**How it stays safe:**
- The join token is single-use and expires quickly.
- The panel stores only a fingerprint, not the node secret.
- A mismatched fingerprint blocks the node from being trusted until reviewed.
- Rotation is a two-step process with a rollback path.
- All checks are logged and alerted.

**How you run it:**
- Add a node check command and a panel node inventory.
- Run it after install, after a Wings upgrade, and on a schedule.
- Review drift reports.
- Rotate tokens on a schedule or after any suspected leak.

**Built in this repo:** `scripts/node_check.py` reads the Wings `/api/system` endpoint, computes a stable SHA-256 fingerprint over the version and system profile, and compares expected fingerprint, version, and node identity. `tests/test_node_check.py` runs against a local stub.

**Stop if:** Wings cannot expose the needed values without patching, or token rotation breaks the panel/Wings channel.

**What you get:** script, panel node inventory, drift report, and rotation runbook.

**Scores:** specificity 4 - why-now 5 - novelty 3 - feasibility 3 - leverage 4 - fit 4

## 5. Panel Bridge

**Status:** working manifest + compatibility page | **Score:** 3.80/5

**One line:** Keep Danex working when Pterodactyl 2.0 replaces panel overrides with extensions.

**Why it matters:**
- Danex is a 1.x panel-override bundle.
- Pterodactyl 2.0.0-beta.3 shipped 2026-11-18 with an extension SDK.
- The 2.0 upgrade guide says 1.x source changes do not carry over.
- Third-party 1.x addons are already publishing v2-specific releases, so the window is closing.

**What it does:**
- Ports the panel features into a versioned `.pteroext` extension.
- Adds a small, permission-scoped bridge for host-level actions.
- Keeps the UI and authorization patches across panel upgrades.
- Ships a compatibility matrix and a migration guide.

**How it stays safe:**
- The extension declares exactly which panel versions and SDK versions it supports.
- The host bridge exposes only named capabilities, not a general root shell.
- Every host action keeps the existing owner and admin checks.
- The extension is signed and installed from a release package.
- Rollback restores the previous extension version.

**How you run it:**
- Start with one screen, then move the rest.
- Test on a 2.0 copy before touching a live panel.
- Keep the 1.x bundle until the 2.0 extension passes the same tests.
- Publish a compatibility table for each release.

**Built in this repo:** `panel_overrides/pterodactyl-extension.json` declares the extension ID, version, panel range, entrypoints, routes, migrations, views, assets, and capabilities. `PanelBridgeService` detects 1.x versus 2.x and feeds the Panel Bridge tab. `tests/test_v2_ideas_static.py` checks the manifest and wiring.

**Stop if:** Host-level data or actions cannot be reached without core patches or a privileged extension. In that case, wait for the SDK to expose a supported capability boundary.

**What you get:** `.pteroext` skeleton, capability API, compatibility matrix, and migration guide.

**Scores:** specificity 4 - why-now 5 - novelty 3 - feasibility 2 - leverage 5 - fit 5
