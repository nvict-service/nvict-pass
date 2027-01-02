# -*- coding: utf-8 -*-
"""Weergave van de lijst: pictogrammen per item en de gekozen dichtheid en kolommen.

Gelijk aan Android: gekleurd rondje met letter, of een eenvoudig pictogram (ingebouwd, of een eigen afbeelding
uit de database).
"""
from __future__ import annotations

from typing import Callable

import html

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..core.icons import FOLDER_ICON, svg
from . import theme

#: hoogte van een regel en grootte van het pictogram per dichtheid
ROWS = {"compact": (30, 20), "normal": (42, 28), "comfortable": (56, 40)}

_state = {"density": "normal", "details": "both", "icons": "letter", "favorites_top": True, "readable": True,
          "qr_codes": False}
_loader: Callable[[str], bytes | None] | None = None
_cache: dict[tuple, QPixmap] = {}


def set_look(settings, loader: Callable[[str], bytes | None] | None = None) -> None:
    """Neemt de keuzes uit de instellingen over; ``loader`` geeft de afbeelding van een eigen pictogram."""
    global _loader
    _state.update(density=settings.density, details=settings.list_details, icons=settings.icon_style,
                  favorites_top=settings.favorites_top, readable=settings.readable_passwords,
                  keep_screen_on=settings.keep_screen_on, qr_codes=getattr(settings, "qr_codes", False))
    _loader = loader
    _cache.clear()


def density() -> str:
    return _state["density"]


def details() -> str:
    return _state["details"]


def keepass_mode() -> bool:
    return _state["icons"] == "keepass"


def favorites_top() -> bool:
    return bool(_state["favorites_top"])


def readable() -> bool:
    return bool(_state["readable"])


def qr_codes() -> bool:
    """Mag een item als QR-code getoond worden (Instellingen › Beveiliging, standaard uit)?"""
    return bool(_state.get("qr_codes"))


def password_shown(on: bool) -> None:
    """Een wachtwoord wordt getoond of weer verborgen. Op Windows gebeurt daar niets mee: het scherm aan houden
    is alleen iets voor de telefoon."""


def readable_html(password: str) -> str:
    """Wachtwoord met gekleurde cijfers en tekens, in een vaste letterbreedte (0/O en l/1 niet te verwarren)."""
    c = theme.colors()
    digit, symbol = c["ACCENT"], c["WARNING"]
    parts = []
    for ch in password:
        text = html.escape(ch) if ch != " " else "&nbsp;"
        if ch.isdigit():
            parts.append(f"<span style='color:{digit}'>{text}</span>")
        elif not ch.isalpha():
            parts.append(f"<span style='color:{symbol}'>{text}</span>")
        else:
            parts.append(text)
    return f"<span style=\"font-family:'Cascadia Mono','Consolas',monospace\">{''.join(parts)}</span>"


def color_dot(color: str, size: int = 14) -> QPixmap:
    key = ("dot", color, size)
    if key in _cache:
        return _cache[key]
    ratio = 2
    pix = QPixmap(size * ratio, size * ratio)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(QRectF(size * ratio * 0.15, size * ratio * 0.15, size * ratio * 0.7, size * ratio * 0.7))
    painter.end()
    pix.setDevicePixelRatio(ratio)
    _cache[key] = pix
    return pix


#: kleuren voor groepen (gelijk aan Android)
GROUP_COLORS = ["#10a2dd", "#8559a5", "#23884c", "#d2690a", "#d13438", "#00897b", "#3f51b5", "#c2185b", "#5f6b7a"]


def row_sizes() -> tuple[int, int]:
    return ROWS.get(_state["density"], ROWS["normal"])


AVATAR_COLORS = ["#10a2dd", "#8559a5", "#28a745", "#e67e22", "#d13438", "#00897b", "#3f51b5", "#c2185b"]
_avatar_cache: dict[tuple[str, str, int], QPixmap] = {}


