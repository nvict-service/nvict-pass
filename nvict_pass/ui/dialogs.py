# -*- coding: utf-8 -*-
"""Dialoogvensters: item bewerken, generator, instellingen, sleutel herstellen, enz."""
from __future__ import annotations

import shutil
from pathlib import Path

import html
from datetime import datetime

from PySide6.QtCore import QDate, QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QCompleter, QDateEdit, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSlider, QSpinBox, QTableWidget,
    QTableWidgetItem, QTextBrowser, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWhatsThis,
    QWidget,
)

import version

from ..core import cloud, generator, keyfile as keyfilemod, strength
from ..core.settings import Settings
from ..core.vault import CustomField
from . import look, theme
from ..core.icons import PICKER_ORDER
from .i18n import T
from .resources import resource_path
from .widgets import PasswordEdit, StrengthBar, label, primary


def _buttons(dialog: QDialog, ok_text: str) -> QDialogButtonBox:
    box = QDialogButtonBox()
    ok = primary(QPushButton(ok_text))
    ok.setDefault(True)
    box.addButton(ok, QDialogButtonBox.ButtonRole.AcceptRole)
    box.addButton(QPushButton(T("Annuleren", "Cancel")), QDialogButtonBox.ButtonRole.RejectRole)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


# ------------------------------------------------------------------ generator

class GeneratorDialog(QDialog):
    """Sterk wachtwoord of woordenzin maken. Met `use_button` verschijnt de knop 'Gebruiken'."""

    _options = generator.GeneratorOptions()  # onthouden zolang de app draait
    _phrase = generator.PassphraseOptions()
    _mode = "password"

    def __init__(self, parent=None, use_button: bool = False, clipboard=None):
        super().__init__(parent)
        self.setWindowTitle(T("Wachtwoordgenerator", "Password generator"))
        self.setMinimumWidth(480)
        self._clipboard = clipboard
        opts = GeneratorDialog._options
        phrase = GeneratorDialog._phrase
        layout = QVBoxLayout(self)

        modes = QHBoxLayout()
        self.m_password = QRadioButton(T("Wachtwoord", "Password"))
        self.m_phrase = QRadioButton(T("Woordenzin (makkelijk te typen)", "Passphrase (easy to type)"))
        (self.m_phrase if GeneratorDialog._mode == "phrase" else self.m_password).setChecked(True)
        modes.addWidget(self.m_password)
        modes.addWidget(self.m_phrase)
        modes.addStretch(1)
        layout.addLayout(modes)

        self.output = QLineEdit()
        self.output.setReadOnly(True)
        self.output.setProperty("mono", True)
        layout.addWidget(self.output)
        self.readable = QLabel()
        self.readable.setTextFormat(Qt.TextFormat.RichText)
        self.readable.setVisible(look.readable())
        layout.addWidget(self.readable)
        self.strength = StrengthBar()
        layout.addWidget(self.strength)

        # wachtwoord
        self.password_box = QWidget()
        pbox = QVBoxLayout(self.password_box)
        pbox.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        grid.addWidget(QLabel(T("Lengte", "Length")), 0, 0)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(8, 64)
        self.slider.setValue(opts.length)
        self.spin = QSpinBox()
        self.spin.setRange(8, 64)
        self.spin.setValue(opts.length)
        self.slider.valueChanged.connect(self.spin.setValue)
        self.spin.valueChanged.connect(self.slider.setValue)
        self.spin.valueChanged.connect(self.regenerate)
        grid.addWidget(self.slider, 0, 1)
        grid.addWidget(self.spin, 0, 2)
        pbox.addLayout(grid)
        self.c_lower = QCheckBox(T("Kleine letters (a-z)", "Lower case (a-z)"))
        self.c_upper = QCheckBox(T("Hoofdletters (A-Z)", "Upper case (A-Z)"))
        self.c_digits = QCheckBox(T("Cijfers (0-9)", "Digits (0-9)"))
        self.c_symbols = QCheckBox(T("Tekens (!@#…)", "Symbols (!@#…)"))
        self.c_ambiguous = QCheckBox(T("Geen tekens die op elkaar lijken (0/O, 1/l/I)", "No look-alike characters (0/O, 1/l/I)"))
        for box, value in ((self.c_lower, opts.lower), (self.c_upper, opts.upper), (self.c_digits, opts.digits),
                           (self.c_symbols, opts.symbols), (self.c_ambiguous, opts.avoid_ambiguous)):
            box.setChecked(value)
            box.toggled.connect(self.regenerate)
            pbox.addWidget(box)
        layout.addWidget(self.password_box)

        # woordenzin
        self.phrase_box = QWidget()
        form = QFormLayout(self.phrase_box)
        form.setContentsMargins(0, 0, 0, 0)
        self.words = QSpinBox()
        self.words.setRange(generator.MIN_WORDS, generator.MAX_WORDS)
        self.words.setValue(phrase.words)
        self.words.valueChanged.connect(self.regenerate)
        form.addRow(T("Aantal woorden", "Number of words"), self.words)
        self.separator = QComboBox()
        for sep, text in (("-", T("Streepje  -", "Dash  -")), (".", T("Punt  .", "Dot  .")), ("_", T("Liggend streepje  _", "Underscore  _")),
                          (" ", T("Spatie", "Space")), ("", T("Niets", "Nothing"))):
            self.separator.addItem(text, sep)
        self.separator.setCurrentIndex(max(0, self.separator.findData(phrase.separator)))
        self.separator.currentIndexChanged.connect(self.regenerate)
        form.addRow(T("Tussen de woorden", "Between the words"), self.separator)
        self.capitalize = QCheckBox(T("Hoofdletter aan het begin van elk woord", "Capital letter at the start of each word"))
        self.capitalize.setChecked(phrase.capitalize)
        self.capitalize.toggled.connect(self.regenerate)
        form.addRow("", self.capitalize)
        self.number = QCheckBox(T("Getal aan het eind", "Number at the end"))
        self.number.setChecked(phrase.number)
        self.number.toggled.connect(self.regenerate)
        form.addRow("", self.number)
        layout.addWidget(self.phrase_box)
        self.m_password.toggled.connect(self.regenerate)

        row = QHBoxLayout()
        again = QPushButton(T("Opnieuw", "Again"))
        again.clicked.connect(self.regenerate)
        row.addWidget(again)
        row.addStretch(1)
        if use_button:
            use = primary(QPushButton(T("Gebruiken", "Use")))
            use.clicked.connect(self.accept)
            row.addWidget(use)
            cancel = QPushButton(T("Annuleren", "Cancel"))
            cancel.clicked.connect(self.reject)
            row.addWidget(cancel)
        else:
            copy = primary(QPushButton(T("Kopiëren", "Copy")))
            copy.clicked.connect(self._copy)
            row.addWidget(copy)
            close = QPushButton(T("Sluiten", "Close"))
            close.clicked.connect(self.reject)
            row.addWidget(close)
        layout.addLayout(row)
        self.regenerate()

    def _current_options(self) -> generator.GeneratorOptions:
        return generator.GeneratorOptions(
            length=self.spin.value(), lower=self.c_lower.isChecked(), upper=self.c_upper.isChecked(),
            digits=self.c_digits.isChecked(), symbols=self.c_symbols.isChecked(),
            avoid_ambiguous=self.c_ambiguous.isChecked(),
        )

    def regenerate(self, *_):
        phrase_mode = self.m_phrase.isChecked()
        self.password_box.setVisible(not phrase_mode)
        self.phrase_box.setVisible(phrase_mode)
        if phrase_mode:
            opts = generator.PassphraseOptions(words=self.words.value(), separator=self.separator.currentData() or "",
                                               capitalize=self.capitalize.isChecked(), number=self.number.isChecked())
            GeneratorDialog._phrase, GeneratorDialog._mode = opts, "phrase"
            pw = generator.passphrase(opts)
        else:
            opts = self._current_options()
            GeneratorDialog._options, GeneratorDialog._mode = opts, "password"
            pw = generator.generate(opts)
        self.output.setText(pw)
        self.readable.setText(look.readable_html(pw))
        self.strength.update_for(pw)
        self.adjustSize()

    def password(self) -> str:
        return self.output.text()

    def _copy(self):
        if self._clipboard:
            seconds = self._clipboard.copy(self.password())
            self.setWindowTitle(T(f"Gekopieerd, wordt over {seconds} s gewist", f"Copied, cleared in {seconds} s"))


# ------------------------------------------------------------------ item

