# Plan

Staff roles for a stock Pterodactyl panel (1.12+): root admins create the staff structure, every
other staff member gets one role and reaches only the admin pages and customer servers that role
allows.

## How it hooks in (two one-line patches)
- `config/app.php`: registers `Pterodactyl\Roles\RolesServiceProvider`.
- `app/Http/Requests/Admin/AdminFormRequest.php`: admin forms accept staff, not only root admins
  (the route-level check has already run by then).

Everything else is swapped in through Laravel's container from the provider, so the stock files stay
untouched: the admin middleware, the 2FA middleware, the client server access middleware, the
server policy, the server permission service, the client server list and the admin user controller.
The admin sidebar comes from a copy of `layouts/admin.blade.php` that the provider puts first in
the view path.

## Rules
- Root admins have every permission, edit role names and permissions, and give or take roles.
- Staff reach an admin route only when the route maps to a permission their role has. A route
  missing from the map is root-only, so a new admin page stays closed until someone maps it.
- Staff only edit or delete users ranked below them and can never grant root admin.
- Customer servers: "view" gives read-only subuser permissions, "control" gives full control.
- Uninstall rolls back the migration and restores the two patched files byte for byte.

## Layout
`/admin/roles` has two tabs: Members (who has which role, assign form) and Roles (one card per role
with its member and permission count). Each role opens on its own page `/admin/roles/{role}`:
name, then the permissions in grouped boxes with a select-all per group and a filter, one Save.

## Tests
- Stock 1.15.2 and 1.12.4 via `scripts/rig.sh` (MySQL + panel in Docker).
- PHPUnit in the panel: route map covers every stock admin route, staff access matrix, rank rules,
  root-admin escalation blocked, customer server view vs control, role rename.
- install, uninstall, byte-compare against a pristine tree.
