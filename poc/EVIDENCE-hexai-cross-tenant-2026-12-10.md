# HexAI gateway: cross-tenant server tool access (2026-12-10)

## Summary
Any authenticated panel user can make the HexAI chat agent read other tenants'
server container logs, container status and volume file metadata on the node.
The `server_*` tools call the Docker API and the volume scanner directly and
never verify that the chatting user owns (or is a subuser of) the target
server. A user only needs another server's UUID, which `server_list` hands out.

CWE-639 / CWE-284 (Broken access control). Local privilege boundary crossed:
panel user -> other panel users' data.

## Affected components
- `ai_gateway/app/tools.py` `execute_server_tool()` `server_*` branches
- `ai_gateway/app/security.py` `_resolve()`, `list_servers()`, `server_logs()`,
  `server_status()`, `scan_files()`, `security_audit()`
- Reachable from `panel_overrides/routes/api-client.php:64-91` (`/api/client/ai/*`)
  through `AiChatController::chat()`; no `root_admin` gate. `config()` advertises
  `serverSecurity: true` to every user.

## Deployment preconditions (from `ai_gateway/docker-compose.yml`)
- `AI_ENABLE_SERVER_SECURITY: "true"`
- gateway mounts all server volumes: `${HEXAI_PTERO_VOLUMES:-/var/lib/pterodactyl/volumes}:/ptero-volumes:ro`
- gateway mounts `${HEXAI_DOCKER_SOCKET:-/var/run/docker.sock}:/var/run/docker.sock:ro`
- `server_*` tools are advertised by `tool_definitions()` whenever
  `ENABLE_SERVER_SECURITY` is on (default true).

## Root cause
Before the fix, every branch was a direct call, e.g.:

```python
if name == "server_logs":
    return _clip(json.dumps(security.server_logs(str(arguments.get("uuid", "")), ...)))
```

`user` was passed into `execute_server_tool()` but only `panel_*` branches used
the user's panel token. `security.server_logs()` accepted any container UUID and
`security.scan_files()` accepted any directory under the volumes mount. There
was no ownership check and no panel round-trip.

`_resolve()` also matched container names by prefix
(`name.startswith(wanted)`), so non-Pterodactyl containers such as `mysql` could
be resolved and their logs read as well.

## Proof of concept
`poc/ai_gateway_tenant_isolation_poc.py` starts a fake Docker API unix socket
(an alice container, a bob container, and an unrelated `mysql` container) and a
fake panel that only authorizes alice, then calls the real
`ai_gateway.app.tools.execute_server_tool()` as alice with alice's panel token.

Pre-fix run (`python3 poc/ai_gateway_tenant_isolation_poc.py --expect vulnerable`):

```
server_list        -> count 2  (alice + bob)
server_status_all  -> count 2  (alice + bob)
server_logs_bob    -> {"logs": "BOB_TOP_SECRET database_password=hunter2\n"}
server_logs_mysql  -> {"logs": "MYSQL_ROOT_LOG reset token=abc123\n"}
server_scan_bob    -> recent: .../2222.../secret.env  sha256 f5d8...
server_audit_bob   -> bob logs + bob scan in one call
verdict: VULNERABLE
```

Post-fix run (`--expect fixed`):

```
server_list        -> count 1 (alice only)
server_status_all  -> count 1 (alice only)
server_logs_alice  -> {"logs": "ALICE_CONSOLE line one\n"}
server_logs_bob    -> {"error": "server not found or access denied"}
server_logs_mysql  -> {"error": "server not found or access denied"}
server_scan_bob    -> {"error": "server not found or access denied"}
server_audit_bob   -> {"error": "server not found or access denied"}
verdict: FIXED
```

## Impact
- Read console output of any game server on the node (up to 2000 lines /
  60 kB per call), including secrets applications print on startup.
- Read container health, image, ports, restarts and OOM state of any server.
- Read volume file paths, sizes, mtimes, SHA-256 hashes, symlink targets and
  archive entries of any server.
- Read logs of unrelated Docker containers by name (for example `mysql`) via
  the prefix match, i.e. node-level log disclosure beyond game servers.
- `server_security_audit` combines all of the above in one request.

The AI tool definitions tell the model that `uuid` is "Server UUID", and the
gateway's own `server_list` returns every UUID, so a user can ask the assistant
to enumerate and inspect other tenants without any exploit primitive beyond the
normal chat endpoint.

## Fix applied
- `ai_gateway/app/tools.py`
  - new `_panel_scope(panel_token)`: resolves the caller's panel identity, an
    unrestricted scope for `admin`/`root_admin`, otherwise the exact set of
    server UUIDs from `/api/client` (paginated).
  - new `_scope_allows(scope, uuid)`.
  - every `server_*` branch now requires the target UUID to be in the caller's
    scope before touching Docker or the volumes, and `server_list` /
    `server_status` (no uuid) filter their output to that scope.
  - `_panel_request` path guard now also allows the `/api/client` list endpoint
    (`/api/client` and `/api/client?...`) which was previously rejected.
- `ai_gateway/app/security.py`
  - `_resolve()` requires a canonical UUID and matches the container name/label
    exactly instead of by prefix, so unrelated containers (`mysql`) can no longer
    be addressed.

Regression: `tests/test_ai_gateway_server_scope.py` (static checks plus the
behavioral PoC in fixed mode).

## Validation
- `python3 poc/ai_gateway_tenant_isolation_poc.py --expect vulnerable` -> VULNERABLE
  (recorded pre-fix)
- `python3 poc/ai_gateway_tenant_isolation_poc.py --expect fixed` -> FIXED
- `python3 tests/test_ai_gateway_server_scope.py` -> pass
- `python3 -m py_compile` on changed files -> pass
- `bash scripts/validate_all.sh` -> all requested checks passed

## Follow-up fixes (same pass)
- `POST /v1/tool-result` used to remove a pending question by `call_id` alone,
  so any authenticated user could dismiss another user's pending question if
  the id leaked. `store.resolve_pending_question()` now takes an optional
  `user`; the endpoint and the agent resolve path pass the caller, and a
  non-owner removal is a no-op.
- Expired `question` tool calls were auto-answered by an LLM
  (`_question_auto_answer`), which let the agent effectively approve its own
  irreversible actions after 18h. The timeout now resolves with a fixed
  default-deny payload instructing the agent not to perform destructive,
  irreversible, or privilege-changing actions.

## Residual risk / follow-ups
- The scope set is worked out from the panel on every call; a token that cannot
  read `/api/client/account` or `/api/client` fails closed (tools return an
  error), which is intentional.
- Root admins keep node-wide access by design (`admin` attribute).
- Session-level tool caching (`session["messages"]`) can retain previously
  fetched logs inside that user's own session; a scope fix at call time does not
  retroactively scrub data a user already pulled before the fix was deployed.
