# Accessibility statement

This statement covers the panel frontend shipped under `panel_overrides/` — the
Danex-derived theme, the unblock portal, and the operator pages. It does not
cover upstream Pterodactyl components that Danex does not override, and it does
not cover nginx error pages served when the challenge or WAF layer blocks a
request.

## Target

The panel frontend aims at **WCAG 2.1 level AA**. Where a rule is not met, it is
listed as a known limitation below rather than left implied.

## What the theme does

- **Contrast**: the restrained monochrome palette is chosen so body text, muted
  text, and interactive borders hold at least 4.5:1 against their surfaces;
  large display text holds at least 3:1.
- **No colour-only signalling**: status is carried by text and icon as well as
  hue. A blocked, suspended, or challenged state is readable with colour
  perception differences and in greyscale.
- **Keyboard operation**: navigation, dialogs, and console controls are reachable
  and operable from the keyboard; focus styling is defined centrally in
  `resources/scripts/assets/css/GlobalStylesheet.ts` (`:focus-visible`) so a
  single change applies across the theme.
- **Reduced motion**: `prefers-reduced-motion` is honoured by the shared
  transition helpers (`elements/Fade.tsx`, `elements/Spinner.tsx`) and the
  animated surfaces they back.
- **Semantics**: landmarks, headings, and labelled controls are used on the
  override pages; decorative elements are not exposed to assistive technology.
- **Zoom and reflow**: layouts reflow without horizontal scrolling at 200% zoom
  on a 1280px viewport, except for the server console, which is a terminal grid.

## Known limitations

- The server console and the file editor are terminal-and-code surfaces. Their
  content is not meaningfully described to a screen reader beyond the raw text.
- The AI chat dock streams responses; long streamed messages interrupt
  screen-reader focus less predictably than static content.
- Upstream Pterodactyl views that Danex does not override keep upstream
  behaviour, including any upstream contrast or focus gaps.
- The unblock portal is a single short form and has not been tested with every
  screen reader / browser pairing.

## Reporting an accessibility problem

Open an issue with the `accessibility` label using the bug report template, or
send a normal issue if the template does not fit. Include the page or route, the
browser and assistive technology you used, and what you expected to be able to
do. Accessibility defects are triaged with the same weight as functional bugs;
they are not deferred to a "polish" backlog.
