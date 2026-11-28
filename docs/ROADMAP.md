# Danex Roadmap

Five v2 features, all kept. The names are meant to be easy to remember.

All five now have a working first slice in this repository. Three run on the
current Pterodactyl 1.15.x stack; Node Check is an operator CLI, and Panel
Bridge is the compatibility foundation for Pterodactyl 2.x.

| # | Name | What it does | Score | State |
| --- | --- | --- | --- | --- |
| 1 | **Undo** | Safely reverse a quarantine or an automatic suspension. | 4.40 | working |
| 2 | **Rule Test** | Try WAF changes on recorded traffic before they go live. | 4.00 | working |
| 3 | **Action Guard** | Add a second check before destructive admin actions. | 3.55 | working |
| 4 | **Node Check** | Verify a Wings node is the one you expect and has not drifted. | 3.70 | working CLI |
| 5 | **Panel Bridge** | Keep Danex working when Pterodactyl 2.0 replaces panel overrides. | 3.80 | foundation |

Suggested build order was **Undo -> Rule Test -> Action Guard -> Node Check -> Panel Bridge**.

Full design notes, security notes, and test lists live in [IDEAS.md](IDEAS.md).

## 1. Undo

**Problem:** Danex can quarantine a file or suspend a server, but it cannot safely put things back. The panel can delete a quarantined file but cannot restore it, and the guard keeps the original path only in memory.

**What is built:**
- Append-only `action_ledger` with chained `prev_hash` / `entry_hash`.
- C++ guard writes a row when it quarantines a file and when it suspends a server.
- `Actions` tab in Protect shows entries, filters, chain status, and restore forms.
- Restore accepts only an action ID; paths come from the ledger, never from the request.
- Root helper re-checks confinement, real path, size, SHA-256, same filesystem, and no-overwrite before moving the file.
- Suspension entries reverse through the panel's `p:server:guard-suspension --action=unsuspend` command.
- `tests/test_action_ledger_static.py` covers schema, hash chain, path guard, and helper behavior.

**Next:** ban and firewall reverse actions, staging restore for high-risk files, retention and metrics.

## 2. Rule Test

**Problem:** one nginx, ModSecurity, or Laravel WAF change can lock out real users or silently drop coverage. Danex has a scorecard and layered tests, but no pre-apply diff.

**What is built:**
- `scripts/rule_test.py` reads JSONL request samples and two rule sets.
- Replays baseline and candidate rules offline; never contacts a live node.
- Reports new blocks, new challenges, removed blocks, and removed challenges.
- `--fail-on-new-blocks` and `--fail-on-new-challenges` make it usable in CI.
- `tests/test_rule_test.py` covers matching, diffs, JSON output, and exit codes.

Example:

```bash
python3 scripts/rule_test.py \
  --samples tests/security/rule-samples.jsonl \
  --baseline rules-current.json \
  --candidate rules-next.json \
  --fail-on-new-blocks 0
```

**Next:** a capture helper with credential redaction, a policy bundle format, and promotion/rollback.

## 3. Action Guard

**Problem:** reboot, delete, cleanup, and quarantine have a large blast radius and are easy to trigger from one stolen session. Danex has a verified-admin gate, but no per-action approval.

**What is built:**
- `ActionGuardService` with a configurable risky-action list.
- Per-actor, per-action, per-target rate limit.
- Mandatory reason of at least 10 characters.
- Typed confirmation phrase for each guarded action.
- Optional break-glass code from `PTEROPROTECT_ACTION_GUARD_BREAKGLASS`.
- Approval and break-glass events are written to the Laravel log.
- Wired into quarantine delete, reboot, and cleanup; forms carry the required fields.

**Next:** signed, time-limited approval tokens and an out-of-band approval channel.

## 4. Node Check

**Problem:** Pterodactyl nodes trust a reusable daemon token stored in plaintext. A leaked or swapped node secret can become a fleet-wide problem. Danex manages the node key and allowlist, but has no node fingerprint.

**What is built:**
- `scripts/node_check.py` calls the Wings `/api/system` endpoint with a bearer token.
- Computes a stable SHA-256 fingerprint over Wings version, OS, architecture, kernel, and Docker version.
- Compares expected fingerprint, version, and node identity.
- TLS verification is on by default; `--insecure` is explicit.
- Token comes from `DANEX_NODE_TOKEN` or a token file, never from the command line.
- `tests/test_node_check.py` runs against a local stub and covers pass, drift, wrong node, bad token, and stable fingerprints.

Example:

```bash
export DANEX_NODE_TOKEN='...'
python3 scripts/node_check.py --url https://node.example:8443 \
  --expected-fingerprint "$(cat node.fingerprint)" \
  --expected-version 1.11.10
```

**Next:** store expected values in the panel node record, add a drift page, and support rotation.

## 5. Panel Bridge

**Problem:** Danex is a 1.x panel-override bundle. Pterodactyl 2.0 replaces that model with extensions, and the upgrade guide says 1.x source changes do not carry over.

**What is built:**
- `panel_overrides/pterodactyl-extension.json` declares the Danex extension ID, version, supported panel range, entrypoints, routes, migrations, views, assets, and capabilities.
- `PanelBridgeService` detects 1.x versus 2.x, finds the manifest, and reports a capability matrix.
- `Panel Bridge` tab in Protect shows panel version, runtime mode, manifest path, and each capability state.
- `tests/test_v2_ideas_static.py` checks the manifest, service, route, and tab wiring.

**Next:** port the Protect screens into a real `.pteroext` package and test on a 2.x checkout.

## 6. Feature Pack

**Problem:** The 64 backlog ideas are only useful if an operator can reach them without waiting for a full panel feature cycle.

**What is built:**
- `scripts/danex_features.py` exposes 64 plan-first commands across Recovery, Identity, Abuse, Node, Data, Panel, Ops, and Supply.
- `feature-pack.json` is the shared manifest; `panel_overrides/feature-pack.json` is the deployment copy.
- `Feature Pack` tab in Protect lists every command, its category, and its mode.
- Freeze is wired into the disk and resource guard loops through `include/freeze_guard.h`.
- Each category module carries a design note (problem, design, failure mode, test), and `tests/test_feature_pack_*.py` exercises the commands.

**Next:** promote the most-used commands into first-class panel actions and add scheduled runbook examples.

## Notes

- Every feature keeps the existing rule: a single noisy signal must not suspend, delete, or block a tenant.
- Undo, Rule Test, and Action Guard fit the current 1.15.x stack.
- Node Check is an operator CLI today; its panel record is the next step.
- Panel Bridge is the long-term 2.0 track.