def avatar(title: str, size: int = 28) -> QPixmap:
    """Gekleurd rondje met de eerste letter: zo is elk item in één oogopslag te herkennen (zoals op Android)."""
    text = (title or "").strip()
    letter = next((ch.upper() for ch in text if ch.isalnum()), "?")
    color = AVATAR_COLORS[_java_hash(text.lower()) % len(AVATAR_COLORS)]
    key = (letter, color, size)
    if key in _avatar_cache:
        return _avatar_cache[key]
    ratio = 2
    pix = QPixmap(size * ratio, size * ratio)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(0, 0, size * ratio, size * ratio)
    font = QFont(theme.FONT_FAMILY)
    font.setBold(True)
    font.setPixelSize(int(size * ratio * 0.48))
    painter.setFont(font)
    painter.setPen(QColor("#ffffff"))
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, letter)
    painter.end()
    pix.setDevicePixelRatio(ratio)
    _avatar_cache[key] = pix
    return pix


def _java_hash(text: str) -> int:
    """Zelfde kleur als op Android (String.hashCode van Java)."""
    h = 0
    for ch in text:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
    return h if h < 0x80000000 else h - 0x100000000


def keepass_icon(icon: int, custom: str = "", size: int = 28) -> QPixmap:
    """Eenvoudig pictogram in de accentkleur op een licht vlak, of een eigen afbeelding uit de database."""
    background = theme.colors()["HOVER"]
    accent = theme.colors()["ACCENT"]
    key = (icon, custom, size, background, accent)
    if key in _cache:
        return _cache[key]
    image = QImage()
    if custom and _loader is not None:
        try:
            data = _loader(custom)
        except Exception:
            data = None
        if data:
            image.loadFromData(data)
    ratio = 2
    full = size * ratio
    pix = QPixmap(full, full)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, full, full), full * 0.26, full * 0.26)
    painter.fillPath(path, QColor(background))
    if not image.isNull():
        inner = int(full * 0.72)
        scaled = image.scaled(inner, inner, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        painter.drawImage((full - scaled.width()) // 2, (full - scaled.height()) // 2, scaled)
    else:
        renderer = QSvgRenderer(QByteArray(svg(icon, accent)))
        inner = full * 0.6
        renderer.render(painter, QRectF((full - inner) / 2, (full - inner) / 2, inner, inner))
    painter.end()
    pix.setDevicePixelRatio(ratio)
    _cache[key] = pix
    return pix


def menu_icon(name: str, size: int = 18, disabled: bool = False):
    """Pictogram voor een menu of knop, in de tekstkleur van het thema (``disabled``: ook een grijze versie
    voor een knop die niet beschikbaar is)."""
    from PySide6.QtGui import QIcon
    if disabled:
        icon = menu_icon(name, size)
        icon.addPixmap(_menu_pixmap(name, size, theme.colors()["BORDER"]), QIcon.Mode.Disabled)
        return icon
    return QIcon(_menu_pixmap(name, size, theme.colors()["TEXT"]))


def _menu_pixmap(name: str, size: int, color: str):
    from .ui_icons import UI_ICONS
    key = ("menu", name, size, color)
    if key not in _cache:
        d = UI_ICONS.get(name, "")
        paths = "".join(f'<path d="{part}"/>' for part in d.split("|") if part)
        data = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="{color}">{paths}</g></svg>'.encode()
        ratio = 2
        pix = QPixmap(size * ratio, size * ratio)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        QSvgRenderer(QByteArray(data)).render(painter, QRectF(0, 0, size * ratio, size * ratio))
        painter.end()
        pix.setDevicePixelRatio(ratio)
        _cache[key] = pix
    return _cache[key]


def entry_icon(entry, size: int = 28) -> QPixmap:
    """Pictogram van een item volgens de gekozen weergave."""
    if keepass_mode():
        return keepass_icon(getattr(entry, "icon", 0), getattr(entry, "custom_icon", ""), size)
    return avatar(entry.title, size)


def group_icon(group, size: int = 20) -> QPixmap | None:
    """Pictogram van een groep in de KeePass-weergave; None = de gewone map tonen."""
    if not keepass_mode() or (group.icon == FOLDER_ICON and not group.custom_icon):
        return None
    return keepass_icon(group.icon, group.custom_icon, size)
