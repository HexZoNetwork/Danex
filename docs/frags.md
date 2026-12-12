# Frags

Frags are small, manifest-driven extensions for the Danex panel. A Frag lives in `frags/<id>/`, is described by `frag.json`, and is controlled from **Admin -> Frags**.

A Frag is not limited to one trick. Every Frag type can register CSS/JS assets, inject HTML or PHP into panel pages, read saved settings, serve admin pages, run boot code, and register authenticated admin routes. The `type` field describes the Frag's main purpose; it does not restrict what the Frag can do.

## How a Frag runs

1. The panel scans `panel/frags/*/frag.json`.
2. `storage/app/frags/state.json` decides which Frags are enabled.
3. Enabled Frags are ordered by `priority` (lowest first, then by id).
4. Assets are registered for `@fragsStyles` and `@fragsScripts`.
5. Each enabled Frag's `boot` file runs.
6. Each enabled Frag's `routes` file is loaded as an authenticated admin route group.
7. When a page renders, injection files run at the requested hook target.
8. Admin views and menu entries are exposed for Frags that declare them.

A disabled Frag contributes nothing: no assets, no boot, no routes, no injection, no admin menu.

### Blade directives

The panel and admin layouts call these directives. If you maintain a custom layout, include them in the matching positions.

| Directive | Renders |
| :-- | :-- |
| `@fragsStyles` | Enabled Frag CSS assets |
| `@fragsScripts` | Enabled Frag JS assets |
| `@fragsHead` | `head` injections |
| `@fragsBodyStart` | `bodyStart` injections |
| `@fragsBodyEnd` | `bodyEnd` injections |
| `@fragsLoginHead` | `loginHead` injections on `auth.*` routes |
| `@fragsLoginBodyStart` | `loginBodyStart` injections on `auth.*` routes |
| `@fragsLoginBodyEnd` | `loginBodyEnd` injections on `auth.*` routes |
| `@fragsAdminHead` | `adminHead` injections in the admin layout |
| `@fragsAdminBodyStart` | `adminBodyStart` injections in the admin layout |
| `@fragsAdminBodyEnd` | `adminBodyEnd` injections in the admin layout |

## Directory layout

```text
frags/my-frag/
├── frag.json
├── theme.css
├── boot.php
├── routes.php
├── admin/
│   └── view.php
└── inject/
    ├── head.html
    └── body-end.php
```

Only `frag.json` is required. Every path in the manifest must resolve inside the Frag directory; absolute paths, `..` segments, and symlinks that escape the directory are rejected.

## Manifest reference

```json
{
  "id": "my-frag",
  "name": "My Frag",
  "version": "1.0.0",
  "type": "theme",
  "description": "What this Frag does.",
  "author": "You",
  "priority": 10,
  "settings": {
    "accent": "#7cd8ff"
  },
  "assets": {
    "css": ["theme.css"],
    "js": ["theme.js"]
  },
  "inject": {
    "head": ["inject/head.html"],
    "bodyEnd": ["inject/body-end.php"]
  },
  "headers": {
    "X-Content-Type-Options": "nosniff"
  },
  "boot": "boot.php",
  "routes": "routes.php",
  "admin": {
    "view": "admin/view.php",
    "permission": "frags.view",
    "menu": {
      "label": "My Frag",
      "icon": "fa-puzzle-piece"
    }
  }
}
```

| Field | Required | Type | Meaning |
| :-- | :--: | :-- | :-- |
| `id` | Yes | string | Lowercase slug, 2-64 chars, `[a-z0-9._-]`, starts with a letter or digit. Must match the directory name. |
| `name` | Yes | string | Display name. |
| `version` | Yes | string | Free-form version string. |
| `type` | Yes | string | `theme`, `security`, `tool`, or `plugin`. |
| `description` | No | string | Short description for the Frags list. |
| `author` | No | string | Author or maintainer. |
| `priority` | No | integer | `0`-`1000`, default `10`. Lower runs first. |
| `settings` | No | object | Default settings merged with saved values. |
| `assets.css` | No | string[] | Stylesheets served from the Frag. |
| `assets.js` | No | string[] | Scripts served from the Frag. |
| `inject` | No | object | HTML/PHP files by hook target. |
| `headers` | No | object | Response headers for `security` Frags. |
| `boot` | No | string | PHP file run when the Frag is enabled. |
| `routes` | No | string | PHP route file loaded under the Frag's admin prefix. |
| `admin.view` | No | string | PHP view served at `/admin/frags/<id>`. |
| `admin.permission` | No | string | Permission required to open the view and see the menu entry. |
| `admin.menu` | No | object | Sidebar entry: `label` and optional Font Awesome `icon`. Requires `admin.view`. |

