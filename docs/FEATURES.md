# Danex v2 Features

Five operator features ship with Danex v2. Each has a working first slice in
this repository. This page is the operator guide; design notes live in
[IDEAS.md](IDEAS.md) and the build plan lives in [ROADMAP.md](ROADMAP.md).

| Feature | What it solves | Where it lives | State |
| --- | --- | --- | --- |
| **Undo** | Reverse a quarantine or automatic suspension safely. | Actions tab, action ledger, restore helper. | Working |
| **Rule Test** | Test WAF changes on recorded traffic before they go live. | `scripts/rule_test.py`. | Working |
| **Action Guard** | Add a second check before destructive admin actions. | Protect forms and `ActionGuardService`. | Working |
| **Node Check** | Verify a Wings node is the expected one and has not drifted. | `scripts/node_check.py`. | Working CLI |
| **Panel Bridge** | Keep Danex usable when Pterodactyl 2.0 replaces overrides. | Extension manifest and Bridge tab. | Foundation |

## Undo

Undo is an append-only action trail plus a safe restore path.

What the guard records:

- Quarantined files: source path, quarantine path, file name, SHA-256, size,
  server, user, reason, and policy version.
- Automatic suspensions: server ID and UUID, actor, reason, and expiry.
- Manual restores: a new `restore` entry that points at the original action
  with `reverses_action_id`.

The original row is never edited. That keeps the hash chain valid. The Actions
view marks an entry as reversed when a matching restore row exists.

Operator flow:

1. Open **Admin -> Protect -> Actions**.
2. Check that the chain says **INTACT**.
3. Find a `quarantine` or `suspend` entry.
4. Enter a reason of at least 10 characters.
5. Type the exact action ID to confirm.
6. Submit **Restore File** or **Unsuspend Server**.

Safety rules enforced by `scripts/action_restore.sh`:

- Source and target must stay inside the server volume and quarantine root.
- Symlinks, path traversal, NUL bytes, and newlines are rejected.
- Source must be a regular file, not a symlink.
- Target must not already exist.
- Size and SHA-256 must match the ledger.
- Source and target must be on the same filesystem.
- The file is staged, verified, then linked into place with a no-clobber link.
- The quarantine source is removed only after the restored file is verified.

Requirements:

```bash
cd /var/www/pterodactyl
php artisan migrate --force
```

The restore helper is installed by `setup.sh` as
`/pteroprotect/scripts/action_restore.sh` and runs as root.

Current scope: quarantine restore and automatic suspension reversal. Ban and
firewall reversal are future work.

## Rule Test

Rule Test replays recorded requests against two rule sets without touching a
live node.

```bash
python3 scripts/rule_test.py \
  --samples tests/security/rule-samples.jsonl \
  --baseline rules-current.json \
  --candidate rules-next.json \
  --fail-on-new-blocks 0
```

Sample format is JSONL with `method`, `path`, `query`, `headers`, and `ip`.
Rules are JSON objects with `id`, `field`, `pattern`, and `action`. Actions are
ordered `allow < challenge < block`.

Use it to answer:

- Which requests become newly blocked?
- Which requests newly need a challenge?
- Which blocks or challenges disappeared?
- Did the change introduce a regression before promotion?

Exit flags:

- `--fail-on-new-blocks 0` fails when any request becomes blocked.
- `--fail-on-new-challenges 0` fails when any request becomes challenged.

The tool never imports an HTTP client and never contacts a node. It is safe to
run in CI and on an operator workstation.

## Action Guard

Action Guard adds friction before actions with a large blast radius.

Guarded by default:

- `quarantine.delete`
- `reboot`
- `cleanup`

Each guarded action requires:

- A reason of at least 10 characters.
- The typed confirmation phrase for that action.
- A per-actor, per-action, per-target rate limit.
- Optional break-glass code for emergencies.

Configuration:

```php
'action_guard' => [
    'enabled' => env('PTEROPROTECT_ACTION_GUARD_ENABLED', true),
    'actions' => ['quarantine.delete', 'reboot', 'cleanup'],
    'attempts_per_minute' => env('PTEROPROTECT_ACTION_GUARD_ATTEMPTS', 6),
    'breakglass_code' => env('PTEROPROTECT_ACTION_GUARD_BREAKGLASS', ''),
],
```

Approvals and break-glass use are written to the Laravel log with actor,
action, target, and reason. A break-glass code is never shown in the UI.

Current scope: reason, typed phrase, rate limit, and break-glass. Signed
out-of-band approval is future work.

## Node Check

Node Check verifies that a Wings node is the node you expect and that its
runtime profile has not drifted.

```bash
export DANEX_NODE_TOKEN='...'
python3 scripts/node_check.py \
  --url https://node.example:8443 \
  --expected-fingerprint "$(cat node.fingerprint)" \
  --expected-version 1.11.10
```

The fingerprint is a SHA-256 over a canonical JSON object containing:

- `version`
- `system.os`
- `system.arch`
- `system.kernel_version`
- `docker.version`

The token comes from `DANEX_NODE_TOKEN` or `--token-file`. It is never accepted
on the command line and never printed. TLS verification is on by default;
`--insecure` is explicit and should only be used in a lab.

Current scope: CLI fingerprint, version, and identity checks. Storing expected
values in the panel node record and adding a drift page are future work.

## Panel Bridge

Panel Bridge keeps Danex usable while Pterodactyl moves from 1.x overrides to
2.x extensions.

`panel_overrides/pterodactyl-extension.json` declares:

- Extension ID `danex` and version `2.0.0`.
- Supported panel range `>=2.0.0-beta.3`.
- Service provider entrypoint.
- Admin and client routes.
- Migrations, views, assets, config, and capability list.

`PanelBridgeService` reports one of three modes:

- `legacy-overrides` — panel version is below 2.0.0.
- `extension-bridge` — 2.x with a valid Danex manifest.
- `unsupported` — 2.x without a manifest.

Open **Admin -> Protect -> Panel Bridge** to see the panel version, mode,
manifest path, and each capability state.

Current scope: manifest, detection, and compatibility page. Porting every
Protect screen into a real Pterodactyl 2.x extension package is future work.

## Tests

The five features are covered by:

```bash
python3 tests/test_action_ledger_static.py
python3 tests/test_rule_test.py
python3 tests/test_node_check.py
python3 tests/test_v2_ideas_static.py
```

Run the full gate with:

```bash
bash scripts/validate_all.sh
```