class EntryDialog(QDialog):
    """Item maken of bewerken: standaardvelden, groep, notities en extra velden (zoals KeePass)."""

    def __init__(self, parent=None, entry=None, clipboard=None, groups=None, group: str | None = None,
                 tags: list[str] | None = None):
        super().__init__(parent)
        self._clipboard = clipboard
        self._icon: int | None = None          # None = ongewijzigd
        self._entry = entry
        self.setWindowTitle(T("Item bewerken", "Edit item") if entry else T("Nieuw item", "New item"))
        self.setMinimumWidth(600)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.title = QLineEdit()
        self.title.setPlaceholderText(T("Bijvoorbeeld: Bank, Gmail, Netflix", "For example: Bank, Gmail, Netflix"))
        self.username = QLineEdit()
        self.username.setPlaceholderText(T("Gebruikersnaam of e-mailadres", "Username or email address"))
        self.password = PasswordEdit(with_generate=True)
        self.password.generateRequested.connect(self._generate)
        self.strength = StrengthBar()
        self.password.textChanged.connect(self.strength.update_for)
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://")
        self.group = QComboBox()
        for g in groups or []:
            text = T("Alles (hoofdgroep)", "All (root group)") if g.parent is None else ("    " * (g.depth - 1)) + "📁 " + g.name
            self.group.addItem(text, g.uuid)
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(80)
        self.tags = QLineEdit()
        self.tags.setPlaceholderText(T("Bijvoorbeeld: werk, bank (gescheiden door komma's)", "For example: work, bank (separated by commas)"))
        if tags:
            self.tags.setToolTip(T("Bestaande labels: ", "Existing labels: ") + ", ".join(tags))
            completer = QCompleter(tags, self)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.tags.setCompleter(completer)
        expiry_row = QHBoxLayout()
        self.expires = QCheckBox(T("Verloopt op", "Expires on"))
        self.expiry = QDateEdit()
        self.expiry.setCalendarPopup(True)
        self.expiry.setDisplayFormat("dd-MM-yyyy")
        self.expiry.setDate(QDate.currentDate().addYears(1))
        self.expiry.setEnabled(False)
        self.expires.toggled.connect(self.expiry.setEnabled)
        expiry_row.addWidget(self.expires)
        expiry_row.addWidget(self.expiry)
        for months, text in ((3, T("+3 mnd", "+3 mo")), (6, T("+6 mnd", "+6 mo")), (12, T("+1 jaar", "+1 yr"))):
            quick = QToolButton()
            quick.setText(text)
            quick.clicked.connect(lambda _=False, m=months: (self.expires.setChecked(True),
                                                              self.expiry.setDate(QDate.currentDate().addMonths(m))))
            expiry_row.addWidget(quick)
        expiry_row.addStretch(1)
        if look.keepass_mode():
            title_row = QHBoxLayout()
            self.icon_button = QToolButton()
            self.icon_button.setAutoRaise(True)
            self.icon_button.setToolTip(T("Pictogram kiezen", "Choose icon"))
            self.icon_button.setIconSize(QSize(28, 28))
            self.icon_button.clicked.connect(self._pick_icon)
            self._show_icon()
            title_row.addWidget(self.icon_button)
            title_row.addWidget(self.title, 1)
            form.addRow(T("Titel", "Title"), title_row)
        else:
            form.addRow(T("Titel", "Title"), self.title)
        form.addRow(T("Gebruikersnaam", "Username"), self.username)
        form.addRow(T("Wachtwoord", "Password"), self.password)
        form.addRow("", self.strength)
        form.addRow(T("Website", "Website"), self.url)
        if groups:
            form.addRow(T("Groep", "Group"), self.group)
        form.addRow(T("Labels", "Labels"), self.tags)
        form.addRow("", expiry_row)
        form.addRow(T("Notities", "Notes"), self.notes)
        layout.addLayout(form)

        layout.addWidget(label(T("Extra velden", "Extra fields"), "section"))
        self.fields = QTableWidget(0, 3)
        self.fields.setHorizontalHeaderLabels([T("Naam", "Name"), T("Waarde", "Value"), T("Geheim", "Secret")])
        self.fields.verticalHeader().setVisible(False)
        header = self.fields.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.fields.setMinimumHeight(110)
        layout.addWidget(self.fields)
        row = QHBoxLayout()
        add = QPushButton(T("＋ Veld toevoegen", "＋ Add field"))
        add.clicked.connect(lambda: self._add_field("", "", False))
        remove = QPushButton(T("Veld verwijderen", "Remove field"))
        remove.clicked.connect(lambda: self.fields.removeRow(self.fields.currentRow()) if self.fields.currentRow() >= 0 else None)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch(1)
        layout.addLayout(row)

        self.error = label("", "error")
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self, T("Opslaan", "Save")))
        if entry:
            self.title.setText(entry.title)
            self.username.setText(entry.username)
            self.password.setText(entry.password)
            self.url.setText(entry.url)
            self.notes.setPlainText(entry.notes)
            self.tags.setText(", ".join(entry.tags))
            if entry.expires is not None:
                local = entry.expires.astimezone()
                self.expires.setChecked(True)
                self.expiry.setDate(QDate(local.year, local.month, local.day))
            self._original_expiry = self.expiry.date() if entry.expires is not None else None
            self.password.textChanged.connect(self._password_changed)
            for f in entry.fields:
                self._add_field(f.name, f.value, f.protected)
            group = entry.group_uuid or group
        else:
            self.password.setText(generator.generate(GeneratorDialog._options))
        if group:
            self.group.setCurrentIndex(max(0, self.group.findData(group)))
        self.title.setFocus()

    def _show_icon(self):
        if self._icon is not None:
            pix = look.keepass_icon(self._icon, "", 28)
        elif self._entry is not None:
            pix = look.keepass_icon(self._entry.icon, self._entry.custom_icon, 28)
        else:
            pix = look.keepass_icon(0, "", 28)
        self.icon_button.setIcon(QIcon(pix))

    def _pick_icon(self):
        current = self._icon if self._icon is not None else (self._entry.icon if self._entry else 0)
        dialog = IconPickerDialog(self, current)
        if dialog.exec() and dialog.chosen is not None:
            self._icon = dialog.chosen
            self._show_icon()

    def _add_field(self, name: str, value: str, protected: bool):
        r = self.fields.rowCount()
        self.fields.insertRow(r)
        self.fields.setItem(r, 0, QTableWidgetItem(name))
        self.fields.setItem(r, 1, QTableWidgetItem(value))
        check = QTableWidgetItem()
        check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        check.setCheckState(Qt.CheckState.Checked if protected else Qt.CheckState.Unchecked)
        self.fields.setItem(r, 2, check)
        if not name:
            self.fields.setCurrentCell(r, 0)
            self.fields.editItem(self.fields.item(r, 0))

    def _generate(self):
        dialog = GeneratorDialog(self, use_button=True)
        if dialog.exec():
            self.password.setText(dialog.password())

    def _field_values(self) -> list[CustomField]:
        result = []
        for r in range(self.fields.rowCount()):
            name = (self.fields.item(r, 0).text() if self.fields.item(r, 0) else "").strip()
            value = self.fields.item(r, 1).text() if self.fields.item(r, 1) else ""
            secret = self.fields.item(r, 2) is not None and self.fields.item(r, 2).checkState() == Qt.CheckState.Checked
            if name:
                result.append(CustomField(name, value, secret))
        return result

    def accept(self):
        if not self.title.text().strip():
            self.error.setText(T("Geef het item een titel.", "Give the item a title."))
            self.title.setFocus()
            return
        names = [f.name for f in self._field_values()]
        reserved = {"Title", "UserName", "Password", "URL", "Notes", "otp"}
        if len(names) != len(set(names)):
            self.error.setText(T("Twee extra velden hebben dezelfde naam.", "Two extra fields have the same name."))
            return
        if any(n in reserved for n in names):
            self.error.setText(T("Deze veldnaam is gereserveerd door KeePass. Kies een andere naam.",
                                 "This field name is reserved by KeePass. Choose another name."))
            return
        url = self.url.text().strip()
        if url and "://" not in url and not url.startswith("androidapp:"):
            self.url.setText("https://" + url)
        super().accept()

    def values(self) -> dict:
        return {
            "title": self.title.text().strip(), "username": self.username.text().strip(),
            "password": self.password.text(), "url": self.url.text().strip(),
            "notes": self.notes.toPlainText(), "fields": self._field_values(),
            "group": self.group.currentData() if self.group.count() else None,
            "icon": self._icon,
            "tags": [t.strip() for t in self.tags.text().split(",") if t.strip()],
            "expires": self._expiry_value(),
        }

    def _password_changed(self, text: str):
        """Nieuw wachtwoord voor een (bijna) verlopen item: de vervaldatum schuift een jaar op (zichtbaar, aan te passen)."""
        original = self._original_expiry
        if (original is None or text == self._entry.password or not self.expires.isChecked()
                or self.expiry.date() != original or original > QDate.currentDate().addDays(14)):
            return
        self.expiry.setDate(QDate.currentDate().addYears(1))

    def _expiry_value(self):
        if not self.expires.isChecked():
            return None
        d = self.expiry.date()
        # einde van de dag, lokale tijd
        return datetime(d.year(), d.month(), d.day(), 23, 59).astimezone()


