# -*- coding: utf-8 -*-
"""De drie schermen: start, ontgrendelen en de kluis zelf."""
from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import QSize, QSortFilterProxyModel, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor, QFont, QIcon, QKeySequence, QPixmap, QShortcut, QStandardItem, QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QPushButton, QScrollArea, QSplitter, QTableView, QToolButton, QTreeWidget,
    QStyledItemDelegate, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core import health
from ..core.vault import EntryData, GroupData
from . import look, theme
from .look import entry_icon
from .i18n import T
from .resources import resource_path
from .widgets import PasswordEdit, card, label, primary


def _logo(size: int) -> QLabel:
    lbl = QLabel()
    pix = QPixmap(str(resource_path("logo.png")))
    if not pix.isNull():
        lbl.setPixmap(pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation))
    return lbl


# ------------------------------------------------------------------ start

class StartPage(QWidget):
    newRequested = Signal()
    openRequested = Signal()
    recentChosen = Signal(str)
    recentForget = Signal(str)
    recentFavorite = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.addStretch(1)
        col = QVBoxLayout()
        col.addStretch(1)
        head = QHBoxLayout()
        head.addWidget(_logo(64))
        titles = QVBoxLayout()
        titles.addWidget(label("NVict Pass", "title"))
        titles.addWidget(label(T("Al je wachtwoorden veilig op één plek", "All your passwords safe in one place"), "muted"))
        head.addLayout(titles, 1)
        col.addLayout(head)
        col.addSpacing(16)

        new = primary(QPushButton(T("＋  Nieuwe database maken", "＋  Create a new database")))
        new.setProperty("big", True)
        new.clicked.connect(self.newRequested)
        col.addWidget(new)
        open_btn = QPushButton(T("📂  Database openen…", "📂  Open database…"))
        open_btn.setProperty("big", True)
        open_btn.clicked.connect(self.openRequested)
        col.addWidget(open_btn)
        col.addSpacing(16)

        self.recent_title = label(T("Recent geopend", "Recently opened"), "subtitle")
        col.addWidget(self.recent_title)
        self.recent = QListWidget()
        self.recent.setMinimumHeight(160)
        self.recent.itemActivated.connect(lambda item: self.recentChosen.emit(item.data(Qt.ItemDataRole.UserRole)))
        self.recent.itemClicked.connect(lambda item: self.recentChosen.emit(item.data(Qt.ItemDataRole.UserRole)))
        self.recent.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._recent_menu)
        col.addWidget(self.recent)
        col.addStretch(2)
        wrapper = QWidget()
        wrapper.setLayout(col)
        wrapper.setMaximumWidth(560)
        wrapper.setMinimumWidth(440)
        outer.addWidget(wrapper)
        outer.addStretch(1)

    def set_recent(self, recent) -> None:
        self.recent.clear()
        ordered = [r for r in recent if r.favorite] + [r for r in recent if not r.favorite]
        for item in ordered:
            path = Path(item.path)
            star = "★  " if item.favorite else ""
            text = f"{star}{path.stem}\n{path.parent}"
            if not path.exists():
                text += T("   (niet gevonden)", "   (not found)")
            entry = QListWidgetItem(text)
            entry.setData(Qt.ItemDataRole.UserRole, item.path)
            entry.setData(Qt.ItemDataRole.UserRole + 1, bool(item.favorite))
            entry.setToolTip(item.path)
            self.recent.addItem(entry)
        has_fav = any(r.favorite for r in recent)
        self.recent_title.setText(T("Favorieten en recent geopend", "Favourites and recently opened") if has_fav
                                  else T("Recent geopend", "Recently opened"))
        self.recent_title.setVisible(bool(recent))
        self.recent.setVisible(bool(recent))

    def _recent_menu(self, pos):
        item = self.recent.itemAt(pos)
        if not item:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        favorite = bool(item.data(Qt.ItemDataRole.UserRole + 1))
        menu = QMenu(self)
        fav = menu.addAction(look.menu_icon("star"), T("Geen favoriet meer", "Remove from favourites") if favorite
                             else T("Favoriet maken", "Make favourite"))
        forget = menu.addAction(look.menu_icon("close"), T("Uit deze lijst verwijderen", "Remove from this list"))
        chosen = menu.exec(self.recent.mapToGlobal(pos))
        if chosen == forget:
            self.recentForget.emit(path)
        elif chosen == fav:
            self.recentFavorite.emit(path, not favorite)


# ------------------------------------------------------------------ ontgrendelen

