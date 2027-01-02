# -*- coding: utf-8 -*-
"""Dialoogvensters: item bewerken, generator, instellingen, sleutel herstellen, enz."""
from __future__ import annotations

import shutil
from pathlib import Path

import html
from datetime import datetime

from PySide6.QtCore import QDate, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QCompleter, QDateEdit, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSlider, QSpinBox, QTableWidget,
    QTableWidgetItem, QTextBrowser, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWhatsThis,
    QWidget,
)

import version

from ..core import cloud, generator, keyfile as keyfilemod, qr, secret_app, strength
from ..core.vault import CustomField, MergePreview, NewAttachment, composite_key
from . import attachments as attachmentsmod, look, theme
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
                 tags: list[str] | None = None, load_attachment=None):
        super().__init__(parent)
        self._clipboard = clipboard
        self._icon: int | None = None          # None = ongewijzigd
        self._entry = entry
        self._load_attachment = load_attachment   # (bijlage-id) -> (naam, bytes) voor bestaande bijlagen
        self._field_rows: list[tuple[tuple, QLineEdit, QLineEdit, QCheckBox]] = []
        #: bijlagen zoals ze na Opslaan worden: {"id": int | None, "name": str, "size": int, "data": bytes | None}
        self._attachments: list[dict] = []
        self.setWindowTitle(T("Item bewerken", "Edit item") if entry else T("Nieuw item", "New item"))
        self.setMinimumWidth(940)
        self.setAcceptDrops(True)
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
        self.notes.setFixedHeight(110)
        body = QHBoxLayout()
        body.setSpacing(24)
        body.addLayout(form, 10)

        # Rechts: extra velden en bijlagen (elk veld een eigen regel met gewone invulvakken)
        right = QVBoxLayout()
        right.setSpacing(6)
        right.addWidget(label(T("Extra velden", "Extra fields"), "section"))
        # één raster voor de kopjes en alle velden, zodat de kolommen precies onder elkaar staan
        self.fields_grid = QGridLayout()
        self.fields_grid.setHorizontalSpacing(6)
        self.fields_grid.setVerticalSpacing(6)
        self._fields_head = []
        for col, text in enumerate((T("Naam", "Name"), T("Waarde", "Value"), T("Geheim", "Secret"))):
            head = label(text, "muted", wrap=False)
            self._fields_head.append(head)
            self.fields_grid.addWidget(head, 0, col, Qt.AlignmentFlag.AlignCenter if col == 2 else Qt.AlignmentFlag.AlignLeft)
        self.fields_grid.setColumnStretch(0, 4)
        self.fields_grid.setColumnStretch(1, 5)
        self._field_row_counter = 0
        right.addLayout(self.fields_grid)
        self.no_fields = label(T("Geen extra velden.", "No extra fields."), "muted")
        right.addWidget(self.no_fields)
        add = QPushButton(T("＋ Veld toevoegen", "＋ Add field"))
        add.clicked.connect(lambda: self._add_field("", "", False, focus=True))
        right.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)

        right.addWidget(label(T("Bijlagen", "Attachments"), "section"))
        self.attachments_box = QVBoxLayout()
        self.attachments_box.setSpacing(6)
        right.addLayout(self.attachments_box)
        drop = QFrame()
        drop.setObjectName("dropzone")
        drop_row = QHBoxLayout(drop)
        drop_row.setContentsMargins(12, 10, 12, 10)
        drop_row.addStretch(1)
        drop_row.addWidget(label(T("Sleep bestanden hierheen of", "Drag files here or"), "muted", wrap=False))
        add_att = QPushButton(T("＋ Bijlage toevoegen…", "＋ Add attachment…"))
        add_att.clicked.connect(self._choose_attachments)
        drop_row.addWidget(add_att)
        drop_row.addStretch(1)
        right.addWidget(drop)
        right.addStretch(1)
        body.addLayout(right, 11)
        layout.addLayout(body)

        self.error = label("", "error")
        layout.addWidget(self.error)
        bottom = QHBoxLayout()
        bottom.addWidget(label(T("Velden en bijlagen worden samen bewaard met Opslaan.",
                                 "Fields and attachments are kept together with Save."), "muted"), 1)
        bottom.addWidget(_buttons(self, T("Opslaan", "Save")))
        layout.addLayout(bottom)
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
            self._attachments = [{"id": a.id, "name": a.name, "size": a.size, "data": None} for a in entry.attachments]
            group = entry.group_uuid or group
        else:
            self.password.setText(generator.generate(GeneratorDialog._options))
        if group:
            self.group.setCurrentIndex(max(0, self.group.findData(group)))
        self._fields_changed()
        self._show_attachments()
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

    def _add_field(self, name: str, value: str, protected: bool, focus: bool = False):
        name_edit = QLineEdit(name)
        name_edit.setPlaceholderText(T("Naam", "Name"))
        value_edit = QLineEdit(value)
        value_edit.setPlaceholderText(T("Waarde", "Value"))
        secret = QCheckBox()
        secret.setToolTip(T("Geheim: verborgen in het overzicht en versleuteld bewaard",
                            "Secret: hidden in the overview and stored encrypted"))
        secret.setChecked(protected)

        def echo(on, edit=value_edit):
            # geheim: zichtbaar zolang je typt, daarna puntjes
            edit.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit if on else QLineEdit.EchoMode.Normal)
        secret.toggled.connect(echo)
        echo(protected)
        remove = QToolButton()
        remove.setText("✕")
        remove.setToolTip(T("Veld verwijderen", "Remove field"))
        self._field_row_counter += 1
        r = self._field_row_counter
        self.fields_grid.addWidget(name_edit, r, 0)
        self.fields_grid.addWidget(value_edit, r, 1)
        self.fields_grid.addWidget(secret, r, 2, Qt.AlignmentFlag.AlignCenter)
        self.fields_grid.addWidget(remove, r, 3)
        entry = ((name_edit, value_edit, secret, remove), name_edit, value_edit, secret)
        remove.clicked.connect(lambda: self._remove_field(entry))
        self._field_rows.append(entry)
        self._fields_changed()
        if focus:
            name_edit.setFocus()

    def _remove_field(self, entry):
        if entry in self._field_rows:
            self._field_rows.remove(entry)
            for widget in entry[0]:
                self.fields_grid.removeWidget(widget)
                widget.setParent(None)
                widget.deleteLater()
        self._fields_changed()

    def _fields_changed(self):
        has = bool(self._field_rows)
        for head in self._fields_head:
            head.setVisible(has)
        self.no_fields.setVisible(not has)

    # --- bijlagen ------------------------------------------------------------

    def _show_attachments(self):
        while self.attachments_box.count():
            widget = self.attachments_box.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        if not self._attachments:
            self.attachments_box.addWidget(label(T("Geen bijlagen.", "No attachments."), "muted"))
        for att in self._attachments:
            row = QFrame()
            row.setObjectName("field")
            r = QHBoxLayout(row)
            r.setContentsMargins(10, 2, 4, 2)
            new = "" if att["data"] is None else T(" · nieuw", " · new")
            r.addWidget(label(f"📎 {html.escape(att['name'])}  <span style='color:gray'>"
                              f"{attachmentsmod.size_text(att['size'])}{new}</span>"), 1)
            for icon, tip, handler in (("open_in_new", T("Openen", "Open"), self._open_attachment),
                                       ("file_download", T("Opslaan als…", "Save as…"), self._save_attachment),
                                       ("close", T("Bijlage verwijderen", "Remove attachment"), self._remove_attachment)):
                b = QToolButton()
                b.setIcon(look.menu_icon(icon, 16))
                b.setToolTip(tip)
                b.clicked.connect(lambda _=False, a=att, h=handler: h(a))
                r.addWidget(b)
            self.attachments_box.addWidget(row)

    def _attachment_data(self, att) -> bytes | None:
        if att["data"] is not None:
            return att["data"]
        if self._load_attachment is None:
            return None
        try:
            return self._load_attachment(att["id"])[1]
        except Exception as exc:
            QMessageBox.warning(self, "NVict Pass", str(exc))
            return None

    def _open_attachment(self, att):
        data = self._attachment_data(att)
        if data is not None:
            attachmentsmod.open_bytes(self, self._entry.uuid if self._entry else "nieuw", att["name"], data)

    def _save_attachment(self, att):
        data = self._attachment_data(att)
        if data is not None:
            attachmentsmod.save_bytes(self, att["name"], data)

    def _remove_attachment(self, att):
        if att in self._attachments:
            self._attachments.remove(att)
        self._show_attachments()

    def _choose_attachments(self):
        self._add_files(attachmentsmod.choose_files(self))

    def _add_files(self, paths):
        for path in paths:
            data = attachmentsmod.read_file(self, path)
            if data is not None:
                self._attachments.append({"id": None, "name": Path(path).name, "size": len(data), "data": data})
        self._show_attachments()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile() and Path(u.toLocalFile()).is_file()]
        if paths:
            event.acceptProposedAction()
            self._add_files(paths)

    def _generate(self):
        dialog = GeneratorDialog(self, use_button=True)
        if dialog.exec():
            self.password.setText(dialog.password())

    def _field_values(self) -> list[CustomField]:
        result = []
        for _row, name_edit, value_edit, secret in self._field_rows:
            name = name_edit.text().strip()
            if name:
                result.append(CustomField(name, value_edit.text(), secret.isChecked()))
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
            "attachments": [NewAttachment(a["name"], a["id"], a["data"]) for a in self._attachments],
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


