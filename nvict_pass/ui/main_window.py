# -*- coding: utf-8 -*-
"""Hoofdvenster: schakelt tussen start, ontgrendelen en de kluis, en regelt beveiliging
(automatisch vergrendelen, klembord wissen, vergrendelen bij Windows-vergrendeling)."""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

import re
import shutil

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, QUrl
from PySide6.QtGui import QCursor, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QInputDialog, QMainWindow, QMenu, QMessageBox, QStackedWidget, QSystemTrayIcon, QWidget,
)

from ..core import hello
from ..core import keyfile as keyfilemod
from ..core.paths import local_dir
from ..core.settings import Settings
from ..core.vault import MasterKeyChangedElsewhere, NotADatabaseError, Vault, VaultError, WrongKeyError, composite_key
from . import dialogs, look, theme, updates, winutil
from .emergency import key_for_sheet, print_sheet
from .i18n import T
from .pages import StartPage, UnlockPage, VaultPage
from .resources import resource_path
from .widgets import ClipboardGuard, run_task
from .wizard import NewDatabaseWizard
from ..browser import register as browser_register
from ..browser.server import BrowserBridge

_ACTIVITY_EVENTS = {
    QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.Wheel,
}
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK = 0x7
WM_POWERBROADCAST = 0x0218
PBT_APMSUSPEND = 0x4


def _temp_attachments_dir() -> Path:
    return local_dir() / "Bijlagen (tijdelijk)"


def _clear_temp_attachments() -> None:
    shutil.rmtree(_temp_attachments_dir(), ignore_errors=True)