class UnlockPage(QWidget):
    unlockRequested = Signal(str, str, bool)   # wachtwoord, pad sleutelbestand, Hello gebruiken
    helloRequested = Signal()
    chooseKeyfile = Signal()
    restoreKeyfile = Signal()
    backRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.addStretch(1)
        box = card()
        box.setMinimumWidth(460)
        box.setMaximumWidth(540)
        col = QVBoxLayout(box)
        col.setContentsMargins(28, 24, 28, 24)
        col.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(_logo(40))
        self.title = label("", "subtitle")
        head.addWidget(self.title, 1)
        col.addLayout(head)
        self.path_label = label("", "muted")
        col.addWidget(self.path_label)
        self.hello_button = primary(QPushButton(T("Ontgrendel met Windows Hello", "Unlock with Windows Hello")))
        self.hello_button.clicked.connect(self.helloRequested)
        col.addWidget(self.hello_button)
        self.or_label = label(T("of met je hoofdwachtwoord:", "or with your master password:"), "muted")
        col.addWidget(self.or_label)

        col.addWidget(label(T("Hoofdwachtwoord", "Master password")))
        self.password = PasswordEdit()
        self.password.returnPressed.connect(self._submit)
        col.addWidget(self.password)

        col.addWidget(label(T("Sleutelbestand (alleen als je er een gebruikt)", "Key file (only if you use one)")))
        row = QHBoxLayout()
        self.keyfile = QLineEdit()
        self.keyfile.setReadOnly(True)
        self.keyfile.setPlaceholderText(T("Geen sleutelbestand", "No key file"))
        row.addWidget(self.keyfile, 1)
        choose = QToolButton()
        choose.setText(T("Kiezen…", "Choose…"))
        choose.clicked.connect(self.chooseKeyfile)
        row.addWidget(choose)
        clear = QToolButton()
        clear.setText("✕")
        clear.setToolTip(T("Geen sleutelbestand", "No key file"))
        clear.clicked.connect(lambda: self.keyfile.setText(""))
        row.addWidget(clear)
        col.addLayout(row)
        restore = QLabel(f"<a href='#'>{T('Sleutelbestand kwijt? Herstel het met de code van je noodblad', 'Lost the key file? Restore it with the code from your emergency sheet')}</a>")
        restore.linkActivated.connect(lambda _: self.restoreKeyfile.emit())
        col.addWidget(restore)

        self.use_hello = QCheckBox(T("Voortaan ontgrendelen met Windows Hello", "Unlock with Windows Hello from now on"))
        col.addWidget(self.use_hello)
        self.message = label("", "error")
        col.addWidget(self.message)
        self.notice = label("", "notice")
        col.addWidget(self.notice)

        buttons = QHBoxLayout()
        back = QPushButton(T("Terug", "Back"))
        back.clicked.connect(self.backRequested)
        buttons.addWidget(back)
        buttons.addStretch(1)
        self.unlock_button = primary(QPushButton(T("Ontgrendelen", "Unlock")))
        self.unlock_button.clicked.connect(self._submit)
        buttons.addWidget(self.unlock_button)
        col.addLayout(buttons)

        v = QVBoxLayout()
        v.addStretch(1)
        v.addWidget(box)
        v.addStretch(2)
        outer.addLayout(v)
        outer.addStretch(1)

    def prepare(self, path: str, keyfile: str, hello_state: str, hello_available: bool, use_hello: bool,
                hello_days: int) -> None:
        p = Path(path)
        self.title.setText(p.stem)
        self.path_label.setText(str(p))
        self.password.clear()
        self.password.toggle.setChecked(False)
        self.keyfile.setText(keyfile)
        self.message.setText("")
        show_hello = hello_state == "valid"
        self.hello_button.setVisible(show_hello)
        self.or_label.setVisible(show_hello)
        self.use_hello.setVisible(hello_available and not show_hello)
        self.use_hello.setChecked(use_hello)
        if hello_state == "expired":
            self.notice.setText(T(
                f"Voor je veiligheid vraagt NVict Pass elke {hello_days} dagen je hoofdwachtwoord. "
                "Daarna werkt Windows Hello weer.",
                f"For your safety NVict Pass asks for your master password every {hello_days} days. "
                "After that Windows Hello works again."))
            self.notice.setVisible(True)
        else:
            self.notice.setVisible(False)
        self.set_busy(False)
        self.password.setFocus()

    def set_busy(self, busy: bool, text: str = "") -> None:
        self.unlock_button.setEnabled(not busy)
        self.hello_button.setEnabled(not busy)
        self.password.setEnabled(not busy)
        if busy:
            self.message.setObjectName("muted")
            self.message.setText(text or T("Bezig met ontgrendelen…", "Unlocking…"))
        else:
            self.message.setObjectName("error")
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def show_error(self, text: str) -> None:
        self.set_busy(False)
        self.message.setText(text)
        self.password.setFocus()

    def _submit(self):
        if not self.unlock_button.isEnabled():
            return
        password = self.password.text()
        # Het hoofdwachtwoord blijft niet in het veld staan, ook niet na een typfout
        self.password.clear()
        self.unlockRequested.emit(password, self.keyfile.text(),
                                  self.use_hello.isVisible() and self.use_hello.isChecked())


# ------------------------------------------------------------------ kluis

def host_of(url: str) -> str:
    if not url:
        return ""
    if url.startswith("androidapp://"):
        return url[len("androidapp://"):]
    full = url if "://" in url else "https://" + url
    host = QUrl(full).host()
    return host[4:] if host.startswith("www.") else (host or url)


def _size_text(size: int) -> str:
    if size <= 0:
        return ""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size / 1024 / 1024:.1f} MB"


