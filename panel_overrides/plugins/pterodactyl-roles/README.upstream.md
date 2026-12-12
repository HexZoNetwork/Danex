<h1 align="center">Pterodactyl Roles</h1>

<p align="center">
  <b>Staff roles for the Pterodactyl panel: give your team admin access without making everyone a root admin.</b><br>
  Rename the roles, pick what each one may do from 47 permissions, and hand them out from one page.
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg">
  <img alt="CI" src="https://img.shields.io/badge/CI-install%20%2B%20phpunit-brightgreen">
  <img alt="Pterodactyl 1.12+" src="https://img.shields.io/badge/Pterodactyl-1.12%2B-0e4688">
  <img alt="Stock theme" src="https://img.shields.io/badge/theme-stock-lightgrey">
  <img alt="No frontend build" src="https://img.shields.io/badge/frontend%20build-not%20needed-62b47a">
</p>

<p align="center">
  <img src="docs/screenshots/roles.png" alt="The Roles page in the Pterodactyl admin area" width="860">
</p>

## What it does

Stock Pterodactyl has one kind of admin: a root admin who can do everything, including reading node
tokens and creating Application API keys. This add-on adds staff roles in between.

- **Roles page** (Admin → Roles): every role with its rank, member count and how many permissions it has.
  A second tab lists your staff and gives or takes roles by email or username.
- **One page per role**: rename it, then tick permissions in grouped boxes. Each group has a select-all
  box, and a filter finds a permission by name (`delete`, `nodes`, ...). One Save button.
- **47 permissions** over the admin area: overview, users, servers (details, build, startup, databases,
  mounts, suspend, reinstall, transfer, delete), nodes, locations, database hosts, mounts, nests and
  eggs, settings.
- **Customer servers**: a role can open any customer server read-only (console output, files, backups)
  or with full control (console, power, files), like a subuser with those rights.
- **Ranks**: staff only edit or delete users ranked below them, and only root admins make someone a
  root admin.
- **Closed by default**: an admin page that is not in the permission map (the Application API, the
  Roles page itself, anything a future panel version adds) stays root-admin only.
- The admin sidebar only shows the pages a staff member can open. With "Require 2FA: admins" in the
  panel settings, staff need 2FA too.

Root admins are not changed: they keep every permission and sit above every role. Only root admins
rename roles, change their permissions and hand them out.

| Roles | Members |
| --- | --- |
| ![Roles](docs/screenshots/roles.png) | ![Members](docs/screenshots/members.png) |
| **Editing a role** | **Filtering permissions** |
| ![Role editor](docs/screenshots/role-editor.png) | ![Filter](docs/screenshots/role-filter.png) |
| **A staff member's admin area** | **A customer server, read-only** |
| ![Staff admin](docs/screenshots/staff-admin.png) | ![View only](docs/screenshots/staff-view-only.png) |

## Install

Works on the stock theme of Pterodactyl **1.12 and later** (tested on 1.15.2 and 1.12.4). You need
shell access to the panel host. There is no frontend build.

```bash
git clone https://github.com/urLixin/pterodactyl-roles.git
cd pterodactyl-roles
sudo bash install.sh                            # panel in /var/www/pterodactyl
sudo bash install.sh --panel /srv/pterodactyl   # somewhere else
```

The installer:

1. Refuses to run if a file it would add already exists, or if the two files it patches do not look stock.
2. Backs up `config/app.php` and `app/Http/Requests/Admin/AdminFormRequest.php` to `.roles-addon/backup/` in the panel folder.
3. Adds the files under `src/` (listed in `.roles-addon/files.txt`) and changes one line in each patched file.
4. Runs the migration (table `staff_roles`, column `users.staff_role_id`) and `php artisan optimize:clear`.

It starts you with five roles: Helper, Support, Moderator, Developer and Manager. Rename them and change
what they may do under **Admin → Roles**. Nobody has a role until you give one out.

Staff open the admin area at `https://your-panel/admin`. The stock client area only shows its admin
link to root admins, so tell your staff to bookmark it.

## Uninstall

```bash
sudo bash install.sh --uninstall
```

This drops the `staff_roles` table and the `users.staff_role_id` column, restores the two patched files
byte for byte, and removes the added files. Everyone who only had a role loses admin access.

## How it hooks in

Only two stock lines change:

- `config/app.php` registers `Pterodactyl\Roles\RolesServiceProvider`.
- `AdminFormRequest::authorize()` accepts staff, not only root admins. By the time a form request runs,
  the admin middleware has already checked the route's permission.

Everything else goes through Laravel's container: the provider binds the stock admin middleware, 2FA
middleware, client server access middleware, server permission service and admin user controller to
subclasses in `app/Roles`, sets its own server policy, and puts a copy of `layouts/admin.blade.php`
(the sidebar) first in the view path. The stock files stay untouched.

The permission map lives in `src/app/Roles/Permissions.php`: `GROUPS` is the list of permissions,
`ROUTES` maps each admin controller action to one, and `DEFAULT_ROLES` is what a fresh install starts with.

## Manual install

If the installer says a file does not look stock (another add-on or theme changed it):

1. Copy everything under `src/` into the panel folder.
2. In `config/app.php`, add `Pterodactyl\Roles\RolesServiceProvider::class,` at the end of the `providers` list.
3. In `app/Http/Requests/Admin/AdminFormRequest.php`, make `authorize()` return
   `\Pterodactyl\Roles\Staff::isStaff($this->user());` instead of checking `root_admin`.
4. Run `php artisan migrate --force` and `php artisan optimize:clear`.

If your theme replaces `resources/views/layouts/admin.blade.php`, merge the sidebar conditions from
`src/resources/views/roles-addon/layouts/admin.blade.php` into it, or staff will see links that answer 403.

## Limits

- Buttons inside stock admin pages are not hidden: a staff member without `servers.create` still sees
  "Create New" on the server list and gets a 403 when they click it.
- The client area's server list has no "show other servers" switch for staff; they reach customer
  servers from the admin server list (the wrench icon) or by URL.
- Staff SFTP into customer servers is not covered; it stays owner, subuser and root admin only.
- One role per user.

## Development

`scripts/rig.sh` runs a stock panel, MySQL and Wings in Docker on `127.0.0.1:8215`:

```bash
scripts/rig.sh up          # MySQL, panel 1.15.2 (or: scripts/rig.sh up 1.12.4), Wings
scripts/rig.sh install     # run install.sh against it
scripts/rig.sh phpunit     # the add-on's tests in tests/php
scripts/rig.sh uninstall   # uninstall and compare with an untouched copy of the panel
scripts/rig.sh down
```

CI does the same on panel 1.15.2 and 1.12.4: install, php-cs-fixer, PHPUnit, uninstall and a diff
against the original source.

## License

MIT, see [LICENSE](LICENSE). Not affiliated with the Pterodactyl project.
