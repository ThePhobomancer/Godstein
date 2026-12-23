"""Keyboard shortcuts for choosing things without the mouse: terrain, icon types,
owners and the vision view. Quick pickers pop up a short list at the mouse that
you narrow by typing; number keys pick a terrain or an owner straight away.
F1 lists every shortcut in the app, and any of them can be changed there;
the changes are kept in keybindings.json in the config folder."""

from __future__ import annotations

import re

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor, QKeySequence
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from hexmap.model.keybindings import changed_bindings, find_clash, load_keybindings, save_keybindings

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
        w._act(help_menu, "&Keyboard shortcuts…", self.show_shortcuts, QKeySequence.HelpContents)
        self._collect()
        self.load()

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
        from hexmap.model.icons import group_of, group_title

        entries = [
            (icons.images.qicon(t, 20, t.hidden_by_default),
             f"{group_title(group_of(t.id))}: {t.name}" if group_of(t.id) else t.name, t.id)
            for t in icons.types().values()
        ]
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

    # ---- key bindings -------------------------------------------------------------
    def _collect(self) -> None:
        """Give every menu action a stable id and remember its built-in keys."""
        self.entries: list[BindingEntry] = []
        used: set[str] = set()

        def walk(menu, top: str, prefix: str, fixed: bool) -> None:
            for a in menu.actions():
                if a.isSeparator():
                    continue
                if a.menu() is not None:
                    sub = clean_text(a.text())
                    walk(a.menu(), top, f"{prefix}{slug(sub)}_", fixed or bool(a.menu().property("summary")))
                    continue
                text = clean_text(a.text())
                base = f"{top}/{prefix}{slug(text)}"
                aid, n = base, 2
                while aid in used:
                    aid, n = f"{base}_{n}", n + 1
                used.add(aid)
                label = f"{clean_text(menu.title())}: {text}" if prefix else text
                self.entries.append(BindingEntry(aid, top, label, a, action_keys(a), fixed))

        for a in self.window.menuBar().actions():
            if a.menu() is not None:
                walk(a.menu(), clean_text(a.text()), "", False)
        self.by_id = {e.id: e for e in self.entries}

    def defaults(self) -> dict[str, list[str]]:
        return {e.id: list(e.default_keys) for e in self.entries}

    def current(self) -> dict[str, list[str]]:
        return {e.id: e.keys() for e in self.entries}

    def apply(self, bindings: dict[str, list[str]]) -> None:
        """Set every action's keys: given ones, else built-in ones. Fixed keys never change."""
        for e in self.entries:
            keys = e.default_keys if e.fixed else bindings.get(e.id, e.default_keys)
            e.action.setShortcuts([QKeySequence(k) for k in with_keypad_enter(keys)])
        self.refresh_hints()

    def load(self) -> None:
        saved = load_keybindings()
        self.apply({aid: keys for aid, keys in saved.items() if aid in self.by_id})

    def save(self) -> None:
        save_keybindings(changed_bindings(self.current(), self.defaults()))

    def key_text(self, action_id: str) -> str:
        """The keys of an action for hints, like "S or Esc", or "" when it has none."""
        e = self.by_id.get(action_id) if hasattr(self, "by_id") else None
        if e is None:
            return ""
        return " or ".join(QKeySequence(k).toString(QKeySequence.NativeText) for k in e.keys())

    def refresh_hints(self) -> None:
        """Tooltips and labels that name keys follow the GM's own keys."""
        w = self.window

        def tip(text: str, action_id: str) -> str:
            keys = self.key_text(action_id)
            return f"{text} ({keys})" if keys else text

        for tool, (text, aid) in {
            Tool.SELECT: ("Click a hex to see its details", "Tools/select"),
            Tool.BRUSH: ("Click or drag to paint", "Tools/brush"),
            Tool.FILL: ("Change a connected area of the same terrain", "Tools/fill"),
            Tool.RECTANGLE: ("Drag a box to paint every hex inside it", "Tools/rectangle"),
        }.items():
            w.tool_buttons[tool].setToolTip(tip(text, aid))
        smaller, larger = self.key_text("Tools/smaller_brush"), self.key_text("Tools/larger_brush")
        w.radius_spin.setToolTip("Brush radius in hexes" + (f". Shortcuts: {smaller} and {larger}" if smaller and larger else ""))
        picker = self.key_text("Tools/pick_terrain")
        w.terrain_list.setToolTip(
            "Pick a terrain to paint with. Right-click a hex on the map to pick up its terrain. "
            "Shortcuts: 1 to 9 and 0 for the first ten" + (f", {picker} to pick from a list" if picker else "")
        )
        owner = self.key_text("Icons/pick_owner_for_new_icons")
        w.icons.owner_combo.setToolTip(
            "New icons you place get this owner. Shortcuts: "
            + (f"{owner} to pick, " if owner else "") + "Alt+1 to Alt+9 for a player, Alt+0 for no owner"
        )
        stop = self.key_text("Tools/select")
        w.icons.stop_action.setText("&Stop placing icons" + (f" ({stop})" if stop else ""))
        if w.world is not None and w.icons.layer.placing is not None:
            w.icons._on_placing_changed(w.icons.layer.placing)  # the hint names the stop key

    def shortcut_rows(self) -> list[tuple[str, str, str]]:
        """(menu, keys, what it does) for every shortcut, menus first."""
        rows: list[tuple[str, str, str]] = []
        for e in self.entries:
            if e.fixed:
                continue
            keys = self.key_text(e.id)
            if keys:
                rows.append((e.menu, keys, e.text))
        for a in self.window.menuBar().actions():
            if a.menu() is not None:
                for sub in a.menu().actions():
                    if sub.menu() is not None and sub.menu().property("summary"):
                        rows.append((clean_text(a.text()), *sub.menu().property("summary")))
        rows += EXTRA_SHORTCUTS
        return rows

    def show_shortcuts(self) -> None:
        dlg = KeyBindingsDialog(self, self.window)
        if dlg.exec() == QDialog.Accepted:
            self.apply(dlg.bindings)
            try:
                self.save()
            except OSError as exc:
                QMessageBox.warning(self.window, "Keyboard shortcuts", f"Could not save your keys: {exc}")