`admin.menu.icon` must be a Font Awesome class such as `fa-signal` or `fa-puzzle-piece`. If omitted, `fa-puzzle-piece` is used.

## Injection hooks

Injection is the core extension point. It works for **every** Frag type. A theme, security pack, tool, or plugin can all use `inject`.

```json
{
  "inject": {
    "head": ["inject/head.html"],
    "bodyStart": ["inject/body-start.html"],
    "bodyEnd": ["inject/body-end.php"],
    "loginHead": ["inject/login-head.html"],
    "loginBodyStart": ["inject/login-body-start.php"],
    "loginBodyEnd": ["inject/login-body-end.php"],
    "adminHead": ["inject/admin-head.html"],
    "adminBodyStart": ["inject/admin-body-start.php"],
    "adminBodyEnd": ["inject/admin-body-end.php"]
  }
}
```

| Target | Where it renders | Pages |
| :-- | :-- | :-- |
| `head` | Just before `</head>` | Every page using the panel wrapper or admin layout |
| `bodyStart` | Immediately after `<body>` | Every page using the panel wrapper or admin layout |
| `bodyEnd` | Just before `</body>` | Every page using the panel wrapper or admin layout |
| `loginHead` | Just before `</head>` | Login, register, and password-reset routes (`auth.*`) |
| `loginBodyStart` | Immediately after `<body>` | Login, register, and password-reset routes |
| `loginBodyEnd` | Just before `</body>` | Login, register, and password-reset routes |
| `adminHead` | Just before `</head>` | Admin layout pages |
| `adminBodyStart` | Immediately after `<body>` | Admin layout pages |
| `adminBodyEnd` | Just before `</body>` | Admin layout pages |

### Ordering

Injection files run in Frag priority order, then in manifest array order. A Frag with `priority: 5` renders before a Frag with `priority: 10`. If two Frags share a priority, the lower id renders first.

### HTML files

`.html` and `.htm` files are inserted as raw HTML. They are not parsed by Blade and they are not escaped. Use them for markup, comments, meta tags, or inline styles.

```html
<meta name="danex-frag" content="my-frag">
```

### PHP files

`.php` files execute inside the panel process and their output is inserted at the target. The file receives these variables:

| Variable | Value |
| :-- | :-- |
| `$frag` | The `Pterodactyl\Frags\Frag` instance. |
| `$manager` | The `FragManager`. |
| `$hooks` | The `Hooks` registry. |
| `$assets` | The `FragAssets` registry. |
| `$settings` | Manifest defaults merged with saved settings. |
| `$target` | The current hook name, such as `bodyEnd`. |

```php
<?php $accent = (string) ($settings['accent'] ?? '#7cd8ff'); ?>
<style>:root { --frag-accent: <?= e($accent) ?>; }</style>
<div data-frag="<?= e($frag->id) ?>" hidden></div>
```

Use `$frag->id` (a property), `$frag->name()`, `$frag->type()`, `$frag->version()`, `$frag->settings()`, and `$frag->enabled` as needed.

### Login and admin targeting

The login hooks are active only when the current route name matches `auth.*`. The admin hooks are active only in `layouts.admin`. Generic hooks such as `head`, `bodyStart`, and `bodyEnd` are active on both the frontend wrapper and the admin layout.

This means a theme can send CSS to the login page with `loginHead` or to the whole panel with `head`, without needing a separate theme type.

### Path and size rules

- Injection entries must point at an existing file inside the Frag.
- `.php`, `.html`, and `.htm` are treated as source files. Other extensions are injected as raw HTML, and the SDK validator warns about them.
- Each PHP injection file runs with output buffering. Exceptions are logged and that file is skipped; they do not break the page.
- A single injection file or rendered output is capped at 8 MB.
- Total injected output per target is capped at 8 MB.

## Settings

`settings` provides defaults. The panel stores per-Frag overrides in `storage/app/frags/settings/<id>.json`. The runtime value is:

```text
manifest defaults <- saved settings
```

Saved keys win. Top-level keys are merged; when a saved value is a nested object or array it replaces that manifest default instead of being deeply merged. The merged result is available as `$settings` in boot files, route files, admin views, and PHP injection files.

Example manifest defaults:

```json
{
  "settings": {
    "accent": "#7cd8ff",
    "showBadge": true
  }
}
```

