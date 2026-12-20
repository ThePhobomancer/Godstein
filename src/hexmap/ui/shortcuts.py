"""Keyboard shortcuts for choosing things without the mouse: terrain, icon types,
owners and the vision view. Quick pickers pop up a short list at the mouse that
you narrow by typing; number keys pick a terrain or an owner straight away.
F1 lists every shortcut in the app."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor, QKeySequence
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from hexmap.ui.map_view import Tool

# Keys 1-9 then 0 pick the 1st to 10th entry.
NUMBER_KEYS = "1234567890"

# Shortcuts that are not on a menu, for the shortcut list.
EXTRA_SHORTCUTS = [
    ("Map", "Arrow keys", "Scroll the map (click the map first)"),
    ("Map", "+ / -", "Zoom in and out (click the map first)"),
    ("Map", "Right-click", "Pick up the terrain of a hex"),
    ("Map", "Middle or right drag", "Pan the map"),
    ("Icons", "Double-click", "Place an icon and open its settings, or open a placed icon's settings"),
]


class QuickPicker(QDialog):
    """A small list that pops up at the mouse. Type to narrow it, arrows to move,
    Enter or a click to choose, Esc to cancel."""

    def __init__(self, title: str, entries: list[tuple], current=None, parent=None) -> None:
        """entries: (icon or None, label, data)."""
        super().__init__(parent, Qt.Popup)
        self.setWindowTitle(title)
        self.chosen = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        heading = QLabel(f"<b>{title}</b>")
        lay.addWidget(heading)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Type to filter, Enter to choose")
        self.filter.setClearButtonEnabled(True)
        lay.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setMinimumWidth(240)
        for icon, label, data in entries:
            item = QListWidgetItem(label)
            if icon is not None:
                item.setIcon(icon)
            item.setData(Qt.UserRole, data)
            self.list.addItem(item)
            if data == current:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        rows = min(max(self.list.count(), 3), 14)
        row_height = max(self.list.sizeHintForRow(0) if self.list.count() else 0, self.fontMetrics().height() + 6)
        self.list.setFixedHeight(rows * row_height + 2 * self.list.frameWidth() + 2)
        lay.addWidget(self.list)
        self.filter.textChanged.connect(self._apply_filter)
        self.filter.returnPressed.connect(self._accept_current)
        self.list.itemActivated.connect(lambda _i: self._accept_current())
        self.list.itemClicked.connect(lambda _i: self._accept_current())
        self.filter.installEventFilter(self)
        self.filter.setFocus()

    def visible_labels(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count()) if not self.list.item(i).isHidden()]

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        first = None
        for i in range(self.list.count()):
            item = self.list.item(i)
            label = item.text().lower()
            hide = bool(needle) and needle not in label
            item.setHidden(hide)
            if not hide and first is None:
                first = item
        # Prefer an entry whose name starts with what was typed.
        if needle:
            for i in range(self.list.count()):
                item = self.list.item(i)
                if not item.isHidden() and item.text().lower().startswith(needle):
                    first = item
                    break
        cur = self.list.currentItem()
        if needle or cur is None or cur.isHidden():
            self.list.setCurrentItem(first)

    def _accept_current(self) -> None:
        item = self.list.currentItem()
        if item is None or item.isHidden():
            return
        self.chosen = item.data(Qt.UserRole)
        self.accept()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        """Up and down in the filter box move through the list."""
        if obj is self.filter and event.type() == event.Type.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            visible = [self.list.item(i) for i in range(self.list.count()) if not self.list.item(i).isHidden()]
            if visible:
                cur = self.list.currentItem()
                idx = visible.index(cur) if cur in visible else -1
                idx = idx + (1 if event.key() == Qt.Key_Down else -1)
                self.list.setCurrentItem(visible[max(0, min(len(visible) - 1, idx))])
            return True
        return super().eventFilter(obj, event)

    def show_at_cursor(self) -> None:
        self.adjustSize()
        pos = QCursor.pos() + QPoint(8, 8)
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            pos.setX(max(screen.left(), min(pos.x(), screen.right() - self.width())))
            pos.setY(max(screen.top(), min(pos.y(), screen.bottom() - self.height())))
        self.move(pos)


class ShortcutController:
    """Adds the quick pickers, number-key shortcuts and the shortcut list to the window."""

    def __init__(self, window) -> None:
        self.window = window

    # ---- install ------------------------------------------------------------------
    def install(self, tools_menu, icons_menu, view_menu) -> None:
        w = self.window
        tools_menu.addSeparator()
        w._act(tools_menu, "Pick &terrain…", self.pick_terrain, "T")
        number_menu = tools_menu.addMenu("Terrain by &number")
        number_menu.setProperty("summary", ("1 … 9, 0", "Paint with the 1st … 10th terrain in the list"))
        for n, key in enumerate(NUMBER_KEYS):
            w._act(number_menu, f"Terrain {n + 1}", lambda _=False, n=n: self.terrain_by_number(n), key)

        icons_menu.addSeparator()
        w._act(icons_menu, "Pick icon type to &place…", self.pick_icon_type, "I")
        w._act(icons_menu, "Pick &owner for new icons…", self.pick_owner, "O")
        owner_menu = icons_menu.addMenu("Owner by n&umber")
        owner_menu.setProperty("summary", ("Alt+1 … Alt+9, Alt+0", "Owner for new icons: the 1st … 9th player, or no owner"))
        w._act(owner_menu, "No owner", lambda: self.owner_by_number(-1), "Alt+0")
        for n, key in enumerate(NUMBER_KEYS[:9]):
            w._act(owner_menu, f"Player {n + 1}", lambda _=False, n=n: self.owner_by_number(n), f"Alt+{key}")

        view_menu.addSeparator()
        w._act(view_menu, "Pick &vision view…", self.pick_vision_view, "V")

        help_menu = w.menuBar().addMenu("&Help")
        w._act(help_menu, "&Keyboard shortcuts", self.show_shortcuts, QKeySequence.HelpContents)

    # ---- pickers ------------------------------------------------------------------
    def run_picker(self, picker: QuickPicker):
        """Show a picker and return what was chosen, or None. Tests replace this."""
        picker.show_at_cursor()
        if picker.exec() != QDialog.Accepted:
            return None
        return picker.chosen

    def _terrain_entries(self) -> list[tuple]:
        from hexmap.ui.terrain_dialog import swatch

        entries = []
        for n, t in enumerate(self.window.world.terrain_types.values()):
            label = f"{NUMBER_KEYS[n]}  {t.name}" if n < len(NUMBER_KEYS) else f"    {t.name}"
            entries.append((swatch(t.color), label, t.id))
        return entries

    def pick_terrain(self) -> None:
        w = self.window
        picker = QuickPicker("Paint with terrain", self._terrain_entries(), w.map_view.terrain_id, w)
        tid = self.run_picker(picker)
        if tid is not None:
            self.choose_terrain(tid)

    def terrain_by_number(self, n: int) -> None:
        ids = list(self.window.world.terrain_types)
        if n < len(ids):
            self.choose_terrain(ids[n])

    def choose_terrain(self, tid: str) -> None:
        """Like clicking the terrain in the sidebar: the Select tool turns into the brush."""
        w = self.window
        w.select_terrain(tid)
        if w.map_view.tool is Tool.SELECT:
            w.set_tool(Tool.BRUSH)
        w.statusBar().showMessage(f"Painting with {w.world.terrain_types[tid].name}", 3000)

    def pick_icon_type(self) -> None:
        icons = self.window.icons
        entries = [(icons.images.qicon(t, 20, t.hidden_by_default), t.name, t.id) for t in icons.types().values()]
        tid = self.run_picker(QuickPicker("Place icon", entries, icons.layer.placing, self.window))
        if tid is not None:
            icons._start_placing(tid)

    def _owner_combo(self):
        return self.window.icons.owner_combo

    def pick_owner(self) -> None:
        combo = self._owner_combo()
        entries = [(combo.itemIcon(i), combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]
        # None is "No owner", which is a real choice, so mark it apart from a cancel.
        entries = [(icon, label, data if data is not None else "") for icon, label, data in entries]
        current = combo.currentData()
        chosen = self.run_picker(QuickPicker("Owner of new icons", entries, current if current is not None else "",
                                             self.window))
        if chosen is not None:
            self.set_owner(chosen or None)

    def owner_by_number(self, n: int) -> None:
        """n = -1 for no owner, else the nth player."""
        combo = self._owner_combo()
        if n < 0:
            self.set_owner(None)
        elif n + 1 < combo.count():
            self.set_owner(combo.itemData(n + 1))

    def set_owner(self, player_id: str | None) -> None:
        icons = self.window.icons
        icons.set_place_owner(player_id)
        icons._on_placing_changed(icons.layer.placing)  # refresh the "Placing X (owner)" hint
        self.window.statusBar().showMessage(f"New icons go to: {self._owner_combo().currentText()}", 3000)

    def pick_vision_view(self) -> None:
        combo = self.window.vision_combo
        entries = [(combo.itemIcon(i), combo.itemText(i), combo.itemData(i) or "") for i in range(combo.count())]
        current = combo.currentData() or ""
        chosen = self.run_picker(QuickPicker("Vision view", entries, current, self.window))
        if chosen is not None:
            self.window.players.set_viewer(chosen or None)

    # ---- shortcut list ----------------------------------------------------------------
    def shortcut_rows(self) -> list[tuple[str, str, str]]:
        """(menu, keys, what it does) for every shortcut, menus first."""
        rows: list[tuple[str, str, str]] = []

        def walk(menu, top: str) -> None:
            for a in menu.actions():
                if a.menu() is not None:
                    summary = a.menu().property("summary")
                    if summary:
                        rows.append((top, *summary))
                    else:
                        walk(a.menu(), top)
                    continue
                keys = [s.toString(QKeySequence.NativeText) for s in a.shortcuts() if not s.isEmpty()]
                if keys:
                    text = a.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
                    rows.append((top, " or ".join(keys), text))

        for a in self.window.menuBar().actions():
            if a.menu() is not None:
                walk(a.menu(), a.text().replace("&", ""))
        rows += EXTRA_SHORTCUTS
        return rows

    def show_shortcuts(self) -> None:
        dlg = ShortcutsDialog(self.shortcut_rows(), self.window)
        dlg.exec()


class ShortcutsDialog(QDialog):
    def __init__(self, rows, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        lay = QVBoxLayout(self)
        table = QTableWidget(len(rows), 3)
        table.setHorizontalHeaderLabels(["Menu", "Keys", "Does"])
        table.verticalHeader().hide()
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionMode(QTableWidget.NoSelection)
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                table.setItem(r, c, QTableWidgetItem(text))
        table.resizeColumnsToContents()
        table.resizeRowsToContents()
        table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(table)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.table = table
        self.resize(620, 560)

