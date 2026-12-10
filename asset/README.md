# Danex logo set (review build)

Built from the supplied artwork:

  https://file.garden/agau7vjWMlJVLn3D/logo.jpg
  source saved as source/logo-source.png (1024x1024, white mark on solid black)

The black plate is removed by mapping luminance to alpha. The source background is
exactly #000000, so there is no fringe or grey haze; antialiased edges (6/255 and
up) survive as partial alpha. RGB is forced to pure white so the mark is a clean
single-colour asset.

Open preview.html in a browser to review everything on dark, light and checker
backgrounds at actual and 4x sizes.

## What was reshaped

The source canvas is optically centred by mass: the bounding box sits left of
centre (margins 129 left / 192 right) so the heavy right side has more room. The
trimmed icons below preserve that optical balance by centring on the alpha
centroid, not the bounding box. The untrimmed original is kept as
png/danex-logo-original-1024.png.

## Files

png/
  danex-logo-original-1024.png   exact supplied composition, transparent
  danex-mark-{1024,512,256,128,96,64,48,32,24,16}.png
                                 trimmed transparent mark, square canvas
  danex-badge-{1024,512,256,128,64,48,32}.png
                                 mark on #0a0908 rounded tile (radius 22.5%)
  danex-round-{512,256,128}.png  circular badge

svg/
  danex-logo.svg                 vector trace, fill #ffffff
  danex-logo-currentColor.svg    vector trace, fill currentColor
  safari-pinned-tab.svg          monochrome trace for Safari pinned tabs

favicons/
  favicon.ico                    transparent, 16/24/32/48/64
  favicon-{16,32,48}.png         transparent
  favicon-badge.ico              badge variant, 16/24/32/48/64
  favicon-badge-{16,32,48}.png   badge variant
  apple-touch-icon.png          180px opaque (iOS masks corners itself)
  apple-touch-icon-precomposed.png
  android-chrome-{192,512}.png   badge tile
  maskable-512x512.png           opaque, 58% mark inside the safe zone
  android-chrome-monochrome-512.png
  mstile-{70x70,150x150,310x310,310x150}.png
  manifest.json / site.webmanifest / browserconfig.xml
  safari-pinned-tab.svg

## Notes

- Use the transparent mark on dark surfaces (the panel UI). White on transparency
  is invisible on light tab bars, so favicon-badge.* is the same mark on the
  Danex #0a0908 tile for browsers that may render light chrome.
- The .ico files carry 16, 24, 32, 48 and 64 px layers.
- Vector fidelity: rendered at 1024, the trace overlaps the raster at 0.991 IoU
  (boundary error under a pixel). The enclosed counter in the mark is preserved
  as a hole through fill-rule evenodd.
- Nothing here is committed or wired into the panel yet.

## Rebuild

  /usr/bin/python3 asset/tools/build_logos.py

Requires Pillow and numpy; the vector trace uses contourpy (matplotlib dependency).

## Integration points found in the repo (not applied yet)

- panel_overrides/resources/views/layouts/admin.blade.php:10-16 and
  panel_overrides/resources/views/templates/wrapper.blade.php:12-18 reference
  /favicons/favicon.ico, favicon-16x16.png, favicon-32x32.png,
  apple-touch-icon.png, manifest.json, safari-pinned-tab.svg and
  browserconfig.xml. Those files would go to panel_overrides/public/favicons/
  (setup.sh currently only syncs public/assets, so pairing that directory is a
  small setup change).
- panel_overrides/resources/scripts/components/auth/LoginFormContainer.tsx:83
  uses /assets/svgs/pterodactyl.svg inside a 46px plate (28px image).
- panel_overrides/resources/scripts/components/NavigationBar.tsx:175 renders
  the "DANEX Fleet control" text brand.
- README.md currently has no logo image; the badge PNG works on both GitHub
  themes.