class MergeDialog(QDialog):
    """Overzicht vóór het samenvoegen met een ander bestand: wat komt erbij, wat wijzigt, wat verdwijnt."""

    def __init__(self, parent, preview: MergePreview):
        super().__init__(parent)
        self.setWindowTitle(T("Samenvoegen", "Merge"))
        self.setMinimumSize(540, 420)
        layout = QVBoxLayout(self)
        head = label(preview.path.name, "subtitle")
        head.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(head)
        if not preview.same_database:
            layout.addWidget(label(T("Dit is geen kopie van deze database, maar een andere database. De items eruit komen erbij.",
                                     "This is not a copy of this database but a different one. Its items will be added."), "notice"))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        untitled = T("(zonder titel)", "(untitled)")
        for title, names in (
            (T("Nieuw in deze database", "New in this database"), preview.added),
            (T("Nieuwere versie", "Newer version"), preview.changed),
            (T("Verwijderd in het andere bestand", "Deleted in the other file"), preview.removed),
            (T("Nieuwe groepen", "New groups"), preview.groups),
        ):
            if names:
                top = QTreeWidgetItem([f"{title} ({len(names)})"])
                for name in sorted(names, key=str.lower):
                    top.addChild(QTreeWidgetItem([name or untitled]))
                self.tree.addTopLevelItem(top)
        self.tree.expandAll()
        if preview.empty:
            self.tree.setVisible(False)
            layout.addWidget(label(T("✓ Alles uit dit bestand staat al in deze database. Alleen eerdere versies van items "
                                     "kunnen nog in de geschiedenis bijkomen.",
                                     "✓ Everything in this file is already in this database. Only earlier versions of items "
                                     "may still be added to the history.")))
            layout.addStretch(1)
        else:
            layout.addWidget(self.tree, 1)
        layout.addWidget(label(T("Van een gewijzigd item blijft de oudere versie in de geschiedenis. Vooraf maakt NVict Pass een "
                                 "reservekopie. Het andere bestand verandert niet.",
                                 "The older version of a changed item stays in its history. NVict Pass makes a backup copy first. "
                                 "The other file does not change."), "muted"))
        layout.addWidget(_buttons(self, T("Samenvoegen", "Merge")))