Edit saved settings from **Admin -> Frags -> Settings**. The form accepts a JSON object. Invalid JSON is rejected. The defaults in `frag.json` are restored when the saved file is removed.

## Routes

A `routes` file is loaded as an authenticated admin route group:

- Prefix: `/admin/frags/<id>`
- Name prefix: `frags.<id>.`
- Middleware: `web`, `auth.session`, `RequireTwoFactorAuthentication`, `AdminAuthenticate`

The route file receives `$frag`, `$manager`, `$hooks`, `$assets`, and `$settings` in scope.

```php
<?php

use Illuminate\Support\Facades\Route;

Route::get('/', static fn () => response()->json([
    'frag' => $frag->id,
    'enabled' => $frag->enabled,
]))->name('index');

Route::post('/refresh', static function () use ($frag, $settings) {
    return response()->json([
        'frag' => $frag->id,
        'refreshSeconds' => (int) ($settings['refreshSeconds'] ?? 30),
    ]);
})->name('refresh');
```

The example above exposes:

- `GET /admin/frags/my-frag` named `frags.my-frag.index`
- `POST /admin/frags/my-frag/refresh` named `frags.my-frag.refresh`

Route files are evaluated when the Frag is enabled. After enabling or disabling Frags, or adding or removing a routes file, clear the route cache and rebuild it if the deployment uses route caching:

```bash
php artisan route:clear
php artisan route:cache
```

## Admin view and menu

`admin.view` is served at `/admin/frags/<id>` for an enabled Frag. If `admin.permission` is set, the viewer must hold that permission (root admins always pass). The same permission gates the sidebar menu entry.

`admin.menu` adds a sidebar item under **Admin -> Frags**:

```json
{
  "admin": {
    "view": "admin/view.php",
    "permission": "frags.view",
    "menu": {
      "label": "Fleet Stats",
      "icon": "fa-signal"
    }
  }
}
```

The menu entry links to the Frag's admin view. Tools that need extra pages or JSON endpoints should declare a `routes` file.

The admin view itself is raw PHP. It can use `$frag`, `$manager`, `$hooks`, `$assets`, and `$settings`.

## Frag types

`type` is a label that describes the Frag's main job. Assets, injection, settings, boot, routes, and admin pages are available to every type.

### Theme

A theme usually ships CSS and might inject markup into the panel shell.

```json
{
  "id": "my-aurora",
  "name": "My Aurora",
  "version": "1.0.0",
  "type": "theme",
  "priority": 10,
  "settings": {
    "accent": "#7cd8ff"
  },
  "assets": {
    "css": ["theme.css"]
  },
  "inject": {
    "head": ["inject/head.html"],
    "bodyEnd": ["inject/body-end.php"]
  }
}
```

Use `loginHead` when the theme should also style the login page. Use `adminHead` for admin-only overrides.

### Security

A security Frag adds response headers. Headers are applied to web responses for enabled `security` Frags only. Names are validated and CRLF characters are stripped from values.

```json
{
  "id": "strict-headers",
  "name": "Strict Headers",
  "version": "1.0.0",
  "type": "security",
  "priority": 20,
  "headers": {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY"
  }
}
```

A security Frag can also use `inject` to add a CSP nonce, a banner, or a verification meta tag.

### Tool

A tool adds an admin page and optionally an admin menu entry and routes.

```json
{
  "id": "fleet-stats",
  "name": "Fleet Stats",
  "version": "1.0.0",
  "type": "tool",
  "priority": 20,
  "settings": {
    "refreshSeconds": 30
  },
  "admin": {
    "view": "admin/view.php",
    "permission": "frags.view",
    "menu": {
      "label": "Fleet Stats",
      "icon": "fa-signal"
    }
  }
}
```

Tools can also ship `routes` for JSON endpoints, `inject` for panel-wide UI, and `boot` for hooks.

### Plugin

A plugin runs PHP on boot and is the right type for hooks, event listeners, or background data preparation.

```json
{
  "id": "announce",
  "name": "Announce",
  "version": "1.0.0",
  "type": "plugin",
  "priority": 30,
  "settings": {
    "label": "FRAGS"
  },
  "boot": "boot.php",
  "routes": "routes.php",
  "inject": {
    "bodyEnd": ["inject/body-end.php"]
  }
}
```

```php
<?php

$assets->addStyle($manager->assetUrl($frag, 'announce.css'));

$hooks->addAction('frags.booted', static function () use ($frag): void {
    logger()->debug('Frag booted', ['frag' => $frag->id]);
});
```

