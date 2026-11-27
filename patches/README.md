# Upstream patches

These patches are for components that live outside this repository (for example
the Wings daemon). Apply them to the matching upstream source tree, rebuild, and
redeploy the affected service.

## wings-console-permission.patch

- Target: `pterodactyl/wings` (verified against `d99a777`, the current `1.x` Wings head).
- Problem: Wings grants `websocket.connect` to every authenticated user on a
  server, then forwards `ConsoleOutputEvent` to every connected socket. A subuser
  who is denied `control.console` can still open the socket and read the full
  console stream (credentials, command output, startup errors).
- Fix: gate `ConsoleOutputEvent` on `control.console` in `SendJson`, matching the
  existing gates for install, backup, and transfer events.
- Apply:

  ```
  cd /path/to/wings
  git apply /path/to/Danex/patches/wings-console-permission.patch
  go build ./...
  ```

- Rollback: `git apply -R patches/wings-console-permission.patch` (or `git checkout -- router/websocket/websocket.go`).

Manual equivalent (if not using `git apply`) — in `router/websocket/websocket.go`,
inside `func (h *Handler) SendJson`, add before the backup-event check:

```go
	// Console output must not leak to users who cannot actually use the console.
	// websocket.connect is granted to every user, including subusers denied
	// control.console, so without this gate they receive the full console stream.
	if v.Event == server.ConsoleOutputEvent {
		if !j.HasPermission(PermissionSendCommand) {
			return nil
		}
	}
```