class MergeKeyDialog(QDialog):
    """Hoofdwachtwoord (en sleutelbestand) van het andere bestand, als dat andere heeft dan deze database."""

    def __init__(self, parent, name: str, error: str = ""):
        super().__init__(parent)
        self.setWindowTitle(T("Samenvoegen", "Merge"))
        self.setMinimumWidth(500)
        self.composite: bytes | None = None
        layout = QVBoxLayout(self)
        intro = label(T(f"{name} heeft een ander hoofdwachtwoord of sleutelbestand dan deze database. "
                        "Vul de gegevens van dat bestand in.",
                        f"{name} has a different master password or key file than this database. "
                        "Enter the details of that file."))
        intro.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(intro)
        form = QFormLayout()
        self.password = PasswordEdit()
        form.addRow(T("Hoofdwachtwoord", "Master password"), self.password)
        row = QHBoxLayout()
        self.keyfile = QLineEdit()
        self.keyfile.setPlaceholderText(T("Geen sleutelbestand", "No key file"))
        choose = QPushButton(T("Kiezen…", "Choose…"))
        choose.setAutoDefault(False)
        choose.clicked.connect(self._choose)
        row.addWidget(self.keyfile, 1)
        row.addWidget(choose)
        form.addRow(T("Sleutelbestand", "Key file"), row)
        layout.addLayout(form)
        self.error = label(error, "error")
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self, T("Verder", "Continue")))
        self.password.setFocus()

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, T("Sleutelbestand kiezen", "Choose key file"), "",
                                              T("Sleutelbestanden (*.keyx *.key);;Alle bestanden (*)",
                                                "Key files (*.keyx *.key);;All files (*)"))
        if path:
            self.keyfile.setText(path)

    def accept(self):
        password, path = self.password.text(), self.keyfile.text().strip()
        if not password and not path:
            self.error.setText(T("Vul het hoofdwachtwoord in.", "Enter the master password."))
            return
        try:
            self.composite = composite_key(password, Path(path).read_bytes() if path else None)
        except OSError:
            self.error.setText(T("Het sleutelbestand is niet te lezen.", "The key file cannot be read."))
            return
        self.password.clear()
        super().accept()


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