class PasskeyRegisterDialog(QDialog):
    """Een website wil een passkey maken: opslaan als nieuw item of bij een bestaand item."""

    def __init__(self, parent, rp_id: str, username: str, candidates: list):
        super().__init__(parent)
        self.setWindowTitle(T("Passkey opslaan", "Save passkey"))
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.addWidget(label(T("Passkey opslaan in NVict Pass?", "Save passkey in NVict Pass?"), "subtitle"))
        who = f"<b>{html.escape(username)}</b> " if username else ""
        layout.addWidget(label(T(f"{html.escape(rp_id)} wil een passkey maken {('voor ' + who) if who else ''}om voortaan "
                                 "zonder wachtwoord in te loggen.",
                                 f"{html.escape(rp_id)} wants to create a passkey {('for ' + who) if who else ''}so you can "
                                 "sign in without a password from now on.")))
        self.new_item = QRadioButton(T("Als nieuw item in de groep 'Passkeys'", "As a new item in the group 'Passkeys'"))
        self.existing = QRadioButton(T("Toevoegen aan een bestaand item:", "Add to an existing item:"))
        self.items = QComboBox()
        for e in candidates:
            extra = T(" (heeft al een passkey, wordt vervangen)", " (already has a passkey, will be replaced)") if e.passkey_rp else ""
            self.items.addItem(f"{e.title}  ·  {e.username}{extra}", e.uuid)
        layout.addWidget(self.new_item)
        if candidates:
            layout.addWidget(self.existing)
            layout.addWidget(self.items)
            same_user = next((i for i, e in enumerate(candidates) if username and e.username == username and not e.passkey_rp), None)
            if same_user is not None:
                self.items.setCurrentIndex(same_user)
                self.existing.setChecked(True)
            else:
                self.new_item.setChecked(True)
        else:
            self.new_item.setChecked(True)
        self.items.setEnabled(self.existing.isChecked())
        self.existing.toggled.connect(self.items.setEnabled)
        layout.addWidget(label(T("De passkey staat versleuteld in je kluis en werkt ook op je telefoon (NVict Pass, Android 14 "
                                 "of nieuwer) en in KeePassXC.",
                                 "The passkey is stored encrypted in your vault and also works on your phone (NVict Pass, "
                                 "Android 14 or newer) and in KeePassXC."), "muted"))
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton(T("Annuleren", "Cancel"))
        cancel.clicked.connect(self.reject)
        save = primary(QPushButton(T("Opslaan", "Save")))
        save.clicked.connect(self.accept)
        save.setDefault(True)
        row.addWidget(cancel)
        row.addWidget(save)
        layout.addLayout(row)

    def choice(self) -> str:
        return (self.items.currentData() or "") if self.existing.isChecked() else ""


class PasskeyLoginDialog(QDialog):
    """Aanmelden met een passkey: kiezen (bij meer dan één) en bevestigen."""

    def __init__(self, parent, rp_id: str, found: list):
        super().__init__(parent)
        self.setWindowTitle(T("Aanmelden met passkey", "Sign in with passkey"))
        self.setMinimumWidth(420)
        self._found = found
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(f"Aanmelden bij {rp_id}", f"Sign in to {rp_id}"), "subtitle"))
        layout.addWidget(label(T("Kies met welke passkey je wilt aanmelden:", "Choose which passkey to sign in with:")
                               if len(found) > 1 else T("Met deze passkey:", "With this passkey:"), "muted"))
        self.list = QListWidget()
        for p in found:
            item = QListWidgetItem(f"🔑  {p.username or T('(geen gebruikersnaam)', '(no username)')}   —   {p.title}")
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        self.list.setMaximumHeight(min(60 + 30 * len(found), 260))
        layout.addWidget(self.list)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton(T("Annuleren", "Cancel"))
        cancel.clicked.connect(self.reject)
        ok = primary(QPushButton(T("Aanmelden", "Sign in")))
        ok.clicked.connect(self.accept)
        ok.setDefault(True)
        row.addWidget(cancel)
        row.addWidget(ok)
        layout.addLayout(row)

    def chosen(self):
        row = self.list.currentRow()
        return self._found[row] if 0 <= row < len(self._found) else None


class HealthDialog(QDialog):
    """Wachtwoordcontrole: zwakke, dubbel gebruikte, oude en verlopen wachtwoorden. Dubbelklik opent het item."""

    def __init__(self, parent, result, on_open):
        super().__init__(parent)
        self.setWindowTitle(T("Wachtwoordcontrole", "Password check"))
        self.setMinimumSize(560, 480)
        layout = QVBoxLayout(self)
        if not result.problems:
            layout.addWidget(label(T("✓ Alles in orde: geen zwakke, dubbele, oude of verlopen wachtwoorden.",
                                     "✓ All good: no weak, reused, old or expired passwords."), "notice"))
        layout.addWidget(label(T("Alles wordt op deze pc gecontroleerd; er gaat niets naar internet. "
                                 "Dubbelklik op een item om het te openen.",
                                 "Everything is checked on this PC; nothing goes to the internet. "
                                 "Double-click an item to open it."), "muted"))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        sections = (
            (T("Verlopen", "Expired"), result.expired, T("de vervaldatum is voorbij", "the expiry date has passed")),
            (T("Verloopt binnenkort", "Expiring soon"), result.expiring, T("binnen 14 dagen", "within 14 days")),
            (T("Zwak", "Weak"), result.weak, T("makkelijk te raden", "easy to guess")),
            (T("Ouder dan een jaar", "Older than a year"), result.old, T("al lang niet gewijzigd", "not changed for a long time")),
        )
        for title, items, hint in sections:
            if items:
                top = QTreeWidgetItem([f"{title} ({len(items)}) — {hint}"])
                for e in items:
                    child = QTreeWidgetItem([f"{e.title or T('(zonder titel)', '(untitled)')}   {e.username}"])
                    child.setData(0, Qt.ItemDataRole.UserRole, e.uuid)
                    top.addChild(child)
                self.tree.addTopLevelItem(top)
        if result.reused:
            top = QTreeWidgetItem([T(f"Dubbel gebruikt ({sum(len(g) for g in result.reused)}) — hetzelfde wachtwoord op meer plekken",
                                     f"Reused ({sum(len(g) for g in result.reused)}) — the same password in more places")])
            for number, group in enumerate(result.reused, 1):
                sub = QTreeWidgetItem([T(f"Wachtwoord {number}: {len(group)} items", f"Password {number}: {len(group)} items")])
                for e in group:
                    child = QTreeWidgetItem([f"{e.title or T('(zonder titel)', '(untitled)')}   {e.username}"])
                    child.setData(0, Qt.ItemDataRole.UserRole, e.uuid)
                    sub.addChild(child)
                top.addChild(sub)
            self.tree.addTopLevelItem(top)
        self.tree.expandAll()
        self.tree.itemDoubleClicked.connect(self._open)
        self._on_open = on_open
        layout.addWidget(self.tree, 1)
        close = QDialogButtonBox()
        close.addButton(QPushButton(T("Sluiten", "Close")), QDialogButtonBox.ButtonRole.RejectRole)
        close.rejected.connect(self.reject)
        layout.addWidget(close)

    def _open(self, item, _column):
        uid = item.data(0, Qt.ItemDataRole.UserRole)
        if uid:
            self._on_open(uid)
            self.accept()


