"""Functieafbeelding (1024x500) voor Google Play, in dezelfde stijl als die van NVict Auth.

Gebruik (vanuit de map android): python distribution/play-store/make_feature_graphic.py
Leest het Play-pictogram en de schermafbeelding "1-lijst-licht.png" uit distribution/play-store/schermafbeeldingen
en schrijft distribution/play-store/functieafbeelding-nl.png en -en.png.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ICON = HERE.parents[2] / "msix" / "logo_1024.png"  # met doorzichtige hoeken
SHOTS = HERE / "schermafbeeldingen"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
ACCENT = (21, 150, 186)  # kleur van NVict Pass (#1596BA)

TEXTS = {
    "nl": ("Al je wachtwoorden", "veilig in één kluis", ["KeePass-formaat · automatisch invullen", "Geen account  ·  Geen advertenties"]),
    "en": ("All your passwords", "safe in one vault", ["KeePass format · autofill", "No account  ·  No ads"]),
}


def background() -> Image.Image:
    w, h = 1024, 500
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = x / (w - 1)
            r = 15
            g = round(15 + (55 - 15) * t ** 1.6)
            b = round(24 + (78 - 24) * t ** 1.6)
            # zachte gloed linksonder, zoals bij NVict Auth
            d = ((x / w) ** 2 + ((h - y) / h) ** 2) ** 0.5
            glow = max(0.0, 1 - d / 0.75)
            px[x, y] = (round(r + 28 * glow), round(g + 12 * glow * (1 - t)), round(b + 30 * glow))
    return img


def phone(shot: Path) -> Image.Image:
    screen = Image.open(shot).convert("RGB")
    width = 252
    scale = width / screen.width
    screen = screen.resize((width, round(screen.height * scale)), Image.LANCZOS)
    frame = Image.new("RGBA", (width + 24, 470), (0, 0, 0, 0))
    d = ImageDraw.Draw(frame)
    d.rounded_rectangle((0, 0, frame.width - 1, frame.height + 60), radius=34, fill=(40, 44, 56, 255))
    mask = Image.new("L", screen.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, screen.width - 1, screen.height + 60), radius=24, fill=255)
    frame.paste(screen, (12, 12), mask)
    return frame


def make(lang: str) -> None:
    line1, line2, small = TEXTS[lang]
    img = background().convert("RGBA")
    d = ImageDraw.Draw(img)

    icon = Image.open(ICON).convert("RGBA").resize((128, 128), Image.LANCZOS)
    img.alpha_composite(icon, (60, 66))
    d.text((205, 130), "NVict Pass", font=ImageFont.truetype(BOLD, 64), fill="white", anchor="lm")

    big = ImageFont.truetype(BOLD, 40)
    d.text((66, 258), line1, font=big, fill="white", anchor="ls")
    d.text((66, 318), line2, font=big, fill=ACCENT, anchor="ls")
    regular = ImageFont.truetype(REGULAR, 23)
    for i, text in enumerate(small):
        d.text((66, 385 + i * 34), text, font=regular, fill=(214, 218, 226), anchor="ls")

    shot = SHOTS / lang / "1-lijst-licht.png"
    device = phone(shot)
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((700, 52, 700 + device.width, 560), radius=34, fill=(0, 0, 0, 120))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
    img.alpha_composite(device, (692, 42))

    img.convert("RGB").save(HERE / f"functieafbeelding-{lang}.png")


if __name__ == "__main__":
    for language in TEXTS:
        make(language)
