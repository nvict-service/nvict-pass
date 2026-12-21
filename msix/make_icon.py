"""Pictogram van dit programma in de NVict-huisstijl: de ring.

Donkere schijf #0F0F18, dikke open ring in de kleur van het programma, wit lijnsymbool.
Geometrie in het 108-raster van een Android adaptive icon; de ring blijft binnen de veilige cirkel.

Dit bestand is in elk NVict-project hetzelfde; alleen APP hieronder verschilt. Het schrijft alle
pictogrambestanden van dit project opnieuw (zie de build-functie van het project). Alleen draaien als
het pictogram verandert; de uitvoer staat in git.

    pip install cairocffi pillow numpy
    python <dit bestand>
"""
import math
import re
import sys
from pathlib import Path

import cairocffi as cairo
import numpy as np
from PIL import Image

APP = "pass"

DARK = (15 / 255, 15 / 255, 24 / 255)
WHITE = (1.0, 1.0, 1.0)
TAU = 2 * math.pi
G = 1.3                         # ontwerp in een raster van 48 -> 108-raster, midden op (54, 54)
OUTER = 22.7 * G                # buitenste straal van de ring (dikke variant) in het 108-raster
ICO_ALL = (16, 20, 24, 28, 30, 32, 36, 40, 42, 48, 60, 64, 72, 96, 128, 256)
ICO_BASIC = (16, 24, 32, 48, 64, 128, 256)
DENSITIES = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}
STORE_TARGETS = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256)
SMALL = 48                      # t/m dit formaat (taakbalk, Startmenu) dikkere ring en een groter symbool


def _rgb(text):
    return tuple(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5))


# ---- symbolen: lijnen in een raster van 24 bij 24 ---------------------------------------------------------------
# ("path", d) | ("circle", cx, cy, r) | ("ellipse", cx, cy, rx, ry) | ("rect", x, y, w, h, r[, draaiing in graden])
# | ("gear",)

GLYPHS = {
    "auth": [("path", "M12 3 L19 6 V11 C19 15.5 16 19 12 21 C8 19 5 15.5 5 11 V6 Z"),
             ("path", "M9 11.5 L11.3 14 L15.2 9.5")],
    "pass": [("circle", 8, 15.5, 4), ("path", "M11 12.5 L20 3.5 M16.5 7 L19 9.5 M13.8 9.7 L15.8 11.7")],
    "reader": [("path", "M6 3 H14 L19 8 V21 H6 Z"), ("path", "M14 3 V8 H19 M9 13 H16 M9 17 H16")],
    "etiketten": [("path", "M4 4 H12 L20.5 12.5 L12.5 20.5 L4 12 Z"), ("circle", 8.3, 8.3, 1.3)],
    "sync": [("path", "M20 12 A8 8 0 0 0 6.2 6.5 M6 3 V6.7 H9.7"),
             ("path", "M4 12 A8 8 0 0 0 17.8 17.5 M18 21 V17.3 H14.3")],
    "tool": [("gear",)],
    "note": [("path", "M4 20 L5 15.5 L16.5 4 L20 7.5 L8.5 19 Z"), ("path", "M14 6.5 L17.5 10 M13 20 H20")],
    "idp-lite": [("rect", 4, 5, 16, 15, 2),
                 ("path", "M4 10 H20 M8 3 V7 M16 3 V7 M9 15 L11.2 17.2 L15.2 12.8")],
    "guard": [("rect", 6, 3, 12, 18, 2.5), ("path", "M9.5 8 L14.5 13 M14.5 8 L9.5 13 M10.5 17.5 H13.5")],
    "connect": [("rect", 2.5, 8.5, 10.5, 7, 3.5, -45), ("rect", 11, 8.5, 10.5, 7, 3.5, -45)],
    "transfer": [("rect", 3, 4, 18, 12, 1.5), ("path", "M12 16 V20 M8 20 H16 M7.5 10 H16 M13 7 L16 10 L13 13")],
    "mail-migrator": [("rect", 3, 3, 18, 12, 2),
                      ("path", "M3.5 5 L12 10.5 L20.5 5 M7 19.5 H17 M14 16.8 L17 19.5 L14 22.2")],
    "autoinstaller": [("path", "M12 3 V15 M7 10.5 L12 15.5 L17 10.5 M4 17 V20.5 H20 V17")],
    "bankvergelijker": [("path", "M18 6.5 A7.5 7.5 0 1 0 18 17.5 M3.5 10 H13.5 M3.5 14 H13.5")],
    "windows-herstel": [("path", "M19.5 8.5 A4 4 0 1 1 15.5 4.5 M12.7 11.3 L4.5 19.5")],
    "idp": [("ellipse", 12, 6, 7, 3), ("path", "M5 6 V18 A7 3 0 0 0 19 18 V6 M5 12 A7 3 0 0 0 19 12")],
    "stress-test": [("path", "M2.5 12.5 H7 L9.5 5.5 L13.5 19 L16 10 L17.5 12.5 H21.5")],
    "windows-uninstaller": [("path", "M4 6.5 H20 M9 6.5 V4 H15 V6.5 M6 6.5 L7 20.5 H17 L18 6.5 "
                                     "M10 10.5 V16.5 M14 10.5 V16.5")],
}