class HistoryDialog(QDialog):
    """Eerdere versies van een item bekijken en terugzetten."""

    def __init__(self, parent, title: str, versions, on_restore):
        super().__init__(parent)
        self.setWindowTitle(T(f"Geschiedenis van {title}", f"History of {title}"))
        self.setMinimumSize(620, 420)
        self._versions = versions
        layout = QVBoxLayout(self)
        layout.addWidget(label(T("Elke wijziging bewaart de vorige versie. Terugzetten maakt van een oude versie weer de "
                                 "huidige; de huidige versie komt dan zelf in de geschiedenis.",
                                 "Every change keeps the previous version. Restoring makes an old version current again; "
                                 "the current version then goes into the history itself."), "muted"))
        self.table = QTableWidget(len(versions), 4)
        self.table.setHorizontalHeaderLabels([T("Gewijzigd", "Modified"), T("Titel", "Title"),
                                              T("Gebruikersnaam", "Username"), T("Wachtwoord", "Password")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        for col in range(4):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        self.show_pw = QCheckBox(T("Wachtwoorden tonen", "Show passwords"))
        self.show_pw.toggled.connect(self._fill)
        layout.addWidget(self.show_pw)
        row = QHBoxLayout()
        restore = primary(QPushButton(T("Deze versie terugzetten", "Restore this version")))
        restore.clicked.connect(self._restore)
        row.addWidget(restore)
        row.addStretch(1)
        close = QPushButton(T("Sluiten", "Close"))
        close.clicked.connect(self.reject)
        row.addWidget(close)
        layout.addLayout(row)
        self._on_restore = on_restore
        self._fill()
        if versions:
            self.table.selectRow(0)

    def _fill(self, *_):
        look.password_shown(self.show_pw.isChecked())
        for r, v in enumerate(self._versions):
            when = v.modified.astimezone().strftime("%d-%m-%Y %H:%M") if v.modified else ""
            password = v.password if self.show_pw.isChecked() else "•" * min(max(len(v.password), 8), 16)
            for c, text in enumerate((when, v.title, v.username, password)):
                self.table.setItem(r, c, QTableWidgetItem(text))

    def done(self, result):
        look.password_shown(False)
        super().done(result)

    def _restore(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        version = self._versions[rows[0].row()]
        when = version.modified.astimezone().strftime("%d-%m-%Y %H:%M") if version.modified else ""
        if QMessageBox.question(self, T("Terugzetten", "Restore"), T(
                f"De versie van {when} terugzetten?", f"Restore the version of {when}?")) == QMessageBox.StandardButton.Yes:
            self._on_restore(version.index)
            self.accept()


class IconPickerDialog(QDialog):
    """Kiezen uit de standaardpictogrammen van KeePass (zelfde nummers als KeePass en de Android-app)."""

    def __init__(self, parent, current: int):
        super().__init__(parent)
        self.setWindowTitle(T("Pictogram kiezen", "Choose icon"))
        self.chosen: int | None = None
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setSpacing(6)
        for position, index in enumerate(PICKER_ORDER):
            button = QToolButton()
            button.setIcon(QIcon(look.keepass_icon(index, "", 32)))
            button.setIconSize(QSize(32, 32))
            button.setCheckable(True)
            button.setChecked(index == current)
            button.setStyleSheet(f"QToolButton:checked {{ border: 2px solid {theme.colors()['ACCENT']}; }}")
            button.clicked.connect(lambda _=False, i=index: self._pick(i))
            grid.addWidget(button, position // 12, position % 12)
        layout.addLayout(grid)
        close = QDialogButtonBox()
        close.addButton(QPushButton(T("Annuleren", "Cancel")), QDialogButtonBox.ButtonRole.RejectRole)
        close.rejected.connect(self.reject)
        layout.addWidget(close)

    def _pick(self, index: int):
        self.chosen = index
        self.accept()


class TrashDialog(QDialog):
    """De prullenbak: terugzetten, definitief verwijderen of legen. Acties gaan via de callbacks
    (die slaan op en geven de nieuwe inhoud terug)."""

    def __init__(self, parent, items, on_restore, on_purge, on_empty):
        super().__init__(parent)
        self.setWindowTitle(T("Prullenbak", "Recycle bin"))
        self.setMinimumSize(520, 420)
        self._restore, self._purge, self._empty = on_restore, on_purge, on_empty
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            "Verwijderde items en groepen staan hier tot je ze terugzet of de prullenbak leegt. "
            "Zo werkt het ook in KeePass en op je andere apparaten.",
            "Deleted items and groups stay here until you restore them or empty the recycle bin. "
            "It works the same in KeePass and on your other devices."), "muted"))
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _i: self._do(self._restore))
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.b_restore = primary(QPushButton(T("Terugzetten", "Restore")))
        self.b_restore.clicked.connect(lambda: self._do(self._restore))
        self.b_purge = QPushButton(T("Definitief verwijderen", "Delete permanently"))
        self.b_purge.clicked.connect(self._purge_selected)
        self.b_empty = QPushButton(T("Prullenbak legen", "Empty recycle bin"))
        self.b_empty.clicked.connect(self._empty_all)
        row.addWidget(self.b_restore)
        row.addWidget(self.b_purge)
        row.addStretch(1)
        row.addWidget(self.b_empty)
        layout.addLayout(row)
        close = QDialogButtonBox()
        close.addButton(QPushButton(T("Sluiten", "Close")), QDialogButtonBox.ButtonRole.RejectRole)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
        self.set_items(items)

    def set_items(self, items):
        self.list.clear()
        for t in items:
            icon = "📁" if t.is_group else "🔑"
            text = f"{icon}  {t.title or T('(zonder titel)', '(untitled)')}" + (f"   —   {t.subtitle}" if t.subtitle else "")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, t.uuid)
            self.list.addItem(item)
        if not items:
            empty = QListWidgetItem(T("De prullenbak is leeg.", "The recycle bin is empty."))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(empty)
        else:
            self.list.setCurrentRow(0)
        for b in (self.b_restore, self.b_purge, self.b_empty):
            b.setEnabled(bool(items))

    def _selected(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _do(self, action):
        uid = self._selected()
        if uid:
            action(uid, self.set_items)

    def _purge_selected(self):
        item = self.list.currentItem()
        if not item or not self._selected():
            return
        answer = QMessageBox.question(self, T("Definitief verwijderen", "Delete permanently"), T(
            f"'{item.text().split('   —   ')[0][3:]}' definitief verwijderen? Dit kan niet ongedaan worden gemaakt.",
            f"Permanently delete '{item.text().split('   —   ')[0][3:]}'? This cannot be undone."))
        if answer == QMessageBox.StandardButton.Yes:
            self._do(self._purge)

    def _empty_all(self):
        answer = QMessageBox.question(self, T("Prullenbak legen", "Empty recycle bin"), T(
            "Alles in de prullenbak wordt definitief verwijderd, ook op je andere apparaten. Dit kan niet ongedaan worden gemaakt.",
            "Everything in the recycle bin is permanently deleted, also on your other devices. This cannot be undone."))
        if answer == QMessageBox.StandardButton.Yes:
            self._empty(self.set_items)


class GroupPickDialog(QDialog):
    """Een groep kiezen (bij verplaatsen)."""

    def __init__(self, parent, title: str, groups, exclude: str | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        excluded_path = next((g.path for g in groups if g.uuid == exclude), None)
        for g in groups:
            if excluded_path is not None and g.parent is not None and (
                    g.path == excluded_path or g.path.startswith(excluded_path + " / ")):
                continue
            text = T("🏠 Alles (hoofdgroep)", "🏠 All (root group)") if g.parent is None else ("    " * g.depth) + "📁 " + g.name
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, g.uuid)
            self.list.addItem(item)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        if self.list.count():
            self.list.setCurrentRow(0)
        layout.addWidget(self.list)
        layout.addWidget(_buttons(self, T("Verplaatsen", "Move")))

    def chosen(self) -> str | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None


# ------------------------------------------------------------------ sleutel herstellen

class RestoreKeyDialog(QDialog):
    """Sleutelbestand opnieuw maken uit de code van het noodblad."""

    def __init__(self, parent=None, suggested_folder: Path | None = None, db_stem: str = "NVict Pass"):
        super().__init__(parent)
        self.setWindowTitle(T("Sleutelbestand herstellen", "Restore key file"))
        self.setMinimumWidth(560)
        self.saved_path: str | None = None
        self._folder = suggested_folder or cloud.documents_folder()
        self._stem = db_stem
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            "Typ de herstelcode van je noodblad over (16 blokken van 4 tekens) en het controlegetal. "
            "Spaties maken niet uit.",
            "Type the recovery code from your emergency sheet (16 blocks of 4 characters) and the checksum. "
            "Spaces do not matter.")))
        self.code = QLineEdit()
        self.code.setProperty("mono", True)
        self.code.setPlaceholderText("A1B2 C3D4 …")
        self.check = QLineEdit()
        self.check.setProperty("mono", True)
        self.check.setMaxLength(12)
        self.check.setPlaceholderText(T("Controlegetal (8 tekens)", "Checksum (8 characters)"))
        form = QFormLayout()
        form.addRow(T("Herstelcode", "Recovery code"), self.code)
        form.addRow(T("Controlegetal", "Checksum"), self.check)
        layout.addLayout(form)
        self.error = label("", "error")
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self, T("Herstellen en opslaan…", "Restore and save…")))

    def accept(self):
        try:
            key = keyfilemod.key_from_recovery_code(self.code.text(), self.check.text())
        except keyfilemod.KeyfileError as exc:
            self.error.setText(T(str(exc), "The code is not correct. Check it for typing errors."))
            return
        self._folder.mkdir(parents=True, exist_ok=True)
        target, _ = QFileDialog.getSaveFileName(
            self, T("Sleutelbestand opslaan", "Save key file"), str(self._folder / f"{self._stem}.keyx"),
            T("Sleutelbestand (*.keyx)", "Key file (*.keyx)"),
        )
        if not target:
            return
        Path(target).write_bytes(keyfilemod.keyfile_xml(key))
        self.saved_path = target
        super().accept()