def _safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "bijlage"


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, initial_path: str | None = None):
        super().__init__()
        self.settings = settings
        self.vault: Vault | None = None
        look.set_look(settings, self._custom_icon)
        _clear_temp_attachments()  # resten van een afgebroken sessie
        self.current_path: str | None = None
        self.hello_available = False
        self._busy = False
        self._queue: list = []
        self._lock_pending = False
        self._close_pending = False
        self._session_registered = False
        self._hello_auto_tried: set[str] = set()
        self._to_background_after_unlock = False

        self.setWindowTitle("NVict Pass")
        icon_path = resource_path("favicon.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumSize(720, 520)
        self._window_timer = QTimer(self)   # grootte pas bewaren als het slepen klaar is
        self._window_timer.setSingleShot(True)
        self._window_timer.setInterval(600)
        self._window_timer.timeout.connect(self._save_window)
        self._restore_window()

        self.clipboard = ClipboardGuard(lambda: self.settings.clipboard_seconds, self)
        self.clipboard.cleared.connect(lambda: self.statusBar().showMessage(T("Klembord gewist.", "Clipboard cleared."), 3000))

        self.stack = QStackedWidget()
        self.start_page = StartPage()
        self.unlock_page = UnlockPage()
        self.vault_page = VaultPage()
        self.vault_page.set_detail_position(settings.detail_position)
        for page in (self.start_page, self.unlock_page, self.vault_page):
            self.stack.addWidget(page)
        self.setCentralWidget(self.stack)
        self.statusBar()

        sp = self.start_page
        sp.newRequested.connect(self.new_database)
        sp.openRequested.connect(self.open_database)
        sp.recentChosen.connect(self.show_unlock)
        sp.recentForget.connect(self._forget_recent)
        sp.recentFavorite.connect(self._set_favorite)

        up = self.unlock_page
        up.unlockRequested.connect(self._unlock_with_password)
        up.helloRequested.connect(self._unlock_with_hello)
        up.chooseKeyfile.connect(self._choose_keyfile)
        up.restoreKeyfile.connect(self._restore_keyfile)
        up.backRequested.connect(self.show_start)

        vp = self.vault_page
        vp.addRequested.connect(self.add_entry)
        vp.editRequested.connect(self.edit_entry)
        vp.deleteRequested.connect(self.delete_entry)
        vp.copyField.connect(self._copy)
        vp.openUrl.connect(self._open_url)
        vp.groupAction.connect(self._group_action)
        vp.attachmentAction.connect(self._attachment_action)
        vp.switchRequested.connect(self._switch)
        vp.lockRequested.connect(self.lock)
        vp.generatorRequested.connect(lambda: dialogs.GeneratorDialog(self, clipboard=self.clipboard).exec())
        vp.menuAction.connect(self._menu)
        self._setup_tray()
        vp.favoriteRequested.connect(self._pin_entry)
        vp.historyRequested.connect(self._history)
        vp.passkeyRemoveRequested.connect(self._remove_passkey)
        vp.sortChanged.connect(self._sort_changed)

        self.autolock_timer = QTimer(self)
        self.autolock_timer.setSingleShot(True)
        self.autolock_timer.timeout.connect(self.lock)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(20_000)
        self.refresh_timer.timeout.connect(self._refresh)
        QApplication.instance().installEventFilter(self)

        run_task(hello.is_available, on_done=self._hello_checked, on_error=lambda _e: self._hello_checked(False))

        self.browser = BrowserBridge(self)
        if settings.browser_integration:
            self._start_browser_integration(quiet=True)

        first = initial_path
        if not first and settings.recent and Path(settings.recent[0].path).exists():
            first = settings.recent[0].path
        if first:
            self.show_unlock(first)
        else:
            self.show_start()
        if settings.check_updates:
            QTimer.singleShot(4000, lambda: updates.check(self, silent=True, before_install=self._prepare_exit))

    # ------------------------------------------------------------------ navigatie

    def show_start(self):
        self.current_path = None
        self.start_page.set_recent(self.settings.recent)
        self.stack.setCurrentWidget(self.start_page)
        self.setWindowTitle("NVict Pass")

    def show_unlock(self, path: str):
        if not Path(path).exists():
            QMessageBox.warning(self, "NVict Pass", T(
                f"Het bestand is niet gevonden:\n{path}\n\nStaat het in een cloudmap die nog niet is bijgewerkt?",
                f"The file was not found:\n{path}\n\nIs it in a cloud folder that has not synced yet?"))
            self.show_start()
            return
        self.current_path = path
        recent = self.settings.find_recent(path)
        hello_state = hello.status(path, self.settings.hello_days) if self.hello_available else "none"
        if hello_state == "expired":
            hello.forget(path)
        self.unlock_page.prepare(
            path, recent.keyfile if recent else "", hello_state, self.hello_available,
            recent.use_hello if recent else self.hello_available, self.settings.hello_days)
        self.stack.setCurrentWidget(self.unlock_page)
        self.setWindowTitle(f"NVict Pass — {Path(path).stem}")
        if hello_state == "valid" and path not in self._hello_auto_tried and self.isActiveWindow():
            self._hello_auto_tried.add(path)
            QTimer.singleShot(300, self._unlock_with_hello)

    def _show_vault(self, select: str | None = None, group: str | None = None):
        self.vault_page.set_data(self.vault.name, self.current_path or "", self.settings.recent,
                                 self.vault.groups(), self.vault.entries(), select, group, len(self.vault.trash()),
                                 tags=self.vault.tags(), used=self.settings.used_at, sort=self.settings.sort)
        self.stack.setCurrentWidget(self.vault_page)
        self.setWindowTitle(f"NVict Pass — {self.vault.name}")
        self.vault_page.search.setFocus()

    def _hello_checked(self, available):
        self.hello_available = bool(available)
        if self.stack.currentWidget() is self.unlock_page and self.current_path:
            self.show_unlock(self.current_path)

    # ------------------------------------------------------------------ taken

    def _run(self, fn, *args, on_done=None, on_error=None, busy_text: str = ""):
        """Achtergrondtaak die nooit tegelijk met een andere taak op de kluis draait."""
        if self._busy:
            # Na de lopende taak uitvoeren (bv. opslaan terwijl er net wordt bijgewerkt)
            self._queue.append((fn, args, on_done, on_error, busy_text))
            return
        self._busy = True
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.BusyCursor))
        if busy_text:
            self.statusBar().showMessage(busy_text)

        def release():
            self._busy = False
            QApplication.restoreOverrideCursor()

        def pending():
            if self._queue and not self._busy:
                q_fn, q_args, q_done, q_error, q_text = self._queue.pop(0)
                self._run(q_fn, *q_args, on_done=q_done, on_error=q_error, busy_text=q_text)
                return
            if self._lock_pending and not self._busy:
                self._lock_pending = False
                self.lock()
            if self._close_pending and not self._busy:
                self.close()

        def done(value):
            release()
            if on_done:
                on_done(value)
            pending()

        def failed(exc):
            release()
            if on_error:
                on_error(exc)
            else:
                self._show_error(exc)
            pending()

        run_task(fn, *args, on_done=done, on_error=failed)

    def _show_error(self, exc: Exception):
        if isinstance(exc, MasterKeyChangedElsewhere):
            QMessageBox.warning(self, "NVict Pass", str(exc))
            self.lock()
            return
        QMessageBox.critical(self, "NVict Pass", str(exc) if isinstance(exc, VaultError) else T(
            f"Er ging iets mis: {exc}", f"Something went wrong: {exc}"))
        if self.vault and not self.vault.locked:
            self._show_vault()

    # ------------------------------------------------------------------ ontgrendelen

    def _unlock_with_password(self, password: str, keyfile_path: str, enroll_hello: bool):
        if not password and not keyfile_path:
            self.unlock_page.show_error(T("Vul je hoofdwachtwoord in.", "Enter your master password."))
            return
        keyfile_bytes = None
        if keyfile_path:
            try:
                keyfile_bytes = Path(keyfile_path).read_bytes()
            except OSError:
                self.unlock_page.show_error(T("Het sleutelbestand is niet te lezen. Kies het opnieuw of herstel het met je noodblad.",
                                              "The key file cannot be read. Choose it again or restore it with your emergency sheet."))
                return
        path = self.current_path
        composite = composite_key(password, keyfile_bytes)
        recent = self.settings.find_recent(path)
        wants_hello = self.hello_available and (enroll_hello or bool(recent and recent.use_hello))
        self.unlock_page.set_busy(True)

        def done(vault):
            self._unlocked(vault, keyfile_path, wants_hello, enroll=wants_hello)

        self._run(Vault.open, path, composite, on_done=done, on_error=self._unlock_failed)

    def _unlock_with_hello(self):
        path = self.current_path
        if not path or self._busy:
            return
        self.unlock_page.set_busy(True, T("Bevestig met Windows Hello…", "Confirm with Windows Hello…"))
        recent = self.settings.find_recent(path)

        def job():
            return Vault.open(path, hello.unlock(path))

        def done(vault):
            self._unlocked(vault, recent.keyfile if recent else "", True, enroll=False)

        def failed(exc):
            if isinstance(exc, hello.HelloCanceled):
                self.unlock_page.set_busy(False)
                self.unlock_page.message.setText("")
            elif isinstance(exc, WrongKeyError):
                hello.forget(path)
                self.show_unlock(path)
                self.unlock_page.show_error(T(
                    "Het hoofdwachtwoord is gewijzigd (misschien op een ander apparaat). Ontgrendel met het nieuwe hoofdwachtwoord.",
                    "The master password has changed (perhaps on another device). Unlock with the new master password."))
            else:
                self.show_unlock(path)
                self.unlock_page.show_error(str(exc))

        self._run(job, on_done=done, on_error=failed)

    def _unlock_failed(self, exc):
        if isinstance(exc, (WrongKeyError, NotADatabaseError, VaultError)):
            self.unlock_page.show_error(str(exc))
        else:
            self.unlock_page.show_error(T(f"Openen is niet gelukt: {exc}", f"Opening failed: {exc}"))

    def _unlocked(self, vault: Vault, keyfile_path: str, use_hello: bool, enroll: bool):
        self.vault = vault
        vault.auto_backup_dir = Path(self.settings.auto_backup_dir) if self.settings.auto_backup_dir else None
        self.current_path = str(vault.path)
        self.settings.remember(self.current_path, keyfile=keyfile_path or "", use_hello=use_hello)
        self._show_vault()
        self._restart_autolock()
        self.refresh_timer.start()
        to_background, self._to_background_after_unlock = self._to_background_after_unlock, False
        if enroll:
            self._enroll_hello()
        elif to_background:
            self._go_to_background()

    def _enroll_hello(self):
        if not self.vault:
            return
        path, composite = self.current_path, self.vault.composite()
        self._run(hello.enroll, path, composite,
                  on_done=lambda _: self.statusBar().showMessage(
                      T("Windows Hello is ingesteld voor deze database.", "Windows Hello is set up for this database."), 6000),
                  on_error=lambda exc: self.statusBar().showMessage(
                      T(f"Windows Hello is niet ingesteld: {exc}", f"Windows Hello was not set up: {exc}"), 8000),
                  busy_text=T("Bevestig met Windows Hello…", "Confirm with Windows Hello…"))

    def _choose_keyfile(self):
        path, _ = QFileDialog.getOpenFileName(self, T("Sleutelbestand kiezen", "Choose key file"), "",
                                              T("Sleutelbestanden (*.keyx *.key);;Alle bestanden (*)",
                                                "Key files (*.keyx *.key);;All files (*)"))
        if path:
            self.unlock_page.keyfile.setText(path)

    def _restore_keyfile(self):
        stem = Path(self.current_path).stem if self.current_path else "NVict Pass"
        dialog = dialogs.RestoreKeyDialog(self, db_stem=stem)
        if dialog.exec() and dialog.saved_path:
            self.unlock_page.keyfile.setText(dialog.saved_path)
            self.statusBar().showMessage(T("Sleutelbestand hersteld.", "Key file restored."), 5000)

    # ------------------------------------------------------------------ vergrendelen

    def lock(self):
        if self._busy:
            self._lock_pending = True
            return
        self.autolock_timer.stop()
        self.refresh_timer.stop()
        self.clipboard.clear()
        _clear_temp_attachments()
        if self.vault:
            self.vault.lock()
            self.vault = None
        look.set_look(self.settings, self._custom_icon)   # pictogrammen van deze database uit het geheugen
        winutil.keep_display_on(False)
        self.vault_page.clear()
        if self.current_path and Path(self.current_path).exists():
            self._hello_auto_tried.add(self.current_path)  # na vergrendelen niet meteen weer Hello tonen
            self.show_unlock(self.current_path)
        else:
            self.show_start()

    def _restart_autolock(self):
        minutes = int(self.settings.autolock_minutes)
        if self.vault and minutes > 0:
            self.autolock_timer.start(minutes * 60_000)

    def eventFilter(self, obj, event):
        if self.vault and event.type() in _ACTIVITY_EVENTS:
            self._restart_autolock()
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            # elk venster en elke dialoog: niet in schermafbeeldingen of opnames (tenzij toegestaan)
            winutil.set_capture_hidden(obj, not self.settings.allow_screenshots)
        return False

    # ------------------------------------------------------------------ grootte van het venster

    def _restore_window(self) -> None:
        """Het venster zo groot (en op de plek) als de vorige keer; past het niet meer op een scherm, dan standaard."""
        saved = self.settings.window if isinstance(self.settings.window, dict) else {}
        try:
            width, height = int(saved.get("w", 920)), int(saved.get("h", 640))
            place = QPoint(int(saved["x"]), int(saved["y"])) if "x" in saved and "y" in saved else None
        except (TypeError, ValueError):
            width, height, place = 920, 640, None
        screens = [s.availableGeometry() for s in QApplication.screens()]
        if place is not None:
            # de titelbalk moet op een aangesloten scherm staan, anders is het venster niet te pakken
            screen = next((s for s in screens if s.contains(place + QPoint(60, 10))), None)
            if screen is None:
                place = None
        if place is None:
            screen = screens[0] if screens else None
        if screen is not None:
            width, height = min(width, screen.width()), min(height, screen.height())
        self.resize(max(720, width), max(520, height))
        if place is not None:
            self.move(place)
        if saved.get("max") is True:
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def _save_window(self) -> None:
        self._window_timer.stop()
        if not self.isVisible() or self.isMinimized() or self.isFullScreen():
            return
        saved = dict(self.settings.window) if isinstance(self.settings.window, dict) else {}
        if self.isMaximized():
            new = {**saved, "max": True}     # de grootte van vóór het maximaliseren blijft staan
        else:
            new = {"w": self.width(), "h": self.height(), "x": self.x(), "y": self.y(), "max": False}
        if new != saved:
            self.settings.window = new
            self.settings.save()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._window_timer.start()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._window_timer.start()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange:
            self._window_timer.start()
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            if self.settings.lock_on_minimize and self.vault:
                self.lock()
        elif event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            if self.vault:
                self._refresh()
            elif (self.stack.currentWidget() is self.unlock_page and self.current_path
                  and self.current_path not in self._hello_auto_tried and self.unlock_page.hello_button.isVisible()):
                self._hello_auto_tried.add(self.current_path)
                QTimer.singleShot(200, self._unlock_with_hello)
        super().changeEvent(event)

    def start_from_windows(self) -> None:
        """Gestart door Windows bij het aanmelden: om ontgrendelen vragen en daarna naar de achtergrond, of (als dat
        uit staat of er nog geen database is) meteen vergrendeld naar de achtergrond."""
        wants_unlock = (self.settings.unlock_on_autostart and self.stack.currentWidget() is self.unlock_page
                        and bool(self.current_path))
        if not wants_unlock:
            if not self.stays_in_tray():
                self.showMinimized()
            return
        self._to_background_after_unlock = True
        self.bring_to_front()
        QApplication.alert(self)
        QTimer.singleShot(900, self._autostart_hello)

    def _autostart_hello(self) -> None:
        """Windows Hello meteen tonen, ook als het venster bij het aanmelden niet het actieve venster werd."""
        if (not self.vault and self.isVisible() and self.stack.currentWidget() is self.unlock_page and self.current_path
                and self.current_path not in self._hello_auto_tried and self.unlock_page.hello_button.isVisible()):
            self._hello_auto_tried.add(self.current_path)
            self._unlock_with_hello()

    def _go_to_background(self) -> None:
        """Na het ontgrendelen bij het starten met Windows: het venster weg, de kluis blijft open voor de browser."""
        if self.stays_in_tray():
            self.hide()
            if not self._tray_told:
                self._tray_told = True
                self.tray.showMessage("NVict Pass", T(
                    "Ontgrendeld. NVict Pass staat in het systeemvak en vult in uw browser in.",
                    "Unlocked. NVict Pass is in the system tray and fills in your browser."),
                    QSystemTrayIcon.MessageIcon.Information, 4000)
        elif not self.settings.lock_on_minimize:
            self.showMinimized()

    def hideEvent(self, event):
        # venster gesloten of geminimaliseerd zonder te ontgrendelen: een latere ontgrendeling houdt het venster in beeld
        if not self.vault:
            self._to_background_after_unlock = False
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "win32" and not self._session_registered:
            try:
                ctypes.windll.wtsapi32.WTSRegisterSessionNotification(int(self.winId()), 0)
                self._session_registered = True
            except Exception:
                pass

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and self.vault:
            try:
                from ctypes import wintypes
                msg = wintypes.MSG.from_address(int(message))
                if (msg.message == WM_WTSSESSION_CHANGE and msg.wParam == WTS_SESSION_LOCK) or (
                        msg.message == WM_POWERBROADCAST and msg.wParam == PBT_APMSUSPEND):
                    QTimer.singleShot(0, self.lock)
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    # ------------------------------------------------------------------ systeemvak en afsluiten

    def _setup_tray(self) -> None:
        """Pictogram in het systeemvak: het venster terughalen, vergrendelen of echt afsluiten."""
        self._quitting = False
        self._tray_told = False
        self.tray = None
        QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self.quit)
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("NVict Pass")
        menu = QMenu()
        menu.addAction(T("NVict Pass openen", "Open NVict Pass")).triggered.connect(self.bring_to_front)
        menu.addAction(T("Vergrendelen", "Lock")).triggered.connect(self.lock)
        menu.addSeparator()
        menu.addAction(T("Afsluiten", "Quit")).triggered.connect(self.quit)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_clicked)
        self.tray.setVisible(self.settings.close_to_tray)

    def _tray_clicked(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.bring_to_front()

    def stays_in_tray(self) -> bool:
        """Blijft het programma actief als het venster dichtgaat?"""
        return bool(self.settings.close_to_tray and self.tray is not None)

    def quit(self) -> None:
        """Echt afsluiten (lint, systeemvak, Ctrl+Q, Windows sluit af)."""
        self._quitting = True
        self.close()

    def _prepare_exit(self):
        self._quitting = True
        self.clipboard.clear()
        if self.vault and not self._busy:
            self.vault.lock()

    def closeEvent(self, event):
        self._save_window()
        if self._busy:
            self._close_pending = True
            self.statusBar().showMessage(T("Bezig met opslaan… NVict Pass sluit zo.", "Saving… NVict Pass will close shortly."))
            event.ignore()
            return
        if self.stays_in_tray() and not self._quitting:
            # Het kruisje sluit alleen het venster; NVict Pass blijft actief voor de browser
            event.ignore()
            self.hide()
            if self.settings.lock_on_minimize and self.vault:
                self.lock()
            if not self._tray_told:
                self._tray_told = True
                self.tray.showMessage("NVict Pass", T(
                    "NVict Pass blijft actief in het systeemvak. Afsluiten kan via het pictogram daar of de knop Afsluiten.",
                    "NVict Pass stays active in the system tray. Quit via the icon there or the Quit button."),
                    QSystemTrayIcon.MessageIcon.Information, 5000)
            return
        self.clipboard.clear()
        _clear_temp_attachments()
        if self.vault:
            self.vault.lock()
            self.vault = None
        if self.tray is not None:
            self.tray.hide()
        if self._session_registered:
            try:
                ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(int(self.winId()))
            except Exception:
                pass
        event.accept()
        QApplication.quit()

    # ------------------------------------------------------------------ synchroniseren

    def _refresh(self):
        if not self.vault or self._busy:
            return
        vault = self.vault
        try:
            if not vault.has_changed_on_disk():
                return
        except OSError:
            return  # cloudmap of netwerk even niet bereikbaar

        def done(result):
            if result is not None and self.vault is vault:
                self._show_vault()
                if result.changed:
                    self.statusBar().showMessage(T("Wijzigingen van een ander apparaat zijn opgehaald.",
                                                   "Changes from another device were loaded."), 6000)

        def failed(exc):
            if isinstance(exc, MasterKeyChangedElsewhere):
                self._show_error(exc)
            else:
                self.statusBar().showMessage(T(f"Bijwerken niet gelukt: {exc}", f"Update failed: {exc}"), 6000)

        self._run(vault.refresh, on_done=done, on_error=failed)

    def _saved_message(self, outcome=None):
        if self.vault is not None and self.vault.auto_backup_error:
            self.statusBar().showMessage(T(f"Opgeslagen, maar de automatische back-up is niet gelukt: {self.vault.auto_backup_error}",
                                           f"Saved, but the automatic backup failed: {self.vault.auto_backup_error}"), 10000)
            return
        if outcome is not None and getattr(outcome, "merged", False):
            self.statusBar().showMessage(T("Opgeslagen. Wijzigingen van een ander apparaat zijn samengevoegd.",
                                           "Saved. Changes from another device were merged."), 6000)
        else:
            self.statusBar().showMessage(T("Opgeslagen.", "Saved."), 3000)

    # ------------------------------------------------------------------ items

    def add_entry(self):
        if not self.vault:
            return
        dialog = dialogs.EntryDialog(self, clipboard=self.clipboard, groups=self.vault.groups(),
                                     group=self.vault_page.current_group(), tags=self.vault.tags())
        if not dialog.exec():
            return
        v = dialog.values()

        def done(uid):
            self._show_vault(uid, v["group"])
            self._saved_message()

        self._run(self.vault.add, v["title"], v["username"], v["password"], v["url"], v["notes"], v["fields"], v["group"],
                  v["icon"] or 0, v["tags"], v["expires"], on_done=done, busy_text=T("Opslaan…", "Saving…"))

    def edit_entry(self, uid: str):
        if not self.vault or self._busy or not uid:
            return
        try:
            entry = self.vault.get(uid)
        except VaultError as exc:
            self._show_error(exc)
            return
        dialog = dialogs.EntryDialog(self, entry, clipboard=self.clipboard, groups=self.vault.groups(), tags=self.vault.tags())
        if not dialog.exec():
            return
        v = dialog.values()

        def done(_):
            self._show_vault(uid)
            self._saved_message()

        self._run(self.vault.update, uid, v["title"], v["username"], v["password"], v["url"], v["notes"], v["fields"],
                  v["group"], v["icon"], v["tags"], v["expires"], on_done=done, busy_text=T("Opslaan…", "Saving…"))

    def delete_entry(self, uid: str):
        if not self.vault or self._busy or not uid:
            return
        entry = self.vault.get(uid)
        answer = QMessageBox.question(
            self, T("Verwijderen", "Delete"),
            T(f"'{entry.title}' naar de prullenbak verplaatsen? Terugzetten kan via Menu › Prullenbak.",
              f"Move '{entry.title}' to the recycle bin? You can restore it via Menu › Recycle bin."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._run(self.vault.delete, uid, on_done=lambda _: (self._show_vault(), self._saved_message()),
                  busy_text=T("Opslaan…", "Saving…"))

    def _copy(self, uid: str, field: str):
        if not self.vault or not uid:
            return
        entry = self.vault.get(uid)
        names = {"username": T("Gebruikersnaam", "Username"), "password": T("Wachtwoord", "Password"),
                 "url": T("Website", "Website"), "notes": T("Notities", "Notes")}
        if field in names:
            value = {"username": entry.username, "password": entry.password, "url": entry.url, "notes": entry.notes}[field]
            what, secret = names[field], field == "password"
        else:
            custom = next((f for f in entry.fields if f.name == field), None)
            value, what, secret = (custom.value, custom.name, custom.protected) if custom else ("", field, False)
        if not value:
            self.statusBar().showMessage(T("Dit veld is leeg.", "This field is empty."), 3000)
            return
        seconds = self.clipboard.copy(value, secret=secret)
        self.settings.mark_used(uid)
        if seconds and secret:
            self.statusBar().showMessage(T(f"{what} gekopieerd. Het klembord wordt over {seconds} seconden gewist.",
                                           f"{what} copied. The clipboard will be cleared in {seconds} seconds."), seconds * 1000)
        else:
            self.statusBar().showMessage(T(f"{what} gekopieerd.", f"{what} copied."), 3000)

    # ------------------------------------------------------------------ groepen

    def _group_action(self, action: str, uid: str):
        if not self.vault or self._busy:
            return
        groups = self.vault.groups()
        group = next((g for g in groups if g.uuid == uid), None)
        if action.startswith("color:"):
            self._run(self.vault.set_group_color, uid, action[len("color:"):],
                      on_done=lambda _: (self._show_vault(), self._saved_message()), busy_text=T("Opslaan…", "Saving…"))
        elif action == "new":
            parent_name = group.name if group and group.parent else T("Alles", "All")
            name, ok = QInputDialog.getText(self, T("Nieuwe groep", "New group"),
                                            T(f"Naam van de nieuwe groep in '{parent_name}':", f"Name of the new group in '{parent_name}':"))
            if ok and name.strip():
                self._run(self.vault.add_group, uid or None, name.strip(),
                          on_done=lambda new_uid: (self._show_vault(group=new_uid), self._saved_message()),
                          busy_text=T("Opslaan…", "Saving…"))
        elif action == "rename" and group:
            name, ok = QInputDialog.getText(self, T("Naam wijzigen", "Rename"), T("Nieuwe naam:", "New name:"), text=group.name)
            if ok and name.strip() and name.strip() != group.name:
                self._run(self.vault.rename_group, uid, name.strip(),
                          on_done=lambda _: (self._show_vault(), self._saved_message()), busy_text=T("Opslaan…", "Saving…"))
        elif action == "move" and group:
            dialog = dialogs.GroupPickDialog(self, T(f"'{group.name}' verplaatsen naar", f"Move '{group.name}' to"), groups, exclude=uid)
            if dialog.exec() and dialog.chosen():
                self._run(self.vault.move_group, uid, dialog.chosen(),
                          on_done=lambda _: (self._show_vault(group=uid), self._saved_message()), busy_text=T("Opslaan…", "Saving…"))
        elif action == "delete" and group:
            answer = QMessageBox.question(
                self, T("Groep verwijderen", "Delete group"),
                T(f"Groep '{group.name}' met alles erin naar de prullenbak verplaatsen? Terugzetten kan via Menu › Prullenbak.",
                  f"Move group '{group.name}' with everything in it to the recycle bin? You can restore it via Menu › Recycle bin."))
            if answer != QMessageBox.StandardButton.Yes:
                return

            def done(_ok):
                self._show_vault(group=group.parent)
                self._saved_message()

            self._run(self.vault.delete_group, uid, on_done=done, busy_text=T("Opslaan…", "Saving…"))

    # ------------------------------------------------------------------ prullenbak

    def _trash(self):
        if not self.vault:
            return
        vault = self.vault

        def action(fn, *args):
            def run(refresh):
                def done(_):
                    self._show_vault(self.vault_page.selected_uuid())
                    self._saved_message()
                    refresh(vault.trash())
                self._run(fn, *args, on_done=done, busy_text=T("Opslaan…", "Saving…"))
            return run

        dialogs.TrashDialog(
            self, vault.trash(),
            on_restore=lambda uid, refresh: action(vault.restore, uid)(refresh),
            on_purge=lambda uid, refresh: action(vault.purge, uid)(refresh),
            on_empty=lambda refresh: action(vault.empty_trash)(refresh),
        ).exec()

    # ------------------------------------------------------------------ bijlagen

    def _attachment_action(self, action: str, uid: str, attachment_id: int):
        if not self.vault or self._busy or not uid:
            return
        if action == "add":
            path, _ = QFileDialog.getOpenFileName(self, T("Bijlage toevoegen", "Add attachment"))
            if not path:
                return
            try:
                data = Path(path).read_bytes()
            except OSError as exc:
                QMessageBox.critical(self, "NVict Pass", str(exc))
                return
            if len(data) > 20 * 1024 * 1024:
                QMessageBox.warning(self, "NVict Pass", T(
                    "Dit bestand is groter dan 20 MB. Grote bijlagen maken de database traag om te synchroniseren.",
                    "This file is larger than 20 MB. Large attachments make the database slow to sync."))
                return
            self._run(self.vault.add_attachment, uid, Path(path).name, data,
                      on_done=lambda _: (self._show_vault(uid), self._saved_message()), busy_text=T("Opslaan…", "Saving…"))
            return
        try:
            name, data = self.vault.attachment(uid, attachment_id)
        except VaultError as exc:
            self._show_error(exc)
            return
        if action == "open":
            folder = _temp_attachments_dir() / uid
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / _safe_filename(name)
            try:
                target.write_bytes(data)
            except OSError as exc:
                QMessageBox.critical(self, "NVict Pass", str(exc))
                return
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
            self.statusBar().showMessage(T("De tijdelijke kopie wordt gewist bij het vergrendelen.",
                                           "The temporary copy is deleted when locking."), 6000)
        elif action == "save":
            path, _ = QFileDialog.getSaveFileName(self, T("Bijlage opslaan", "Save attachment"), name)
            if path:
                try:
                    Path(path).write_bytes(data)
                    self.statusBar().showMessage(T("Bijlage opgeslagen.", "Attachment saved."), 4000)
                except OSError as exc:
                    QMessageBox.critical(self, "NVict Pass", str(exc))
        elif action == "delete":
            answer = QMessageBox.question(self, T("Bijlage verwijderen", "Delete attachment"),
                                          T(f"Bijlage '{name}' verwijderen?", f"Delete attachment '{name}'?"))
            if answer == QMessageBox.StandardButton.Yes:
                self._run(self.vault.delete_attachment, uid, attachment_id,
                          on_done=lambda _: (self._show_vault(uid), self._saved_message()), busy_text=T("Opslaan…", "Saving…"))

    def _open_url(self, uid: str):
        if not self.vault:
            return
        self.settings.mark_used(uid)
        if not dialogs.open_url(self.vault.get(uid).url):
            self.statusBar().showMessage(T("Dit item heeft geen geldig webadres.", "This item has no valid web address."), 4000)

    # ------------------------------------------------------------------ databases

    def new_database(self):
        wizard = NewDatabaseWizard(self, self.hello_available)
        if not wizard.exec():
            return
        v = wizard.result_values()
        keyfile_bytes = None
        if v["keyfile_path"]:
            keyfile_bytes = keyfilemod.keyfile_xml(v["key"])
            try:
                Path(v["keyfile_path"]).parent.mkdir(parents=True, exist_ok=True)
                Path(v["keyfile_path"]).write_bytes(keyfile_bytes)
            except OSError as exc:
                QMessageBox.critical(self, "NVict Pass", T(f"Het sleutelbestand kon niet worden opgeslagen: {exc}",
                                                           f"The key file could not be saved: {exc}"))
                return
        composite = composite_key(v["password"], keyfile_bytes)
        self.current_path = str(v["path"])

        def done(vault):
            self._unlocked(vault, v["keyfile_path"] or "", v["use_hello"], enroll=v["use_hello"])
            self.statusBar().showMessage(T("Je database is klaar. Voeg je eerste wachtwoord toe met ＋ Nieuw.",
                                           "Your database is ready. Add your first password with ＋ New."), 8000)

        self._run(Vault.create, v["path"], composite, v["name"], on_done=done,
                  busy_text=T("Database maken…", "Creating database…"))

    def open_database(self):
        path, _ = QFileDialog.getOpenFileName(self, T("Database openen", "Open database"), "",
                                              T("KeePass-database (*.kdbx);;Alle bestanden (*)",
                                                "KeePass database (*.kdbx);;All files (*)"))
        if path:
            self.show_unlock(path)

    def _forget_recent(self, path: str):
        self.settings.forget(path)
        hello.forget(path)
        self.start_page.set_recent(self.settings.recent)

    def _set_favorite(self, path: str, favorite: bool):
        self.settings.set_favorite(path, favorite)
        self.start_page.set_recent(self.settings.recent)

    def _switch(self, target: str):
        """Naar een andere database: de open database wordt eerst vergrendeld."""
        if self._busy:
            return
        if target == "open":
            path, _ = QFileDialog.getOpenFileName(self, T("Database openen", "Open database"), "",
                                                  T("KeePass-database (*.kdbx);;Alle bestanden (*)",
                                                    "KeePass database (*.kdbx);;All files (*)"))
            if not path:
                return
            target = path
        self._close_vault()
        if target == "new":
            self.show_start()
            self.new_database()
        else:
            self.show_unlock(target)

    def _custom_icon(self, icon_id: str) -> bytes | None:
        return self.vault.custom_icon(icon_id) if self.vault else None

    # ------------------------------------------------------------------ extra's

    def _pin_entry(self, uid: str, favorite: bool):
        if not self.vault or self._busy or not uid:
            return
        self._run(self.vault.set_favorite, uid, favorite, on_done=lambda _: self._show_vault(uid),
                  busy_text=T("Opslaan…", "Saving…"))

    def _remove_passkey(self, uid: str):
        if not self.vault or self._busy or not uid:
            return
        entry = self.vault.get(uid)
        if QMessageBox.question(self, T("Passkey weghalen", "Remove passkey"), T(
                f"De passkey voor {entry.passkey_rp} uit '{entry.title}' halen? Je kunt dan niet meer met deze passkey "
                "inloggen. De rest van het item blijft staan; via Geschiedenis kun je hem terugzetten.",
                f"Remove the passkey for {entry.passkey_rp} from '{entry.title}'? You can then no longer sign in with this "
                "passkey. The rest of the item stays; you can restore it via History.")) != QMessageBox.StandardButton.Yes:
            return
        self._run(self.vault.remove_passkey, uid, on_done=lambda _: (self._show_vault(uid), self._saved_message()),
                  busy_text=T("Opslaan…", "Saving…"))

    def _sort_changed(self, sort: str):
        self.settings.sort = sort
        self.settings.save()

    def _history(self, uid: str):
        if not self.vault or self._busy or not uid:
            return
        entry = self.vault.get(uid)

        def restore(index):
            self._run(self.vault.restore_version, uid, index,
                      on_done=lambda _: (self._show_vault(uid), self._saved_message()), busy_text=T("Opslaan…", "Saving…"))
        dialogs.HistoryDialog(self, entry.title, self.vault.history(uid), restore).exec()

    def _health(self):
        if not self.vault:
            return
        from ..core import health
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.BusyCursor))
        try:
            result = health.check(self.vault.entries())
        finally:
            QApplication.restoreOverrideCursor()
        dialogs.HealthDialog(self, result, lambda uid: self.vault_page.select(uid)).exec()

    def _import(self):
        if not self.vault or self._busy:
            return
        from datetime import date

        from ..core import transfer
        path, _ = QFileDialog.getOpenFileName(self, T("Importeren uit CSV", "Import from CSV"), str(Path.home()),
                                              T("CSV-bestanden (*.csv);;Alle bestanden (*)", "CSV files (*.csv);;All files (*)"))
        if not path:
            return
        try:
            raw = Path(path).read_bytes()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1252")
            parsed = transfer.parse_csv(text)
        except (OSError, transfer.ImportError_) as exc:
            QMessageBox.warning(self, T("Importeren", "Import"), str(exc))
            return
        if not parsed.records:
            QMessageBox.information(self, T("Importeren", "Import"), T("Er staan geen inloggegevens in dit bestand.",
                                                                       "There are no login details in this file."))
            return
        group = T(f"Geïmporteerd uit {parsed.source} {date.today():%d-%m-%Y}", f"Imported from {parsed.source} {date.today():%Y-%m-%d}")
        answer = QMessageBox.question(self, T("Importeren", "Import"), T(
            f"{len(parsed.records)} items gevonden ({parsed.source}).\n\nZe komen in de nieuwe groep '{group}'. "
            "Items die precies zo al bestaan worden overgeslagen.\n\nVerwijder het CSV-bestand daarna: het is niet versleuteld.",
            f"{len(parsed.records)} items found ({parsed.source}).\n\nThey go into the new group '{group}'. "
            "Items that already exist exactly like this are skipped.\n\nDelete the CSV file afterwards: it is not encrypted."))
        if answer != QMessageBox.StandardButton.Yes:
            return

        def done(result):
            added, skipped = result
            self._show_vault()
            QMessageBox.information(self, T("Importeren", "Import"), T(
                f"{added} items toegevoegd, {skipped} overgeslagen (bestonden al).",
                f"{added} items added, {skipped} skipped (already existed)."))
        self._run(self.vault.import_records, parsed.records, group, on_done=done, busy_text=T("Importeren…", "Importing…"))

    def _export(self):
        if not self.vault:
            return
        answer = QMessageBox.warning(
            self, T("Exporteren naar CSV", "Export to CSV"),
            T("Het CSV-bestand bevat al je wachtwoorden zonder versleuteling. Iedereen die het bestand kan openen, kan ze lezen.\n\n"
              "Bewaar het niet in een cloudmap en verwijder het zodra je het niet meer nodig hebt. Doorgaan?",
              "The CSV file contains all your passwords without encryption. Anyone who can open the file can read them.\n\n"
              "Do not keep it in a cloud folder and delete it as soon as you no longer need it. Continue?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, T("Exporteren naar CSV", "Export to CSV"),
                                              str(Path.home() / f"{self.vault.name} export.csv"),
                                              T("CSV-bestanden (*.csv)", "CSV files (*.csv)"))
        if not path:
            return
        try:
            Path(path).write_text(self.vault.export_csv(), encoding="utf-8-sig", newline="")
        except OSError as exc:
            QMessageBox.warning(self, T("Exporteren", "Export"), str(exc))
            return
        self.statusBar().showMessage(T("Geëxporteerd. Verwijder het bestand zodra je het niet meer nodig hebt.",
                                       "Exported. Delete the file as soon as you no longer need it."), 8000)

    def _apply_look(self):
        """Thema, accentkleur, tekstgrootte en lijstweergave meteen toepassen (zonder herstarten)."""
        for window in QApplication.topLevelWidgets():
            if window.isVisible():
                winutil.set_capture_hidden(window, not self.settings.allow_screenshots)
        theme.apply(QApplication.instance(), self.settings.theme, self.settings.accent, self.settings.text_size)
        look.set_look(self.settings, self._custom_icon)
        self.vault_page.refresh_icons()
        self.vault_page.set_detail_position(self.settings.detail_position)
        if self.vault:
            self.vault.auto_backup_dir = Path(self.settings.auto_backup_dir) if self.settings.auto_backup_dir else None
            self._show_vault(self.vault_page.selected_uuid(), self.vault_page.current_group())

    def _close_vault(self):
        self.autolock_timer.stop()
        self.refresh_timer.stop()
        self.clipboard.clear()
        _clear_temp_attachments()
        if self.vault:
            self.vault.lock()
            self.vault = None
        look.set_look(self.settings, self._custom_icon)   # pictogrammen van deze database uit het geheugen
        self.vault_page.clear()

    # ------------------------------------------------------------------ menu

    def _menu(self, key: str):
        if key == "settings":
            if dialogs.SettingsDialog(self, self.settings, self.hello_available).exec():
                self._apply_look()
                if self.tray is not None:
                    self.tray.setVisible(self.settings.close_to_tray)
            self._restart_autolock()
        elif key == "quit":
            self.quit()
        elif key == "about":
            dialogs.AboutDialog(self).exec()
        elif key == "updates":
            updates.check(self, silent=False, before_install=self._prepare_exit)
        elif key == "browser":
            self._browser_settings()
        elif not self.vault:
            return
        elif key == "sheet":
            recent = self.settings.find_recent(self.current_path)
            keyfile_path = recent.keyfile if recent else ""
            print_sheet(self, self.vault.name, self.current_path, keyfile_path or None, key_for_sheet(keyfile_path))
        elif key == "share":
            self._share()
        elif key == "master":
            self._change_master()
        elif key == "hello":
            self._hello_settings()
        elif key == "trash":
            self._trash()
        elif key == "health":
            self._health()
        elif key == "import":
            self._import()
        elif key == "export":
            self._export()
        elif key == "favorite":
            recent = self.settings.find_recent(self.current_path)
            favorite = not (recent and recent.favorite)
            self.settings.set_favorite(self.current_path, favorite)
            self._show_vault(self.vault_page.selected_uuid())
            self.statusBar().showMessage(T("Staat nu als favoriet op het beginscherm.", "Now a favourite on the start screen.")
                                         if favorite else T("Geen favoriet meer.", "No longer a favourite."), 4000)

    def _share(self):
        dialog = dialogs.ShareDialog(self, Path(self.current_path))
        dialog.exec()
        if dialog.moved_to:
            old = self.current_path
            recent = self.settings.find_recent(old)
            self.settings.forget(old)
            hello.forget(old)
            self.vault.path = dialog.moved_to
            self.current_path = str(dialog.moved_to)
            use_hello = bool(recent and recent.use_hello and self.hello_available)
            self.settings.remember(self.current_path, keyfile=recent.keyfile if recent else "", use_hello=use_hello)
            QMessageBox.information(self, "NVict Pass", T(
                f"De database staat nu hier:\n{dialog.moved_to}\n\nOpen dit bestand op je andere apparaten. "
                "Print ook een nieuw noodblad, want de bestandslocatie is veranderd.",
                f"The database is now here:\n{dialog.moved_to}\n\nOpen this file on your other devices. "
                "Also print a new emergency sheet, because the file location has changed."))
            if use_hello:
                self._enroll_hello()

    def _change_master(self):
        recent = self.settings.find_recent(self.current_path)
        current_keyfile = recent.keyfile if recent else ""
        dialog = dialogs.ChangeMasterDialog(self, current_keyfile, Path(self.current_path).stem)
        if not dialog.exec():
            return
        try:
            current_bytes = Path(current_keyfile).read_bytes() if current_keyfile else None
        except OSError:
            current_bytes = None
        if composite_key(dialog.current.text(), current_bytes) != self.vault.composite():
            QMessageBox.warning(self, "NVict Pass", T("Het huidige wachtwoord klopt niet.", "The current password is not correct."))
            return
        if dialog.kf_new.isChecked():
            try:
                Path(dialog.new_keyfile_path).write_bytes(dialog.new_keyfile_bytes)
            except OSError as exc:
                QMessageBox.critical(self, "NVict Pass", str(exc))
                return
        new_composite = composite_key(dialog.new.text(), dialog.new_keyfile_bytes)

        def done(_):
            use_hello = bool(recent and recent.use_hello and self.hello_available)
            hello.forget(self.current_path)
            self.settings.remember(self.current_path, keyfile=dialog.new_keyfile_path, use_hello=use_hello)
            QMessageBox.information(self, "NVict Pass", T(
                "Het hoofdwachtwoord is gewijzigd. Print nu een nieuw noodblad en vernietig het oude.",
                "The master password has been changed. Print a new emergency sheet now and destroy the old one."))
            print_sheet(self, self.vault.name, self.current_path, dialog.new_keyfile_path or None, dialog.new_key)
            if use_hello:
                self._enroll_hello()

        self._run(self.vault.change_master_key, new_composite, on_done=done, busy_text=T("Opslaan…", "Saving…"))

    # ------------------------------------------------------------------ browserkoppeling

    def bring_to_front(self):
        if self.isMinimized():   # terug naar hoe het venster was, ook als dat gemaximaliseerd is
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _prompt_parent(self):
        """Venster waar een vraag van de browser bij hoort. Staat NVict Pass in het systeemvak of geminimaliseerd,
        dan komt de vraag los in beeld: een venster van een verborgen of geminimaliseerd hoofdvenster toont Windows niet."""
        return self if self.isVisible() and not self.isMinimized() else None

    def _ask(self, dialog) -> bool:
        """Een vraag van de browser tonen, altijd bovenop: Windows laat een programma op de achtergrond anders niet
        naar voren komen en dan blijft de vraag onzichtbaar achter de browser staan."""
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        dialog.setWindowIcon(self.windowIcon())
        if not dialog.windowTitle():
            dialog.setWindowTitle("NVict Pass")

        def front():
            dialog.raise_()
            dialog.activateWindow()
            QApplication.alert(dialog)

        QTimer.singleShot(0, front)
        return bool(dialog.exec())

    def ask_browser_association(self, db_name: str) -> str | None:
        """Bevestiging voor een nieuwe browserkoppeling; geeft de naam terug of None."""
        dialog = dialogs.BrowserAssociateDialog(self._prompt_parent(), db_name)
        return dialog.name() if self._ask(dialog) else None

    def ask_browser_access(self, site: str, items: list):
        """De browser vraagt de gegevens van items voor een site. Geeft (toegestane uuids, onthouden) of None."""
        dialog = dialogs.BrowserAccessDialog(self._prompt_parent(), site, items)
        return (dialog.chosen(), dialog.remember()) if self._ask(dialog) else None

    def ask_browser_update(self, title: str, username: str) -> bool:
        """Bevestiging voordat de browser het wachtwoord van een bestaand item vervangt."""
        who = f"{title} ({username})" if username else title
        box = QMessageBox(
            QMessageBox.Icon.Question, T("Wachtwoord bijwerken?", "Update password?"),
            T(f"De browser wil het wachtwoord van '{who}' vervangen. Het oude wachtwoord blijft in de geschiedenis staan.",
              f"The browser wants to replace the password of '{who}'. The old password stays in the history."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self._prompt_parent())
        box.setDefaultButton(QMessageBox.StandardButton.No)
        self._ask(box)
        return box.standardButton(box.clickedButton()) == QMessageBox.StandardButton.Yes

    def ask_passkey_register(self, rp_id: str, username: str, candidates: list) -> str | None:
        """Bevestiging voor een nieuwe passkey. Geeft "" (nieuw item), een item-UUID of None (geannuleerd)."""
        dialog = dialogs.PasskeyRegisterDialog(self._prompt_parent(), rp_id, username, candidates)
        return dialog.choice() if self._ask(dialog) else None

    def ask_passkey_login(self, rp_id: str, found: list):
        """Kiezen en bevestigen met welke passkey er wordt aangemeld; None = geannuleerd."""
        dialog = dialogs.PasskeyLoginDialog(self._prompt_parent(), rp_id, found)
        return dialog.chosen() if self._ask(dialog) else None

    def run_for_browser(self, fn, *args, on_done=None, on_error=None):
        self._run(fn, *args, on_done=on_done, on_error=on_error, busy_text=T("Opslaan…", "Saving…"))

    def after_browser_save(self):
        if self.vault and not self.vault.locked:
            self._show_vault(self.vault_page.selected_uuid())
            self.statusBar().showMessage(T("Opgeslagen vanuit de browser.", "Saved from the browser."), 5000)

    def _start_browser_integration(self, quiet: bool = False) -> bool:
        try:
            browser_register.register()
        except OSError as exc:
            if not quiet:
                QMessageBox.warning(self, "NVict Pass", str(exc))
            return False
        if not self.browser.server.start():
            if not quiet:
                QMessageBox.warning(self, "NVict Pass", T(
                    "De browserkoppeling kon niet starten. Draait NVict Pass al in een ander venster?",
                    "The browser integration could not start. Is NVict Pass already running in another window?"))
            return False
        return True

    def _browser_settings(self):
        dialog = dialogs.BrowserDialog(self, self.settings, browser_register.other_owner(), self.vault)
        if not dialog.exec():
            return
        if dialog.enabled():
            if self._start_browser_integration():
                self.settings.browser_integration = True
                self.statusBar().showMessage(T("Browserkoppeling staat aan.", "Browser integration is on."), 5000)
        else:
            self.browser.server.stop()
            browser_register.unregister()
            self.settings.browser_integration = False
        self.settings.save()

    def _hello_settings(self):
        if not self.hello_available:
            QMessageBox.information(self, "NVict Pass", T(
                "Windows Hello is op deze pc niet ingesteld. Stel het in via Instellingen > Accounts > Aanmeldingsopties.",
                "Windows Hello is not set up on this PC. Set it up in Settings > Accounts > Sign-in options."))
            return
        state = hello.status(self.current_path, self.settings.hello_days)
        if state == "valid":
            answer = QMessageBox.question(self, "Windows Hello", T(
                "Windows Hello is ingesteld voor deze database. Uitschakelen?",
                "Windows Hello is set up for this database. Turn it off?"))
            if answer == QMessageBox.StandardButton.Yes:
                hello.forget(self.current_path)
                self.settings.remember(self.current_path, use_hello=False)
        else:
            answer = QMessageBox.question(self, "Windows Hello", T(
                "Deze database voortaan ontgrendelen met Windows Hello (vingerafdruk, gezicht of pincode)?",
                "Unlock this database with Windows Hello (fingerprint, face or PIN) from now on?"))
            if answer == QMessageBox.StandardButton.Yes:
                self.settings.remember(self.current_path, use_hello=True)
                self._enroll_hello()
