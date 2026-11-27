# Panel preview

A dependency-free design preview for the DANEX panel. It runs the new monochrome
interface without installing Pterodactyl, Yarn packages, PHP, or a database.

    npm run dev

Open http://127.0.0.1:5177. The server uses only Node built-ins (Node 22+), watches
this directory, and reloads the page when a preview file changes.

Optional environment variables:

    PORT=5178 npm run dev
    HOST=0.0.0.0 npm run dev

## What this is

- `index.html` — representative dashboard: rail, top bar, fleet health, allocation,
  server list, activity, theme switch, and ⌘K command palette.
- `styles.css` — the monochrome design system: warm graphite/ivory tokens, hairline
  rules, restrained reveal/hover motion, light and dark themes, reduced-motion support.
- `app.js` — clock, theme persistence, mobile navigation, command palette.
- `server.mjs` — zero-dependency static server with live reload.

## Relationship to the real panel

The production React bundle still builds with the existing webpack setup:

    yarn build
    yarn build:production

`npm run dev` is intentionally a visual harness. It mirrors the tokens and motion
used by `resources/scripts/assets/css/GlobalStylesheet.ts` and the admin Blade
layout, so layout and theme changes can be reviewed before a full panel install.
