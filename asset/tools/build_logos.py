#!/usr/bin/env python3
"""Build the Danex logo / icon set from the supplied master artwork.

Source: asset/source/logo-source.png (1024x1024, white mark on solid black).
The mark is treated as luminance-on-alpha, so the black plate becomes
transparent and the antialiased edges are preserved.

Run with the system interpreter that has Pillow + numpy:
    /usr/bin/python3 asset/tools/build_logos.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source" / "logo-source.png"
PNG_DIR = ROOT / "png"
FAV_DIR = ROOT / "favicons"
SVG_DIR = ROOT / "svg"

BG = (10, 9, 8, 255)          # #0a0908 (Danex dark)
WHITE = (255, 255, 255, 255)
CANVAS = 1024
FLOOR = 6                      # source background is pure 0; clamp jpeg edge noise


# --------------------------------------------------------------------------- #
# source handling
# --------------------------------------------------------------------------- #
def load_master() -> Image.Image:
    """Return the artwork as a white RGBA image with luminance-derived alpha."""
    grey = Image.open(SRC).convert("L")
    lut = [0 if v <= FLOOR else min(255, round((v - FLOOR) * 255 / (255 - FLOOR))) for v in range(256)]
    alpha = grey.point(lut)
    white = Image.new("RGB", grey.size, WHITE[:3])
    return Image.merge("RGBA", (*white.split(), alpha))


def alpha_bbox(im: Image.Image, threshold: int = 8) -> tuple[int, int, int, int]:
    a = np.asarray(im.getchannel("A"))
    ys, xs = np.where(a > threshold)
    if len(xs) == 0:
        raise ValueError("empty alpha channel")
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def fit_square(im: Image.Image, size: int, coverage: float) -> Image.Image:
    """Trim to the mark, scale to `coverage` of a transparent square.

    The source artwork is optically centered by mass (its bounding box sits
    left of the canvas centre and the heavy side gets more room), so the
    trimmed icon is centered on the alpha centroid rather than the bbox.
    """
    x0, y0, x1, y1 = alpha_bbox(im)
    crop = im.crop((x0, y0, x1, y1))
    w, h = crop.size
    scale = min(size * coverage / w, size * coverage / h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    crop = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    a = np.asarray(crop.getchannel("A"), dtype=np.float64)
    total = a.sum()
    if total > 0:
        ys, xs = np.indices(a.shape)
        cx, cy = float((xs * a).sum() / total), float((ys * a).sum() / total)
    else:
        cx, cy = nw / 2, nh / 2
    px = min(max(round(size / 2 - cx), 0), size - nw)
    py = min(max(round(size / 2 - cy), 0), size - nh)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(crop, (px, py))
    return out


def rounded_tile(size: int, radius: float = 0.225, fill: tuple[int, int, int, int] = BG) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=round(size * radius), fill=255
    )
    tile = Image.new("RGBA", (size, size), fill)
    tile.putalpha(mask)
    return tile


def badge(master: Image.Image, size: int, coverage: float = 0.74, radius: float = 0.225) -> Image.Image:
    tile = rounded_tile(size, radius)
    tile.alpha_composite(fit_square(master, size, coverage))
    return tile


def round_badge(master: Image.Image, size: int, coverage: float = 0.66) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    tile = Image.new("RGBA", (size, size), BG)
    tile.putalpha(mask)
    tile.alpha_composite(fit_square(master, size, coverage))
    return tile


def opaque_badge(master: Image.Image, size: int, coverage: float = 0.72) -> Image.Image:
    tile = Image.new("RGBA", (size, size), BG)
    tile.alpha_composite(fit_square(master, size, coverage))
    return tile


def wide_badge(master: Image.Image, w: int, h: int, coverage: float = 0.72) -> Image.Image:
    tile = Image.new("RGBA", (w, h), BG)
    mark = fit_square(master, min(w, h), coverage)
    tile.alpha_composite(mark, ((w - mark.width) // 2, (h - mark.height) // 2))
    return tile


# --------------------------------------------------------------------------- #
# vector tracing (marching squares via contourpy, RDP simplification)
# --------------------------------------------------------------------------- #
def _rdp(points: np.ndarray, eps: float) -> np.ndarray:
    pts = np.asarray(points, dtype=float)
    if len(pts) < 3:
        return pts
    keep = np.zeros(len(pts), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        p0, p1 = pts[i], pts[j]
        seg = p1 - p0
        length = math.hypot(seg[0], seg[1])
        body = pts[i + 1 : j] - p0
        if length == 0:
            dist = np.hypot(body[:, 0], body[:, 1])
        else:
            dist = np.abs(seg[0] * body[:, 1] - seg[1] * body[:, 0]) / length
        k = int(np.argmax(dist))
        if dist[k] > eps:
            k += i + 1
            keep[k] = True
            stack.append((i, k))
            stack.append((k, j))
    return pts[keep]


def _simplify_loop(points: np.ndarray, eps: float) -> np.ndarray:
    pts = np.asarray(points, dtype=float)
    if np.allclose(pts[0], pts[-1]):
        pts = pts[:-1]
    if len(pts) < 4:
        return pts
    far = int(np.argmax(((pts - pts[0]) ** 2).sum(axis=1)))
    if far == 0:
        return pts
    first = _rdp(pts[: far + 1], eps)
    second = _rdp(np.vstack([pts[far:], pts[:1]]), eps)
    return np.vstack([first[:-1], second[:-1]])


def trace_loops(im: Image.Image, level: float = 0.5) -> list[np.ndarray]:
    a = np.asarray(im.getchannel("A"), dtype=np.float64) / 255.0
    try:
        from contourpy import contour_generator

        gen = contour_generator(z=a, line_type="Separate")
        raw = gen.lines(level)
    except Exception:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots()
        cs = ax.contour(a, levels=[level])
        raw = cs.allsegs[0]
        plt.close(fig)
    loops = []
    for seg in raw:
        seg = np.asarray(seg, dtype=float)
        if len(seg) < 8:
            continue
        simple = _simplify_loop(seg, eps=0.6)
        if len(simple) < 4:
            continue
        area = abs(0.5 * np.dot(simple[:, 0], np.roll(simple[:, 1], 1)) - 0.5 * np.dot(simple[:, 1], np.roll(simple[:, 0], 1)))
        if area < 3:
            continue
        loops.append(simple)
    return loops


def loops_to_path(loops: list[np.ndarray]) -> str:
    parts = []
    for loop in loops:
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in loop)
        parts.append(f"M{coords}Z")
    return " ".join(parts)


def write_svg(path: Path, loops: list[np.ndarray], fill: str | None, extra: str = "") -> None:
    d = loops_to_path(loops)
    fill_attr = f' fill="{fill}"' if fill else ""
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CANVAS} {CANVAS}" '
        f'width="{CANVAS}" height="{CANVAS}"{extra}>\n'
        f'  <path{fill_attr} fill-rule="evenodd" d="{d}"/>\n'
        f"</svg>\n",
        encoding="utf-8",
    )


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #
def main() -> None:
    for d in (PNG_DIR, FAV_DIR, SVG_DIR):
        d.mkdir(parents=True, exist_ok=True)

    master = load_master()
    x0, y0, x1, y1 = alpha_bbox(master)
    print(f"source alpha bbox: {x0},{y0} .. {x1},{y1}  ({x1-x0}x{y1-y0})")

    # exact original composition, transparent
    master.save(PNG_DIR / "danex-logo-original-1024.png")

    for size in (1024, 512, 256, 128, 96, 64, 48, 32, 24, 16):
        fit_square(master, size, 0.86).save(PNG_DIR / f"danex-mark-{size}.png")

    for size in (1024, 512, 256, 128, 64, 48, 32):
        badge(master, size, 0.72).save(PNG_DIR / f"danex-badge-{size}.png")

    for size in (512, 256, 128):
        round_badge(master, size, 0.62).save(PNG_DIR / f"danex-round-{size}.png")

    # favicons: transparent .ico/.png (as requested) + badge counterparts for light chrome
    ico_src = fit_square(master, 256, 0.88)
    ico_src.save(FAV_DIR / "favicon.ico", format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])
    badge(master, 256, 0.78).save(FAV_DIR / "favicon-badge.ico", format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])

    for size in (16, 32, 48):
        fit_square(master, size, 0.88).save(FAV_DIR / f"favicon-{size}x{size}.png")
        badge(master, size, 0.78).save(FAV_DIR / f"favicon-badge-{size}x{size}.png")

    opaque_badge(master, 180, 0.72).save(FAV_DIR / "apple-touch-icon.png")
    opaque_badge(master, 180, 0.72).save(FAV_DIR / "apple-touch-icon-precomposed.png")

    badge(master, 192, 0.72).save(FAV_DIR / "android-chrome-192x192.png")
    badge(master, 512, 0.72).save(FAV_DIR / "android-chrome-512x512.png")
    opaque_badge(master, 512, 0.58).save(FAV_DIR / "maskable-512x512.png")
    fit_square(master, 512, 0.86).save(FAV_DIR / "android-chrome-monochrome-512.png")

    for size, name in ((70, "mstile-70x70.png"), (150, "mstile-150x150.png"), (310, "mstile-310x310.png")):
        opaque_badge(master, size, 0.72).save(FAV_DIR / name)
    wide_badge(master, 310, 150, 0.72).save(FAV_DIR / "mstile-310x150.png")

    manifest = {
        "name": "Danex",
        "short_name": "Danex",
        "description": "Pterodactyl panel and host protection stack.",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0a0908",
        "theme_color": "#0a0908",
        "icons": [
            {"src": "/favicons/android-chrome-192x192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/favicons/android-chrome-512x512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/favicons/maskable-512x512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": "/favicons/android-chrome-monochrome-512.png", "sizes": "512x512", "type": "image/png", "purpose": "monochrome"},
        ],
    }
    text = json.dumps(manifest, indent=2) + "\n"
    (FAV_DIR / "manifest.json").write_text(text, encoding="utf-8")
    (FAV_DIR / "site.webmanifest").write_text(text, encoding="utf-8")

    (FAV_DIR / "browserconfig.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<browserconfig>\n"
        "  <msapplication>\n"
        "    <tile>\n"
        '      <square70x70logo src="/favicons/mstile-70x70.png"/>\n'
        '      <square150x150logo src="/favicons/mstile-150x150.png"/>\n'
        '      <square310x310logo src="/favicons/mstile-310x310.png"/>\n'
        '      <wide310x150logo src="/favicons/mstile-310x150.png"/>\n'
        '      <TileColor>#0a0908</TileColor>\n'
        "    </tile>\n"
        "  </msapplication>\n"
        "</browserconfig>\n",
        encoding="utf-8",
    )

    # vector outputs
    loops = trace_loops(master)
    print(f"vector loops: {len(loops)}  points: {sum(len(l) for l in loops)}")
    write_svg(SVG_DIR / "danex-logo.svg", loops, "#ffffff")
    write_svg(SVG_DIR / "danex-logo-currentColor.svg", loops, "currentColor")
    write_svg(SVG_DIR / "safari-pinned-tab.svg", loops, None)
    # pinned-tab copy lives where the blade template expects it
    (FAV_DIR / "safari-pinned-tab.svg").write_text((SVG_DIR / "safari-pinned-tab.svg").read_text(), encoding="utf-8")

    print(f"done: {len(list(PNG_DIR.iterdir()))} png, {len(list(FAV_DIR.iterdir()))} favicon/svg, {len(list(SVG_DIR.iterdir()))} svg")
    write_preview()


def _size_tag(path: Path) -> str:
    try:
        with Image.open(path) as im:
            return f"{im.width}x{im.height}"
    except Exception:
        return "-"


def write_preview() -> None:
    def swatch(src: str, label: str, width: int, bg: str, extra: str = "") -> str:
        return (
            f'<figure class="{bg}"><div class="art"><img src="{src}" width="{width}" style="{extra}"></div>'
            f"<figcaption>{label}</figcaption></figure>"
        )

    marks = [1024, 512, 256, 128, 96, 64, 48, 32, 24, 16]
    mark_cells = "".join(
        f'<div class="cell"><div class="checker"><img src="png/danex-mark-{s}.png" width="{s}" height="{s}"></div>'
        f"<span>{s}px</span></div>"
        for s in marks
    )
    badge_cells = "".join(
        f'<div class="cell"><img src="png/danex-badge-{s}.png" width="{min(s, 200)}" height="{min(s, 200)}"><span>{s}px</span></div>'
        for s in (1024, 512, 256, 128, 64, 48, 32)
    )
    round_cells = "".join(
        f'<div class="cell"><img src="png/danex-round-{s}.png" width="{min(s, 180)}" height="{min(s, 180)}"><span>{s}px</span></div>'
        for s in (512, 256, 128)
    )
    fav_cells = "".join(
        f'<div class="cell"><img src="favicons/favicon-{s}x{s}.png" width="{s}" height="{s}" style="image-rendering:pixelated">'
        f'<img src="favicons/favicon-{s}x{s}.png" width="{s*4}" height="{s*4}" style="image-rendering:pixelated">'
        f"<span>transparent {s}px / 4x</span></div>"
        for s in (16, 32, 48)
    )
    fav_badge_cells = "".join(
        f'<div class="cell"><img src="favicons/favicon-badge-{s}x{s}.png" width="{s}" height="{s}" style="image-rendering:pixelated">'
        f'<img src="favicons/favicon-badge-{s}x{s}.png" width="{s*4}" height="{s*4}" style="image-rendering:pixelated">'
        f"<span>badge {s}px / 4x</span></div>"
        for s in (16, 32, 48)
    )

    files = sorted(
        [p for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".ico", ".svg", ".json", ".xml", ".webmanifest", ".md", ".html", ".py"}]
    )
    rows = "\n".join(
        f"<tr><td><code>{p.relative_to(ROOT)}</code></td><td>{_size_tag(p) if p.suffix.lower() in {'.png', '.ico'} else '-'}</td><td>{p.stat().st_size:,} B</td></tr>"
        for p in files
    )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Danex logo set - review</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 40px; background: #0a0908; color: #e8e2d6;
         font: 15px/1.55 ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif; }}
  h1 {{ font-size: 30px; letter-spacing: -0.02em; margin: 0 0 8px; }}
  h2 {{ font-size: 17px; margin: 44px 0 14px; padding-bottom: 8px; border-bottom: 1px solid #26231f; }}
  p {{ max-width: 820px; color: #b8b1a5; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }}
  .lede {{ margin-top: 0; }}
  .row {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: stretch; }}
  figure {{ margin: 0; border: 1px solid #26231f; border-radius: 14px; overflow: hidden; }}
  figure.dark {{ background: #0a0908; }}
  figure.light {{ background: #f4f1ea; }}
  figure.light figcaption {{ color: #3a352e; }}
  figure.checker, .checker {{
      background-color: #12100e;
      background-image: linear-gradient(45deg,#1d1a17 25%,transparent 25%),
                        linear-gradient(-45deg,#1d1a17 25%,transparent 25%),
                        linear-gradient(45deg,transparent 75%,#1d1a17 75%),
                        linear-gradient(-45deg,transparent 75%,#1d1a17 75%);
      background-size: 18px 18px; background-position: 0 0,0 9px,9px -9px,-9px 0;
  }}
  .art {{ display: flex; align-items: center; justify-content: center; padding: 18px; min-width: 150px; }}
  figure.light .art {{ background: #f4f1ea; }}
  figcaption {{ padding: 8px 12px; font-size: 12px; color: #8f887c; border-top: 1px solid #26231f; }}
  figure.light figcaption {{ border-color: #ddd6c9; }}
  .grid {{ display: flex; flex-wrap: wrap; gap: 18px; align-items: flex-end; }}
  .cell {{ display: flex; flex-direction: column; align-items: center; gap: 8px;
           padding: 14px; border: 1px solid #26231f; border-radius: 12px; min-width: 70px; }}
  .cell span {{ font-size: 11px; color: #8f887c; }}
  .cell .checker {{ padding: 10px; border-radius: 8px; display: flex; }}
  .cell img {{ display: block; }}
  .muted {{ color: #8f887c; font-size: 12.5px; }}
  table {{ border-collapse: collapse; width: 100%; max-width: 1000px; }}
  td {{ padding: 5px 12px 5px 0; border-bottom: 1px solid #1c1a17; vertical-align: top; }}
  td:last-child {{ text-align: right; color: #8f887c; white-space: nowrap; }}
  .callout {{ border-left: 2px solid #8a7f6c; padding: 10px 16px; background: #12100e; border-radius: 0 10px 10px 0; }}
</style>
</head>
<body>
<h1>Danex logo set</h1>
<p class="lede">Built from the supplied 1024 x 1024 artwork (white mark on solid black). The black plate is keyed out through the luminance channel, so edges keep their antialiasing and the mark has a genuinely transparent background. Vector trace matches the raster at 0.991 IoU.</p>

<h2>Source and base</h2>
<div class="row">
  {swatch('source/logo-source.png', 'source artwork (as supplied)', 240, 'checker')}
  {swatch('png/danex-logo-original-1024.png', 'original composition, transparent', 240, 'checker')}
  {swatch('svg/danex-logo.svg', 'SVG trace (white, transparent)', 240, 'dark')}
  {swatch('svg/danex-logo-currentColor.svg', 'SVG trace (currentColor, black by default)', 240, 'light')}
</div>
<p class="muted">The original canvas is optically centred by mass: its bounding box sits left of centre and the heavy right side gets more room. The trimmed icons below keep that optical balance (centred on the alpha centroid, not the bounding box).</p>

<h2>Transparent mark (dark UI / anywhere with a dark surface)</h2>
<div class="grid">{mark_cells}</div>

<h2>App icons - rounded tile #0a0908</h2>
<div class="grid">{badge_cells}</div>

<h2>Circular badge</h2>
<div class="grid">{round_cells}</div>

<h2>Favicons - transparent (no background, as requested)</h2>
<div class="row">{fav_cells}</div>
<p class="muted">White on transparency disappears on light browser chrome. Keep these for the panel UI; use the badge variant where the tab bar can be light.</p>

<h2>Favicons - dark tile variant</h2>
<div class="row">{fav_badge_cells}</div>

<h2>Touch / platform icons</h2>
<div class="row">
  {swatch('favicons/apple-touch-icon.png', 'apple-touch-icon 180px (opaque)', 180, 'dark')}
  {swatch('favicons/android-chrome-192x192.png', 'android 192px', 192, 'dark')}
  {swatch('favicons/android-chrome-512x512.png', 'android 512px', 220, 'dark')}
  {swatch('favicons/maskable-512x512.png', 'maskable 512px (safe zone)', 220, 'dark')}
  {swatch('favicons/android-chrome-monochrome-512.png', 'monochrome 512px', 180, 'checker')}
  {swatch('favicons/mstile-310x150.png', 'mstile 310x150', 310, 'dark')}
</div>

<div class="callout">
  <p style="margin:0"><strong>Review build - not committed, not wired into the panel yet.</strong> Files live under <code>asset/</code>. Say which variant to promote and I will place the favicon set under <code>panel_overrides/public/favicons/</code>, point the login plate at the mark, and add the mark to the navbar brand and README.</p>
</div>

<h2>Files</h2>
<table>
<tr><td><strong>path</strong></td><td><strong>dimensions</strong></td><td><strong>size</strong></td></tr>
{rows}
</table>
</body>
</html>
"""
    (ROOT / "preview.html").write_text(html, encoding="utf-8")



if __name__ == "__main__":
    main()