## Assets

`assets.css` and `assets.js` are registered automatically when a Frag is enabled. They render through `@fragsStyles` and `@fragsScripts` in the panel and admin layouts.

Asset URLs are public and follow this shape:

```text
/frags/assets/<id>/<path>
```

Allowed asset extensions are `css`, `js`, `png`, `jpg`, `jpeg`, `gif`, `svg`, `webp`, `woff`, `woff2`, `ttf`, `otf`, and `map`. The asset serving cap is 8 MB per file. PHP files are never served as assets.

If you need to add an asset from boot code, use:

```php
$assets->addStyle($manager->assetUrl($frag, 'extra.css'));
$assets->addScript($manager->assetUrl($frag, 'extra.js'));
```

## Boot files

`boot` runs once per request while the Frag is enabled, before injection and route dispatch. It receives `$frag`, `$manager`, `$hooks`, `$assets`, and `$settings`.

The default boot file is `boot.php`. If the manifest declares a different filename, that file is used.

Use boot files for:

- registering hooks
- adding assets conditionally
- reading settings and preparing shared data
- registering callbacks that should not run on every injection

## Headers

Only `security` Frags contribute headers. Header names must use letters, digits, and hyphens. Header values are scalar and have `\r` and `\n` removed before they are set. Headers are applied by `FragHeadersMiddleware` on the `web` middleware group.

## Security model

- A Frag is executable panel code. Only install Frags you trust.
- PHP in `boot`, `routes`, admin views, and injection files runs with panel privileges.
- HTML injection is raw. It is not escaped and it is not Blade.
- Every manifest path is checked with realpath containment. Symlinks outside the Frag directory are rejected.
- The SDK rejects path traversal, unsafe injection targets, missing files, CRLF header injection, invalid priorities, and malformed settings.
- Injection exceptions are logged and skipped. They do not expose a stack trace to the page.
- Asset and injection output is capped at 8 MB.
- Disable a Frag immediately from **Admin -> Frags** if it misbehaves. Disabled Frags contribute no code, assets, routes, or markup.
- Frags are global panel extensions. They are not per-server plugins and they do not run inside game servers.

## State and storage

- Enabled state: `storage/app/frags/state.json`
- Per-Frag settings: `storage/app/frags/settings/<id>.json`
- Uploaded bundle limit: 20 MB, `.zip` only
- Asset serving cap: 8 MB per file
- Injection output cap: 8 MB per target

## SDK

The companion SDK at `SDK-Danex` provides a zero-dependency CLI:

```bash
danex-frags new theme my-aurora
danex-frags validate my-aurora
danex-frags pack my-aurora
danex-frags install my-aurora --panel /var/www/pterodactyl
danex-frags list --panel /var/www/pterodactyl
```

The validator checks:

- manifest shape, id, name, version, and type
- asset paths and extensions
- injection targets, paths, and source extensions
- priority range and settings type
- header names and CRLF values
- boot, routes, admin view, admin permission, and admin menu fields
- path safety for every declared file

`pack` includes nested files such as `inject/` and `admin/` in the ZIP. `install` copies the Frag and leaves it disabled until an administrator enables it.

## Examples

The repository ships four examples under `panel_overrides/frags`:

- `danex-aurora`: theme with CSS, a head meta tag, and a PHP body-end accent override
- `security-headers`: security headers
- `fleet-stats`: tool with an admin view, permission, menu entry, priority, and settings
- `plugin-announce`: plugin with boot code, settings, and a body-end injection

Run `danex-frags validate` against any example to see the expected manifest shape.

## Troubleshooting

**Injection does not appear**

Check that the Frag is enabled in `storage/app/frags/state.json` or **Admin -> Frags**. Check that the manifest target name is one of the nine supported names. Check `storage/logs/laravel.log` for `Frag injection failed`.

**Login injection appears on every page**

Only `loginHead`, `loginBodyStart`, and `loginBodyEnd` are restricted to `auth.*`. The generic `head`, `bodyStart`, and `bodyEnd` hooks are intentionally global.

**Admin menu entry is missing**

The Frag must be enabled, declare `admin.view`, and declare `admin.menu`. The viewer must hold `frags.view` and any `admin.permission` set by the Frag.

**Routes return 404 after enabling**

Run `php artisan route:clear`. If the deployment uses `php artisan route:cache`, closure routes cannot be cached; use class-based actions or skip route caching.

**Settings changes do not apply**

Check that the settings form contains a valid JSON object. The runtime merges manifest defaults with saved settings, and saved keys win.
