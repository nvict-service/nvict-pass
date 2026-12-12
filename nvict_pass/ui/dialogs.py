# -*- coding: utf-8 -*-
"""Dialoogvensters: item bewerken, generator, instellingen, sleutel herstellen, enz."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton, QSlider, QSpinBox, QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import version

from ..core import cloud, generator, keyfile as keyfilemod, strength
from ..core.settings import Settings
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
    """Sterk wachtwoord maken. Met `use_button` verschijnt de knop 'Gebruiken'."""

    _options = generator.GeneratorOptions()  # onthouden zolang de app draait

    def __init__(self, parent=None, use_button: bool = False, clipboard=None):
        super().__init__(parent)
        self.setWindowTitle(T("Wachtwoordgenerator", "Password generator"))
        self.setMinimumWidth(460)
        self._clipboard = clipboard
        opts = GeneratorDialog._options
        layout = QVBoxLayout(self)

        self.output = QLineEdit()
        self.output.setReadOnly(True)
        self.output.setProperty("mono", True)
        layout.addWidget(self.output)
        self.strength = StrengthBar()
        layout.addWidget(self.strength)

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
        layout.addLayout(grid)

        self.c_lower = QCheckBox(T("Kleine letters (a-z)", "Lower case (a-z)"))
        self.c_upper = QCheckBox(T("Hoofdletters (A-Z)", "Upper case (A-Z)"))
        self.c_digits = QCheckBox(T("Cijfers (0-9)", "Digits (0-9)"))
        self.c_symbols = QCheckBox(T("Tekens (!@#…)", "Symbols (!@#…)"))
        self.c_ambiguous = QCheckBox(T("Geen tekens die op elkaar lijken (0/O, 1/l/I)", "No look-alike characters (0/O, 1/l/I)"))
        for box, value in ((self.c_lower, opts.lower), (self.c_upper, opts.upper), (self.c_digits, opts.digits),
                           (self.c_symbols, opts.symbols), (self.c_ambiguous, opts.avoid_ambiguous)):
            box.setChecked(value)
            box.toggled.connect(self.regenerate)
            layout.addWidget(box)

        row = QHBoxLayout()
        again = QPushButton(T("Nieuw wachtwoord", "New password"))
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
        opts = self._current_options()
        GeneratorDialog._options = opts
        pw = generator.generate(opts)
        self.output.setText(pw)
        self.strength.update_for(pw)

    def password(self) -> str:
        return self.output.text()

    def _copy(self):
        if self._clipboard:
            seconds = self._clipboard.copy(self.password())
            self.setWindowTitle(T(f"Gekopieerd, wordt over {seconds} s gewist", f"Copied, cleared in {seconds} s"))


# ------------------------------------------------------------------ item

class EntryDialog(QDialog):
    def __init__(self, parent=None, entry=None, clipboard=None):
        super().__init__(parent)
        self._clipboard = clipboard
        self.setWindowTitle(T("Item bewerken", "Edit item") if entry else T("Nieuw item", "New item"))
        self.setMinimumWidth(520)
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
        form.addRow(T("Titel", "Title"), self.title)
        form.addRow(T("Gebruikersnaam", "Username"), self.username)
        form.addRow(T("Wachtwoord", "Password"), self.password)
        form.addRow("", self.strength)
        form.addRow(T("Website", "Website"), self.url)
        layout.addLayout(form)
        self.error = label("", "error")
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self, T("Opslaan", "Save")))
        if entry:
            self.title.setText(entry.title)
            self.username.setText(entry.username)
            self.password.setText(entry.password)
            self.url.setText(entry.url)
        else:
            self.password.setText(generator.generate(GeneratorDialog._options))
        self.title.setFocus()

    def _generate(self):
        dialog = GeneratorDialog(self, use_button=True)
        if dialog.exec():
            self.password.setText(dialog.password())

    def accept(self):
        if not self.title.text().strip():
            self.error.setText(T("Geef het item een titel.", "Give the item a title."))
            self.title.setFocus()
            return
        url = self.url.text().strip()
        if url and "://" not in url:
            self.url.setText("https://" + url)
        super().accept()

    def values(self) -> tuple[str, str, str, str]:
        return (self.title.text().strip(), self.username.text().strip(), self.password.text(), self.url.text().strip())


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

class SettingsDialog(QDialog):
    def __init__(self, parent, settings: Settings, hello_available: bool):
        super().__init__(parent)
        self.setWindowTitle(T("Instellingen", "Settings"))
        self.setMinimumWidth(480)
        self.settings = settings
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.language = QComboBox()
        for code, text in (("auto", T("Automatisch (Windows)", "Automatic (Windows)")),
                           ("nl", "Nederlands"), ("en", "English")):
            self.language.addItem(text, code)
        self.language.setCurrentIndex(max(0, self.language.findData(settings.language)))
        form.addRow(T("Taal", "Language"), self.language)

        self.theme = QComboBox()
        for code, text in (("system", T("Zoals Windows", "Like Windows")), ("light", T("Licht", "Light")),
                           ("dark", T("Donker", "Dark"))):
            self.theme.addItem(text, code)
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.theme)))
        form.addRow(T("Thema", "Theme"), self.theme)

        self.autolock = QSpinBox()
        self.autolock.setRange(0, 240)
        self.autolock.setSuffix(T(" min", " min"))
        self.autolock.setSpecialValueText(T("Nooit", "Never"))
        self.autolock.setValue(settings.autolock_minutes)
        form.addRow(T("Vergrendelen na", "Lock after"), self.autolock)

        self.clipboard = QSpinBox()
        self.clipboard.setRange(0, 600)
        self.clipboard.setSuffix(" s")
        self.clipboard.setSpecialValueText(T("Niet wissen", "Do not clear"))
        self.clipboard.setValue(settings.clipboard_seconds)
        form.addRow(T("Klembord wissen na", "Clear clipboard after"), self.clipboard)

        self.hello_days = QSpinBox()
        self.hello_days.setRange(1, 30)
        self.hello_days.setSuffix(T(" dagen", " days"))
        self.hello_days.setValue(settings.hello_days)
        self.hello_days.setEnabled(hello_available)
        form.addRow(T("Hoofdwachtwoord vragen na", "Ask master password after"), self.hello_days)

        self.minimize = QCheckBox(T("Vergrendelen bij minimaliseren", "Lock when minimized"))
        self.minimize.setChecked(settings.lock_on_minimize)
        form.addRow("", self.minimize)
        self.updates = QCheckBox(T("Controleren op updates (websiteversie)", "Check for updates (website version)"))
        self.updates.setChecked(settings.check_updates)
        form.addRow("", self.updates)
        layout.addLayout(form)
        layout.addWidget(label(T("Taal en thema worden na herstarten van NVict Pass volledig toegepast.",
                                 "Language and theme are fully applied after restarting NVict Pass."), "muted"))
        layout.addWidget(_buttons(self, T("Opslaan", "Save")))

    def accept(self):
        s = self.settings
        s.language = self.language.currentData()
        s.theme = self.theme.currentData()
        s.autolock_minutes = self.autolock.value()
        s.clipboard_seconds = self.clipboard.value()
        s.hello_days = self.hello_days.value()
        s.lock_on_minimize = self.minimize.isChecked()
        s.check_updates = self.updates.isChecked()
        s.save()
        super().accept()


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
