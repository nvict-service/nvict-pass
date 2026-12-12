#!/usr/bin/env python3
"""Genereer de MSIX/Store-afbeeldingen in msix/Assets uit logo_1024.png.

Alleen opnieuw draaien als het logo verandert; de PNG's staan in git.

    python msix/make_assets.py
"""
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "Assets"
LOGO = HERE / "logo_1024.png"


def _square(src, size, padding=0.0):
    inner = max(1, round(size * (1 - 2 * padding)))
    im = src.copy()
    im.thumbnail((inner, inner), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
    return canvas


def _wide(src, width, height):
    inner = round(height * 0.8)
    im = src.copy()
    im.thumbnail((inner, inner), Image.LANCZOS)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.paste(im, ((width - im.width) // 2, (height - im.height) // 2), im)
    return canvas


def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    logo = Image.open(LOGO).convert("RGBA")
    for scale in (100, 200, 400):
        f = scale / 100
        _square(logo, round(44 * f)).save(OUT / f"Square44x44Logo.scale-{scale}.png")
        _square(logo, round(150 * f), padding=0.15).save(OUT / f"Square150x150Logo.scale-{scale}.png")
        _square(logo, round(50 * f)).save(OUT / f"StoreLogo.scale-{scale}.png")
    for scale in (100, 200):
        f = scale / 100
        _wide(logo, round(310 * f), round(150 * f)).save(OUT / f"Wide310x150Logo.scale-{scale}.png")
    for size in (16, 24, 32, 48, 256):
        _square(logo, size).save(OUT / f"Square44x44Logo.targetsize-{size}.png")
        _square(logo, size).save(OUT / f"Square44x44Logo.targetsize-{size}_altform-unplated.png")
    # Store-tegels
    store = HERE / "store"
    store.mkdir(exist_ok=True)
    for size in (71, 150, 300):
        _square(logo, size).save(store / f"AppTileIcon_{size}x{size}.png")
    print(f"{len(list(OUT.glob('*.png')))} afbeeldingen geschreven naar {OUT}")


if __name__ == "__main__":
    main()