# ------------------------------------------------------------------ hoofdwachtwoord wijzigen

class ChangeMasterDialog(QDialog):
    def __init__(self, parent, current_keyfile: str, db_stem: str):
        super().__init__(parent)
        self.setWindowTitle(T("Hoofdwachtwoord wijzigen", "Change master password"))
        self.setMinimumWidth(560)
        self._db_stem = db_stem
        self.new_keyfile_path: str = ""
        self.new_keyfile_bytes: bytes | None = None
        self.new_key: bytes | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            "Na het wijzigen werkt het oude wachtwoord niet meer, ook niet op je andere apparaten. "
            "Print daarna een nieuw noodblad.",
            "After the change the old password no longer works, also not on your other devices. "
            "Print a new emergency sheet afterwards."), "notice"))
        form = QFormLayout()
        self.current = PasswordEdit()
        self.new = PasswordEdit()
        self.repeat = PasswordEdit()
        self.strength = StrengthBar()
        self.new.textChanged.connect(self.strength.update_for)
        form.addRow(T("Huidig wachtwoord", "Current password"), self.current)
        form.addRow(T("Nieuw wachtwoord", "New password"), self.new)
        form.addRow("", self.strength)
        form.addRow(T("Herhaal", "Repeat"), self.repeat)
        layout.addLayout(form)

        layout.addWidget(label(T("Sleutelbestand", "Key file"), "subtitle"))
        self.kf_keep = QRadioButton(T("Huidig sleutelbestand houden", "Keep current key file"))
        self.kf_new = QRadioButton(T("Nieuw sleutelbestand maken", "Create a new key file"))
        self.kf_none = QRadioButton(T("Geen sleutelbestand", "No key file"))
        group = QButtonGroup(self)
        for btn in (self.kf_keep, self.kf_new, self.kf_none):
            group.addButton(btn)
            layout.addWidget(btn)
        if current_keyfile:
            self.kf_keep.setChecked(True)
            self.kf_keep.setText(self.kf_keep.text() + f"  ({Path(current_keyfile).name})")
        else:
            self.kf_keep.setVisible(False)
            self.kf_none.setChecked(True)
        self._current_keyfile = current_keyfile
        self.error = label("", "error")
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self, T("Wijzigen", "Change")))

    def accept(self):
        if self.new.text() != self.repeat.text():
            self.error.setText(T("De nieuwe wachtwoorden zijn niet gelijk.", "The new passwords do not match."))
            return
        if strength.evaluate(self.new.text()).score < strength.MASTER_MIN_SCORE:
            self.error.setText(T("Kies een sterker wachtwoord (minimaal 'Sterk').",
                                 "Choose a stronger password (at least 'Strong')."))
            return
        if self.kf_new.isChecked():
            folder = cloud.documents_folder()
            folder.mkdir(parents=True, exist_ok=True)
            target, _ = QFileDialog.getSaveFileName(
                self, T("Nieuw sleutelbestand opslaan", "Save new key file"),
                str(folder / f"{self._db_stem}.keyx"), T("Sleutelbestand (*.keyx)", "Key file (*.keyx)"))
            if not target:
                return
            self.new_key = keyfilemod.generate_key()
            self.new_keyfile_bytes = keyfilemod.keyfile_xml(self.new_key)
            self.new_keyfile_path = target
        elif self.kf_keep.isChecked():
            self.new_keyfile_path = self._current_keyfile
            try:
                self.new_keyfile_bytes = Path(self._current_keyfile).read_bytes()
            except OSError:
                self.error.setText(T("Het huidige sleutelbestand is niet te lezen.", "The current key file cannot be read."))
                return
            self.new_key = keyfilemod.key_from_keyfile_xml(self.new_keyfile_bytes)
        super().accept()


# ------------------------------------------------------------------ instellingen

def _with_info(item, text: str) -> QWidget:
    """Een onderdeel met rechts een i-symbool; de uitleg verschijnt pas na een klik."""
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    if isinstance(item, QWidget):
        row.addWidget(item, 0 if isinstance(item, QCheckBox) else 1)
    else:
        row.addLayout(item, 1)
    button = QToolButton()
    button.setIcon(look.menu_icon("info", 16))
    button.setAutoRaise(True)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setAccessibleName(T("Uitleg", "Explanation"))
    button.setAccessibleDescription(text)
    button.clicked.connect(lambda: QWhatsThis.showText(button.mapToGlobal(button.rect().bottomLeft()), text, button))
    row.addWidget(button)
    if isinstance(item, QCheckBox):
        row.addStretch(1)
    return box