class BindingEntry:
    def __init__(self, action_id, menu, text, action, default_keys, fixed) -> None:
        self.id = action_id
        self.menu = menu
        self.text = text
        self.action = action
        self.default_keys = default_keys
        self.fixed = fixed  # number keys: shown, but not changed one by one

    def keys(self) -> list[str]:
        return action_keys(self.action)


def action_keys(action) -> list[str]:
    """An action's keys, with the keypad Enter left out when it only doubles Return."""
    keys = [k.toString(QKeySequence.PortableText) for k in action.shortcuts() if not k.isEmpty()]
    if "Return" in keys:
        keys = [k for k in keys if k != "Enter"]
    return keys


def with_keypad_enter(keys: list[str]) -> list[str]:
    """Return on the main keyboard also means Enter on the keypad."""
    return keys + ["Enter"] if "Return" in keys and "Enter" not in keys else list(keys)


def clean_text(text: str) -> str:
    text = text.replace("&&", "\0").replace("&", "").replace("\0", "&")
    text = re.sub(r"\s*\([^)]*\)\s*$", "", text)  # "Stop placing icons (S or Esc)"
    return text.strip()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower().replace("…", "")).strip("_")


class KeyBindingsDialog(QDialog):
    """Every menu command with its keys. Pick a row and press new keys to change them."""

    COLUMNS = ["Menu", "Does", "Keys"]

    def __init__(self, controller: ShortcutController, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        self.controller = controller
        self.bindings = controller.current()
        self.defaults = controller.defaults()
        self.entries = controller.entries
        lay = QVBoxLayout(self)
        intro = QLabel("Pick a command, then click a key box and press the keys you want. "
                       "Each command can have two keys.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Search commands or keys")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        lay.addWidget(self.filter)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.currentCellChanged.connect(lambda *_: self._load_row())
        lay.addWidget(self.table, 1)

        edit = QGroupBox("Keys for the selected command")
        el = QHBoxLayout(edit)
        self.key_edits = []
        for n in range(2):
            ke = QKeySequenceEdit()
            ke.setMaximumSequenceLength(1)
            ke.setClearButtonEnabled(True)
            ke.editingFinished.connect(lambda n=n: self._on_key_edited(n))
            self.key_edits.append(ke)
            el.addWidget(QLabel("Key" if n == 0 else "or"))
            el.addWidget(ke, 1)
        self.default_btn = QPushButton("Default")
        self.default_btn.setToolTip("Put back this command's built-in keys")
        self.default_btn.clicked.connect(self._reset_row)
        el.addWidget(self.default_btn)
        lay.addWidget(edit)
        self.edit_box = edit
        self.message = QLabel()
        self.message.setWordWrap(True)
        lay.addWidget(self.message)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.RestoreDefaults)
        buttons.button(QDialogButtonBox.RestoreDefaults).setText("Reset all to defaults")
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(self.reset_all)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self._fill_table()
        self.resize(680, 640)

    # ---- table ----------------------------------------------------------------------
    def _rows(self):
        """Editable commands, then the fixed number keys and mouse actions."""
        rows = [(e.id, e.menu, e.text) for e in self.entries if not e.fixed]
        for menu, keys, text in self.controller.shortcut_rows():
            if (menu, keys, text) in EXTRA_SHORTCUTS or "…" in keys:
                rows.append((None, menu, text, keys))
        return rows

    def _fill_table(self) -> None:
        rows = self._rows()
        self.table.setRowCount(len(rows))
        grey = self.palette().color(self.palette().ColorGroup.Disabled, self.palette().ColorRole.Text)
        for r, row in enumerate(rows):
            aid, menu, text = row[:3]
            keys = self._keys_text(aid) if aid else f"{row[3]}  (fixed)"
            for c, value in enumerate((menu, text, keys)):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, aid)
                if aid is None:
                    item.setForeground(grey)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        self.table.resizeRowsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setCurrentCell(0, 0)
        self._load_row()

    def _keys_text(self, aid: str) -> str:
        keys = self.bindings.get(aid, [])
        text = " or ".join(QKeySequence(k).toString(QKeySequence.NativeText) for k in keys)
        if keys != self.defaults.get(aid, []):
            text += "  (changed)" if text else "(none, changed)"
        return text

    def _refresh_keys_column(self) -> None:
        for r in range(self.table.rowCount()):
            aid = self.table.item(r, 0).data(Qt.UserRole)
            if aid:
                self.table.item(r, 2).setText(self._keys_text(aid))

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        for r in range(self.table.rowCount()):
            row_text = " ".join(self.table.item(r, c).text().lower() for c in range(3))
            self.table.setRowHidden(r, bool(needle) and needle not in row_text)

    def current_id(self) -> str | None:
        item = self.table.item(self.table.currentRow(), 0)
        return item.data(Qt.UserRole) if item else None

    def select(self, aid: str) -> None:
        for r in range(self.table.rowCount()):
            if self.table.item(r, 0).data(Qt.UserRole) == aid:
                self.table.setCurrentCell(r, 0)
                return
        raise KeyError(aid)

    def _load_row(self) -> None:
        aid = self.current_id()
        self.edit_box.setEnabled(aid is not None)
        keys = self.bindings.get(aid, []) if aid else []
        for n, ke in enumerate(self.key_edits):
            ke.blockSignals(True)
            ke.setKeySequence(QKeySequence(keys[n]) if n < len(keys) else QKeySequence())
            ke.blockSignals(False)
        self.message.setText("" if aid else "Number keys and mouse actions can't be changed here.")

    # ---- editing ----------------------------------------------------------------------
    def _on_key_edited(self, n: int) -> None:
        aid = self.current_id()
        if aid is None:
            return
        keys = [ke.keySequence().toString(QKeySequence.PortableText) for ke in self.key_edits]
        if not self.set_keys(aid, [k for k in keys if k]):
            self._load_row()

    def set_keys(self, aid: str, keys: list[str]) -> bool:
        """Give a command these keys. A key another command uses moves here if the GM agrees.
        Returns False if nothing changed."""
        keys = list(dict.fromkeys(k for k in keys if k))
        name = self.controller.by_id[aid].text
        for key in keys:
            shown = QKeySequence(key).toString(QKeySequence.NativeText)
            if key in RESERVED_KEYS:
                self.message.setText(f"{shown} moves and zooms the map, so it can't be used.")
                return False
            other = find_clash(self.bindings, key, except_id=aid)
            if other is None:
                continue
            other_entry = self.controller.by_id[other]
            if other_entry.fixed:
                self.message.setText(f"{shown} is already {other_entry.text}, which can't be changed.")
                return False
            if not self.confirm(f"{shown} is already used for \u201c{other_entry.text}\u201d.\n\n"
                                f"Use it for \u201c{name}\u201d instead?"):
                return False
            self.bindings[other] = [k for k in self.bindings[other] if k != key]
        self.bindings[aid] = keys
        self.message.setText("")
        self._refresh_keys_column()
        self._load_row()
        return True

    def confirm(self, question: str) -> bool:
        return QMessageBox.question(self, "Key already in use", question) == QMessageBox.Yes

    def _reset_row(self) -> None:
        aid = self.current_id()
        if aid is not None:
            self.set_keys(aid, self.defaults.get(aid, []))

    def reset_all(self) -> None:
        self.bindings = dict(self.defaults)
        self.message.setText("Every command has its built-in keys again. Press OK to keep that.")
        self._refresh_keys_column()
        self._load_row()


# Keys the map itself uses: arrows scroll, + and - zoom.
RESERVED_KEYS = {"Left", "Right", "Up", "Down", "+", "=", "-"}
