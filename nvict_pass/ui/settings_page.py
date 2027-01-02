# -*- coding: utf-8 -*-
"""Instellingen: één pagina met tabbladen (zoals IDP lite). Een wijziging geldt meteen; er is geen knop Opslaan."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from ..core import autostart
from . import look, theme, updates as updatesmod
from .dialogs import CHROME_STORE, EDGE_STORE, _with_info
from .i18n import T
from .widgets import label


def _combo(options, current) -> QComboBox:
    box = QComboBox()
    for code, text in options:
        box.addItem(text, code)
    box.setCurrentIndex(max(0, box.findData(current)))
    return box


def _choice(options, current, unit) -> QComboBox:
    """Keuzelijst met vaste waarden; een eerder ingestelde afwijkende waarde blijft kiesbaar."""
    box = QComboBox()
    values = dict(options)
    if current not in values:
        values[current] = f"{current} {unit}"
    for value in sorted(values, key=lambda v: (v == 0, v)):
        box.addItem(values[value], value)
    box.setCurrentIndex(max(0, box.findData(current)))
    return box


def _button(icon: str, text: str, handler) -> QPushButton:
    button = QPushButton(text)
    button.setIcon(look.menu_icon(icon, 16))
    button.clicked.connect(handler)
    return button


def _row(*widgets) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    for w in widgets:
        row.addWidget(w)
    row.addStretch(1)
    return box


class SettingsPage(QWidget):
    """Tabbladen Uiterlijk, Beveiliging, Database, Browser en Algemeen."""

    closeRequested = Signal()
    TABS = ("look", "security", "database", "browser", "general")

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.settings = window.settings
        self._target = None       # het tabblad (database) waar Instellingen › Database over gaat
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(4)
        head = QHBoxLayout()
        head.setContentsMargins(16, 0, 16, 0)
        back = QToolButton()
        back.setText("←")
        back.setToolTip(T("Terug (Esc)", "Back (Esc)"))
        back.setStyleSheet("font-size: 15pt;")
        back.clicked.connect(self.closeRequested)
        head.addWidget(back)
        head.addWidget(label(T("Instellingen", "Settings"), "subtitle", wrap=False))
        head.addStretch(1)
        head.addWidget(label(T("Wijzigingen gelden meteen", "Changes apply immediately"), "muted", wrap=False))
        outer.addLayout(head)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("settingstabs")
        self.tabs.setDocumentMode(True)
        outer.addWidget(self.tabs, 1)

    # --- openen en opbouwen --------------------------------------------------

    def open(self, tab: str | None = None, target=None) -> None:
        self._target = target
        self.build()
        if tab in self.TABS:
            self.tabs.setCurrentIndex(self.TABS.index(tab))

    def build(self) -> None:
        """Alles opnieuw opbouwen (na een ander thema, of als een database vergrendelt of opengaat)."""
        index = max(0, self.tabs.currentIndex())
        scroll_positions = [self.tabs.widget(i).verticalScrollBar().value() for i in range(self.tabs.count())]
        while self.tabs.count():
            page = self.tabs.widget(0)
            self.tabs.removeTab(0)
            page.deleteLater()
        if self._target not in self.window.tabs:
            self._target = self.window.tab
        for title, builder in ((T("Uiterlijk", "Appearance"), self._look),
                               (T("Beveiliging", "Security"), self._security),
                               (T("Database", "Database"), self._database),
                               (T("Browser", "Browser"), self._browser),
                               (T("Algemeen", "General"), self._general)):
            body = QWidget()
            col = QVBoxLayout(body)
            col.setContentsMargins(24, 8, 24, 24)
            builder(col)
            col.addStretch(1)
            self._align_labels(col)
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            body.setMaximumWidth(820)
            row.addWidget(body, 1)
            row.addStretch(0)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(holder)
            self.tabs.addTab(scroll, title)
        self.tabs.setCurrentIndex(min(index, self.tabs.count() - 1))
        for i, value in enumerate(scroll_positions[: self.tabs.count()]):
            QTimer.singleShot(0, lambda i=i, v=value: self.tabs.widget(i) and self.tabs.widget(i).verticalScrollBar().setValue(v))

    @staticmethod
    def _align_labels(col: QVBoxLayout) -> None:
        """Alle onderdelen van een tabblad beginnen op dezelfde plek, ook in verschillende kopjes."""
        labels = []
        for i in range(col.count()):
            form = col.itemAt(i).layout()
            if isinstance(form, QFormLayout):
                for row in range(form.rowCount()):
                    item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                    if item is not None and item.widget() is not None:
                        labels.append(item.widget())
        width = max((w.sizeHint().width() for w in labels), default=0)
        for w in labels:
            w.setMinimumWidth(max(width, 190))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.closeRequested.emit()
            return
        super().keyPressEvent(event)

    # --- hulp ----------------------------------------------------------------

    def _form(self, col: QVBoxLayout, title: str) -> QFormLayout:
        col.addWidget(label(title, "section"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(10)
        col.addLayout(form)
        return form

    def _save(self, **values) -> None:
        for key, value in values.items():
            setattr(self.settings, key, value)
        self.settings.save()

    def _look_changed(self, rebuild: bool = False, **values) -> None:
        self._save(**values)
        self.window.apply_look()
        if rebuild:
            QTimer.singleShot(0, self.build)   # nieuwe kleuren ook in deze pagina (na het signaal, niet tijdens)

    def _check(self, text: str, checked: bool, handler) -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(checked)
        box.toggled.connect(handler)
        return box

    # --- Uiterlijk -------------------------------------------------------------

    def _look(self, col):
        s = self.settings
        form = self._form(col, T("Thema", "Theme"))
        mode = _combo((("system", T("Zoals Windows", "Like Windows")), ("light", T("Licht", "Light")),
                       ("dark", T("Donker", "Dark")), ("black", T("Echt zwart", "True black"))), s.theme)
        mode.currentIndexChanged.connect(lambda _i: self._look_changed(True, theme=mode.currentData()))
        form.addRow(T("Thema", "Theme"), mode)

        accents = QGridLayout()
        accents.setSpacing(8)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for code, (nl, en, light_color, dark_color) in theme.ACCENTS.items():
            button = QToolButton()
            button.setCheckable(True)
            button.setFixedSize(30, 30)
            button.setToolTip(T(nl, en))
            button.setAccessibleName(T(nl, en))
            button.setStyleSheet(
                f"QToolButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {light_color}, stop:1 {dark_color});"
                f" border-radius: 15px; border: 2px solid transparent; }}"
                f" QToolButton:checked {{ border: 3px solid {theme.colors()['TEXT']}; }}")
            button.setChecked(code == s.accent)
            button.clicked.connect(lambda _=False, c=code: self._look_changed(True, accent=c))
            index = len(group.buttons())
            group.addButton(button)
            accents.addWidget(button, index // 6, index % 6)
        accents.setColumnStretch(6, 1)
        form.addRow(T("Accentkleur", "Accent colour"), accents)
        size = _combo((("small", T("Klein", "Small")), ("normal", T("Normaal", "Normal")),
                       ("large", T("Groot", "Large")), ("xlarge", T("Extra groot", "Extra large"))), s.text_size)
        size.currentIndexChanged.connect(lambda _i: self._look_changed(True, text_size=size.currentData()))
        form.addRow(T("Tekstgrootte", "Text size"), size)

        form = self._form(col, T("Lijst", "List"))
        density = _combo((("compact", T("Compact", "Compact")), ("normal", T("Normaal", "Normal")),
                          ("comfortable", T("Ruim", "Spacious"))), s.density)
        density.currentIndexChanged.connect(lambda _i: self._look_changed(density=density.currentData()))
        form.addRow(T("Regelhoogte", "Row height"), density)
        details = _combo((("both", T("Gebruikersnaam en website", "Username and website")),
                          ("username", T("Alleen gebruikersnaam", "Username only")),
                          ("website", T("Alleen website", "Website only")),
                          ("none", T("Alleen de titel", "Title only"))), s.list_details)
        details.currentIndexChanged.connect(lambda _i: self._look_changed(list_details=details.currentData()))
        form.addRow(T("Kolommen", "Columns"), details)
        position = _combo((("right", T("Rechts van de lijst", "Right of the list")),
                           ("bottom", T("Onder de lijst", "Below the list")),
                           ("hidden", T("Niet tonen", "Do not show"))), s.detail_position)
        position.currentIndexChanged.connect(lambda _i: self._look_changed(detail_position=position.currentData()))
        form.addRow(T("Gegevens van het item", "Item details"), position)
        icons = _combo((("letter", T("Gekleurd rondje met letter", "Coloured circle with letter")),
                        ("keepass", T("Pictogram", "Icon"))), s.icon_style)
        icons.currentIndexChanged.connect(lambda _i: self._look_changed(icon_style=icons.currentData()))
        form.addRow(T("Pictogrammen", "Icons"), _with_info(icons, T(
            "Bij 'Pictogram' kies je per item een eenvoudig pictogram in het venster Bewerken.",
            "With 'Icon' you choose a simple icon per item in the Edit window.")))
        form.addRow("", self._check(T("Vastgezette items (★) bovenaan", "Pinned items (★) at the top"), s.favorites_top,
                                    lambda on: self._look_changed(favorites_top=on)))
        form.addRow("", _with_info(self._check(T("Wachtwoord leesbaar tonen", "Show passwords readably"), s.readable_passwords,
                                               lambda on: self._look_changed(readable_passwords=on)), T(
            "Cijfers en tekens gekleurd en een vaste letterbreedte, zodat 0/O en l/1 niet te verwarren zijn.",
            "Digits and symbols coloured and a fixed width, so 0/O and l/1 are not confused.")))

    # --- Beveiliging -----------------------------------------------------------

    def _security(self, col):
        s = self.settings
        form = self._form(col, T("Vergrendelen", "Locking"))
        autolock = _choice(((1, T("1 minuut", "1 minute")), (2, T("2 minuten", "2 minutes")), (5, T("5 minuten", "5 minutes")),
                            (10, T("10 minuten", "10 minutes")), (15, T("15 minuten", "15 minutes")),
                            (30, T("30 minuten", "30 minutes")), (60, T("1 uur", "1 hour")), (0, T("Nooit", "Never"))),
                           s.autolock_minutes, T("minuten", "minutes"))

        def autolock_changed(_i):
            self._save(autolock_minutes=autolock.currentData())
            self.window.restart_autolock()
        autolock.currentIndexChanged.connect(autolock_changed)
        form.addRow(T("Vergrendelen na", "Lock after"), _with_info(autolock, T(
            "Zo lang zonder muis of toetsenbord in NVict Pass: dan vergrendelen alle geopende databases tegelijk.",
            "This long without mouse or keyboard in NVict Pass: then all open databases lock at once.")))
        form.addRow("", self._check(T("Vergrendelen bij minimaliseren", "Lock when minimized"), s.lock_on_minimize,
                                    lambda on: self._save(lock_on_minimize=on)))
        hello_days = _choice(((1, T("1 dag", "1 day")), (3, T("3 dagen", "3 days")), (7, T("7 dagen", "7 days")),
                              (14, T("14 dagen", "14 days")), (30, T("30 dagen", "30 days")),
                              (0, T("Nooit (alleen Windows Hello)", "Never (Windows Hello only)"))),
                             s.hello_days, T("dagen", "days"))
        hello_days.setEnabled(self.window.hello_available)

        def hello_changed(_i):
            days = hello_days.currentData()
            if days > 0:
                self.settings.hello_days_last = days
            self._save(hello_days=days)
        hello_days.currentIndexChanged.connect(hello_changed)
        form.addRow(T("Hoofdwachtwoord vragen na", "Ask master password after"), _with_info(hello_days, T(
            "Op 'Nooit' vraagt NVict Pass het hoofdwachtwoord niet meer zolang Windows Hello werkt. "
            "Het noodblad blijft dan je enige reserve.",
            "With 'Never' NVict Pass no longer asks for the master password while Windows Hello works. "
            "The emergency sheet is then your only backup.")))

        form = self._form(col, T("Privacy", "Privacy"))
        clipboard = _choice(((10, T("10 seconden", "10 seconds")), (20, T("20 seconden", "20 seconds")),
                             (30, T("30 seconden", "30 seconds")), (60, T("1 minuut", "1 minute")),
                             (120, T("2 minuten", "2 minutes")), (0, T("Niet wissen", "Do not clear"))),
                            s.clipboard_seconds, T("seconden", "seconds"))
        clipboard.currentIndexChanged.connect(lambda _i: self._save(clipboard_seconds=clipboard.currentData()))
        form.addRow(T("Klembord wissen na", "Clear clipboard after"), clipboard)
        form.addRow("", _with_info(self._check(
            T("Schermafbeeldingen en schermopnames toestaan", "Allow screenshots and screen recording"), s.allow_screenshots,
            lambda on: self._look_changed(allow_screenshots=on)), T(
            "Uit: de vensters van NVict Pass blijven leeg in schermafbeeldingen, opnames en bij schermdelen "
            "(bijvoorbeeld bij hulp op afstand).",
            "Off: the NVict Pass windows stay blank in screenshots, recordings and when sharing your screen "
            "(for example during remote support).")))
        form.addRow("", _with_info(self._check(
            T("QR-code van een item tonen", "Show an item as a QR code"), s.qr_codes,
            lambda on: self._look_changed(qr_codes=on)), T(
            "Aan: bij elk item staat de knop QR-code. Daarmee komen de gebruikersnaam, het wachtwoord en andere "
            "velden naar keuze als QR-code in beeld, om met de camera van een andere telefoon te scannen. "
            "Iedereen die het scherm kan zien of fotograferen, kan de code lezen.",
            "On: every item gets the QR code button. It shows the username, password and other fields of your "
            "choice as a QR code, to scan with the camera of another phone. "
            "Anyone who can see or photograph the screen can read the code.")))

    # --- Database --------------------------------------------------------------

    def _database(self, col):
        tabs = self.window.tabs
        form = self._form(col, T("Deze database", "This database"))
        if not tabs:
            col.addWidget(label(T("Er is geen database geopend.", "No database is open."), "muted"))
        else:
            target = _combo([(i, self.window.tab_name(t)) for i, t in enumerate(tabs)], tabs.index(self._target))

            def target_changed(_i):
                self._target = tabs[target.currentData()]
                QTimer.singleShot(0, self.build)
            target.currentIndexChanged.connect(target_changed)
            form.addRow(T("Instellingen voor", "Settings for"), _with_info(target, T(
                "Standaard de database van het tabblad waar je vandaan komt.",
                "By default the database of the tab you came from.")))
            tab = self._target
            unlocked = tab.vault is not None
            for icon, key, title, text in (
                ("key", "master", T("Hoofdwachtwoord", "Master password"), T("Hoofdwachtwoord wijzigen…", "Change master password…")),
                ("fingerprint", "hello", "Windows Hello", T("Windows Hello voor deze database…", "Windows Hello for this database…")),
                ("devices", "share", T("Apparaten", "Devices"), T("Op meerdere apparaten gebruiken…", "Use on multiple devices…")),
                ("print", "sheet", T("Noodblad", "Emergency sheet"), T("Noodblad afdrukken…", "Print emergency sheet…")),
            ):
                button = _button(icon, text, lambda _=False, k=key, t=tab: self.window.database_action(k, t))
                button.setEnabled(unlocked)
                form.addRow(title, _row(button))
            if not unlocked:
                form.addRow("", label(T("Ontgrendel deze database eerst om deze instellingen te wijzigen.",
                                        "Unlock this database first to change these settings."), "warning"))
            recent = self.settings.find_recent(tab.path)

            def favorite(on, path=tab.path):
                self.settings.remember(path)
                self.settings.set_favorite(path, on)
            form.addRow("", _with_info(self._check(T("Favoriet op het beginscherm", "Favourite on the start screen"),
                                                   bool(recent and recent.favorite), favorite), T(
                "Een favoriet staat bovenaan het beginscherm en in het menu van ＋ (nog een database openen).",
                "A favourite is at the top of the start screen and in the ＋ menu (open another database).")))
            form.addRow(T("Bestand", "File"), label(tab.path, "muted"))

        form = self._form(col, T("Alle databases", "All databases"))
        backup = QLineEdit(self.settings.auto_backup_dir)
        backup.setPlaceholderText(T("Uit", "Off"))
        backup.setReadOnly(True)

        def choose():
            folder = QFileDialog.getExistingDirectory(self, T("Map voor de automatische back-up", "Folder for the automatic backup"),
                                                      backup.text() or str(Path.home()))
            if folder:
                backup.setText(str(Path(folder)))
                self._look_changed(auto_backup_dir=str(Path(folder)))

        def off():
            backup.setText("")
            self._look_changed(auto_backup_dir="")
        row = QHBoxLayout()
        row.addWidget(backup, 1)
        row.addWidget(_button("folder_open", T("Kies map…", "Choose folder…"), choose))
        row.addWidget(QPushButton(T("Uit", "Off"), clicked=off))
        form.addRow(T("Automatische back-up", "Automatic backup"), _with_info(row, T(
            "Na elke wijziging een kopie van de database in deze map (bijvoorbeeld op de NAS). "
            "Eén bestand per dag, de laatste 10 blijven staan. Openen met hetzelfde hoofdwachtwoord.",
            "After every change a copy of the database in this folder (for example on the NAS). "
            "One file per day, the last 10 are kept. Open with the same master password.")))

    # --- Browser ---------------------------------------------------------------

    def _browser(self, col):
        form = self._form(col, T("Browserkoppeling", "Browser integration"))
        col.insertWidget(col.count() - 1, label(T(
            "Met de gratis browserextensie <b>KeePassXC-Browser</b> herkent je browser inlogvelden: NVict Pass vult "
            "ze in en biedt aan nieuwe inloggegevens op te slaan. Werkt in Chrome, Edge, Brave en Firefox.",
            "With the free browser extension <b>KeePassXC-Browser</b> your browser recognises login fields: NVict Pass "
            "fills them in and offers to save new login details. Works in Chrome, Edge, Brave and Firefox.")))
        toggle = QCheckBox(T("Browserkoppeling aan", "Browser integration on"))
        toggle.setChecked(self.settings.browser_integration)

        def toggled(on):
            if not self.window.set_browser_enabled(on):
                toggle.blockSignals(True)
                toggle.setChecked(self.settings.browser_integration)
                toggle.blockSignals(False)
        toggle.toggled.connect(toggled)
        form.addRow("", _with_info(toggle, T(
            "NVict Pass moet open en ontgrendeld zijn om in te vullen. Zijn er meerdere databases open, dan zoekt NVict Pass "
            "in alle ontgrendelde databases die met de browser gekoppeld zijn.",
            "NVict Pass must be open and unlocked to fill in. With several databases open, NVict Pass searches all "
            "unlocked databases that are connected to the browser.")))
        steps = label(T(
            f"1. Installeer de extensie: <a href='{CHROME_STORE}'>Chrome</a> · <a href='{EDGE_STORE}'>Edge</a>.<br>"
            "2. Klik in de browser op het pictogram van de extensie en kies <b>Verbinden</b>. NVict Pass vraagt "
            "dan om een naam voor de koppeling. Elke database wordt apart gekoppeld.<br>"
            "3. Voor <b>passkeys</b>: zet in de instellingen van de extensie <i>Passkeys inschakelen</i> aan.",
            f"1. Install the extension: <a href='{CHROME_STORE}'>Chrome</a> · <a href='{EDGE_STORE}'>Edge</a>.<br>"
            "2. In the browser, click the extension icon and choose <b>Connect</b>. NVict Pass then asks for a name "
            "for the connection. Each database is connected separately.<br>"
            "3. For <b>passkeys</b>: turn on <i>Enable passkeys</i> in the extension settings."))
        form.addRow(T("Zo werkt het", "How it works"), steps)
        other = self.window.browser_other_owner()
        if other:
            form.addRow("", label(T(
                f"Let op: de koppeling staat nu op een ander programma (waarschijnlijk KeePassXC):<br>{other}<br>"
                "Aanzetten neemt die koppeling over; KeePassXC zet hem bij het starten weer terug.",
                f"Note: the integration currently points to another program (probably KeePassXC):<br>{other}<br>"
                "Turning it on takes it over; KeePassXC sets it back when it starts."), "warning"))
        if updatesmod.is_packaged():
            form.addRow("", label(T(
                "In de versie uit de Microsoft Store werkt de browserkoppeling mogelijk niet: Windows schermt het register "
                "van Store-apps af. Gebruik dan de versie van nvict.nl.",
                "In the Microsoft Store version the browser integration may not work: Windows shields the registry of "
                "Store apps. Use the version from nvict.nl instead."), "warning"))

        col.addWidget(label(T("Gekoppelde browsers", "Connected browsers"), "section"))
        links = QListWidget()
        links.setMaximumHeight(170)
        locked = 0
        for tab in self.window.tabs:
            if tab.vault is None:
                locked += 1
                continue
            for name in tab.vault.browser_keys():
                item = QListWidgetItem(f"{name}  —  {self.window.tab_name(tab)}")
                item.setData(Qt.ItemDataRole.UserRole, (tab, name))
                links.addItem(item)
        if not links.count():
            links.addItem(T("(nog geen)", "(none yet)"))
            links.setEnabled(False)
        col.addWidget(links)

        def remove():
            item = links.currentItem()
            data = item.data(Qt.ItemDataRole.UserRole) if item else None
            if not data:
                return
            tab, name = data
            if tab.vault is None:
                return
            try:
                tab.vault.set_browser_key(name, None)
            except Exception as exc:
                QMessageBox.warning(self, "NVict Pass", str(exc))
                return
            links.takeItem(links.row(item))
        col.addWidget(_row(_button("delete", T("Koppeling verwijderen", "Remove connection"), remove)))
        if locked:
            col.addWidget(label(T("Koppelingen van vergrendelde databases zie je na het ontgrendelen.",
                                  "Connections of locked databases are shown after unlocking."), "muted"))

    # --- Algemeen --------------------------------------------------------------

    def _general(self, col):
        s = self.settings
        form = self._form(col, T("Programma", "Program"))
        language = _combo((("auto", T("Automatisch (Windows)", "Automatic (Windows)")),
                           ("nl", "Nederlands"), ("en", "English")), s.language)
        language.currentIndexChanged.connect(lambda _i: self._save(language=language.currentData()))
        form.addRow(T("Taal", "Language"), _with_info(language, T(
            "Een andere taal wordt na herstarten van NVict Pass volledig toegepast.",
            "A different language is fully applied after restarting NVict Pass.")))

        possible = autostart.available() and not updatesmod.is_packaged()
        start = QCheckBox(T("Starten met Windows", "Start with Windows"))
        start.setChecked(autostart.is_enabled())
        start.setEnabled(possible)
        unlock = QCheckBox(T("Dan meteen om ontgrendelen vragen", "Then ask to unlock right away"))
        unlock.setChecked(s.unlock_on_autostart)
        unlock.setEnabled(possible and start.isChecked())

        def start_toggled(on):
            try:
                autostart.set_enabled(on)
            except OSError as exc:
                QMessageBox.warning(self, "NVict Pass", T("Starten met Windows kon niet worden ingesteld: ",
                                                          "Start with Windows could not be set: ") + str(exc))
                start.blockSignals(True)
                start.setChecked(autostart.is_enabled())
                start.blockSignals(False)
            unlock.setEnabled(possible and start.isChecked())
        start.toggled.connect(start_toggled)
        unlock.toggled.connect(lambda on: self._save(unlock_on_autostart=on))
        form.addRow("", _with_info(start, T(
            "NVict Pass start dan vanzelf als je je aanmeldt in Windows, zodat de browserkoppeling meteen klaarstaat. "
            "Kan alleen in de geïnstalleerde versie van nvict.nl, niet in de versie uit de Microsoft Store.",
            "NVict Pass then starts by itself when you sign in to Windows, so the browser integration is ready at "
            "once. Only possible in the installed version from nvict.nl, not in the Microsoft Store version.")))
        form.addRow("", _with_info(unlock, T(
            "Aan: bij het starten met Windows vraagt NVict Pass direct om te ontgrendelen (Windows Hello of je "
            "hoofdwachtwoord). Daarna verdwijnt het venster naar het systeemvak (of het wordt geminimaliseerd als "
            "'Actief blijven' uit staat) en blijft de kluis open voor je browser, tot de ingestelde tijd voor "
            "automatisch vergrendelen. Uit: NVict Pass start vergrendeld en zonder venster.",
            "On: when starting with Windows, NVict Pass asks to unlock right away (Windows Hello or your master "
            "password). After that the window goes to the system tray (or is minimized when 'Stay active' is off) "
            "and the vault stays open for your browser, until the set time for automatic locking. Off: NVict Pass "
            "starts locked and without a window.")))

        def tray(on):
            self._save(close_to_tray=on)
            if self.window.tray is not None:
                self.window.tray.setVisible(on)
        form.addRow("", _with_info(self._check(
            T("Actief blijven als het venster sluit (kruisje)", "Stay active when the window closes (X)"), s.close_to_tray, tray), T(
            "Het kruisje verbergt dan alleen het venster: NVict Pass blijft actief in het systeemvak (naast de klok), "
            "zodat de browser kan blijven invullen. Vergrendelen na de ingestelde tijd blijft werken. Echt afsluiten: "
            "de knop Afsluiten in het lint, Ctrl+Q of rechtsklikken op het pictogram in het systeemvak.",
            "The X then only hides the window: NVict Pass stays active in the system tray (next to the clock), so the "
            "browser can keep filling in. Locking after the set time keeps working. To really quit: the Quit button "
            "in the ribbon, Ctrl+Q or right-click the icon in the system tray.")))

        form = self._form(col, T("Updates", "Updates"))
        form.addRow("", _with_info(self._check(T("Controleren op updates", "Check for updates"), s.check_updates,
                                               lambda on: self._save(check_updates=on)), T(
            "Geldt voor de versie van de website. De versie uit de Microsoft Store wordt door de Store bijgewerkt.",
            "Applies to the website version. The Microsoft Store version is updated by the Store.")))
        form.addRow("", _row(_button("system_update", T("Nu controleren", "Check now"), self.window.check_updates_now)))

        form = self._form(col, T("Over", "About"))
        import version
        form.addRow(f"NVict Pass {version.APP_VERSION}",
                    _row(_button("info", T("Over NVict Pass…", "About NVict Pass…"), self.window.show_about)))