class SettingsDialog(QDialog):
    def __init__(self, parent, settings: Settings, hello_available: bool):
        super().__init__(parent)
        self.setWindowTitle(T("Instellingen", "Settings"))
        self.setMinimumWidth(580)
        self.settings = settings
        layout = QVBoxLayout(self)
        layout.addWidget(label(T("Taal en uiterlijk", "Language and appearance"), "section"))
        looks = QFormLayout()

        self.language = QComboBox()
        for code, text in (("auto", T("Automatisch (Windows)", "Automatic (Windows)")),
                           ("nl", "Nederlands"), ("en", "English")):
            self.language.addItem(text, code)
        self.language.setCurrentIndex(max(0, self.language.findData(settings.language)))
        looks.addRow(T("Taal", "Language"), _with_info(self.language, T(
            "Een andere taal wordt na herstarten van NVict Pass volledig toegepast.",
            "A different language is fully applied after restarting NVict Pass.")))

        def combo(options, current):
            box = QComboBox()
            for code, text in options:
                box.addItem(text, code)
            box.setCurrentIndex(max(0, box.findData(current)))
            return box

        self.theme = combo((("system", T("Zoals Windows", "Like Windows")), ("light", T("Licht", "Light")),
                            ("dark", T("Donker", "Dark")), ("black", T("Echt zwart", "True black"))), settings.theme)
        looks.addRow(T("Thema", "Theme"), self.theme)

        accents = QGridLayout()
        accents.setSpacing(8)
        self.accent = QButtonGroup(self)
        self.accent.setExclusive(True)
        for code, (nl, en, light_color, dark_color) in theme.ACCENTS.items():
            button = QToolButton()
            button.setCheckable(True)
            button.setFixedSize(30, 30)
            button.setToolTip(T(nl, en))
            button.setProperty("accent", code)
            button.setStyleSheet(
                f"QToolButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {light_color}, stop:1 {dark_color});"
                f" border-radius: 15px; border: 2px solid transparent; }}"
                f" QToolButton:checked {{ border: 3px solid {theme.colors()['TEXT']}; }}")
            button.setChecked(code == settings.accent)
            index = len(self.accent.buttons())
            self.accent.addButton(button)
            accents.addWidget(button, index // 6, index % 6)
        if self.accent.checkedButton() is None:
            self.accent.buttons()[0].setChecked(True)
        accents.setColumnStretch(6, 1)
        looks.addRow(T("Accentkleur", "Accent colour"), accents)

        self.text_size = combo((("small", T("Klein", "Small")), ("normal", T("Normaal", "Normal")),
                                ("large", T("Groot", "Large")), ("xlarge", T("Extra groot", "Extra large"))), settings.text_size)
        looks.addRow(T("Tekstgrootte", "Text size"), self.text_size)
        self.density = combo((("compact", T("Compact", "Compact")), ("normal", T("Normaal", "Normal")),
                              ("comfortable", T("Ruim", "Spacious"))), settings.density)
        looks.addRow(T("Lijst", "List"), self.density)
        self.details = combo((("both", T("Gebruikersnaam en website", "Username and website")),
                              ("username", T("Alleen gebruikersnaam", "Username only")),
                              ("website", T("Alleen website", "Website only")),
                              ("none", T("Alleen de titel", "Title only"))), settings.list_details)
        looks.addRow(T("Kolommen", "Columns"), self.details)
        self.detail_position = combo((("right", T("Rechts van de lijst", "Right of the list")),
                                      ("bottom", T("Onder de lijst", "Below the list")),
                                      ("hidden", T("Niet tonen", "Do not show"))), settings.detail_position)
        looks.addRow(T("Gegevens van het item", "Item details"), self.detail_position)
        self.icon_style = combo((("letter", T("Gekleurd rondje met letter", "Coloured circle with letter")),
                                 ("keepass", T("Pictogram", "Icon"))), settings.icon_style)
        looks.addRow(T("Pictogrammen", "Icons"), _with_info(self.icon_style, T(
            "Bij 'Pictogram' kies je per item een eenvoudig pictogram in het venster Bewerken.",
            "With 'Icon' you choose a simple icon per item in the Edit window.")))
        self.favorites_top = QCheckBox(T("Vastgezette items (★) bovenaan", "Pinned items (★) at the top"))
        self.favorites_top.setChecked(settings.favorites_top)
        looks.addRow("", self.favorites_top)
        self.readable = QCheckBox(T("Wachtwoord leesbaar tonen", "Show passwords readably"))
        self.readable.setChecked(settings.readable_passwords)
        looks.addRow("", _with_info(self.readable, T(
            "Cijfers en tekens gekleurd en een vaste letterbreedte, zodat 0/O en l/1 niet te verwarren zijn.",
            "Digits and symbols coloured and a fixed width, so 0/O and l/1 are not confused.")))
        layout.addLayout(looks)

        backup_row = QHBoxLayout()
        self.backup_dir = QLineEdit(settings.auto_backup_dir)
        self.backup_dir.setPlaceholderText(T("Uit", "Off"))
        self.backup_dir.setReadOnly(True)
        choose = QPushButton(T("Kies map…", "Choose folder…"))
        choose.clicked.connect(self._choose_backup_dir)
        off = QPushButton(T("Uit", "Off"))
        off.clicked.connect(lambda: self.backup_dir.setText(""))
        backup_row.addWidget(self.backup_dir, 1)
        backup_row.addWidget(choose)
        backup_row.addWidget(off)

        layout.addWidget(label(T("Beveiliging", "Security"), "section"))
        form = QFormLayout()

        def choice(options, current, unit):
            """Keuzelijst met vaste waarden; een eerder ingestelde afwijkende waarde blijft kiesbaar."""
            box = QComboBox()
            values = dict(options)
            if current not in values:
                values[current] = f"{current} {unit}"
            for value in sorted(values, key=lambda v: (v == 0, v)):
                box.addItem(values[value], value)
            box.setCurrentIndex(max(0, box.findData(current)))
            return box

        self.autolock = choice(((1, T("1 minuut", "1 minute")), (2, T("2 minuten", "2 minutes")), (5, T("5 minuten", "5 minutes")),
                                (10, T("10 minuten", "10 minutes")), (15, T("15 minuten", "15 minutes")),
                                (30, T("30 minuten", "30 minutes")), (60, T("1 uur", "1 hour")), (0, T("Nooit", "Never"))),
                               settings.autolock_minutes, T("minuten", "minutes"))
        form.addRow(T("Vergrendelen na", "Lock after"), self.autolock)

        self.clipboard = choice(((10, T("10 seconden", "10 seconds")), (20, T("20 seconden", "20 seconds")),
                                 (30, T("30 seconden", "30 seconds")), (60, T("1 minuut", "1 minute")),
                                 (120, T("2 minuten", "2 minutes")), (0, T("Niet wissen", "Do not clear"))),
                                settings.clipboard_seconds, T("seconden", "seconds"))
        form.addRow(T("Klembord wissen na", "Clear clipboard after"), self.clipboard)

        self.allow_screenshots = QCheckBox(T("Schermafbeeldingen en schermopnames toestaan",
                                             "Allow screenshots and screen recording"))
        self.allow_screenshots.setChecked(settings.allow_screenshots)

        self.hello_days = choice(((1, T("1 dag", "1 day")), (3, T("3 dagen", "3 days")), (7, T("7 dagen", "7 days")),
                                  (14, T("14 dagen", "14 days")), (30, T("30 dagen", "30 days")),
                                  (0, T("Nooit (alleen Windows Hello)", "Never (Windows Hello only)"))),
                                 settings.hello_days, T("dagen", "days"))
        self.hello_days.setEnabled(hello_available)
        form.addRow(T("Hoofdwachtwoord vragen na", "Ask master password after"), _with_info(self.hello_days, T(
            "Op 'Nooit' vraagt NVict Pass het hoofdwachtwoord niet meer zolang Windows Hello werkt. "
            "Het noodblad blijft dan je enige reserve.",
            "With 'Never' NVict Pass no longer asks for the master password while Windows Hello works. "
            "The emergency sheet is then your only backup.")))

        self.minimize = QCheckBox(T("Vergrendelen bij minimaliseren", "Lock when minimized"))
        self.minimize.setChecked(settings.lock_on_minimize)
        form.addRow("", self.minimize)
        self.close_to_tray = QCheckBox(T("Actief blijven als het venster sluit (kruisje)", "Stay active when the window closes (X)"))
        self.close_to_tray.setChecked(settings.close_to_tray)
        form.addRow("", _with_info(self.close_to_tray, T(
            "Het kruisje verbergt dan alleen het venster: NVict Pass blijft actief in het systeemvak (naast de klok), "
            "zodat de browser kan blijven invullen. Vergrendelen na de ingestelde tijd blijft werken. Echt afsluiten: "
            "de knop Afsluiten in het lint, Ctrl+Q of rechtsklikken op het pictogram in het systeemvak.",
            "The X then only hides the window: NVict Pass stays active in the system tray (next to the clock), so the "
            "browser can keep filling in. Locking after the set time keeps working. To really quit: the Quit button "
            "in the ribbon, Ctrl+Q or right-click the icon in the system tray.")))
        form.addRow("", _with_info(self.allow_screenshots, T(
            "Uit: de vensters van NVict Pass blijven leeg in schermafbeeldingen, opnames en bij schermdelen "
            "(bijvoorbeeld bij hulp op afstand).",
            "Off: the NVict Pass windows stay blank in screenshots, recordings and when sharing your screen "
            "(for example during remote support).")))
        from ..core import autostart
        from . import updates as updatesmod
        self.autostart = QCheckBox(T("Starten met Windows", "Start with Windows"))
        self.autostart.setChecked(autostart.is_enabled())
        self._autostart_possible = autostart.available() and not updatesmod.is_packaged()
        self.autostart.setEnabled(self._autostart_possible)
        form.addRow("", _with_info(self.autostart, T(
            "NVict Pass start dan vanzelf als je je aanmeldt in Windows, zodat de browserkoppeling meteen klaarstaat. "
            "Kan alleen in de geïnstalleerde versie van nvict.nl, niet in de versie uit de Microsoft Store.",
            "NVict Pass then starts by itself when you sign in to Windows, so the browser integration is ready at "
            "once. Only possible in the installed version from nvict.nl, not in the Microsoft Store version.")))
        self.unlock_on_autostart = QCheckBox(T("Dan meteen om ontgrendelen vragen", "Then ask to unlock right away"))
        self.unlock_on_autostart.setChecked(settings.unlock_on_autostart)
        self.unlock_on_autostart.setEnabled(self._autostart_possible and self.autostart.isChecked())
        self.autostart.toggled.connect(lambda on: self.unlock_on_autostart.setEnabled(self._autostart_possible and on))
        form.addRow("", _with_info(self.unlock_on_autostart, T(
            "Aan: bij het starten met Windows vraagt NVict Pass direct om te ontgrendelen (Windows Hello of je "
            "hoofdwachtwoord). Daarna verdwijnt het venster naar het systeemvak (of het wordt geminimaliseerd als "
            "'Actief blijven' uit staat) en blijft de kluis open voor je browser, tot de ingestelde tijd voor "
            "automatisch vergrendelen. Uit: NVict Pass start vergrendeld en zonder venster.",
            "On: when starting with Windows, NVict Pass asks to unlock right away (Windows Hello or your master "
            "password). After that the window goes to the system tray (or is minimized when 'Stay active' is off) "
            "and the vault stays open for your browser, until the set time for automatic locking. Off: NVict Pass "
            "starts locked and without a window.")))
        layout.addLayout(form)

        layout.addWidget(label(T("Back-up en updates", "Backup and updates"), "section"))
        extra = QFormLayout()
        extra.addRow(T("Automatische back-up", "Automatic backup"), _with_info(backup_row, T(
            "Na elke wijziging een kopie van de database in deze map (bijvoorbeeld op de NAS). "
            "Eén bestand per dag, de laatste 10 blijven staan. Openen met hetzelfde hoofdwachtwoord.",
            "After every change a copy of the database in this folder (for example on the NAS). "
            "One file per day, the last 10 are kept. Open with the same master password.")))
        self.updates = QCheckBox(T("Controleren op updates", "Check for updates"))
        self.updates.setChecked(settings.check_updates)
        extra.addRow("", _with_info(self.updates, T(
            "Geldt voor de versie van de website. De versie uit de Microsoft Store wordt door de Store bijgewerkt.",
            "Applies to the website version. The Microsoft Store version is updated by the Store.")))
        layout.addLayout(extra)
        layout.addWidget(_buttons(self, T("Opslaan", "Save")))

    def _choose_backup_dir(self):
        folder = QFileDialog.getExistingDirectory(self, T("Map voor de automatische back-up", "Folder for the automatic backup"),
                                                  self.backup_dir.text() or str(Path.home()))
        if folder:
            self.backup_dir.setText(str(Path(folder)))

    def accept(self):
        s = self.settings
        s.language = self.language.currentData()
        s.theme = self.theme.currentData()
        checked = self.accent.checkedButton()
        s.accent = checked.property("accent") if checked is not None else "blue"
        s.text_size = self.text_size.currentData()
        s.density = self.density.currentData()
        s.list_details = self.details.currentData()
        s.icon_style = self.icon_style.currentData()
        s.favorites_top = self.favorites_top.isChecked()
        s.readable_passwords = self.readable.isChecked()
        s.allow_screenshots = self.allow_screenshots.isChecked()
        s.detail_position = self.detail_position.currentData()
        s.auto_backup_dir = self.backup_dir.text().strip()
        s.autolock_minutes = self.autolock.currentData()
        s.clipboard_seconds = self.clipboard.currentData()
        if self.hello_days.currentData() > 0:
            s.hello_days_last = self.hello_days.currentData()
        s.hello_days = self.hello_days.currentData()
        if self._autostart_possible:
            from ..core import autostart
            try:
                autostart.set_enabled(self.autostart.isChecked())
            except OSError as exc:
                QMessageBox.warning(self, "NVict Pass", T("Starten met Windows kon niet worden ingesteld: ",
                                                          "Start with Windows could not be set: ") + str(exc))
        s.lock_on_minimize = self.minimize.isChecked()
        s.close_to_tray = self.close_to_tray.isChecked()
        s.unlock_on_autostart = self.unlock_on_autostart.isChecked()
        s.check_updates = self.updates.isChecked()
        s.save()
        super().accept()


# ------------------------------------------------------------------ browserkoppeling

CHROME_STORE = "https://chromewebstore.google.com/detail/keepassxc-browser/oboonakemofpalcgghocfoadofidjkkk"
EDGE_STORE = "https://microsoftedge.microsoft.com/addons/detail/keepassxcbrowser/pdffhmdngciaglkoonimfcmckehcpafo"


class BrowserDialog(QDialog):
    """Browserkoppeling aan/uit en de gekoppelde browsers."""

    def __init__(self, parent, settings: Settings, other_owner: str | None, vault=None):
        super().__init__(parent)
        self._vault = vault if vault is not None and not vault.locked else None
        self.setWindowTitle(T("Browserkoppeling", "Browser integration"))
        self.setMinimumWidth(560)
        self.settings = settings
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            "Met de gratis browserextensie <b>KeePassXC-Browser</b> herkent je browser inlogvelden: NVict Pass vult "
            "ze in en biedt aan nieuwe inloggegevens op te slaan. Werkt in Chrome, Edge, Brave en Firefox.",
            "With the free browser extension <b>KeePassXC-Browser</b> your browser recognises login fields: NVict Pass "
            "fills them in and offers to save new login details. Works in Chrome, Edge, Brave and Firefox.")))
        steps = label(T(
            "1. Zet hieronder de koppeling aan.<br>"
            f"2. Installeer de extensie: <a href='{CHROME_STORE}'>Chrome</a> · <a href='{EDGE_STORE}'>Edge</a>.<br>"
            "3. Klik in de browser op het pictogram van de extensie en kies <b>Verbinden</b>. NVict Pass vraagt "
            "dan om een naam voor de koppeling.<br>"
            "4. Voor <b>passkeys</b>: zet in de instellingen van de extensie <i>Passkeys inschakelen</i> aan.<br>"
            "NVict Pass moet open en ontgrendeld zijn om in te vullen.",
            "1. Turn on the integration below.<br>"
            f"2. Install the extension: <a href='{CHROME_STORE}'>Chrome</a> · <a href='{EDGE_STORE}'>Edge</a>.<br>"
            "3. In the browser, click the extension icon and choose <b>Connect</b>. NVict Pass then asks for a name "
            "for the connection.<br>4. For <b>passkeys</b>: turn on <i>Enable passkeys</i> in the extension settings.<br>"
            "NVict Pass must be open and unlocked to fill in."))
        layout.addWidget(steps)
        self.toggle = QCheckBox(T("Browserkoppeling aan", "Browser integration on"))
        self.toggle.setChecked(settings.browser_integration)
        layout.addWidget(self.toggle)
        if other_owner:
            layout.addWidget(label(T(
                f"Let op: de koppeling staat nu op een ander programma (waarschijnlijk KeePassXC):<br>{other_owner}<br>"
                "Aanzetten neemt die koppeling over; KeePassXC zet hem bij het starten weer terug.",
                f"Note: the integration currently points to another program (probably KeePassXC):<br>{other_owner}<br>"
                "Turning it on takes it over; KeePassXC sets it back when it starts."), "warning"))
        packaged = False
        try:
            from . import updates
            packaged = updates.is_packaged()
        except Exception:
            pass
        if packaged:
            layout.addWidget(label(T(
                "In de versie uit de Microsoft Store werkt de browserkoppeling mogelijk niet: Windows schermt het register "
                "van Store-apps af. Gebruik dan de versie van nvict.nl.",
                "In the Microsoft Store version the browser integration may not work: Windows shields the registry of "
                "Store apps. Use the version from nvict.nl instead."), "warning"))

        layout.addWidget(label(T("Gekoppelde browsers", "Connected browsers"), "section"))
        self.list = QListWidget()
        self.list.setMaximumHeight(140)
        for name in (self._vault.browser_keys() if self._vault else {}):
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.list.addItem(item)
        if not self.list.count():
            self.list.addItem(T("(nog geen)", "(none yet)") if self._vault
                              else T("(open eerst de database)", "(open the database first)"))
            self.list.setEnabled(False)
        layout.addWidget(self.list)
        remove = QPushButton(T("Koppeling verwijderen", "Remove connection"))
        remove.clicked.connect(self._remove)
        layout.addWidget(remove, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(_buttons(self, T("Opslaan", "Save")))

    def _remove(self):
        item = self.list.currentItem()
        data = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not data:
            return
        try:
            self._vault.set_browser_key(data, None)
        except Exception as exc:
            QMessageBox.warning(self, "NVict Pass", str(exc))
            return
        self.list.takeItem(self.list.row(item))

    def enabled(self) -> bool:
        return self.toggle.isChecked()


class BrowserAssociateDialog(QDialog):
    """Bevestiging als een browser wil koppelen."""

    def __init__(self, parent, db_name: str):
        super().__init__(parent)
        self.setWindowTitle(T("Browser koppelen", "Connect browser"))
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            f"Een browserextensie wil verbinding maken met de database <b>{db_name}</b>.<br><br>"
            "Sta dit alleen toe als je zelf net in de extensie KeePassXC-Browser op <b>Verbinden</b> hebt geklikt. "
            "Na het koppelen kan de browser de inloggegevens van websites opvragen en nieuwe opslaan.",
            f"A browser extension wants to connect to the database <b>{db_name}</b>.<br><br>"
            "Only allow this if you just clicked <b>Connect</b> in the KeePassXC-Browser extension yourself. "
            "After connecting, the browser can request login details for websites and save new ones.")))
        form = QFormLayout()
        self.edit = QLineEdit(T("Mijn browser", "My browser"))
        form.addRow(T("Naam van deze koppeling", "Name of this connection"), self.edit)
        layout.addLayout(form)
        layout.addWidget(_buttons(self, T("Toestaan", "Allow")))
        self.edit.selectAll()
        self.edit.setFocus()

    def accept(self):
        if self.edit.text().strip():
            super().accept()

    def name(self) -> str:
        return self.edit.text().strip()