class DetailPanel(QWidget):
    """Rechts: alle velden van het gekozen item, extra velden, notities en bijlagen."""

    copyField = Signal(str, str)          # uuid, veld ("username", "password", "url", "notes" of naam extra veld)
    openUrl = Signal(str)
    editRequested = Signal(str)
    deleteRequested = Signal(str)
    attachmentAction = Signal(str, str, int)  # actie (open/save/delete/add), uuid, bijlage-id
    favoriteRequested = Signal(str, bool)
    historyRequested = Signal(str)
    passkeyRemoveRequested = Signal(str)
    qrRequested = Signal(str)
    shareRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._uid: str | None = None
        self.can_share = False   # NVict Secret staat op deze pc (zie core/secret_app.py)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(self.scroll)
        self.show_entry(None)

    def show_entry(self, entry: EntryData | None) -> None:
        look.password_shown(False)   # een ander item: getoond wachtwoord is weer verborgen
        self._uid = entry.uuid if entry else None
        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(14, 6, 10, 10)
        col.setSpacing(8)
        if entry is None:
            col.addWidget(label(T("Kies een item om de gegevens te zien.", "Choose an item to see its details."), "muted"))
            col.addStretch(1)
            self.scroll.setWidget(body)
            return
        head = QHBoxLayout()
        pic = QLabel()
        pic.setPixmap(entry_icon(entry, 44))
        head.addWidget(pic)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label(entry.title or T("(zonder titel)", "(untitled)"), "subtitle"))
        if entry.group_path:
            titles.addWidget(label(f"📁 {entry.group_path}", "purple"))
        head.addLayout(titles, 1)
        star = QToolButton()
        star.setText("★" if entry.favorite else "☆")
        star.setToolTip(T("Losmaken van bovenaan", "Unpin from the top") if entry.favorite
                        else T("Vastzetten bovenaan de lijst", "Pin to the top of the list"))
        star.setStyleSheet(f"font-size: {13 * theme.scale():.0f}pt; color: {theme.colors()['WARNING'] if entry.favorite else theme.colors()['MUTED']};")
        star.clicked.connect(lambda: self.favoriteRequested.emit(self._uid or "", not entry.favorite))
        head.addWidget(star, 0, Qt.AlignmentFlag.AlignTop)
        col.addLayout(head)
        if entry.tags:
            col.addWidget(label("🏷 " + "  ·  ".join(html.escape(t) for t in entry.tags), "muted"))
        if entry.passkey_rp:
            row = QHBoxLayout()
            row.addWidget(label(T(f"🔑 Passkey voor <b>{html.escape(entry.passkey_rp)}</b>", f"🔑 Passkey for <b>{html.escape(entry.passkey_rp)}</b>")
                                + (f" · {html.escape(entry.passkey_user)}" if entry.passkey_user else ""), "purple"), 1)
            drop = QToolButton()
            drop.setText(T("Weghalen…", "Remove…"))
            drop.setToolTip(T("Alleen de passkey uit dit item halen", "Remove only the passkey from this item"))
            drop.clicked.connect(lambda: self.passkeyRemoveRequested.emit(self._uid or ""))
            row.addWidget(drop)
            col.addLayout(row)
        state = health.expiry_state(entry)
        if entry.expires is not None:
            when = entry.expires.astimezone().strftime("%d-%m-%Y")
            text = {"expired": T(f"⚠ Verlopen op {when}: vervang dit wachtwoord", f"⚠ Expired on {when}: replace this password"),
                    "expiring": T(f"⚠ Verloopt op {when}", f"⚠ Expires on {when}")}.get(state, T(f"Verloopt op {when}", f"Expires on {when}"))
            col.addWidget(label(text, "error" if state == "expired" else ("warning" if state else "muted")))

        if entry.username:
            col.addWidget(self._field(T("Gebruikersnaam", "Username"), entry.username, "username", secret=False))
        if entry.password:
            col.addWidget(self._field(T("Wachtwoord", "Password"), entry.password, "password", secret=True))
        if entry.url:
            col.addWidget(self._field(T("Website", "Website"), entry.url, "url", secret=False, link=True))
        for f in entry.fields:
            col.addWidget(self._field(f.name, f.value, f.name, secret=f.protected))
        if entry.notes:
            col.addWidget(self._field(T("Notities", "Notes"), entry.notes, "notes", secret=False, multiline=True))

        col.addWidget(label(T("Bijlagen", "Attachments"), "section"))
        for att in entry.attachments:
            row = QFrame()
            row.setObjectName("field")
            r = QHBoxLayout(row)
            r.setContentsMargins(10, 4, 4, 4)
            name = label(f"📎 {att.name}  <span style='color:gray'>{_size_text(att.size)}</span>", wrap=True)
            r.addWidget(name, 1)
            for text, action, tip in ((T("Openen", "Open"), "open", ""), (T("Opslaan…", "Save…"), "save", ""),
                                      ("✕", "delete", T("Bijlage verwijderen", "Delete attachment"))):
                b = QToolButton()
                b.setText(text)
                if tip:
                    b.setToolTip(tip)
                b.clicked.connect(lambda _=False, a=action, i=att.id: self.attachmentAction.emit(a, self._uid or "", i))
                r.addWidget(b)
            col.addWidget(row)
        add = QToolButton()
        add.setText(T("＋ Bijlage toevoegen…", "＋ Add attachment…"))
        add.clicked.connect(lambda: self.attachmentAction.emit("add", self._uid or "", -1))
        col.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)

        col.addStretch(1)
        buttons = QHBoxLayout()
        edit = primary(QPushButton(T("Bewerken", "Edit")))
        edit.clicked.connect(lambda: self.editRequested.emit(self._uid or ""))
        delete = QPushButton(T("Verwijderen", "Delete"))
        delete.clicked.connect(lambda: self.deleteRequested.emit(self._uid or ""))
        buttons.addWidget(edit)
        buttons.addWidget(delete)
        if entry.history_count:
            history = QPushButton(T(f"Geschiedenis ({entry.history_count})…", f"History ({entry.history_count})…"))
            history.clicked.connect(lambda: self.historyRequested.emit(self._uid or ""))
            buttons.addWidget(history)
        if look.qr_codes():
            qr = QPushButton(T("QR-code…", "QR code…"))
            qr.setToolTip(T("Gegevens van dit item als QR-code tonen, om met een telefoon te scannen",
                            "Show the details of this item as a QR code, to scan with a phone"))
            qr.clicked.connect(lambda: self.qrRequested.emit(self._uid or ""))
            buttons.addWidget(qr)
        if self.can_share:
            share = QPushButton(T("Eenmalig delen…", "Share once…"))
            share.setToolTip(T("Een link maken waarmee iemand deze gegevens één keer kan bekijken",
                               "Create a link that lets someone view these details once"))
            share.clicked.connect(lambda: self.shareRequested.emit(self._uid or ""))
            buttons.addWidget(share)
        buttons.addStretch(1)
        col.addLayout(buttons)
        self.scroll.setWidget(body)

    def _field(self, name: str, value: str, key: str, secret: bool, link: bool = False, multiline: bool = False) -> QFrame:
        box = QFrame()
        box.setObjectName("field")
        row = QHBoxLayout(box)
        row.setContentsMargins(10, 6, 4, 6)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        texts.addWidget(label(name, "fieldname", wrap=False))
        shown = QLabel()
        shown.setWordWrap(multiline)
        shown.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction if secret
                                      else Qt.TextInteractionFlag.TextSelectableByMouse)
        if secret:
            shown.setProperty("mono", True)
        masked = "•" * min(max(len(value), 8), 16)
        shown.setText(masked if secret else value)
        texts.addWidget(shown)
        row.addLayout(texts, 1)
        if secret:
            toggle = QToolButton()
            toggle.setText(T("Toon", "Show"))
            toggle.setCheckable(True)

            def flip(on, s=shown, t=toggle):
                if secret:
                    look.password_shown(on)
                if on and key == "password" and look.readable():
                    s.setTextFormat(Qt.TextFormat.RichText)
                    s.setText(look.readable_html(value))
                else:
                    s.setTextFormat(Qt.TextFormat.PlainText)
                    s.setText(value if on else masked)
                t.setText(T("Verberg", "Hide") if on else T("Toon", "Show"))
            toggle.toggled.connect(flip)
            row.addWidget(toggle)
        if link:
            go = QToolButton()
            go.setText(T("Openen", "Open"))
            go.clicked.connect(lambda: self.openUrl.emit(self._uid or ""))
            row.addWidget(go)
        copy = QToolButton()
        copy.setText(T("Kopieer", "Copy"))
        copy.clicked.connect(lambda: self.copyField.emit(self._uid or "", key))
        row.addWidget(copy)
        return box