class QrDialog(QDialog):
    """De gegevens van een item als QR-code, om met een andere telefoon te scannen. De gebruiker kiest welke velden
    erin staan; met één veld bevat de code alleen de waarde (zie ``core/qr.py``)."""

    SIDE = 400   # zijde van het witte vlak met de code

    def __init__(self, parent, entry):
        super().__init__(parent)
        title = entry.title or T("(zonder titel)", "(untitled)")
        self.setWindowTitle(T(f"QR-code van {title}", f"QR code of {title}"))
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        # Vaste grootte die bij de inhoud past (een regel met afgebroken tekst schat Qt anders te laag in)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        # Altijd zwart op wit, ook in een donker thema: zo leest elke camera de code
        self.picture = QLabel()
        self.picture.setFixedSize(self.SIDE, self.SIDE)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setWordWrap(True)
        self.picture.setStyleSheet("background: #ffffff; color: #1a1a1a; border-radius: 8px; padding: 0px;")
        layout.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignHCenter)

        layout.addWidget(label(T("In de QR-code", "In the QR code"), "section"))
        parts = [("username", T("Gebruikersnaam", "Username"), entry.username),
                 ("password", T("Wachtwoord", "Password"), entry.password),
                 ("url", T("Website", "Website"), entry.url)]
        parts += [("field", f.name, f.value) for f in entry.fields]
        parts.append(("notes", T("Notities", "Notes"), entry.notes))
        parts = [part for part in parts if part[2]]
        # Standaard gebruikersnaam en wachtwoord; heeft het item die niet, dan alles
        login = bool(entry.username or entry.password)
        self._boxes: list[tuple[QCheckBox, str, str]] = []
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        for i, (key, name, value) in enumerate(parts):
            box = QCheckBox(name)
            box.setChecked(key in ("username", "password") or not login)
            box.toggled.connect(self._render)
            grid.addWidget(box, i // 2, i % 2)
            self._boxes.append((box, name, value))
        layout.addLayout(grid)
        layout.addWidget(label(T("Scan de code met de camera van een telefoon. Met één veld aangevinkt staat alleen "
                                 "die waarde in de code, klaar om te plakken.",
                                 "Scan the code with a phone camera. With one field ticked the code holds only that "
                                 "value, ready to paste."), "muted"))
        row = QHBoxLayout()
        row.addStretch(1)
        close = primary(QPushButton(T("Sluiten", "Close")))
        close.setDefault(True)
        close.clicked.connect(self.reject)
        row.addWidget(close)
        layout.addLayout(row)
        self._render()

    def showEvent(self, event):
        super().showEvent(event)
        self._render()   # nu is bekend op welk scherm het venster staat (scherpe blokjes bij 125% of 150%)

    def _render(self, *_):
        chosen = [(name, value) for box, name, value in self._boxes if box.isChecked()]
        cells = qr.matrix(qr.text(chosen)) if chosen else None
        if cells is None:
            self.picture.setPixmap(QPixmap())
            self.picture.setText(T("Kies minstens één veld.", "Choose at least one field.") if not chosen else T(
                "Dit is te veel tekst voor één QR-code.\nKies minder velden.",
                "This is too much text for one QR code.\nChoose fewer fields."))
            return
        self.picture.setText("")
        self.picture.setPixmap(self._pixmap(cells))

    def _pixmap(self, cells: list[list[bool]]) -> QPixmap:
        ratio = self.devicePixelRatioF()
        count = len(cells) + 2 * qr.QUIET_ZONE
        cell = max(1, int(self.SIDE * ratio) // count)   # hele beeldpunten per blokje: scherpe randen
        side = cell * count
        image = QImage(side, side, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        black = QColor("#000000")
        for y, line in enumerate(cells):
            for x, dark in enumerate(line):
                if dark:
                    painter.fillRect((x + qr.QUIET_ZONE) * cell, (y + qr.QUIET_ZONE) * cell, cell, cell, black)
        painter.end()
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(ratio)
        return pixmap


class ShareOnceDialog(QDialog):
    """Velden van een item kiezen om één keer te delen; het programma NVict Secret maakt de link (``core/secret_app.py``)."""

    def __init__(self, parent, entry):
        super().__init__(parent)
        title = entry.title or T("(zonder titel)", "(untitled)")
        self.setWindowTitle(T(f"Eenmalig delen: {title}", f"Share once: {title}"))
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(label(T("In de link", "In the link"), "section"))
        parts = [("username", T("Gebruikersnaam", "Username"), entry.username),
                 ("password", T("Wachtwoord", "Password"), entry.password),
                 ("url", T("Website", "Website"), entry.url)]
        parts += [("field", f.name, f.value) for f in entry.fields]
        parts.append(("notes", T("Notities", "Notes"), entry.notes))
        self._boxes: list[tuple[QCheckBox, str, str]] = []
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        for i, (key, name, value) in enumerate(part for part in parts if part[2]):
            box = QCheckBox(name)
            box.setChecked(key in ("username", "password"))
            box.toggled.connect(self._changed)
            grid.addWidget(box, i // 2, i % 2)
            self._boxes.append((box, name, value))
        layout.addLayout(grid)
        layout.addWidget(label(T("Extra code (mag leeg)", "Extra code (optional)"), "section"))
        self.code = QLineEdit()
        self.code.setMaxLength(100)
        self.code.setToolTip(T("De ontvanger moet deze code invullen. Geef hem apart door, bijvoorbeeld telefonisch.",
                               "The recipient has to enter this code. Pass it on separately, for example by phone."))
        layout.addWidget(self.code)
        self.status = label("", "muted")
        self.status.setMinimumWidth(420)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch(1)
        self.share_button = primary(QPushButton(T("Delen", "Share")))
        self.share_button.setDefault(True)
        self.share_button.clicked.connect(self.accept)
        close = QPushButton(T("Annuleren", "Cancel"))
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        row.addWidget(close)
        row.addWidget(self.share_button)
        layout.addLayout(row)
        self._changed()

    def chosen(self) -> list[tuple[str, str]]:
        return [(name, value) for box, name, value in self._boxes if box.isChecked()]

    def _changed(self, *_):
        chosen = self.chosen()
        fits = secret_app.fits(chosen)
        self.share_button.setEnabled(fits)
        self.status.setText(
            T("Kies minstens één veld.", "Choose at least one field.") if not chosen else
            T("Dit is te veel tekst voor één link. Kies minder velden.",
              "This is too much text for one link. Choose fewer fields.") if not fits else
            T("NVict Secret opent en maakt er meteen een link van.", "NVict Secret opens and turns it into a link at once."))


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


# ------------------------------------------------------------------ browserkoppeling

CHROME_STORE = "https://chromewebstore.google.com/detail/keepassxc-browser/oboonakemofpalcgghocfoadofidjkkk"
EDGE_STORE = "https://microsoftedge.microsoft.com/addons/detail/keepassxcbrowser/pdffhmdngciaglkoonimfcmckehcpafo"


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
