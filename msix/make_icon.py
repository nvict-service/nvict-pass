"""Pictogram NVict Pass in de stijl van NVict Auth: donker vlak, schild (cyaan rand, paarse vulling), witte sleutel.

Geometrie in het 108-raster van een Android adaptive icon (zelfde schild als NVict Auth). Maakt
favicon.ico, logo.png, msix/logo_1024.png, msix/store/AppTileIcon_*.png, het Play-pictogram en het logo
in de Android-app. Het Android-pictogram zelf staat als vector in android/app/src/main/res/drawable/.
Daarna `python msix/make_assets.py` voor de Store-afbeeldingen.

    pip install cairocffi pillow
    python msix/make_icon.py
"""
import sys
from pathlib import Path
import cairocffi as cairo
from PIL import Image

BG = (15 / 255, 15 / 255, 24 / 255)
CYAN = (0 / 255, 212 / 255, 248 / 255)
PURPLE = (133 / 255, 89 / 255, 166 / 255)
WHITE = (1, 1, 1)

# Sleutel (wit), in 108-coördinaten. Kop met gat (even-odd), steel met twee baarden rechts.
KEY_HEAD = (54.0, 45.5, 9.0, 3.6)  # cx, cy, r, gat-r
KEY_BODY = [
    (51.6, 53.0), (56.4, 53.0), (56.4, 59.5), (61.6, 59.5), (61.6, 63.3), (56.4, 63.3),
    (56.4, 65.0), (60.2, 65.0), (60.2, 68.6), (56.4, 68.6), (56.4, 71.2), (54.0, 73.8), (51.6, 71.2),
]

KEY_PATH = (
    "M54,36.5 A9,9 0 1,1 54,54.5 A9,9 0 1,1 54,36.5 Z "
    "M54,41.9 A3.6,3.6 0 1,0 54,49.1 A3.6,3.6 0 1,0 54,41.9 Z"
)
KEY_BODY_PATH = "M" + " L".join(f"{x:g},{y:g}" for x, y in KEY_BODY) + " Z"


def shield(ctx, outer: bool):
    if outer:
        ctx.move_to(54, 25); ctx.line_to(78, 33); ctx.line_to(78, 53)
        ctx.curve_to(78, 68, 68, 79, 54, 84); ctx.curve_to(40, 79, 30, 68, 30, 53); ctx.line_to(30, 33)
    else:
        ctx.move_to(54, 29.5); ctx.line_to(74, 36.2); ctx.line_to(74, 53)
        ctx.curve_to(74, 65.6, 65.8, 75, 54, 79.6); ctx.curve_to(42.2, 75, 34, 65.6, 34, 53); ctx.line_to(34, 36.2)
    ctx.close_path()


def key(ctx):
    cx, cy, r, hole = KEY_HEAD
    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    ctx.new_sub_path(); ctx.arc(cx, cy, r, 0, 6.2832)
    ctx.new_sub_path(); ctx.arc_negative(cx, cy, hole, 0, -6.2832)
    ctx.fill()
    ctx.set_fill_rule(cairo.FILL_RULE_WINDING)
    ctx.move_to(*KEY_BODY[0])
    for p in KEY_BODY[1:]:
        ctx.line_to(*p)
    ctx.close_path(); ctx.fill()


def emblem(ctx):
    shield(ctx, True); ctx.set_source_rgb(*CYAN); ctx.fill()
    shield(ctx, False); ctx.set_source_rgb(*PURPLE); ctx.fill()
    ctx.set_source_rgb(*WHITE); key(ctx)


def render(size: int, rounded=True, background=True, scale_factor=6.5 / 512) -> Image.Image:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    if background:
        r = size * 0.18 if rounded else 0
        ctx.new_sub_path()
        ctx.arc(size - r, r, r, -1.5708, 0); ctx.arc(size - r, size - r, r, 0, 1.5708)
        ctx.arc(r, size - r, r, 1.5708, 3.1416); ctx.arc(r, r, r, 3.1416, 4.7124); ctx.close_path()
        ctx.set_source_rgb(*BG); ctx.fill()
    s = size * scale_factor
    ctx.translate(size / 2 - 54 * s, size / 2 - 54 * s)
    ctx.scale(s, s)
    emblem(ctx)
    surf.flush()
    buf = bytes(surf.get_data())
    img = Image.frombuffer("RGBA", (size, size), buf, "raw", "BGRA", 0, 1)
    # cairo levert voorvermenigvuldigde alfa; terugrekenen
    px = img.load()
    for y in range(size):
        for x in range(size):
            r_, g_, b_, a_ = px[x, y]
            if 0 < a_ < 255:
                px[x, y] = (min(255, r_ * 255 // a_), min(255, g_ * 255 // a_), min(255, b_ * 255 // a_), a_)
    return img.copy()


def main(repo: Path):
    big = render(1024)
    big.save(repo / "msix" / "logo_1024.png")
    render(512).save(repo / "logo.png")
    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    render(256).save(repo / "favicon.ico", sizes=[(s, s) for s in ico_sizes])
    # Store-tegels (vierkant, zonder ronde hoek: de Store rondt zelf af)
    for s in (71, 150, 300):
        render(s, rounded=False).save(repo / "msix" / "store" / f"AppTileIcon_{s}x{s}.png")
    # Android: Play-pictogram 512 (vierkant; Play maakt zelf de ronde hoeken) en logo in de app
    render(512, rounded=False).save(repo / "android" / "distribution" / "play-icon-512.png")
    render(512).save(repo / "android" / "app" / "src" / "main" / "res" / "drawable" / "app_logo.png")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent)
