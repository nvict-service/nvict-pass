# -*- coding: utf-8 -*-
"""De drie schermen: start, ontgrendelen en de kluis zelf."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence, QPixmap, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QPushButton, QTableView, QToolButton, QVBoxLayout, QWidget,
)

from ..core.vault import EntryData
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
        for item in recent:
            path = Path(item.path)
            exists = path.exists()
            text = f"{path.stem}\n{path.parent}"
            if not exists:
                text += T("   (niet gevonden)", "   (not found)")
            entry = QListWidgetItem(text)
            entry.setData(Qt.ItemDataRole.UserRole, item.path)
            entry.setToolTip(item.path)
            self.recent.addItem(entry)
        self.recent_title.setVisible(bool(recent))
        self.recent.setVisible(bool(recent))

    def _recent_menu(self, pos):
        item = self.recent.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        forget = menu.addAction(T("Uit deze lijst verwijderen", "Remove from this list"))
        if menu.exec(self.recent.mapToGlobal(pos)) == forget:
            self.recentForget.emit(item.data(Qt.ItemDataRole.UserRole))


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
        self.unlockRequested.emit(self.password.text(), self.keyfile.text(),
                                  self.use_hello.isVisible() and self.use_hello.isChecked())


# ------------------------------------------------------------------ kluis

class _FilterModel(QSortFilterProxyModel):
    def filterAcceptsRow(self, row, parent):
        text = self.filterRegularExpression().pattern()
        if not text:
            return True
        model = self.sourceModel()
        needle = text.lower()
        for col in range(model.columnCount()):
            value = model.index(row, col, parent).data() or ""
            if needle in value.lower():
                return True
        return False


class VaultPage(QWidget):
    addRequested = Signal()
    editRequested = Signal(str)
    deleteRequested = Signal(str)
    copyUser = Signal(str)
    copyPassword = Signal(str)
    openUrl = Signal(str)
    lockRequested = Signal()
    generatorRequested = Signal()
    menuAction = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 8)

        top = QHBoxLayout()
        top.addWidget(_logo(28))
        self.title = label("", "subtitle", wrap=False)
        top.addWidget(self.title)
        top.addSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("Zoeken… (Ctrl+F)", "Search… (Ctrl+F)"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        top.addWidget(self.search, 1)
        add = primary(QPushButton(T("＋ Nieuw", "＋ New")))
        add.setToolTip("Ctrl+N")
        add.clicked.connect(self.addRequested)
        top.addWidget(add)
        gen = QPushButton(T("Generator", "Generator"))
        gen.clicked.connect(self.generatorRequested)
        top.addWidget(gen)
        menu_button = QToolButton()
        menu_button.setText(T("Menu ▾", "Menu ▾"))
        menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(menu_button)
        for key, text in (
            ("share", T("Op meerdere apparaten gebruiken…", "Use on multiple devices…")),
            ("sheet", T("Noodblad afdrukken…", "Print emergency sheet…")),
            ("master", T("Hoofdwachtwoord wijzigen…", "Change master password…")),
            ("hello", T("Windows Hello voor deze database…", "Windows Hello for this database…")),
            (None, None),
            ("settings", T("Instellingen…", "Settings…")),
            ("updates", T("Controleren op updates", "Check for updates")),
            ("about", T("Over NVict Pass", "About NVict Pass")),
        ):
            if key is None:
                menu.addSeparator()
                continue
            action = menu.addAction(text)
            action.triggered.connect(lambda _=False, k=key: self.menuAction.emit(k))
        menu_button.setMenu(menu)
        top.addWidget(menu_button)
        lock = QPushButton(T("🔒 Vergrendelen", "🔒 Lock"))
        lock.setToolTip("Ctrl+L")
        lock.clicked.connect(self.lockRequested)
        top.addWidget(lock)
        layout.addLayout(top)

        self.model = QStandardItemModel(0, 3)
        self.model.setHorizontalHeaderLabels([T("Titel", "Title"), T("Gebruikersnaam", "Username"),
                                              T("Website", "Website")])
        self.proxy = _FilterModel()
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setHighlightSections(False)
        self.table.doubleClicked.connect(lambda _: self._emit_selected(self.editRequested))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.selectionModel().selectionChanged.connect(self._update_buttons)
        layout.addWidget(self.table, 1)

        self.empty = label(T("Nog geen items. Klik op <b>＋ Nieuw</b> om je eerste wachtwoord toe te voegen.",
                             "No items yet. Click <b>＋ New</b> to add your first password."), "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty)

        actions = QHBoxLayout()
        self.b_user = QPushButton(T("Kopieer gebruikersnaam", "Copy username"))
        self.b_user.setToolTip("Ctrl+B")
        self.b_user.clicked.connect(lambda: self._emit_selected(self.copyUser))
        self.b_pass = primary(QPushButton(T("Kopieer wachtwoord", "Copy password")))
        self.b_pass.setToolTip("Ctrl+C")
        self.b_pass.clicked.connect(lambda: self._emit_selected(self.copyPassword))
        self.b_url = QPushButton(T("Open website", "Open website"))
        self.b_url.setToolTip("Ctrl+U")
        self.b_url.clicked.connect(lambda: self._emit_selected(self.openUrl))
        self.b_edit = QPushButton(T("Bewerken", "Edit"))
        self.b_edit.clicked.connect(lambda: self._emit_selected(self.editRequested))
        self.b_delete = QPushButton(T("Verwijderen", "Delete"))
        self.b_delete.clicked.connect(lambda: self._emit_selected(self.deleteRequested))
        for b in (self.b_user, self.b_pass, self.b_url):
            actions.addWidget(b)
        actions.addStretch(1)
        actions.addWidget(self.b_edit)
        actions.addWidget(self.b_delete)
        layout.addLayout(actions)

        for keys, handler in (
            (QKeySequence.StandardKey.Find, lambda: (self.search.setFocus(), self.search.selectAll())),
            (QKeySequence.StandardKey.New, self.addRequested.emit),
            ("Ctrl+L", self.lockRequested.emit),
            ("Ctrl+B", lambda: self._emit_selected(self.copyUser)),
            ("Ctrl+U", lambda: self._emit_selected(self.openUrl)),
            ("Delete", lambda: self._emit_selected(self.deleteRequested)),
        ):
            sc = QShortcut(QKeySequence(keys), self)
            sc.activated.connect(handler)
        copy = QShortcut(QKeySequence.StandardKey.Copy, self.table)
        copy.activated.connect(lambda: self._emit_selected(self.copyPassword))
        enter = QShortcut(QKeySequence("Return"), self.table)
        enter.activated.connect(lambda: self._emit_selected(self.editRequested))
        self.search.returnPressed.connect(self._focus_first)
        self._update_buttons()

    # --- gegevens ----------------------------------------------------------

    def set_entries(self, name: str, entries: list[EntryData], keep: str | None = None) -> None:
        self.title.setText(name)
        selected = keep or self.selected_uuid()
        self.model.removeRows(0, self.model.rowCount())
        for e in entries:
            row = []
            for value in (e.title, e.username, e.url):
                item = QStandardItem(value)
                item.setData(e.uuid, Qt.ItemDataRole.UserRole)
                row.append(item)
            self.model.appendRow(row)
        self.empty.setVisible(not entries)
        self.table.setVisible(bool(entries))
        if selected:
            self.select(selected)
        if self.selected_uuid() is None and self.proxy.rowCount():
            self.table.selectRow(0)
        self._update_buttons()

    def select(self, uid: str) -> None:
        for r in range(self.proxy.rowCount()):
            if self.proxy.index(r, 0).data(Qt.ItemDataRole.UserRole) == uid:
                self.table.selectRow(r)
                self.table.scrollTo(self.proxy.index(r, 0))
                return

    def selected_uuid(self) -> str | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return rows[0].data(Qt.ItemDataRole.UserRole) if rows else None

    def clear(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        self.search.clear()

    # --- intern ------------------------------------------------------------

    def _filter(self, text: str):
        self.proxy.setFilterFixedString(text.strip())
        if self.proxy.rowCount() and self.selected_uuid() is None:
            self.table.selectRow(0)

    def _focus_first(self):
        if self.proxy.rowCount():
            if self.selected_uuid() is None:
                self.table.selectRow(0)
            self.table.setFocus()

    def _emit_selected(self, signal):
        uid = self.selected_uuid()
        if uid:
            signal.emit(uid)

    def _update_buttons(self, *_):
        has = self.selected_uuid() is not None
        for b in (self.b_user, self.b_pass, self.b_url, self.b_edit, self.b_delete):
            b.setEnabled(has)

    def _context_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        menu = QMenu(self)
        items = [
            (T("Kopieer gebruikersnaam", "Copy username"), self.copyUser),
            (T("Kopieer wachtwoord", "Copy password"), self.copyPassword),
            (T("Open website", "Open website"), self.openUrl),
            (None, None),
            (T("Bewerken", "Edit"), self.editRequested),
            (T("Verwijderen", "Delete"), self.deleteRequested),
        ]
        actions = {}
        for text, signal in items:
            if text is None:
                menu.addSeparator()
            else:
                actions[menu.addAction(text)] = signal
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen in actions:
            self._emit_selected(actions[chosen])