COLORS = {
    "auth": "#8B5FD0", "pass": "#1596BA", "reader": "#DC4A3F", "etiketten": "#D06F12", "sync": "#1F9A52",
    "tool": "#718096", "note": "#B88A00", "idp-lite": "#3B74E8", "guard": "#D2437A", "connect": "#14A89A",
    "transfer": "#5B6EE1", "mail-migrator": "#2E9BD6", "autoinstaller": "#7CB518", "bankvergelijker": "#9C7A3C",
    "windows-herstel": "#E8622C", "idp": "#2F5FB3", "stress-test": "#B04CC4", "windows-uninstaller": "#A0522D",
}

_TOKEN = re.compile(r"[MLHVCAZ]|-?\d*\.?\d+")


def _svg_arc(ctx, x1, y1, rx, ry, phi, large, sweep, x2, y2):
    """Boog zoals in een SVG-pad (eindpunten) omgezet naar een boog van cairo (middelpunt)."""
    phi = math.radians(phi); c, s = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = c * dx + s * dy, -s * dx + c * dy
    lam = xp * xp / (rx * rx) + yp * yp / (ry * ry)
    if lam > 1:
        rx *= math.sqrt(lam); ry *= math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    den = rx * rx * yp * yp + ry * ry * xp * xp
    k = math.sqrt(max(0.0, num / den)) * (-1 if large == sweep else 1)
    cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
    cx, cy = c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2
    a1 = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
    a2 = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx)
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(phi); ctx.scale(rx, ry)
    (ctx.arc if sweep else ctx.arc_negative)(0, 0, 1, a1, a2)
    ctx.restore()


def _svg_path(ctx, d):
    tokens = _TOKEN.findall(d); i = 0; x = y = 0.0; cmd = ""

    def num():
        nonlocal i
        i += 1
        return float(tokens[i - 1])

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]; i += 1
        if cmd == "M":
            x, y = num(), num(); ctx.move_to(x, y); cmd = "L"
        elif cmd == "L":
            x, y = num(), num(); ctx.line_to(x, y)
        elif cmd == "H":
            x = num(); ctx.line_to(x, y)
        elif cmd == "V":
            y = num(); ctx.line_to(x, y)
        elif cmd == "C":
            p = [num() for _ in range(6)]; ctx.curve_to(*p); x, y = p[4], p[5]
        elif cmd == "A":
            rx, ry, phi, large, sweep, x2, y2 = (num() for _ in range(7))
            _svg_arc(ctx, x, y, rx, ry, phi, int(large), int(sweep), x2, y2); x, y = x2, y2
        elif cmd == "Z":
            ctx.close_path()


def _round_rect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi); ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def _gear(ctx):
    cx = cy = 12.0; teeth, r_out, r_in = 8, 9.4, 7.0
    step = TAU / teeth; first = True
    for n in range(teeth):
        a = n * step - math.pi / 2
        for part, rr in ((-0.30, r_in), (-0.17, r_out), (0.17, r_out), (0.30, r_in)):
            p = (cx + rr * math.cos(a + part * step), cy + rr * math.sin(a + part * step))
            (ctx.move_to if first else ctx.line_to)(*p); first = False
    ctx.close_path()
    ctx.new_sub_path(); ctx.arc(cx, cy, 2.9, 0, TAU)