class Ribbon(QWidget):
    """Lint bovenaan het venster: Nieuw / Groep / Generator / Vergrendelen, wat je met de open database doet, plus
    Instellingen en Afsluiten. Alles wat met instellingen te maken heeft (ook het noodblad) staat in Instellingen
    (tabbladen), niet hier."""

    action = Signal(str)
    #: knoppen die een ontgrendelde database nodig hebben
    VAULT_ACTIONS = {"new", "group", "health", "trash", "import", "export"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ribbon")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rib = QHBoxLayout(self)
        rib.setContentsMargins(12, 4, 12, 4)
        rib.setSpacing(2)
        self._buttons: dict[str, tuple[QToolButton, str]] = {}
        for key, icon, text, tip in (
            ("new", "add", T("Nieuw", "New"), T("Nieuw item (Ctrl+N)", "New item (Ctrl+N)")),
            ("group", "create_new_folder", T("Groep", "Group"), T("Nieuwe groep", "New group")),
            ("generator", "key", T("Generator", "Generator"), T("Wachtwoordgenerator", "Password generator")),
            ("lock", "lock", T("Vergrendelen", "Lock"),
             T("Deze database of alle databases vergrendelen (Ctrl+L = alle)", "Lock this database or all databases (Ctrl+L = all)")),
            (None, None, None, None),
            ("health", "health_and_safety", T("Controle", "Check"), T("Wachtwoordcontrole…", "Password check…")),
            ("trash", "delete", T("Prullenbak", "Recycle bin"), T("Prullenbak…", "Recycle bin…")),
            (None, None, None, None),
            ("import", "file_download", T("Importeren", "Import"),
             T("Importeren uit CSV of samenvoegen met een ander databasebestand",
               "Import from CSV or merge with another database file")),
            ("export", "file_upload", T("Exporteren", "Export"), T("Exporteren naar CSV…", "Export to CSV…")),
            (None, None, None, None),
            ("settings", "settings", T("Instellingen", "Settings"), T("Instellingen", "Settings")),
            ("quit", "close", T("Afsluiten", "Quit"), T("NVict Pass helemaal afsluiten (Ctrl+Q)", "Quit NVict Pass completely (Ctrl+Q)")),
        ):
            if key is None:
                line = QFrame()
                line.setFrameShape(QFrame.Shape.VLine)
                line.setObjectName("ribbonline")
                rib.addWidget(line)
                continue
            button = QToolButton()
            button.setProperty("ribbon", True)
            button.setText(text)
            button.setToolTip(tip)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIconSize(QSize(22, 22))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if key == "settings":
                button.setCheckable(True)
            if key == "lock":
                menu = QMenu(button)
                menu.addAction(T("Deze database vergrendelen", "Lock this database")).triggered.connect(
                    lambda: self.action.emit("lock_this"))
                menu.addAction(T("Alle databases vergrendelen (Ctrl+L)", "Lock all databases (Ctrl+L)")).triggered.connect(
                    lambda: self.action.emit("lock_all"))
                button.setMenu(menu)
                button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                self._lock_menu = menu
            elif key == "import":
                menu = QMenu(button)
                menu.addAction(T("Importeren uit CSV (Chrome, Edge, Firefox, Bitwarden…)…",
                                 "Import from CSV (Chrome, Edge, Firefox, Bitwarden…)…")).triggered.connect(
                    lambda: self.action.emit("import"))
                menu.addAction(T("Samenvoegen met ander bestand (.kdbx)…", "Merge with another file (.kdbx)…")).triggered.connect(
                    lambda: self.action.emit("merge"))
                button.setMenu(menu)
                button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                self._import_menu = menu
            else:
                button.clicked.connect(lambda _=False, k=key: self.action.emit(k))
            rib.addWidget(button)
            self._buttons[key] = (button, icon)
        rib.addStretch(1)
        rib.addWidget(_logo(24))
        self.refresh_icons()

    def refresh_icons(self) -> None:
        """Pictogrammen opnieuw tekenen in de tekstkleur van het (nieuwe) thema."""
        for button, icon in self._buttons.values():
            button.setIcon(look.menu_icon(icon, 22, disabled=True))
        for action in self._lock_menu.actions():
            action.setIcon(look.menu_icon("lock"))
        for action, icon in zip(self._import_menu.actions(), ("file_download", "call_merge")):
            action.setIcon(look.menu_icon(icon))

    def set_vault_open(self, unlocked: bool, any_unlocked: bool | None = None) -> None:
        """``unlocked``: de database vooraan is open; ``any_unlocked``: er is minstens één database open
        (Vergrendelen werkt dan ook vanaf een vergrendeld tabblad: "Alle databases")."""
        for key in self.VAULT_ACTIONS:
            self._buttons[key][0].setEnabled(unlocked)
        self._buttons["lock"][0].setEnabled(unlocked if any_unlocked is None else any_unlocked)

    def set_settings_shown(self, shown: bool) -> None:
        self._buttons["settings"][0].setChecked(shown)

    def button(self, key: str) -> QToolButton:
        return self._buttons[key][0]


class VaultPage(QWidget):
    addRequested = Signal()
    editRequested = Signal(str)
    deleteRequested = Signal(str)
    copyField = Signal(str, str)
    openUrl = Signal(str)
    lockRequested = Signal()
    lockAllRequested = Signal()
    generatorRequested = Signal()
    menuAction = Signal(str)
    groupAction = Signal(str, str)            # new/rename/move/delete, groep-uuid
    attachmentAction = Signal(str, str, int)
    favoriteRequested = Signal(str, bool)
    historyRequested = Signal(str)
    passkeyRemoveRequested = Signal(str)
    qrRequested = Signal(str)
    shareRequested = Signal(str)
    sortChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[EntryData] = []
        self._groups: list[GroupData] = []
        self._current_group: str | None = None
        self._open: set[str] = set()   # groepen die de gebruiker heeft opengeklapt
        self._root: str | None = None
        self._trash_count = 0
        self._used: dict = {}
        self._sort = "name"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 10, 16, 8)
        outer.addWidget(body, 1)

        # Nieuw / Groep / Generator / Vergrendelen staan in het lint; hier alleen zoeken
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("Zoeken in items en mappen… (Ctrl+F)", "Search items and folders… (Ctrl+F)"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._fill_entries())
        top.addWidget(self.search, 1)
        layout.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setMinimumWidth(170)
        self.tree.itemSelectionChanged.connect(self._group_selected)
        self.tree.itemExpanded.connect(self._group_expanded)
        self.tree.itemCollapsed.connect(self._group_collapsed)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._group_menu)
        split.addWidget(self.tree)

        middle = QWidget()
        mid = QVBoxLayout(middle)
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(4)
        self.notice = label("", "notice")
        self.notice.setTextFormat(Qt.TextFormat.RichText)
        self.notice.setOpenExternalLinks(False)        # anders komt linkActivated niet
        self.notice.linkActivated.connect(lambda _l: self.menuAction.emit("health"))
        self.notice.setVisible(False)
        mid.addWidget(self.notice)
        # Naast de database staat een conflictkopie van de cloud: aanbieden om samen te voegen
        self.copy_notice = label("", "notice")
        self.copy_notice.setTextFormat(Qt.TextFormat.RichText)
        self.copy_notice.setOpenExternalLinks(False)
        self.copy_notice.linkActivated.connect(self.menuAction.emit)
        self.copy_notice.setVisible(False)
        mid.addWidget(self.copy_notice)
        bar = QHBoxLayout()
        self.location = label("", "muted", wrap=False)
        bar.addWidget(self.location, 1)
        self.tag_filter = QComboBox()
        self.tag_filter.setToolTip(T("Alleen items met dit label (in alle groepen)", "Only items with this label (in all groups)"))
        self.tag_filter.currentIndexChanged.connect(lambda _i: self._fill_entries())
        bar.addWidget(self.tag_filter)
        self.sort_box = QComboBox()
        for code, text in (("name", T("Op naam", "By name")), ("modified", T("Laatst gewijzigd", "Last modified")),
                           ("used", T("Laatst gebruikt", "Last used")), ("created", T("Nieuwste eerst", "Newest first"))):
            self.sort_box.addItem(text, code)
        self.sort_box.currentIndexChanged.connect(self._sort_changed)
        bar.addWidget(self.sort_box)
        mid.addLayout(bar)
        self.model = QStandardItemModel(0, 4)
        self.model.setHorizontalHeaderLabels([T("Titel", "Title"), T("Gebruikersnaam", "Username"),
                                              T("Website", "Website"), T("Groep", "Group")])
        self.proxy = QSortFilterProxyModel()
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.table = QTableView()
        self.table.setObjectName("entries")
        self.table.setModel(self.proxy)
        self.table.setItemDelegateForColumn(0, _GroupBarDelegate(self.table))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.setIconSize(QSize(28, 28))
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setHighlightSections(False)
        self.table.doubleClicked.connect(lambda _: self._activate())
        self.table.clicked.connect(self._clicked)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.selectionModel().selectionChanged.connect(self._selection_changed)
        mid.addWidget(self.table, 1)
        self.empty = label("", "muted")
        self.empty.setTextFormat(Qt.TextFormat.RichText)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mid.addWidget(self.empty, 1)
        self.content = QSplitter(Qt.Orientation.Horizontal)
        self.content.setChildrenCollapsible(False)
        self.content.addWidget(middle)

        self.detail = DetailPanel()
        self.detail.setMinimumWidth(280)
        self.detail.copyField.connect(self.copyField)
        self.detail.openUrl.connect(self.openUrl)
        self.detail.editRequested.connect(self.editRequested)
        self.detail.deleteRequested.connect(self.deleteRequested)
        self.detail.attachmentAction.connect(self.attachmentAction)
        self.detail.favoriteRequested.connect(self.favoriteRequested)
        self.detail.historyRequested.connect(self.historyRequested)
        self.detail.passkeyRemoveRequested.connect(self.passkeyRemoveRequested)
        self.detail.qrRequested.connect(self.qrRequested)
        self.detail.shareRequested.connect(self.shareRequested)
        self.content.addWidget(self.detail)
        split.addWidget(self.content)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 9)
        split.setSizes([200, 900])
        layout.addWidget(split, 1)
        self._detail_position = ""
        self.set_detail_position("right")

        for keys, handler in (
            (QKeySequence.StandardKey.Find, lambda: (self.search.setFocus(), self.search.selectAll())),
            (QKeySequence.StandardKey.New, self.addRequested.emit),
            ("Ctrl+L", self.lockAllRequested.emit),
            ("Ctrl+B", lambda: self._emit_field("username")),
            ("Ctrl+U", lambda: self._emit_selected(self.openUrl)),
            ("Delete", lambda: self._emit_selected(self.deleteRequested)),
        ):
            sc = QShortcut(QKeySequence(keys), self)
            sc.activated.connect(handler)
        copy = QShortcut(QKeySequence.StandardKey.Copy, self.table)
        copy.activated.connect(lambda: self._emit_field("password"))
        enter = QShortcut(QKeySequence("Return"), self.table)
        enter.activated.connect(self._activate)
        self.search.returnPressed.connect(self._focus_first)

    # --- indeling ----------------------------------------------------------

    def set_copies(self, names: list[str]) -> None:
        """Melding boven de lijst over conflictkopieën naast de database (leeg = geen melding)."""
        if names:
            first = html.escape(names[0])
            more = len(names) - 1
            extra_nl, extra_en = (f" (en nog {more})", f" (and {more} more)") if more else ("", "")
            self.copy_notice.setText(T(
                f"⚠ De cloud heeft een tweede versie van deze database bewaard: {first}{extra_nl}. "
                "<a href='merge_copy'>Samenvoegen…</a> &nbsp; <a href='hide_copies'>Nu niet</a>",
                f"⚠ The cloud has kept a second version of this database: {first}{extra_en}. "
                "<a href='merge_copy'>Merge…</a> &nbsp; <a href='hide_copies'>Not now</a>"))
        self.copy_notice.setVisible(bool(names))

    def refresh_icons(self) -> None:
        """Pictogrammen opnieuw tekenen in de tekstkleur van het (nieuwe) thema (de knoppen staan in het lint)."""

    def set_detail_position(self, position: str) -> None:
        """Waar de gegevens van het gekozen item staan: right, bottom of hidden."""
        if position not in ("right", "bottom", "hidden"):
            position = "right"
        if position == self._detail_position:
            return
        self._detail_position = position
        self.detail.setVisible(position != "hidden")
        if position == "bottom":
            self.content.setOrientation(Qt.Orientation.Vertical)
            self.detail.setMinimumWidth(0)
            self.detail.setMinimumHeight(180)
            self.content.setSizes([520, 300])
        elif position == "right":
            self.content.setOrientation(Qt.Orientation.Horizontal)
            self.detail.setMinimumHeight(0)
            self.detail.setMinimumWidth(280)
            self.content.setSizes([520, 380])

    # --- gegevens ----------------------------------------------------------

    def set_data(self, groups: list[GroupData], entries: list[EntryData], keep: str | None = None, group: str | None = None, trash_count: int = 0,
                 tags: list[str] | None = None, used: dict | None = None, sort: str = "name") -> None:
        self._trash_count = trash_count
        self._used = used or {}
        self._sort = sort
        self.sort_box.blockSignals(True)
        self.sort_box.setCurrentIndex(max(0, self.sort_box.findData(sort)))
        self.sort_box.blockSignals(False)
        wanted = self.__dict__.pop("_restore_tag", None)
        if wanted is None:
            wanted = self.tag_filter.currentData()
        self.tag_filter.blockSignals(True)
        self.tag_filter.clear()
        self.tag_filter.addItem(T("Alle labels", "All labels"), "")
        for tag in tags or []:
            self.tag_filter.addItem(f"🏷 {tag}", tag)
        self.tag_filter.setCurrentIndex(max(0, self.tag_filter.findData(wanted or "")))
        self.tag_filter.setVisible(bool(tags))
        self.tag_filter.blockSignals(False)
        selected = keep or self.selected_uuid()
        self._entries = entries
        self._groups = groups
        self._root = next((g.uuid for g in groups if g.parent is None), None)
        known = {g.uuid for g in groups}
        if group is not None:
            self._current_group = group
        if self._current_group not in known:
            self._current_group = self._root
        self._fill_tree()
        self._fill_entries(selected)

    def current_group(self) -> str | None:
        return self._current_group

    def new_group(self) -> None:
        """Nieuwe groep in de map die open staat (knop Groep in het lint)."""
        self.groupAction.emit("new", self._current_group or self._root or "")

    def _fill_tree(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        items: dict[str, QTreeWidgetItem] = {}
        for g in self._groups:
            count = sum(1 for e in self._entries if e.group_uuid == g.uuid)
            if g.parent is None:
                item = QTreeWidgetItem([T("🏠  Alles", "🏠  All") + (f"   {count}" if count else "")])
                self.tree.addTopLevelItem(item)
            else:
                pic = look.group_icon(g)
                if g.color:
                    pic = look.color_dot(g.color, 16)
                item = QTreeWidgetItem([("" if pic else "📁  ") + g.name + (f"   {count}" if count else "")])
                if pic is not None:
                    item.setIcon(0, QIcon(pic))
                parent = items.get(g.parent)
                (parent.addChild(item) if parent is not None else self.tree.addTopLevelItem(item))
            item.setData(0, Qt.ItemDataRole.UserRole, g.uuid)
            item.setToolTip(0, g.path or g.name)
            items[g.uuid] = item
        trash = QTreeWidgetItem([T("🗑  Prullenbak", "🗑  Recycle bin") + (f"   {self._trash_count}" if self._trash_count else "")])
        trash.setData(0, Qt.ItemDataRole.UserRole, "__trash__")
        trash.setToolTip(0, T("Verwijderde items terugzetten of definitief verwijderen", "Restore or permanently delete deleted items"))
        self.tree.addTopLevelItem(trash)
        # Mappen staan dicht tot de gebruiker ze opent; alleen de weg naar de gekozen groep gaat open
        parents = {g.uuid: g.parent for g in self._groups}
        up = parents.get(self._current_group)
        while up is not None and up not in self._open:
            self._open.add(up)
            up = parents.get(up)
        self._open &= set(items)
        for uid, item in items.items():
            item.setExpanded(uid == self._root or uid in self._open)
        if self._current_group in items:
            self.tree.setCurrentItem(items[self._current_group])
        self.tree.blockSignals(False)

    def _group_expanded(self, item):
        self._open.add(item.data(0, Qt.ItemDataRole.UserRole))

    def _group_collapsed(self, item):
        self._open.discard(item.data(0, Qt.ItemDataRole.UserRole))

    def _fill_entries(self, keep: str | None = None):
        keep = keep or self.selected_uuid()
        needle = self.search.text().strip().lower()
        tag = self.tag_filter.currentData() or ""
        found_groups = []
        if needle:
            found_groups = [g for g in self._groups if g.parent is not None and needle in (g.name or "").lower()]
        if needle or tag:
            shown = [e for e in self._entries if needle in " ".join(
                [e.title, e.username, e.url, e.notes] + e.tags + [f.value for f in e.fields if not f.protected]).lower()]
            if tag:
                shown = [e for e in shown if tag.lower() in (t.lower() for t in e.tags)]
            if tag:
                found_groups = []
            where = T(f"Label '{tag}'", f"Label '{tag}'") if tag and not needle else T("Zoekresultaten", "Search results")
            counts = T(f"{len(found_groups)} mappen, {len(shown)} items", f"{len(found_groups)} folders, {len(shown)} items") \
                if found_groups else str(len(shown))
            self.location.setText(T(f"{where} in alle groepen ({counts})", f"{where} in all groups ({counts})"))
        else:
            shown = [e for e in self._entries if e.group_uuid == self._current_group]
            group = next((g for g in self._groups if g.uuid == self._current_group), None)
            where = group.path if group and group.path else T("Alles (hoofdgroep)", "All (root group)")
            self.location.setText(f"📁 {where}")
        needle = needle or tag
        self.table.setColumnHidden(3, not needle)
        shown = _ordered(shown, self._sort, self._used, look.favorites_top())
        colors = {g.uuid: g.color for g in self._groups}
        expiring = 0
        for e in self._entries:
            if health.expiry_state(e):
                expiring += 1
        if expiring:
            self.notice.setText(T(f"⚠ {expiring} wachtwoord(en) verlopen of verlopen binnenkort. <a href='health'>Bekijken</a>",
                                  f"⚠ {expiring} password(s) expired or expiring soon. <a href='health'>View</a>"))
        self.notice.setVisible(bool(expiring))
        shown_details = look.details()
        self.table.setColumnHidden(1, shown_details in ("website", "none"))
        self.table.setColumnHidden(2, shown_details in ("username", "none"))
        row_height, icon_size = look.row_sizes()
        self.table.verticalHeader().setDefaultSectionSize(row_height)
        self.table.setIconSize(QSize(icon_size, icon_size))
        self.model.removeRows(0, self.model.rowCount())
        bold = QFont()
        bold.setBold(True)
        counts = {}
        for e in self._entries:
            counts[e.group_uuid] = counts.get(e.group_uuid, 0) + 1
        folder = look.menu_icon("folder_open", icon_size)
        for g in found_groups:
            # een gevonden map: klikken opent de map
            parent_path = g.path.rsplit(" / ", 1)[0] if " / " in g.path else ""
            n = counts.get(g.uuid, 0)
            texts = ("📁  " + g.name if folder.isNull() else g.name,
                     parent_path.replace(" / ", " › ") if parent_path else T("in Alles", "in All"),
                     T(f"{n} items", f"{n} items") if n != 1 else T("1 item", "1 item"), g.path.replace(" / ", " › "))
            row = []
            for col, value in enumerate(texts):
                item = QStandardItem(value)
                item.setData(_GROUP_PREFIX + g.uuid, Qt.ItemDataRole.UserRole)
                item.setToolTip(T("Klik om deze map te openen", "Click to open this folder"))
                if col == 0:
                    item.setData(folder, Qt.ItemDataRole.DecorationRole)
                    item.setData(g.color, _COLOR_ROLE)
                    item.setFont(bold)
                    item.setForeground(QColor(theme.colors()["ACCENT"]))
                row.append(item)
            self.model.appendRow(row)
        for e in shown:
            row = []
            state = health.expiry_state(e)
            title = ("★ " if e.favorite else "") + ("⚠ " if state == "expired" else "") + (e.title or T("(zonder titel)", "(untitled)"))
            for col, value in enumerate((title, e.username, host_of(e.url), e.group_path)):
                item = QStandardItem(value)
                item.setData(e.uuid, Qt.ItemDataRole.UserRole)
                if col == 0:
                    item.setData(entry_icon(e, icon_size), Qt.ItemDataRole.DecorationRole)
                    item.setData(colors.get(e.group_uuid, ""), _COLOR_ROLE)
                    item.setFont(bold)
                    if state == "expired":
                        item.setForeground(QColor(theme.colors()["ERROR"]))
                    if e.attachments:
                        item.setToolTip(T("Heeft bijlagen", "Has attachments"))
                row.append(item)
            self.model.appendRow(row)
        has = bool(shown) or bool(found_groups)
        self.table.setVisible(has)
        self.empty.setVisible(not has)
        if not has:
            self.empty.setText(T("Niets gevonden.", "Nothing found.") if needle else (
                T("Nog geen items. Klik op <b>＋ Nieuw</b> om je eerste wachtwoord toe te voegen.",
                  "No items yet. Click <b>＋ New</b> to add your first password.") if not self._entries
                else T("Deze groep is leeg.", "This group is empty.")))
        if keep:
            self.select(keep)
        if self._selected_value() is None and self.proxy.rowCount():
            first = next((r for r in range(self.proxy.rowCount())
                          if not str(self.proxy.index(r, 0).data(Qt.ItemDataRole.UserRole)).startswith(_GROUP_PREFIX)), 0)
            self.table.selectRow(first)
        self._selection_changed()

    def select(self, uid: str) -> None:
        for r in range(self.proxy.rowCount()):
            if self.proxy.index(r, 0).data(Qt.ItemDataRole.UserRole) == uid:
                self.table.selectRow(r)
                self.table.scrollTo(self.proxy.index(r, 0))
                return

    def selected_uuid(self) -> str | None:
        """Het gekozen item (None als er niets of een gevonden map gekozen is)."""
        value = self._selected_value()
        return None if value is None or value.startswith(_GROUP_PREFIX) else value

    def _selected_value(self) -> str | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return rows[0].data(Qt.ItemDataRole.UserRole) if rows else None

    def open_group(self, uid: str) -> None:
        """Naar een map (bijvoorbeeld uit de zoekresultaten): de zoekopdracht vervalt, de boom klapt open tot de map."""
        self._current_group = uid
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._fill_tree()
        self._fill_entries()
        self.table.setFocus()

    def _clicked(self, index):
        value = index.data(Qt.ItemDataRole.UserRole) if index.isValid() else None
        if value and value.startswith(_GROUP_PREFIX):
            self.open_group(value[len(_GROUP_PREFIX):])

    def _activate(self):
        """Dubbelklik of Enter: een map openen, of het item bewerken."""
        value = self._selected_value()
        if value and value.startswith(_GROUP_PREFIX):
            self.open_group(value[len(_GROUP_PREFIX):])
        elif value:
            self.editRequested.emit(value)

    def save_view(self) -> dict:
        """Wat er in beeld is (voor het wisselen tussen tabbladen)."""
        return {"group": self._current_group, "open": set(self._open), "search": self.search.text(),
                "selected": self.selected_uuid(), "tag": self.tag_filter.currentData() or ""}

    def restore_view(self, view: dict) -> None:
        self._current_group = view.get("group")
        self._open = set(view.get("open") or ())
        self.search.blockSignals(True)
        self.search.setText(view.get("search") or "")
        self.search.blockSignals(False)
        self._restore_tag = view.get("tag") or ""

    def clear(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        self.tree.clear()
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.tag_filter.blockSignals(True)
        self.tag_filter.clear()
        self.tag_filter.blockSignals(False)
        self._entries, self._groups = [], []
        self._open.clear()             # bij het volgende openen staan alle mappen weer dicht
        self._current_group = None
        self.detail.show_entry(None)

    # --- intern ------------------------------------------------------------

    def _selection_changed(self, *_):
        uid = self.selected_uuid()
        self.detail.show_entry(next((e for e in self._entries if e.uuid == uid), None))

    def _group_selected(self):
        item = self.tree.currentItem()
        if item is None:
            return
        if item.data(0, Qt.ItemDataRole.UserRole) == "__trash__":
            # Prullenbak opent een eigen venster; de selectie blijft op de groep
            self.tree.blockSignals(True)
            self._fill_tree()
            self.tree.blockSignals(False)
            self.menuAction.emit("trash")
            return
        self._current_group = item.data(0, Qt.ItemDataRole.UserRole)
        if self.search.text():
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        self._fill_entries()

    def _group_menu(self, pos):
        item = self.tree.itemAt(pos)
        if item is None:
            return
        uid = item.data(0, Qt.ItemDataRole.UserRole)
        if uid == "__trash__":
            return
        menu = QMenu(self)
        actions = {menu.addAction(look.menu_icon("create_new_folder"), T("Nieuwe subgroep…", "New subgroup…")): "new"}
        colors = menu.addMenu(look.menu_icon("palette"), T("Kleur", "Colour"))
        current = next((g.color for g in self._groups if g.uuid == uid), "")
        for color in look.GROUP_COLORS:
            action = colors.addAction(QIcon(look.color_dot(color, 16)), "✓" if color == current else "")
            actions[action] = f"color:{color}"
        colors.addSeparator()
        actions[colors.addAction(T("Geen kleur", "No colour"))] = "color:"
        if uid != self._root:
            actions[menu.addAction(look.menu_icon("edit"), T("Naam wijzigen…", "Rename…"))] = "rename"
            actions[menu.addAction(look.menu_icon("drive_file_move"), T("Verplaatsen naar…", "Move to…"))] = "move"
            menu.addSeparator()
            actions[menu.addAction(look.menu_icon("delete"), T("Verwijderen", "Delete"))] = "delete"
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen in actions:
            self.groupAction.emit(actions[chosen], uid)

    def _focus_first(self):
        if self.proxy.rowCount():
            if self._selected_value() is None:
                self.table.selectRow(0)
            self.table.setFocus()

    def _emit_selected(self, signal):
        uid = self.selected_uuid()
        if uid:
            signal.emit(uid)

    def _toggle_favorite(self):
        uid = self.selected_uuid()
        entry = next((e for e in self._entries if e.uuid == uid), None)
        if entry is not None:
            self.favoriteRequested.emit(uid, not entry.favorite)

    def _sort_changed(self, _index: int):
        self._sort = self.sort_box.currentData() or "name"
        self.sortChanged.emit(self._sort)
        self._fill_entries()

    def _emit_field(self, field: str):
        uid = self.selected_uuid()
        if uid:
            self.copyField.emit(uid, field)

    def _context_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        if str(index.data(Qt.ItemDataRole.UserRole)).startswith(_GROUP_PREFIX):
            return
        menu = QMenu(self)
        items = [
            ("person", T("Kopieer gebruikersnaam", "Copy username"), lambda: self._emit_field("username")),
            ("content_copy", T("Kopieer wachtwoord", "Copy password"), lambda: self._emit_field("password")),
            ("open_in_new", T("Open website", "Open website"), lambda: self._emit_selected(self.openUrl)),
        ]
        if look.qr_codes():
            items.append(("qr_code_2", T("QR-code tonen…", "Show QR code…"), lambda: self._emit_selected(self.qrRequested)))
        if self.detail.can_share:
            items.append(("open_in_new", T("Eenmalig delen…", "Share once…"), lambda: self._emit_selected(self.shareRequested)))
        items += [
            (None, None, None),
            ("push_pin", T("Vastzetten bovenaan / losmaken", "Pin to top / unpin"), self._toggle_favorite),
            ("edit", T("Bewerken", "Edit"), lambda: self._emit_selected(self.editRequested)),
            ("delete", T("Verwijderen", "Delete"), lambda: self._emit_selected(self.deleteRequested)),
        ]
        actions = {}
        for icon, text, handler in items:
            if text is None:
                menu.addSeparator()
            else:
                actions[menu.addAction(look.menu_icon(icon), text)] = handler
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen in actions:
            actions[chosen]()


_COLOR_ROLE = Qt.ItemDataRole.UserRole + 1
_GROUP_PREFIX = "group:"   # een gevonden map in de lijst (in plaats van een item-uuid)


class _GroupBarDelegate(QStyledItemDelegate):
    """Een smalle streep in de kleur van de groep links van de titel."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        color = index.data(_COLOR_ROLE)
        if color:
            painter.save()
            painter.fillRect(option.rect.x(), option.rect.y() + 4, 4, option.rect.height() - 8, QColor(color))
            painter.restore()


def _ordered(entries: list, sort: str, used: dict, favorites_top: bool) -> list:
    """Volgorde in de lijst: vastgezette items eerst (als dat aan staat), dan volgens de gekozen sortering."""
    def stamp(value):
        return value.timestamp() if value is not None else 0.0
    by_name = sorted(entries, key=lambda e: (e.title or "").lower())
    if sort == "modified":
        result = sorted(by_name, key=lambda e: stamp(e.modified), reverse=True)
    elif sort == "used":
        result = sorted(by_name, key=lambda e: used.get(e.uuid, 0), reverse=True)
    elif sort == "created":
        result = sorted(by_name, key=lambda e: stamp(e.created), reverse=True)
    else:
        result = by_name
    if favorites_top:
        result = [e for e in result if e.favorite] + [e for e in result if not e.favorite]
    return result