class BrowserAccessDialog(QDialog):
    """De browser vraagt voor het eerst de inloggegevens van een site: toestaan of weigeren."""

    def __init__(self, parent, site: str, items: list):
        super().__init__(parent)
        self.setWindowTitle(T("Inloggegevens aan de browser geven?", "Give login details to the browser?"))
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            f"De browser vraagt de inloggegevens voor <b>{html.escape(site)}</b>.<br>"
            "Sta dit alleen toe als je zelf op die website wilt inloggen.",
            f"The browser asks for the login details for <b>{html.escape(site)}</b>.<br>"
            "Only allow this if you want to sign in to that website yourself.")))
        self._boxes: list[tuple[str, QCheckBox]] = []
        for uid, title, username in items:
            box = QCheckBox(f"{title}  ·  {username}" if username else title)
            box.setChecked(True)
            layout.addWidget(box)
            self._boxes.append((uid, box))
        self._remember = QCheckBox(T("Onthouden voor deze website", "Remember for this website"))
        self._remember.setChecked(True)
        layout.addSpacing(6)
        layout.addWidget(self._remember)
        box = QDialogButtonBox()
        allow = primary(QPushButton(T("Toestaan", "Allow")))
        deny = QPushButton(T("Weigeren", "Deny"))
        deny.setDefault(True)   # Enter weigert: toestaan vraagt een bewuste klik
        box.addButton(allow, QDialogButtonBox.ButtonRole.AcceptRole)
        box.addButton(deny, QDialogButtonBox.ButtonRole.RejectRole)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

    def chosen(self) -> list[str]:
        return [uid for uid, box in self._boxes if box.isChecked()]

    def remember(self) -> bool:
        return self._remember.isChecked()