def glyph(ctx, items, small, color=WHITE):
    """Het symbool: witte lijnen, in het midden van de ring."""
    k = (29 if small else 22) / 24 * G      # klein: groter symbool, anders is het op de taakbalk nauwelijks te zien
    for item in items:
        ctx.save()
        ctx.translate(54 - 12 * k, 54 - 12 * k); ctx.scale(k, k)
        ctx.set_line_width(2.5 if small else 2.1)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_source_rgb(*color)
        ctx.new_path()
        kind = item[0]
        if kind == "path":
            _svg_path(ctx, item[1])
        elif kind == "circle":
            ctx.new_sub_path(); ctx.arc(item[1], item[2], item[3], 0, TAU)
        elif kind == "ellipse":
            ctx.save(); ctx.translate(item[1], item[2]); ctx.scale(item[3], item[4])
            ctx.new_sub_path(); ctx.arc(0, 0, 1, 0, TAU); ctx.restore()
        elif kind == "rect":
            ctx.save()
            if len(item) > 6:
                ctx.translate(12, 12); ctx.rotate(math.radians(item[6])); ctx.translate(-12, -12)
            _round_rect(ctx, *item[1:6]); ctx.restore()
        elif kind == "gear":
            _gear(ctx)
        ctx.stroke()
        ctx.restore()


def emblem(ctx, app, small=False, monochrome=False):
    """Schijf, ring en symbool in het 108-raster. monochrome: alleen ring en symbool, in wit."""
    color = WHITE if monochrome else _rgb(COLORS[app])
    if not monochrome:
        ctx.new_sub_path(); ctx.arc(54, 54, 21 * G, 0, TAU); ctx.set_source_rgb(*DARK); ctx.fill()
    ctx.set_source_rgb(*color)
    ctx.set_line_width((5.4 if small else 4.6) * G)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.new_sub_path(); ctx.arc(54, 54, 20 * G, math.radians(-62), math.radians(-62 + 292.2)); ctx.stroke()
    glyph(ctx, GLYPHS[app], small)


# ---- afbeeldingen ---------------------------------------------------------------------------------------------

