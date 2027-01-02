# -*- coding: utf-8 -*-
"""Wizard 'Nieuwe database' in vier stappen: plek, hoofdwachtwoord, extra beveiliging, noodblad."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFileDialog, QHBoxLayout, QLineEdit, QPushButton, QRadioButton, QVBoxLayout,
    QWizard, QWizardPage,
)

from ..core import cloud, keyfile as keyfilemod, strength
from .emergency import print_sheet
from .i18n import T
from .widgets import PasswordEdit, StrengthBar, label, primary


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().rstrip(".")
    return cleaned or "Wachtwoorden"


class _LocationPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle(T("Naam en plek", "Name and location"))
        self.setSubTitle(T("Waar wil je je wachtwoorden bewaren?", "Where do you want to keep your passwords?"))
        layout = QVBoxLayout(self)
        layout.addWidget(label(T("Naam van de database", "Database name")))
        self.name = QLineEdit(T("Mijn wachtwoorden", "My passwords"))
        self.name.textChanged.connect(self.completeChanged)
        layout.addWidget(self.name)

        layout.addWidget(label(T("Opslaan in", "Save in"), "subtitle"))
        self.group = QButtonGroup(self)
        self.choices: list[tuple[QRadioButton, Path | None]] = []
        folders = cloud.find_cloud_folders()
        for folder in folders:
            btn = QRadioButton(f"{folder.name}   ({folder.path})")
            btn.setToolTip(T(folder.hint_nl, folder.hint_en))
            self._add_choice(layout, btn, folder.path)
        local = QRadioButton(T("Alleen op deze pc (Documenten)", "Only on this PC (Documents)") +
                             f"   ({cloud.documents_folder()})")
        self._add_choice(layout, local, cloud.documents_folder())
        self.other = QRadioButton(T("Andere map…", "Other folder…"))
        self._add_choice(layout, self.other, None)
        row = QHBoxLayout()
        self.other_path = QLineEdit()
        self.other_path.setReadOnly(True)
        browse = QPushButton(T("Bladeren…", "Browse…"))
        browse.clicked.connect(self._browse)
        row.addWidget(self.other_path, 1)
        row.addWidget(browse)
        layout.addLayout(row)
        self.choices[0][0].setChecked(True)

        layout.addWidget(label(T(
            "Wil je je wachtwoorden ook op je telefoon of een andere pc gebruiken? Kies dan een cloudmap. "
            "Je database is versleuteld: de cloud kan je wachtwoorden niet lezen.",
            "Do you also want to use your passwords on your phone or another PC? Then choose a cloud folder. "
            "Your database is encrypted: the cloud cannot read your passwords."), "notice"))
        self.error = label("", "error")
        layout.addWidget(self.error)
        layout.addStretch(1)

    def _add_choice(self, layout, btn, path):
        self.group.addButton(btn)
        self.choices.append((btn, path))
        btn.toggled.connect(self.completeChanged)
        layout.addWidget(btn)

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, T("Kies een map", "Choose a folder"))
        if folder:
            self.other_path.setText(folder)
            self.other.setChecked(True)
            self.completeChanged.emit()

    def folder(self) -> Path | None:
        for btn, path in self.choices:
            if btn.isChecked():
                if path is None:
                    return Path(self.other_path.text()) if self.other_path.text() else None
                return path
        return None

    def target(self) -> Path | None:
        folder = self.folder()
        if folder is None:
            return None
        return folder / f"{_safe_filename(self.name.text())}.kdbx"

    def isComplete(self) -> bool:
        return bool(self.name.text().strip()) and self.folder() is not None

    def validatePage(self) -> bool:
        target = self.target()
        if target is None:
            return False
        if target.exists():
            self.error.setText(T(f"Er bestaat al een database {target.name} in die map. Kies een andere naam.",
                                 f"A database {target.name} already exists in that folder. Choose another name."))
            return False
        self.error.setText("")
        return True


class _PasswordPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle(T("Hoofdwachtwoord", "Master password"))
        self.setSubTitle(T("Dit is het enige wachtwoord dat je nog hoeft te onthouden.",
                           "This is the only password you still need to remember."))
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            "<b>Er is geen 'wachtwoord vergeten'.</b> Niemand kan je hoofdwachtwoord terughalen, ook NVict niet. "
            "Daarom schrijf je het straks op het noodblad.",
            "<b>There is no 'forgot password'.</b> Nobody can recover your master password, not even NVict. "
            "That is why you will write it on the emergency sheet in a moment."), "danger"))
        layout.addWidget(label(T("Kies een hoofdwachtwoord", "Choose a master password")))
        self.password = PasswordEdit()
        layout.addWidget(self.password)
        self.strength = StrengthBar()
        layout.addWidget(self.strength)
        layout.addWidget(label(T("Herhaal het hoofdwachtwoord", "Repeat the master password")))
        self.repeat = PasswordEdit()
        layout.addWidget(self.repeat)
        layout.addWidget(label(T(
            "Tip: maak een zin van vier of vijf losse woorden met een cijfer of teken ertussen, "
            "bijvoorbeeld <i>Fiets-Tomaat-Wolk-Haven7</i> (maar bedenk je eigen!).",
            "Tip: make a phrase of four or five unrelated words with a digit or symbol in between, "
            "for example <i>Bicycle-Tomato-Cloud-Harbour7</i> (but think of your own!)."), "muted"))
        self.error = label("", "error")
        layout.addWidget(self.error)
        layout.addStretch(1)
        self.password.textChanged.connect(self._changed)
        self.repeat.textChanged.connect(self._changed)

    def _changed(self, *_):
        self.strength.update_for(self.password.text())
        self.error.setText("")
        self.completeChanged.emit()

    def isComplete(self) -> bool:
        return bool(self.password.text()) and bool(self.repeat.text())

    def validatePage(self) -> bool:
        if self.password.text() != self.repeat.text():
            self.error.setText(T("De twee wachtwoorden zijn niet gelijk.", "The two passwords do not match."))
            return False
        if strength.evaluate(self.password.text()).score < strength.MASTER_MIN_SCORE:
            self.error.setText(T("Dit wachtwoord is te zwak. Kies een langer wachtwoord (minimaal 'Sterk').",
                                 "This password is too weak. Choose a longer password (at least 'Strong')."))
            return False
        return True


class _SecurityPage(QWizardPage):
    def __init__(self, hello_available: bool):
        super().__init__()
        self.setTitle(T("Extra beveiliging", "Extra security"))
        self.setSubTitle(T("Beide zijn optioneel.", "Both are optional."))
        layout = QVBoxLayout(self)

        self.use_keyfile = QCheckBox(T("Sleutelbestand gebruiken", "Use a key file"))
        layout.addWidget(self.use_keyfile)
        layout.addWidget(label(T(
            "Naast het wachtwoord is dan ook een bestand nodig om de database te openen. Bewaar het op een andere "
            "plek dan de database (bijvoorbeeld op deze pc of een USB-stick, <b>niet</b> in dezelfde cloudmap). "
            "Op het noodblad komt een herstelcode voor als je het bestand kwijtraakt.",
            "Besides the password, a file is then needed to open the database. Keep it somewhere other than the "
            "database (for example on this PC or a USB stick, <b>not</b> in the same cloud folder). The emergency "
            "sheet gets a recovery code in case you lose the file."), "muted"))
        row = QHBoxLayout()
        self.keyfile_path = QLineEdit()
        self.keyfile_path.setReadOnly(True)
        self.browse = QPushButton(T("Andere plek…", "Other location…"))
        self.browse.clicked.connect(self._browse)
        row.addWidget(self.keyfile_path, 1)
        row.addWidget(self.browse)
        layout.addLayout(row)
        self.use_keyfile.toggled.connect(self._toggle_keyfile)
        self._toggle_keyfile(False)

        layout.addSpacing(12)
        self.use_hello = QCheckBox(T("Ontgrendelen met Windows Hello (vingerafdruk, gezicht of pincode)",
                                     "Unlock with Windows Hello (fingerprint, face or PIN)"))
        self.use_hello.setChecked(hello_available)
        self.use_hello.setEnabled(hello_available)
        layout.addWidget(self.use_hello)
        layout.addWidget(label(
            T("Om de paar dagen vraagt NVict Pass toch je hoofdwachtwoord, zodat je het niet vergeet.",
              "Every few days NVict Pass still asks for your master password, so you do not forget it.")
            if hello_available else
            T("Windows Hello is op deze pc niet ingesteld. Dit kan later nog via Instellingen van Windows.",
              "Windows Hello is not set up on this PC. You can do that later in Windows Settings."), "muted"))
        self.error = label("", "error")
        layout.addWidget(self.error)
        layout.addStretch(1)

    def initializePage(self):
        if not self.keyfile_path.text():
            wizard = self.wizard()
            stem = wizard.location.target().stem if wizard.location.target() else "NVict Pass"
            self.keyfile_path.setText(str(cloud.documents_folder() / "Sleutelbestanden" / f"{stem}.keyx"))

    def _toggle_keyfile(self, on: bool):
        self.keyfile_path.setEnabled(on)
        self.browse.setEnabled(on)

    def _browse(self):
        target, _ = QFileDialog.getSaveFileName(
            self, T("Sleutelbestand opslaan", "Save key file"), self.keyfile_path.text(),
            T("Sleutelbestand (*.keyx)", "Key file (*.keyx)"))
        if target:
            self.keyfile_path.setText(target)

    def validatePage(self) -> bool:
        if not self.use_keyfile.isChecked():
            return True
        target = Path(self.keyfile_path.text())
        db_target = self.wizard().location.target()
        if db_target and target.parent.resolve() == db_target.parent.resolve():
            self.error.setText(T("Zet het sleutelbestand niet in dezelfde map als de database.",
                                 "Do not put the key file in the same folder as the database."))
            return False
        if target.exists():
            self.error.setText(T("Daar staat al een bestand met die naam. Kies een andere plek.",
                                 "A file with that name already exists there. Choose another location."))
            return False
        return True


class _SheetPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle(T("Noodblad", "Emergency sheet"))
        self.setSubTitle(T("De laatste stap, en de belangrijkste.", "The last step, and the most important one."))
        layout = QVBoxLayout(self)
        layout.addWidget(label(T(
            "Print het noodblad, schrijf er met de hand je hoofdwachtwoord op en berg het veilig op. "
            "Ben je je wachtwoord ooit kwijt, dan is dit blad de enige manier om weer bij je gegevens te komen.",
            "Print the emergency sheet, write your master password on it by hand and keep it safe. "
            "If you ever forget your password, this sheet is the only way to get back to your data.")))
        self.print_button = primary(QPushButton(T("Noodblad afdrukken…", "Print emergency sheet…")))
        self.print_button.clicked.connect(self._print)
        layout.addWidget(self.print_button)
        self.printed_note = label("", "muted")
        layout.addWidget(self.printed_note)
        layout.addSpacing(8)
        self.confirm = QCheckBox(T(
            "Ik heb het noodblad afgedrukt, mijn hoofdwachtwoord erop geschreven en het veilig opgeborgen.",
            "I have printed the emergency sheet, written my master password on it and stored it safely."))
        self.confirm.toggled.connect(self.completeChanged)
        layout.addWidget(self.confirm)
        layout.addStretch(1)

    def _print(self):
        wizard = self.wizard()
        target = wizard.location.target()
        keyfile_path = wizard.keyfile_target()
        ok = print_sheet(self, wizard.location.name.text().strip(), str(target), keyfile_path, wizard.key)
        if ok:
            self.printed_note.setText(T("Afgedrukt.", "Printed."))

    def isComplete(self) -> bool:
        return self.confirm.isChecked()


class NewDatabaseWizard(QWizard):
    """Na accept(): result() met alle keuzes; de database zelf maakt het hoofdvenster aan."""

    def __init__(self, parent, hello_available: bool):
        super().__init__(parent)
        self.setWindowTitle(T("Nieuwe database", "New database"))
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setMinimumSize(680, 600)
        self.setButtonText(QWizard.WizardButton.NextButton, T("Volgende", "Next"))
        self.setButtonText(QWizard.WizardButton.BackButton, T("Vorige", "Back"))
        self.setButtonText(QWizard.WizardButton.FinishButton, T("Database maken", "Create database"))
        self.setButtonText(QWizard.WizardButton.CancelButton, T("Annuleren", "Cancel"))
        self.location = _LocationPage()
        self.password = _PasswordPage()
        self.security = _SecurityPage(hello_available)
        self.sheet = _SheetPage()
        for page in (self.location, self.password, self.security, self.sheet):
            self.addPage(page)
        # De sleutel ligt al vast vóór het noodblad, zodat de herstelcode erop kan
        self.key: bytes | None = None
        self.currentIdChanged.connect(self._page_changed)

    def _page_changed(self, _id):
        if self.currentPage() is self.sheet:
            if self.security.use_keyfile.isChecked():
                if self.key is None:
                    self.key = keyfilemod.generate_key()
            else:
                self.key = None

    def keyfile_target(self) -> str | None:
        return self.security.keyfile_path.text() if self.security.use_keyfile.isChecked() else None

    def result_values(self) -> dict:
        return {
            "path": self.location.target(),
            "name": self.location.name.text().strip(),
            "password": self.password.password.text(),
            "keyfile_path": self.keyfile_target(),
            "key": self.key,
            "use_hello": self.security.use_hello.isChecked() and self.security.use_hello.isEnabled(),
        }