# ------------------------------------------------------------------ delen tussen apparaten

class ShareDialog(QDialog):
    """Uitleg en hulp om de database op meerdere apparaten te gebruiken."""

    def __init__(self, parent, db_path: Path):
        super().__init__(parent)
        self.setWindowTitle(T("Op meerdere apparaten gebruiken", "Use on multiple devices"))
        self.setMinimumWidth(600)
        self.db_path = Path(db_path)
        self.moved_to: Path | None = None
        layout = QVBoxLayout(self)
        folders = cloud.find_cloud_folders()
        in_cloud = next((f for f in folders if _is_inside(self.db_path, f.path.parent)), None)

        layout.addWidget(label(T("Hoe werkt het?", "How does it work?"), "subtitle"))
        layout.addWidget(label(T(
            "Je database is één versleuteld bestand. Zet je het in een cloudmap (OneDrive, Google Drive, Dropbox, "
            "Synology Drive, Nextcloud of een netwerkmap), dan opent NVict Pass op je telefoon en andere pc's "
            "hetzelfde bestand. Wijzigingen op verschillende apparaten worden automatisch samengevoegd. "
            "De cloud ziet alleen versleutelde gegevens.",
            "Your database is one encrypted file. Put it in a cloud folder (OneDrive, Google Drive, Dropbox, "
            "Synology Drive, Nextcloud or a network folder) and NVict Pass on your phone and other PCs opens the "
            "same file. Changes on different devices are merged automatically. The cloud only sees encrypted data.")))
        layout.addWidget(label(T("Nu staat je database hier:", "Your database is currently here:") +
                               f"<br><b>{self.db_path}</b>"))
        if in_cloud:
            layout.addWidget(label(T(f"Dit is een {in_cloud.name}-map. Op Android: ", f"This is a {in_cloud.name} folder. On Android: ") +
                                   T(in_cloud.hint_nl, in_cloud.hint_en), "notice"))
        elif folders:
            layout.addWidget(label(T("Deze database staat nog niet in een cloudmap. Verplaatsen naar:",
                                     "This database is not in a cloud folder yet. Move it to:")))
            for folder in folders:
                btn = QPushButton(f"{folder.name}  —  {folder.path}")
                btn.clicked.connect(lambda _=False, f=folder: self._move(f.path))
                layout.addWidget(btn)
        else:
            layout.addWidget(label(T(
                "Er is op deze pc geen cloudprogramma gevonden. Installeer bijvoorbeeld OneDrive, Google Drive, "
                "Dropbox of Synology Drive Client en kies daarna hier de map.",
                "No cloud program was found on this PC. Install for example OneDrive, Google Drive, Dropbox or "
                "Synology Drive Client and then choose the folder here."), "notice"))
        other = QPushButton(T("Verplaatsen naar een andere map…", "Move to another folder…"))
        other.clicked.connect(self._move_other)
        layout.addWidget(other)
        layout.addWidget(label(T(
            "Tip: zet een sleutelbestand <b>niet</b> in dezelfde cloudmap als de database. Op je telefoon kies je "
            "het sleutelbestand één keer; NVict Pass onthoudt het.",
            "Tip: do <b>not</b> put a key file in the same cloud folder as the database. On your phone you pick the "
            "key file once; NVict Pass remembers it."), "muted"))
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)

    def _move_other(self):
        folder = QFileDialog.getExistingDirectory(self, T("Kies een map", "Choose a folder"), str(self.db_path.parent))
        if folder:
            self._move(Path(folder))

    def _move(self, folder: Path):
        target = Path(folder) / self.db_path.name
        if target.exists():
            QMessageBox.warning(self, "NVict Pass", T(f"Er staat al een bestand {target.name} in die map.",
                                                      f"There is already a file {target.name} in that folder."))
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.db_path, target)
            if target.read_bytes() != self.db_path.read_bytes():
                raise OSError("kopie wijkt af")
            self.db_path.unlink()
        except OSError as exc:
            QMessageBox.critical(self, "NVict Pass", T(f"Verplaatsen is niet gelukt: {exc}", f"Moving failed: {exc}"))
            return
        self.moved_to = target
        self.accept()


def _is_inside(path: Path, folder: Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except (ValueError, OSError):
        return False


# ------------------------------------------------------------------ over

class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Over NVict Pass", "About NVict Pass"))
        layout = QVBoxLayout(self)
        logo = QLabel()
        pix = QPixmap(str(resource_path("logo.png")))
        if not pix.isNull():
            logo.setPixmap(pix.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(logo)
        title = label(f"NVict Pass {version.APP_VERSION}", "title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        text = label(T(
            "Eenvoudige, veilige wachtwoordkluis.<br>Bestandsformaat: KeePass (KDBX 4), AES-256 met Argon2id.<br>"
            "Open source onder de GPL-3.0-licentie.<br><br>"
            "<a href='https://www.nvict.nl/software/NVict_Pass/'>www.nvict.nl</a> &middot; "
            "<a href='https://github.com/nvict-service/nvict-pass'>broncode</a><br>"
            "<a href='legal:privacy'>Privacyverklaring</a> &middot; <a href='legal:disclaimer'>Disclaimer</a>",
            "Simple, secure password vault.<br>File format: KeePass (KDBX 4), AES-256 with Argon2id.<br>"
            "Open source under the GPL-3.0 licence.<br><br>"
            "<a href='https://www.nvict.nl/software/NVict_Pass/'>www.nvict.nl</a> &middot; "
            "<a href='https://github.com/nvict-service/nvict-pass'>source code</a><br>"
            "<a href='legal:privacy'>Privacy statement</a> &middot; <a href='legal:disclaimer'>Disclaimer</a>"))
        text.setOpenExternalLinks(False)
        text.linkActivated.connect(self._link)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(text)
        layout.addWidget(label(version.APP_COPYRIGHT, "muted"))
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)

    def _link(self, url: str) -> None:
        if url.startswith("legal:"):
            LegalDialog(url.split(":", 1)[1], self).exec()
        else:
            open_url(url)


def _legal_is_heading(line: str) -> bool:
    # Zelfde regel als web/make_pages.py
    return len(line) <= 40 and not line.endswith((".", ":")) and not line.startswith("- ")


def legal_html(name: str) -> tuple[str, str]:
    """Titel en HTML van legal/<name>.txt (privacy of disclaimer); dezelfde tekst als op de website."""
    from html import escape
    try:
        text = resource_path(f"legal/{name}.txt").read_text(encoding="utf-8-sig")
    except OSError:
        return name, ""
    lines = [line.strip() for line in text.splitlines()]
    parts, in_list = [], False
    for line in lines[1:]:
        if not line:
            continue
        if line.startswith("- "):
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{escape(line[2:])}</li>")
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        if _legal_is_heading(line):
            parts.append(f"<h3>{escape(line)}</h3>")
        else:
            parts.append(f"<p>{escape(line)}</p>")
    if in_list:
        parts.append("</ul>")
    return lines[0], "".join(parts)


class LegalDialog(QDialog):
    """Privacyverklaring of disclaimer (alleen in het Nederlands, zoals bij de andere NVict-programma's)."""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        title, body = legal_html(name)
        self.setWindowTitle(title)
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setHtml(body)
        layout.addWidget(view)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)


def open_url(url: str) -> bool:
    """Open alleen http(s)-adressen in de browser."""
    url = (url or "").strip()
    if not url:
        return False
    if "://" not in url:
        url = "https://" + url
    qurl = QUrl(url)
    if qurl.scheme().lower() not in ("http", "https") or not qurl.host():
        return False
    return QDesktopServices.openUrl(qurl)