def _image(surf, size):
    surf.flush()
    arr = np.frombuffer(bytes(surf.get_data()), dtype=np.uint8).reshape(size, size, 4).astype(np.uint16)
    b, g, r, a = arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3]
    safe = np.where(a == 0, 1, a)  # cairo levert voorvermenigvuldigde alfa; terugrekenen
    out = np.stack([np.minimum(255, r * 255 // safe), np.minimum(255, g * 255 // safe),
                    np.minimum(255, b * 255 // safe), a], axis=-1).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def render(app, size: int, rounded=True) -> Image.Image:
    """Het hele pictogram. rounded: de ring op een doorzichtige achtergrond, vult het vlak.
    Niet rounded: vierkant donker vlak met de ring erin (Store-tegel, Play-pictogram)."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    if not rounded:
        ctx.rectangle(0, 0, size, size); ctx.set_source_rgb(*DARK); ctx.fill()
    s = size * (0.485 if rounded else 0.39) / OUTER
    ctx.translate(size / 2 - 54 * s, size / 2 - 54 * s)
    ctx.scale(s, s)
    emblem(ctx, app, small=size <= SMALL)
    return _image(surf, size)


def foreground(app, size: int) -> Image.Image:
    """Voorgrond van een Android adaptive icon: doorzichtig, in het 108-raster."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    ctx.scale(size / 108, size / 108)
    emblem(ctx, app)
    return _image(surf, size)


# ---- vectoren (Android en SVG): dezelfde tekenopdrachten, opgevangen als paden --------------------------------

class Recorder:
    """Geeft alles door aan cairo en onthoudt elke vulling en lijn als pad in rastercoördinaten."""

    def __init__(self):
        self._c = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 108, 108))
        self._rgb = (0.0, 0.0, 0.0)
        self.shapes = []

    def __getattr__(self, name):
        return getattr(self._c, name)

    def set_source_rgb(self, r, g, b):
        self._rgb = (r, g, b)
        self._c.set_source_rgb(r, g, b)

    def _path(self):
        out = []
        for kind, pts in self._c.copy_path():
            xy = [self._c.user_to_device(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)]
            flat = " ".join(f"{_n(x)},{_n(y)}" for x, y in xy)
            if kind == cairo.PATH_MOVE_TO:
                out.append("M" + flat)
            elif kind == cairo.PATH_LINE_TO:
                out.append("L" + flat)
            elif kind == cairo.PATH_CURVE_TO:
                out.append("C" + flat)
            else:
                out.append("Z")
        if len(out) > 1 and out[-1].startswith("M"):   # cairo zet na het sluiten nog een losse startpunt neer
            out.pop()
        return " ".join(out)

    def fill(self):
        even_odd = self._c.get_fill_rule() == cairo.FILL_RULE_EVEN_ODD
        self.shapes.append({"d": self._path(), "color": _hex(self._rgb), "evenodd": even_odd})
        self._c.new_path()

    def stroke(self):
        sx, sy = self._c.user_to_device_distance(1, 0)
        cap = "round" if self._c.get_line_cap() == cairo.LINE_CAP_ROUND else "butt"
        join = "round" if self._c.get_line_join() == cairo.LINE_JOIN_ROUND else "miter"
        self.shapes.append({"d": self._path(), "color": _hex(self._rgb), "cap": cap, "join": join,
                            "width": _n(self._c.get_line_width() * math.hypot(sx, sy))})
        self._c.new_path()


def _n(v):
    return f"{round(v, 2):g}"


def _hex(rgb):
    return "#" + "".join(f"{round(c * 255):02X}" for c in rgb)


def shapes(app, monochrome=False):
    rec = Recorder()
    emblem(rec, app, monochrome=monochrome)
    return rec.shapes


def android_vector(app, name, monochrome=False) -> str:
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             f"<!-- {name}: ring in de NVict-huisstijl. Gemaakt door make_icon.py; niet met de hand wijzigen. -->",
             '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
             '    android:width="108dp"', '    android:height="108dp"',
             '    android:viewportWidth="108"', '    android:viewportHeight="108">']
    for s in shapes(app, monochrome):
        lines.append("    <path")
        if "width" in s:
            lines.append(f'        android:strokeColor="{s["color"]}"')
            lines.append(f'        android:strokeWidth="{s["width"]}"')
            lines.append(f'        android:strokeLineCap="{s["cap"]}"')
            lines.append(f'        android:strokeLineJoin="{s["join"]}"')
        else:
            lines.append(f'        android:fillColor="{s["color"]}"')
            if s["evenodd"]:
                lines.append('        android:fillType="evenOdd"')
        lines.append(f'        android:pathData="{s["d"]}" />')
    lines.append("</vector>")
    return "\n".join(lines) + "\n"


def svg(app, name) -> str:
    """Het hele pictogram (ring op een doorzichtige achtergrond) als SVG van 512 x 512."""
    s = 512 * 0.485 / OUTER
    off = 256 - 54 * s
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">',
             f"  <title>{name}</title>",
             f'  <g transform="translate({_n(off)} {_n(off)}) scale({_n(s)})">']
    for sh in shapes(app):
        if "width" in sh:
            lines.append(f'    <path d="{sh["d"]}" fill="none" stroke="{sh["color"]}" stroke-width="{sh["width"]}" '
                         f'stroke-linecap="{sh["cap"]}" stroke-linejoin="{sh["join"]}"/>')
        else:
            rule = ' fill-rule="evenodd"' if sh["evenodd"] else ""
            lines.append(f'    <path d="{sh["d"]}" fill="{sh["color"]}"{rule}/>')
    lines += ["  </g>", "</svg>"]
    return "\n".join(lines) + "\n"


# ---- bestanden schrijven --------------------------------------------------------------------------------------

def save_ico(app, path: Path, sizes):
    frames = [render(app, s) for s in sorted(sizes, reverse=True)]
    frames[0].save(path, format="ICO", sizes=[(f.width, f.height) for f in frames], append_images=frames[1:])


