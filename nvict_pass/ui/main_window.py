# -*- coding: utf-8 -*-
"""Hoofdvenster: lint, een tabblad per geopende database, en per tabblad ontgrendelen of de kluis; regelt ook de
beveiliging (automatisch vergrendelen, klembord wissen, vergrendelen bij Windows-vergrendeling)."""
from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QEvent, QFile, QPoint, Qt, QTimer
from PySide6.QtGui import QCursor, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QInputDialog, QMainWindow, QMenu, QMessageBox, QStackedWidget,
    QSystemTrayIcon, QTabBar, QToolButton, QVBoxLayout, QWidget,
)

from ..core import conflicts, hello, secret_app
from ..core import keyfile as keyfilemod
from ..core.settings import Settings
from ..core.vault import MasterKeyChangedElsewhere, NotADatabaseError, Vault, VaultError, WrongKeyError, composite_key
from . import attachments, dialogs, look, theme, updates, winutil
from .emergency import key_for_sheet, print_sheet
from .i18n import T
from .pages import Ribbon, StartPage, UnlockPage, VaultPage
from .settings_page import SettingsPage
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


_clear_temp_attachments = attachments.clear_temp


@dataclass(eq=False)
class DbTab:
    """Eén geopende database (een tabblad): vergrendeld (``vault`` None) of open."""
    path: str
    vault: Vault | None = None
    #: wat er in beeld was (groep, opengeklapte mappen, zoekopdracht), voor het terugwisselen
    view: dict = field(default_factory=dict)
    #: conflictkopieën van de cloud naast dit bestand, en welke de gebruiker nu niet wil samenvoegen
    copies: list[Path] = field(default_factory=list)
    ignored_copies: set[Path] = field(default_factory=set)


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, initial_path: str | None = None):
        super().__init__()
        self.settings = settings
        self.tabs: list[DbTab] = []
        self._shown_tab: DbTab | None = None
        self._qr_dialog = None
        self._merge_dialog = None
        look.set_look(settings, self._custom_icon)
        _clear_temp_attachments()  # resten van een afgebroken sessie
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
        self.settings_page = SettingsPage(self)
        self.settings_page.closeRequested.connect(self.close_settings)
        for page in (self.start_page, self.unlock_page, self.vault_page, self.settings_page):
            self.stack.addWidget(page)

        # Bovenaan het lint, daaronder een tabblad per database, daaronder de pagina van dat tabblad
        self.ribbon = Ribbon()
        self.ribbon.action.connect(self._menu)
        self.tab_strip = QWidget()
        self.tab_strip.setObjectName("tabstrip")
        self.tab_strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        strip = QHBoxLayout(self.tab_strip)
        strip.setContentsMargins(16, 8, 16, 0)
        strip.setSpacing(4)
        self.tab_bar = QTabBar()
        self.tab_bar.setObjectName("dbtabs")
        self.tab_bar.setMovable(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        self.tab_bar.setUsesScrollButtons(True)
        self.tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tab_bar.customContextMenuRequested.connect(self._tab_menu)
        self.tab_bar.currentChanged.connect(self._tab_changed)
        self.tab_bar.tabMoved.connect(self._tab_moved)
        strip.addWidget(self.tab_bar, 0, Qt.AlignmentFlag.AlignBottom)
        self.plus_button = QToolButton()
        self.plus_button.setObjectName("tabplus")
        self.plus_button.setToolTip(T("Nog een database openen", "Open another database"))
        self.plus_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.plus_menu = QMenu(self.plus_button)
        self.plus_menu.aboutToShow.connect(self._fill_plus_menu)
        self.plus_button.setMenu(self.plus_menu)
        strip.addWidget(self.plus_button, 0, Qt.AlignmentFlag.AlignVCenter)
        strip.addStretch(1)
        central = QWidget()
        column = QVBoxLayout(central)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.ribbon)
        column.addWidget(self.tab_strip)
        column.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.statusBar()
        self._refresh_chrome_icons()

        sp = self.start_page
        sp.newRequested.connect(self.new_database)
        sp.openRequested.connect(self.open_database)
        sp.recentChosen.connect(self.open_tab)
        sp.recentForget.connect(self._forget_recent)
        sp.recentFavorite.connect(self._set_favorite)

        up = self.unlock_page
        up.unlockRequested.connect(self._unlock_with_password)
        up.helloRequested.connect(self._unlock_with_hello)
        up.chooseKeyfile.connect(self._choose_keyfile)
        up.restoreKeyfile.connect(self._restore_keyfile)
        up.backRequested.connect(lambda: self.close_tab(self.tab))

        vp = self.vault_page
        vp.addRequested.connect(self.add_entry)
        vp.editRequested.connect(self.edit_entry)
        vp.deleteRequested.connect(self.delete_entry)
        vp.copyField.connect(self._copy)
        vp.openUrl.connect(self._open_url)
        vp.groupAction.connect(self._group_action)
        vp.attachmentAction.connect(self._attachment_action)
        vp.lockRequested.connect(lambda: self.lock_tab(self.tab))
        vp.lockAllRequested.connect(self.lock)
        vp.generatorRequested.connect(lambda: dialogs.GeneratorDialog(self, clipboard=self.clipboard).exec())
        vp.menuAction.connect(self._menu)
        self._setup_tray()
        vp.favoriteRequested.connect(self._pin_entry)
        vp.historyRequested.connect(self._history)
        vp.passkeyRemoveRequested.connect(self._remove_passkey)
        vp.qrRequested.connect(self._show_qr)
        vp.shareRequested.connect(self._share_once)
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

        # De tabbladen van de vorige keer terug (vergrendeld), plus een database die bij het starten is meegegeven
        paths = [p for p in (settings.open_tabs if isinstance(settings.open_tabs, list) else [])
                 if isinstance(p, str) and Path(p).exists()]
        active = settings.active_tab if isinstance(settings.active_tab, int) else 0
        if initial_path and Path(initial_path).exists():
            known = [str(Path(p)).lower() for p in paths]
            if str(Path(initial_path)).lower() in known:
                active = known.index(str(Path(initial_path)).lower())
            else:
                paths.append(str(Path(initial_path)))
                active = len(paths) - 1
        if not paths and settings.recent and Path(settings.recent[0].path).exists():
            paths = [settings.recent[0].path]
        for path in paths:
            self.open_tab(path, activate=False)
        if self.tabs:
            self._select_tab(max(0, min(active, len(self.tabs) - 1)))
        else:
            self.show_start()
        if settings.check_updates:
            QTimer.singleShot(4000, lambda: updates.check(self, silent=True, before_install=self._prepare_exit))

    # ------------------------------------------------------------------ tabbladen

    @property
    def tab(self) -> DbTab | None:
        """Het tabblad dat in beeld is (None als er geen database open is)."""
        index = self.tab_bar.currentIndex()
        return self.tabs[index] if 0 <= index < len(self.tabs) else None

    @property
    def vault(self) -> Vault | None:
        """De ontgrendelde database van het tabblad in beeld (None als die vergrendeld is)."""
        tab = self.tab
        return tab.vault if tab is not None else None

    @property
    def current_path(self) -> str | None:
        tab = self.tab
        return tab.path if tab is not None else None

    def unlocked_vaults(self) -> list[Vault]:
        return [t.vault for t in self.tabs if t.vault is not None and not t.vault.locked]

    def browser_vault(self) -> Vault | None:
        """Voor de browser: de database in beeld als die open is, anders de eerste ontgrendelde."""
        if self.vault is not None and not self.vault.locked:
            return self.vault
        found = self.unlocked_vaults()
        return found[0] if found else None

    def tab_name(self, tab: DbTab) -> str:
        if tab.vault is not None and not tab.vault.locked:
            return tab.vault.name
        return Path(tab.path).stem

    def _find_tab(self, path: str) -> DbTab | None:
        key = str(Path(path)).lower()
        return next((t for t in self.tabs if str(Path(t.path)).lower() == key), None)

    def open_tab(self, path: str, activate: bool = True) -> DbTab | None:
        """Een database in een (nieuw) tabblad. Staat hij al open, dan naar dat tabblad."""
        tab = self._find_tab(path)
        if tab is None:
            if not Path(path).exists():
                QMessageBox.warning(self, "NVict Pass", T(
                    f"Het bestand is niet gevonden:\n{path}\n\nStaat het in een cloudmap die nog niet is bijgewerkt?",
                    f"The file was not found:\n{path}\n\nIs it in a cloud folder that has not synced yet?"))
                return None
            tab = DbTab(str(Path(path)))
            self.tabs.append(tab)
            self.tab_bar.blockSignals(True)
            index = self.tab_bar.addTab("")
            close = QToolButton()
            close.setObjectName("tabclose")
            close.setText("✕")
            close.setToolTip(T("Tabblad sluiten", "Close tab"))
            close.setCursor(Qt.CursorShape.PointingHandCursor)
            close.clicked.connect(lambda _=False, t=tab: self.close_tab(t))
            self.tab_bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, close)
            self.tab_bar.blockSignals(False)
            self._update_tab(tab)
            self._save_tabs()
        if activate:
            self._select_tab(self.tabs.index(tab))
        self.tab_strip.setVisible(bool(self.tabs) and self.stack.currentWidget() is not self.settings_page)
        return tab

    def _select_tab(self, index: int) -> None:
        if self.tab_bar.currentIndex() == index:
            self._tab_changed(index)
        else:
            self.tab_bar.setCurrentIndex(index)

    def close_tab(self, tab: DbTab | None) -> None:
        if tab is None or tab not in self.tabs:
            return
        if self._busy and tab.vault is not None:
            QTimer.singleShot(300, lambda: self.close_tab(tab))   # eerst het opslaan laten afronden
            return
        if tab.vault is not None:
            tab.vault.lock()
            tab.vault = None
        index = self.tabs.index(tab)
        self.tabs.pop(index)
        if self._shown_tab is tab:
            self._shown_tab = None
        self.tab_bar.blockSignals(True)
        self.tab_bar.removeTab(index)
        self.tab_bar.blockSignals(False)
        self._save_tabs()
        self._after_lock()
        if self.stack.currentWidget() is self.settings_page:
            self.settings_page.build()
        elif self.tabs:
            self._tab_changed(self.tab_bar.currentIndex())
        else:
            self.show_start()

    def _tab_changed(self, _index: int) -> None:
        previous = self._shown_tab
        if previous is not None and previous in self.tabs and previous.vault is not None:
            previous.view = self.vault_page.save_view()
        tab = self.tab
        self._shown_tab = tab
        self._save_tabs()
        if self.stack.currentWidget() is self.settings_page:
            return
        if tab is None:
            self.show_start()
            return
        if tab.vault is not None:
            look.set_look(self.settings, self._custom_icon)   # eigen pictogrammen horen bij deze database
            self.vault_page.clear()
            self.vault_page.restore_view(tab.view)
            self._show_vault(tab.view.get("selected"))
        else:
            self.show_unlock(tab.path)

    def _tab_moved(self, origin: int, target: int) -> None:
        self.tabs.insert(target, self.tabs.pop(origin))
        self._save_tabs()

    def _update_tab(self, tab: DbTab) -> None:
        if tab not in self.tabs:
            return
        index = self.tabs.index(tab)
        self.tab_bar.setTabText(index, self.tab_name(tab))
        self.tab_bar.setTabIcon(index, look.menu_icon("key" if tab.vault is not None else "lock", 16))
        self.tab_bar.setTabToolTip(index, tab.path + ("" if tab.vault is not None else T("  (vergrendeld)", "  (locked)")))

    def _refresh_chrome_icons(self) -> None:
        """Lint, tabbladen en de knop ＋ opnieuw tekenen in de tekstkleur van het thema."""
        self.ribbon.refresh_icons()
        self.vault_page.refresh_icons()
        self.plus_button.setIcon(look.menu_icon("add", 18))
        for tab in self.tabs:
            self._update_tab(tab)

    def _save_tabs(self) -> None:
        paths = [t.path for t in self.tabs]
        active = max(0, self.tab_bar.currentIndex())
        if paths != self.settings.open_tabs or active != self.settings.active_tab:
            self.settings.open_tabs = paths
            self.settings.active_tab = active
            self.settings.save()

    def _fill_plus_menu(self) -> None:
        menu = self.plus_menu
        menu.clear()
        open_paths = {str(Path(t.path)).lower() for t in self.tabs}
        others = [r for r in self.settings.recent if str(Path(r.path)).lower() not in open_paths]
        others.sort(key=lambda r: not r.favorite)
        for r in others:
            action = menu.addAction(look.menu_icon("star" if r.favorite else "key"), Path(r.path).stem)
            action.setToolTip(r.path)
            action.triggered.connect(lambda _=False, p=r.path: self.open_tab(p))
        if others:
            menu.addSeparator()
        menu.addAction(look.menu_icon("folder_open"), T("Ander bestand openen…", "Open another file…")).triggered.connect(
            self.open_database)
        menu.addAction(look.menu_icon("add"), T("Nieuwe database maken…", "Create a new database…")).triggered.connect(
            self.new_database)

    def _tab_menu(self, pos) -> None:
        index = self.tab_bar.tabAt(pos)
        if index < 0:
            return
        tab = self.tabs[index]
        menu = QMenu(self)
        lock = menu.addAction(look.menu_icon("lock"), T("Alleen deze vergrendelen", "Lock only this one"))
        lock.setEnabled(tab.vault is not None)
        recent = self.settings.find_recent(tab.path)
        favorite = bool(recent and recent.favorite)
        fav = menu.addAction(look.menu_icon("star"), T("Geen favoriet meer", "Remove from favourites") if favorite
                             else T("Favoriet op het beginscherm", "Favourite on the start screen"))
        settings = menu.addAction(look.menu_icon("settings"), T("Instellingen van deze database…", "Settings of this database…"))
        menu.addSeparator()
        close = menu.addAction(look.menu_icon("close"), T("Tabblad sluiten", "Close tab"))
        chosen = menu.exec(self.tab_bar.mapToGlobal(pos))
        if chosen == lock:
            self.lock_tab(tab)
        elif chosen == fav:
            self.settings.remember(tab.path)
            self.settings.set_favorite(tab.path, not favorite)
            self.statusBar().showMessage(T("Staat nu als favoriet op het beginscherm.", "Now a favourite on the start screen.")
                                         if not favorite else T("Geen favoriet meer.", "No longer a favourite."), 4000)
        elif chosen == settings:
            self.open_settings("database", tab)
        elif chosen == close:
            self.close_tab(tab)

    # ------------------------------------------------------------------ navigatie

    def show_start(self):
        self.start_page.set_recent(self.settings.recent)
        self.stack.setCurrentWidget(self.start_page)
        self.tab_strip.setVisible(bool(self.tabs))
        self.ribbon.set_vault_open(False, bool(self.unlocked_vaults()))
        self.setWindowTitle("NVict Pass")

    def show_unlock(self, path: str):
        recent = self.settings.find_recent(path)
        hello_state = hello.status(path, self.settings.hello_days) if self.hello_available else "none"
        if hello_state == "expired":
            hello.forget(path)
        self.unlock_page.prepare(
            path, recent.keyfile if recent else "", hello_state, self.hello_available,
            recent.use_hello if recent else self.hello_available, self.settings.hello_days)
        self.stack.setCurrentWidget(self.unlock_page)
        self.tab_strip.setVisible(True)
        self.ribbon.set_vault_open(False, bool(self.unlocked_vaults()))
        self.setWindowTitle(f"NVict Pass — {Path(path).stem}")
        if not Path(path).exists():
            self.unlock_page.show_error(T(
                "Het bestand is niet gevonden. Staat het in een cloudmap die nog niet is bijgewerkt?",
                "The file was not found. Is it in a cloud folder that has not synced yet?"))
            return
        if hello_state == "valid" and path not in self._hello_auto_tried and self.isActiveWindow():
            self._hello_auto_tried.add(path)
            QTimer.singleShot(300, self._unlock_with_hello)

    def _show_vault(self, select: str | None = None, group: str | None = None):
        """De kluis van het tabblad in beeld (opnieuw) tonen. Staat Instellingen open, dan blijft die in beeld."""
        vault = self.vault
        if vault is None or vault.locked:
            return
        self.vault_page.detail.can_share = secret_app.program() is not None
        self.vault_page.set_data(vault.groups(), vault.entries(), select, group, len(vault.trash()),
                                 tags=vault.tags(), used=self.settings.used_at, sort=self.settings.sort)
        self._show_copies()
        self._update_tab(self.tab)
        if self.stack.currentWidget() is self.settings_page:
            return
        switching = self.stack.currentWidget() is not self.vault_page
        self.stack.setCurrentWidget(self.vault_page)
        self.tab_strip.setVisible(True)
        self.ribbon.set_vault_open(True)
        self.setWindowTitle(f"NVict Pass — {vault.name}")
        if switching:
            self.vault_page.search.setFocus()

    # ------------------------------------------------------------------ instellingen

    def open_settings(self, tab_name: str | None = None, target: DbTab | None = None) -> None:
        if self.stack.currentWidget() is not self.settings_page:
            if self._shown_tab is not None and self._shown_tab.vault is not None:
                self._shown_tab.view = self.vault_page.save_view()
        self.settings_page.open(tab_name, target or self.tab)
        self.stack.setCurrentWidget(self.settings_page)
        self.tab_strip.setVisible(False)
        self.ribbon.set_vault_open(False, bool(self.unlocked_vaults()))
        self.ribbon.set_settings_shown(True)
        self.setWindowTitle(T("NVict Pass — Instellingen", "NVict Pass — Settings"))
        self.settings_page.setFocus()

    def close_settings(self) -> None:
        if self.stack.currentWidget() is not self.settings_page:
            return
        self.ribbon.set_settings_shown(False)
        self.stack.setCurrentWidget(self.start_page)   # tijdelijk: _tab_changed kiest de juiste pagina
        self._shown_tab = None
        if self.tabs:
            self._tab_changed(self.tab_bar.currentIndex())
        else:
            self.show_start()

    def _hello_checked(self, available):
        self.hello_available = bool(available)
        if self.stack.currentWidget() is self.unlock_page and self.current_path and self.vault is None:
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
        tab = self.tab
        if tab is None:
            return
        path = tab.path
        composite = composite_key(password, keyfile_bytes)
        recent = self.settings.find_recent(path)
        wants_hello = self.hello_available and (enroll_hello or bool(recent and recent.use_hello))
        self.unlock_page.set_busy(True)

        def done(vault):
            self._unlocked(tab, vault, keyfile_path, wants_hello, enroll=wants_hello)

        def failed(exc):
            if tab is self.tab and self.stack.currentWidget() is self.unlock_page:
                self._unlock_failed(exc)

        self._run(Vault.open, path, composite, on_done=done, on_error=failed)

    def _unlock_with_hello(self):
        tab = self.tab
        if tab is None or tab.vault is not None or self._busy or self.stack.currentWidget() is not self.unlock_page:
            return
        path = tab.path
        self.unlock_page.set_busy(True, T("Bevestig met Windows Hello…", "Confirm with Windows Hello…"))
        recent = self.settings.find_recent(path)

        def job():
            return Vault.open(path, hello.unlock(path))

        def done(vault):
            self._unlocked(tab, vault, recent.keyfile if recent else "", True, enroll=False)

        def failed(exc):
            if tab is not self.tab or self.stack.currentWidget() is not self.unlock_page:
                if isinstance(exc, WrongKeyError):
                    hello.forget(path)
                return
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

    def _unlocked(self, tab: DbTab, vault: Vault, keyfile_path: str, use_hello: bool, enroll: bool):
        if tab not in self.tabs or tab.vault is not None:
            vault.lock()      # het tabblad is intussen gesloten (of al open)
            return
        tab.vault = vault
        tab.view = {}         # bij het openen staan alle mappen dicht
        vault.auto_backup_dir = Path(self.settings.auto_backup_dir) if self.settings.auto_backup_dir else None
        tab.path = str(vault.path)
        self.settings.remember(tab.path, keyfile=keyfile_path or "", use_hello=use_hello)
        tab.copies = conflicts.find_copies(tab.path)
        self._update_tab(tab)
        self._save_tabs()
        if tab is self.tab:
            self._shown_tab = tab
            look.set_look(self.settings, self._custom_icon)
            self.vault_page.clear()
            self._show_vault()
        elif self.stack.currentWidget() is self.settings_page:
            self.settings_page.build()
        self._restart_autolock()
        self.refresh_timer.start()
        to_background, self._to_background_after_unlock = self._to_background_after_unlock, False
        if enroll:
            self._enroll_hello(tab)
        elif to_background:
            self._go_to_background()

    def _enroll_hello(self, tab: DbTab | None = None):
        tab = tab or self.tab
        if tab is None or tab.vault is None:
            return
        path, composite = tab.path, tab.vault.composite()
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
        """Alle databases vergrendelen (automatisch vergrendelen, Ctrl+L, Windows vergrendelt, systeemvak)."""
        if self._busy:
            self._lock_pending = True
            return
        for tab in list(self.tabs):
            self._lock_vault(tab)
        self._after_lock()
        self._locked_view()

    def lock_tab(self, tab: DbTab | None):
        """Alleen deze database vergrendelen; de andere tabbladen blijven open."""
        if tab is None or tab.vault is None:
            return
        if self._busy:
            QTimer.singleShot(300, lambda: self.lock_tab(tab))
            return
        self._lock_vault(tab)
        self._after_lock()
        self._locked_view()

    def _lock_vault(self, tab: DbTab) -> None:
        if tab.vault is not None:
            tab.vault.lock()
            tab.vault = None
        tab.view = {}
        self._hello_auto_tried.add(tab.path)   # na vergrendelen niet meteen weer Hello tonen
        self._update_tab(tab)

    def _after_lock(self) -> None:
        """Opruimen als er geen database meer open is."""
        self.clipboard.clear()
        if self._qr_dialog is not None:
            self._qr_dialog.reject()   # een getoonde QR-code verdwijnt bij het vergrendelen
        if self._merge_dialog is not None:
            self._merge_dialog.reject()
        if self.unlocked_vaults():
            return
        self.autolock_timer.stop()
        self.refresh_timer.stop()
        _clear_temp_attachments()
        winutil.keep_display_on(False)

    def _locked_view(self) -> None:
        """Na het vergrendelen: het tabblad in beeld toont het ontgrendelscherm (Instellingen blijft open)."""
        look.set_look(self.settings, self._custom_icon)   # pictogrammen van deze database uit het geheugen
        if self.stack.currentWidget() is self.settings_page:
            self.settings_page.build()
            return
        tab = self.tab
        if tab is None:
            self.show_start()
        elif tab.vault is None:
            self.vault_page.clear()
            self._shown_tab = tab
            self.show_unlock(tab.path)

    def restart_autolock(self):
        self._restart_autolock()

    def _restart_autolock(self):
        minutes = int(self.settings.autolock_minutes)
        if self.unlocked_vaults() and minutes > 0:
            self.autolock_timer.start(minutes * 60_000)
        else:
            self.autolock_timer.stop()

    def eventFilter(self, obj, event):
        if event.type() in _ACTIVITY_EVENTS and self.autolock_timer.isActive():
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
        elif screen is not None:
            # eerste start, of de oude plek valt buiten de schermen: midden op het hoofdscherm
            self.move(screen.center() - QPoint(self.width() // 2, self.height() // 2))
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
            if self.settings.lock_on_minimize and self.unlocked_vaults():
                self.lock()
        elif event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            if self.unlocked_vaults():
                self._refresh()
            if (not self.vault and self.stack.currentWidget() is self.unlock_page and self.current_path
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
        if not self.unlocked_vaults():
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
        if sys.platform == "win32" and self.unlocked_vaults():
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
        menu.addAction(T("Alles vergrendelen", "Lock all")).triggered.connect(self.lock)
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
        self._save_window()   # ook bij een update of het afsluiten van Windows
        self._quitting = True
        self.clipboard.clear()
        if not self._busy:
            for tab in self.tabs:
                if tab.vault is not None:
                    tab.vault.lock()
                    tab.vault = None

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
            if self.settings.lock_on_minimize and self.unlocked_vaults():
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
        self._save_tabs()
        for tab in self.tabs:
            if tab.vault is not None:
                tab.vault.lock()
                tab.vault = None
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
        """Wijzigingen van een ander apparaat ophalen, voor elke open database."""
        if self._busy:
            return
        if self.vault is not None:
            self._find_copies(self.tab)
        for tab in self.tabs:
            vault = tab.vault
            if vault is None or vault.locked:
                continue
            try:
                if not vault.has_changed_on_disk():
                    continue
            except OSError:
                continue  # cloudmap of netwerk even niet bereikbaar

            def done(result, tab=tab, vault=vault):
                if result is not None and tab.vault is vault and tab is self.tab:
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

    # ------------------------------------------------------------------ samenvoegen met een ander bestand

    def _find_copies(self, tab: DbTab) -> None:
        """Kijken of de cloud een conflictkopie naast deze database heeft gezet."""
        copies = conflicts.find_copies(tab.path)
        if copies != tab.copies:
            tab.copies = copies
            self._show_copies()

    def _show_copies(self) -> None:
        tab = self.tab
        names = [p.name for p in tab.copies if p not in tab.ignored_copies] if tab is not None else []
        self.vault_page.set_copies(names)

    def _merge_file(self, path: Path | None = None):
        tab, vault = self.tab, self.vault
        if vault is None or self._busy:
            return
        if path is None:
            chosen, _ = QFileDialog.getOpenFileName(
                self, T("Samenvoegen met ander bestand", "Merge with another file"), str(Path(tab.path).parent),
                T("Databases (*.kdbx);;Alle bestanden (*)", "Databases (*.kdbx);;All files (*)"))
            if not chosen or vault.locked:
                return
            path = Path(chosen)
        try:
            same = path.samefile(tab.path)
        except OSError:
            same = False
        if same:
            QMessageBox.information(self, T("Samenvoegen", "Merge"), T(
                "Dit is de database die nu open is. Kies het andere bestand.",
                "This is the database that is open now. Choose the other file."))
            return
        self._preview_merge(tab, vault, path)

    def _preview_merge(self, tab: DbTab, vault: Vault, path: Path, composite: bytes | None = None):
        def done(preview):
            self.statusBar().clearMessage()
            # pas na het afronden van deze taak: wachtende taken lopen door terwijl het venster open is
            QTimer.singleShot(0, lambda: self._confirm_merge(tab, vault, preview))

        def failed(exc):
            self.statusBar().clearMessage()
            if isinstance(exc, WrongKeyError):
                QTimer.singleShot(0, lambda: self._ask_merge_key(tab, vault, path, retry=composite is not None))
            else:
                self._show_error(exc)

        self._run(vault.preview_merge, path, composite, on_done=done, on_error=failed,
                  busy_text=T("Bestanden vergelijken…", "Comparing files…"))

    def _merge_exec(self, dialog) -> bool:
        """Venster tonen dat bij het vergrendelen vanzelf sluit."""
        self._merge_dialog = dialog
        try:
            return bool(dialog.exec())
        finally:
            self._merge_dialog = None

    def _ask_merge_key(self, tab: DbTab, vault: Vault, path: Path, retry: bool):
        if tab.vault is not vault or vault.locked:
            return
        dialog = dialogs.MergeKeyDialog(self, path.name, T(
            "Het hoofdwachtwoord of het sleutelbestand klopt niet.",
            "The master password or key file is not correct.") if retry else "")
        if self._merge_exec(dialog) and not vault.locked:
            self._preview_merge(tab, vault, path, dialog.composite)

    def _confirm_merge(self, tab: DbTab, vault: Vault, preview):
        if tab.vault is not vault or vault.locked:
            return
        if not self._merge_exec(dialogs.MergeDialog(self, preview)) or vault.locked:
            return

        def done(_preview):
            if tab is self.tab and tab.vault is vault:
                self._show_vault()
            self.statusBar().showMessage(T(
                f"Samengevoegd: {len(preview.added)} nieuw, {len(preview.changed)} gewijzigd, {len(preview.removed)} verwijderd.",
                f"Merged: {len(preview.added)} new, {len(preview.changed)} changed, {len(preview.removed)} deleted."), 10000)
            if conflicts.is_copy_name(Path(tab.path).name, preview.path.name) or preview.path in tab.copies:
                QTimer.singleShot(0, lambda: self._offer_trash(tab, preview))

        self._run(vault.merge_file, preview, on_done=done, busy_text=T("Samenvoegen…", "Merging…"))

    def _offer_trash(self, tab: DbTab, preview):
        """Na het samenvoegen is de conflictkopie niet meer nodig: aanbieden om hem weg te gooien."""
        title = T("Samenvoegen", "Merge")
        answer = QMessageBox.question(self, title, T(
            f"Alles uit {preview.path.name} staat nu in deze database.\n\nDat bestand naar de Prullenbak van Windows verplaatsen?",
            f"Everything from {preview.path.name} is now in this database.\n\nMove that file to the Windows Recycle Bin?"))
        if answer != QMessageBox.StandardButton.Yes:
            tab.ignored_copies.add(preview.path)
        elif not preview.unchanged():
            QMessageBox.warning(self, title, T(
                "Het bestand is intussen gewijzigd en blijft daarom staan. Voeg het nog een keer samen.",
                "The file has changed in the meantime, so it was left in place. Merge it once more."))
        else:
            self.close_tab(self._find_tab(str(preview.path)))
            if QFile(str(preview.path)).moveToTrash():
                self.settings.forget(str(preview.path))
            else:
                tab.ignored_copies.add(preview.path)
                QMessageBox.warning(self, title, T(
                    f"Verplaatsen naar de Prullenbak is niet gelukt (op een netwerkmap kan dat niet altijd). "
                    f"Verwijder het bestand zelf:\n{preview.path}",
                    f"Moving to the Recycle Bin failed (this is not always possible on a network folder). "
                    f"Delete the file yourself:\n{preview.path}"))
        tab.copies = conflicts.find_copies(tab.path)
        self._show_copies()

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
        vault = self.vault
        if not dialog.exec() or vault.locked:
            return
        v = dialog.values()

        def done(uid):
            self._show_vault(uid, v["group"])
            self._saved_message()

        self._run(vault.add, v["title"], v["username"], v["password"], v["url"], v["notes"], v["fields"], v["group"],
                  v["icon"] or 0, v["tags"], v["expires"], v["attachments"], on_done=done, busy_text=T("Opslaan…", "Saving…"))

    def edit_entry(self, uid: str):
        if not self.vault or self._busy or not uid:
            return
        try:
            entry = self.vault.get(uid)
        except VaultError as exc:
            self._show_error(exc)
            return
        vault = self.vault
        dialog = dialogs.EntryDialog(self, entry, clipboard=self.clipboard, groups=vault.groups(), tags=vault.tags(),
                                     load_attachment=lambda att_id: vault.attachment(uid, att_id))
        if not dialog.exec() or vault.locked:
            return
        v = dialog.values()

        def done(_):
            self._show_vault(uid)
            self._saved_message()

        self._run(vault.update, uid, v["title"], v["username"], v["password"], v["url"], v["notes"], v["fields"],
                  v["group"], v["icon"], v["tags"], v["expires"], v["attachments"], on_done=done,
                  busy_text=T("Opslaan…", "Saving…"))

    def delete_entry(self, uid: str):
        if not self.vault or self._busy or not uid:
            return
        entry = self.vault.get(uid)
        answer = QMessageBox.question(
            self, T("Verwijderen", "Delete"),
            T(f"'{entry.title}' naar de prullenbak verplaatsen? Terugzetten kan via de Prullenbak (lint of links onderaan).",
              f"Move '{entry.title}' to the recycle bin? You can restore it via the Recycle bin (ribbon or bottom left)."),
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
                T(f"Groep '{group.name}' met alles erin naar de prullenbak verplaatsen? Terugzetten kan via de Prullenbak.",
                  f"Move group '{group.name}' with everything in it to the recycle bin? You can restore it via the Recycle bin."))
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
        vault = self.vault
        if action == "add":
            paths = attachments.choose_files(self)
            files = [(Path(p).name, data) for p in paths if (data := attachments.read_file(self, p)) is not None]
            if not files:
                return

            def add_all():
                for name, data in files:
                    vault.add_attachment(uid, name, data)
            self._run(add_all, on_done=lambda _: (self._show_vault(uid), self._saved_message()),
                      busy_text=T("Opslaan…", "Saving…"))
            return
        try:
            name, data = vault.attachment(uid, attachment_id)
        except VaultError as exc:
            self._show_error(exc)
            return
        if action == "open":
            if attachments.open_bytes(self, uid, name, data):
                self.statusBar().showMessage(T("De tijdelijke kopie wordt gewist bij het vergrendelen.",
                                               "The temporary copy is deleted when locking."), 6000)
        elif action == "save":
            if attachments.save_bytes(self, name, data):
                self.statusBar().showMessage(T("Bijlage opgeslagen.", "Attachment saved."), 4000)
        elif action == "delete":
            answer = QMessageBox.question(self, T("Bijlage verwijderen", "Delete attachment"),
                                          T(f"Bijlage '{name}' verwijderen?", f"Delete attachment '{name}'?"))
            if answer == QMessageBox.StandardButton.Yes:
                self._run(vault.delete_attachment, uid, attachment_id,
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

        def done(vault):
            tab = self.open_tab(str(vault.path))
            if tab is None:
                vault.lock()
                return
            self._unlocked(tab, vault, v["keyfile_path"] or "", v["use_hello"], enroll=v["use_hello"])
            self.statusBar().showMessage(T("Je database is klaar. Voeg je eerste wachtwoord toe met ＋ Nieuw.",
                                           "Your database is ready. Add your first password with ＋ New."), 8000)

        self._run(Vault.create, v["path"], composite, v["name"], on_done=done,
                  busy_text=T("Database maken…", "Creating database…"))

    def open_database(self):
        path, _ = QFileDialog.getOpenFileName(self, T("Database openen", "Open database"), "",
                                              T("KeePass-database (*.kdbx);;Alle bestanden (*)",
                                                "KeePass database (*.kdbx);;All files (*)"))
        if path:
            self.open_tab(path)

    def _forget_recent(self, path: str):
        self.settings.forget(path)
        hello.forget(path)
        self.start_page.set_recent(self.settings.recent)

    def _set_favorite(self, path: str, favorite: bool):
        self.settings.set_favorite(path, favorite)
        self.start_page.set_recent(self.settings.recent)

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

    def _show_qr(self, uid: str):
        """De gegevens van een item als QR-code (alleen als dat bij Instellingen › Beveiliging aan staat)."""
        if not self.vault or self._busy or not uid or not self.settings.qr_codes:
            return
        entry = self.vault.get(uid)
        if not (entry.username or entry.password or entry.url or entry.notes or any(f.value for f in entry.fields)):
            self.statusBar().showMessage(T("Dit item heeft geen gegevens voor een QR-code.",
                                           "This item has no details for a QR code."), 3000)
            return
        self.settings.mark_used(uid)
        self._qr_dialog = dialogs.QrDialog(self, entry)
        try:
            self._qr_dialog.exec()
        finally:
            self._qr_dialog = None

    def _share_once(self, uid: str):
        """De gegevens van een item één keer delen: NVict Secret op deze pc maakt er een link van."""
        if not self.vault or self._busy or not uid:
            return
        entry = self.vault.get(uid)
        if not (entry.username or entry.password or entry.url or entry.notes or any(f.value for f in entry.fields)):
            self.statusBar().showMessage(T("Dit item heeft geen gegevens om te delen.",
                                           "This item has no details to share."), 3000)
            return
        self._qr_dialog = dialog = dialogs.ShareOnceDialog(self, entry)   # sluit ook bij het vergrendelen
        try:
            if not dialog.exec():
                return
        finally:
            self._qr_dialog = None
        self.settings.mark_used(uid)
        items, code = dialog.chosen(), dialog.code.text().strip()
        self.statusBar().showMessage(T("Doorgeven aan NVict Secret…", "Passing on to NVict Secret…"))
        run_task(lambda: secret_app.send(entry.title, items, code),
                 on_done=lambda _r: self.statusBar().showMessage(T("Doorgegeven aan NVict Secret.", "Passed on to NVict Secret."), 4000),
                 on_error=lambda _e: self.statusBar().showMessage(
                     T("NVict Secret reageert niet. Start het programma en probeer het opnieuw.",
                       "NVict Secret does not respond. Start the program and try again."), 8000))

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

    def apply_look(self):
        self._apply_look()

    def _apply_look(self):
        """Thema, accentkleur, tekstgrootte en lijstweergave meteen toepassen (zonder herstarten)."""
        for window in QApplication.topLevelWidgets():
            if window.isVisible():
                winutil.set_capture_hidden(window, not self.settings.allow_screenshots)
        theme.apply(QApplication.instance(), self.settings.theme, self.settings.accent, self.settings.text_size)
        look.set_look(self.settings, self._custom_icon)
        self._refresh_chrome_icons()
        self.vault_page.set_detail_position(self.settings.detail_position)
        backup = Path(self.settings.auto_backup_dir) if self.settings.auto_backup_dir else None
        for vault in self.unlocked_vaults():
            vault.auto_backup_dir = backup
        if self.vault:
            self._show_vault(self.vault_page.selected_uuid(), self.vault_page.current_group())

    # ------------------------------------------------------------------ lint

    def _menu(self, key: str):
        if key == "settings":
            if self.stack.currentWidget() is self.settings_page:
                self.close_settings()
            else:
                self.open_settings()
            return
        if key == "quit":
            self.quit()
            return
        if key == "generator":   # werkt ook zonder open database
            dialogs.GeneratorDialog(self, clipboard=self.clipboard).exec()
            return
        if key == "lock_all":
            self.lock()
            return
        if key == "lock_this":
            if self.tab is not None:
                self.lock_tab(self.tab)
            return
        if self.stack.currentWidget() is self.settings_page:
            self.close_settings()
        if not self.vault:
            return
        if key == "new":
            self.add_entry()
        elif key == "group":
            self.vault_page.new_group()
        elif key == "trash":
            self._trash()
        elif key == "merge":
            self._merge_file()
        elif key == "merge_copy":
            waiting = [p for p in self.tab.copies if p not in self.tab.ignored_copies]
            if waiting:
                self._merge_file(waiting[0])
        elif key == "hide_copies":
            self.tab.ignored_copies.update(self.tab.copies)
            self._show_copies()
        elif key == "health":
            self._health()
        elif key == "import":
            self._import()
        elif key == "export":
            self._export()

    def check_updates_now(self):
        updates.check(self, silent=False, before_install=self._prepare_exit)

    def show_about(self):
        dialogs.AboutDialog(self).exec()

    def database_action(self, key: str, tab: DbTab | None) -> None:
        """Instellingen › Database: hoofdwachtwoord, Windows Hello, apparaten en noodblad van één database."""
        if tab is None or tab not in self.tabs or tab.vault is None or self._busy:
            return
        if key == "sheet":
            recent = self.settings.find_recent(tab.path)
            keyfile_path = recent.keyfile if recent else ""
            print_sheet(self, tab.vault.name, tab.path, keyfile_path or None, key_for_sheet(keyfile_path))
        elif key == "share":
            self._share(tab)
        elif key == "master":
            self._change_master(tab)
        elif key == "hello":
            self._hello_settings(tab)
        if self.stack.currentWidget() is self.settings_page:
            self.settings_page.build()

    def _share(self, tab: DbTab):
        dialog = dialogs.ShareDialog(self, Path(tab.path))
        dialog.exec()
        if dialog.moved_to and tab.vault is not None:
            old = tab.path
            recent = self.settings.find_recent(old)
            self.settings.forget(old)
            hello.forget(old)
            tab.vault.path = dialog.moved_to
            tab.path = str(dialog.moved_to)
            self._update_tab(tab)
            self._save_tabs()
            use_hello = bool(recent and recent.use_hello and self.hello_available)
            self.settings.remember(tab.path, keyfile=recent.keyfile if recent else "", use_hello=use_hello)
            QMessageBox.information(self, "NVict Pass", T(
                f"De database staat nu hier:\n{dialog.moved_to}\n\nOpen dit bestand op je andere apparaten. "
                "Print ook een nieuw noodblad, want de bestandslocatie is veranderd.",
                f"The database is now here:\n{dialog.moved_to}\n\nOpen this file on your other devices. "
                "Also print a new emergency sheet, because the file location has changed."))
            if use_hello:
                self._enroll_hello(tab)

    def _change_master(self, tab: DbTab):
        vault = tab.vault
        recent = self.settings.find_recent(tab.path)
        current_keyfile = recent.keyfile if recent else ""
        dialog = dialogs.ChangeMasterDialog(self, current_keyfile, Path(tab.path).stem)
        if not dialog.exec() or vault.locked:
            return
        try:
            current_bytes = Path(current_keyfile).read_bytes() if current_keyfile else None
        except OSError:
            current_bytes = None
        if composite_key(dialog.current.text(), current_bytes) != vault.composite():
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
            hello.forget(tab.path)
            self.settings.remember(tab.path, keyfile=dialog.new_keyfile_path, use_hello=use_hello)
            QMessageBox.information(self, "NVict Pass", T(
                "Het hoofdwachtwoord is gewijzigd. Print nu een nieuw noodblad en vernietig het oude.",
                "The master password has been changed. Print a new emergency sheet now and destroy the old one."))
            print_sheet(self, vault.name, tab.path, dialog.new_keyfile_path or None, dialog.new_key)
            if use_hello:
                self._enroll_hello(tab)

        self._run(vault.change_master_key, new_composite, on_done=done, busy_text=T("Opslaan…", "Saving…"))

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
        if self.vault and not self.vault.locked and self.stack.currentWidget() is self.vault_page:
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

    def browser_other_owner(self) -> str | None:
        return browser_register.other_owner()

    def set_browser_enabled(self, on: bool) -> bool:
        """Instellingen › Browser: de koppeling aan of uit. False als aanzetten niet lukte."""
        if on:
            if not self._start_browser_integration():
                return False
            self.settings.browser_integration = True
            self.statusBar().showMessage(T("Browserkoppeling staat aan.", "Browser integration is on."), 5000)
        else:
            self.browser.server.stop()
            browser_register.unregister()
            self.settings.browser_integration = False
        self.settings.save()
        return True

    def _hello_settings(self, tab: DbTab):
        if not self.hello_available:
            QMessageBox.information(self, "NVict Pass", T(
                "Windows Hello is op deze pc niet ingesteld. Stel het in via Instellingen > Accounts > Aanmeldingsopties.",
                "Windows Hello is not set up on this PC. Set it up in Settings > Accounts > Sign-in options."))
            return
        state = hello.status(tab.path, self.settings.hello_days)
        if state == "valid":
            answer = QMessageBox.question(self, "Windows Hello", T(
                "Windows Hello is ingesteld voor deze database. Uitschakelen?",
                "Windows Hello is set up for this database. Turn it off?"))
            if answer == QMessageBox.StandardButton.Yes:
                hello.forget(tab.path)
                self.settings.remember(tab.path, use_hello=False)
        else:
            answer = QMessageBox.question(self, "Windows Hello", T(
                "Deze database voortaan ontgrendelen met Windows Hello (vingerafdruk, gezicht of pincode)?",
                "Unlock this database with Windows Hello (fingerprint, face or PIN) from now on?"))
            if answer == QMessageBox.StandardButton.Yes:
                self.settings.remember(tab.path, use_hello=True)
                self._enroll_hello(tab)