def fit(app, width: int, height: int) -> Image.Image:
    """Het pictogram gecentreerd op een doorzichtig vlak van een andere verhouding."""
    side = min(width, height)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.alpha_composite(render(app, side), ((width - side) // 2, (height - side) // 2))
    return canvas


def store_assets(app, folder: Path, targets=STORE_TARGETS):
    """Afbeeldingen voor het Store-pakket (msix/Assets)."""
    folder.mkdir(parents=True, exist_ok=True)
    for scale in (100, 200, 400):
        f = scale / 100
        render(app, round(150 * f)).save(folder / f"Square150x150Logo.scale-{scale}.png")
        render(app, round(44 * f)).save(folder / f"Square44x44Logo.scale-{scale}.png")
        render(app, round(50 * f)).save(folder / f"StoreLogo.scale-{scale}.png")
    for scale in (100, 200):
        width, height = round(310 * scale / 100), round(150 * scale / 100)
        side = int(height * 0.95)
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        canvas.alpha_composite(render(app, side), ((width - side) // 2, (height - side) // 2))
        canvas.save(folder / f"Wide310x150Logo.scale-{scale}.png")
    for size in targets:  # taakbalk en Startmenu
        small = render(app, size)
        small.save(folder / f"Square44x44Logo.targetsize-{size}.png")
        small.save(folder / f"Square44x44Logo.targetsize-{size}_altform-unplated.png")


def store_tiles(app, folder: Path):
    for size in (71, 150, 300):
        render(app, size, rounded=False).save(folder / f"AppTileIcon_{size}x{size}.png")


def android_foregrounds(app, res: Path, folder: str):
    for density, size in DENSITIES.items():
        foreground(app, size).save(res / f"{folder}-{density}" / "ic_launcher_foreground.png")


def build_auth(root: Path, app):
    drawable = root / "app" / "src" / "main" / "res" / "drawable"
    (drawable / "ic_launcher_foreground.xml").write_text(android_vector(app, "NVict Auth"), encoding="utf-8")
    save_ico(app, root / "desktop" / "icon.ico", ICO_BASIC)
    render(app, 512).save(root / "desktop" / "icon.png")
    render(app, 256).save(root / "desktop" / "src" / "main" / "resources" / "icon.png")
    render(app, 1024).save(root / "distribution" / "website" / "images" / "nvict_auth_logo.png")
    store_assets(app, root / "msix" / "Assets", (16, 24, 32, 48, 256))


def build_pass(root: Path, app):
    render(app, 1024).save(root / "msix" / "logo_1024.png")
    render(app, 512).save(root / "logo.png")
    save_ico(app, root / "favicon.ico", ICO_ALL)
    store_tiles(app, root / "msix" / "store")
    render(app, 512, rounded=False).convert("RGB").save(root / "android" / "distribution" / "play-icon-512.png")
    res = root / "android" / "app" / "src" / "main" / "res" / "drawable"
    render(app, 512).save(res / "app_logo.png")
    (res / "ic_launcher_foreground.xml").write_text(android_vector(app, "NVict Pass"), encoding="utf-8")
    (res / "ic_launcher_monochrome.xml").write_text(android_vector(app, "NVict Pass", monochrome=True),
                                                    encoding="utf-8")
    sys.path.insert(0, str(root / "msix"))
    import make_assets                     # Store-afbeeldingen uit logo_1024.png
    make_assets.main()
    for size in STORE_TARGETS:             # taakbalk en Startmenu: eigen tekening met het grotere symbool
        small = render(app, size)
        small.save(root / "msix" / "Assets" / f"Square44x44Logo.targetsize-{size}.png")
        small.save(root / "msix" / "Assets" / f"Square44x44Logo.targetsize-{size}_altform-unplated.png")


def build_reader(root: Path, app):
    # pdf_file_icon.ico (het pictogram van pdf-bestanden in de Verkenner) blijft zoals het is: wens Neil 16-12-2026.
    render(app, 1024).save(root / "logo.png")
    render(app, 1024).save(root / "reader_logo.png")
    save_ico(app, root / "favicon.ico", ICO_ALL)
    (root / "nvict_pdf_icon.svg").write_text(svg(app, "NVict Reader"), encoding="utf-8")
    store_tiles(app, root / "msix" / "store")
    print("Draai hierna: python msix/make_assets.py (Store-afbeeldingen uit logo.png)")


def build_reader_android(root: Path, app):
    res = root / "app" / "src" / "main" / "res"
    android_foregrounds(app, res, "mipmap")
    render(app, 512).save(res / "drawable-nodpi" / "reader_logo.png")
    render(app, 512, rounded=False).convert("RGB").save(root / "distribution" / "play-icon-512.png")


def build_etiketten(root: Path, app):
    render(app, 1024).save(root / "Logo.png")
    save_ico(app, root / "favicon.ico", ICO_ALL)
    (root / "nvict_label_icon.svg").write_text(svg(app, "NVict Etiketten Maker"), encoding="utf-8")


def _build_assets(root: Path, app, stem: str, title: str, ico_sizes, png_size: int):
    assets = root / "assets"
    (assets / f"{stem}_icon.svg").write_text(svg(app, title), encoding="utf-8")
    render(app, 1024).save(assets / f"{stem}_card.png")
    render(app, png_size).save(assets / f"{stem}.png")
    save_ico(app, assets / f"{stem}.ico", ico_sizes)
    for height in (32, 40, 48, 56, 64, 80, 96):   # zie LOGO_HEIGHTS in app.py
        render(app, height).save(assets / f"logo_{height}.png")
    store_assets(app, root / "msix" / "Assets")


def build_sync(root: Path, app):
    _build_assets(root, app, "nvict_sync", "NVict Sync", ICO_BASIC, 256)


def build_tool(root: Path, app):
    _build_assets(root, app, "nvict_tool", "NVict System Tool", ICO_ALL, 1024)
    fit(app, 448, 512).save(root / "assets" / "nvict_tool_website.png")


def build_note(root: Path, app):
    drawable = root / "app" / "src" / "main" / "res" / "drawable"
    (drawable / "ic_launcher_foreground.xml").write_text(android_vector(app, "NVict Note"), encoding="utf-8")
    save_ico(app, root / "desktop" / "icon.ico", ICO_BASIC)
    render(app, 512).save(root / "desktop" / "icon.png")
    render(app, 256).save(root / "desktop" / "src" / "main" / "resources" / "icon.png")


def build_idp(root: Path, app):
    android_foregrounds(app, root / "app" / "src" / "main" / "res", "drawable")
    save_ico(app, root / "desktop" / "icon.ico", ICO_BASIC)
    render(app, 256).save(root / "desktop" / "icon.png")
    render(app, 256).save(root / "shared" / "src" / "commonMain" / "composeResources" / "drawable" / "app_icon.png")


def build_guard(root: Path, app):
    drawable = root / "app" / "src" / "main" / "res" / "drawable"
    (drawable / "ic_launcher_foreground.xml").write_text(android_vector(app, "NVict Guard"), encoding="utf-8")


APPS = {  # APP: (symbool en kleur, bestanden schrijven, aantal mappen tussen dit bestand en de hoofdmap)
    "auth": ("auth", build_auth, 1),                         # tools/make_icon.py
    "pass": ("pass", build_pass, 1),                         # msix/make_icon.py
    "reader": ("reader", build_reader, 1),                   # msix/make_icon.py
    "reader-android": ("reader", build_reader_android, 1),   # tools/make_icon.py
    "etiketten": ("etiketten", build_etiketten, 0),          # make_icon.py
    "sync": ("sync", build_sync, 1),                         # assets/make_icon.py
    "tool": ("tool", build_tool, 1),                         # assets/make_icon.py
    "note": ("note", build_note, 1),                         # tools/make_icon.py
    "idp-lite": ("idp-lite", build_idp, 1),                  # tools/make_icon.py
    "guard": ("guard", build_guard, 1),                      # tools/make_icon.py
}


def main():
    app, build, depth = APPS[APP]
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[depth]
    build(root, app)
    print("Pictogram geschreven in", root)


if __name__ == "__main__":
    main()
