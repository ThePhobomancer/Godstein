"""Offscreen tests of the keyboard shortcuts: select, terrain by number, the quick
pickers for terrain, icon types, owners and the vision view, and the shortcut list."""

import pytest

pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtWidgets import QDialog  # noqa: E402

from hexmap.model.players import Player  # noqa: E402
from hexmap.model.world import Icon, World  # noqa: E402
from hexmap.ui import icon_panel, shortcuts  # noqa: E402
from hexmap.ui.map_view import Tool  # noqa: E402
from hexmap.ui.shortcuts import QuickPicker  # noqa: E402


@pytest.fixture
def window(window, qtbot, monkeypatch):
    monkeypatch.setattr(icon_panel.IconDialog, "exec", lambda self: QDialog.Rejected)
    window.set_world(World(12, 10), None)
    window.world.players = [Player("p1", "Alice", vision=2), Player("p2", "Bob", vision=2)]
    window._refresh_all()
    window.activateWindow()
    window.map_view.setFocus()
    qtbot.waitUntil(lambda: window.map_view.hasFocus())
    return window


def press(qtbot, window, key, modifier=Qt.NoModifier, widget=None):
    qtbot.keyClick(widget or window.map_view, key, modifier)


def answer_picker(monkeypatch, window, choose):
    """Make the next quick picker answer with choose(picker) instead of waiting."""
    seen = []

    def run(picker):
        seen.append(picker)
        return choose(picker)

    monkeypatch.setattr(window.shortcuts, "run_picker", run)
    return seen


def test_s_and_esc_switch_to_select(window, qtbot):
    window.set_tool(Tool.BRUSH)
    press(qtbot, window, Qt.Key_S)
    assert window.map_view.tool is Tool.SELECT
    window.set_tool(Tool.FILL)
    press(qtbot, window, Qt.Key_Escape)
    assert window.map_view.tool is Tool.SELECT


def test_s_stops_placing_icons(window, qtbot):
    window.icons._start_placing("town")
    press(qtbot, window, Qt.Key_S)
    assert window.icons.layer.placing is None


def test_number_keys_pick_terrain_and_turn_select_into_brush(window, qtbot):
    ids = list(window.world.terrain_types)
    press(qtbot, window, Qt.Key_2)
    assert window.map_view.terrain_id == ids[1]
    assert window.map_view.tool is Tool.BRUSH
    assert window.terrain_list.currentItem().data(Qt.UserRole) == ids[1]
    window.set_tool(Tool.FILL)
    press(qtbot, window, Qt.Key_1)
    assert window.map_view.terrain_id == ids[0]
    assert window.map_view.tool is Tool.FILL  # a terrain tool stays as it is


def test_number_past_the_list_does_nothing(window):
    window.select_terrain(next(iter(window.world.terrain_types)))
    before = window.map_view.terrain_id
    window.shortcuts.terrain_by_number(len(window.world.terrain_types))
    assert window.map_view.terrain_id == before


def test_typing_in_a_number_box_does_not_pick_terrain(window, qtbot):
    spin = window.round_spin
    spin.setFocus()
    qtbot.waitUntil(spin.hasFocus)
    spin.selectAll()
    before = window.map_view.terrain_id
    qtbot.keyClicks(spin, "7")
    assert spin.text().endswith("7")
    assert window.map_view.terrain_id == before


def test_t_picks_terrain_from_a_list(window, qtbot, monkeypatch):
    ids = list(window.world.terrain_types)
    seen = answer_picker(monkeypatch, window, lambda p: ids[3])
    press(qtbot, window, Qt.Key_T)
    assert len(seen) == 1 and seen[0].list.count() == len(ids)
    assert seen[0].list.item(0).text().startswith("1")
    assert window.map_view.terrain_id == ids[3]
    assert window.map_view.tool is Tool.BRUSH


def test_cancelled_picker_changes_nothing(window, qtbot, monkeypatch):
    answer_picker(monkeypatch, window, lambda p: None)
    press(qtbot, window, Qt.Key_T)
    press(qtbot, window, Qt.Key_I)
    press(qtbot, window, Qt.Key_O)
    assert window.map_view.tool is Tool.SELECT
    assert window.icons.layer.placing is None
    assert window.icons.owner_combo.currentData() is None


def test_i_picks_an_icon_type_to_place(window, qtbot, monkeypatch):
    window.set_tool(Tool.BRUSH)
    answer_picker(monkeypatch, window, lambda p: "scout")
    press(qtbot, window, Qt.Key_I)
    assert window.icons.layer.placing == "scout"
    assert window.map_view.tool is Tool.SELECT


def test_o_picks_the_owner_including_no_owner(window, qtbot, monkeypatch):
    seen = answer_picker(monkeypatch, window, lambda p: "p2")
    press(qtbot, window, Qt.Key_O)
    assert window.icons.owner_combo.currentData() == "p2"
    assert seen[0].visible_labels() == ["No owner", "Alice", "Bob"]
    answer_picker(monkeypatch, window, lambda p: "")  # "No owner"
    press(qtbot, window, Qt.Key_O)
    assert window.icons.owner_combo.currentData() is None


def test_alt_numbers_pick_the_owner(window, qtbot):
    press(qtbot, window, Qt.Key_2, Qt.AltModifier)
    assert window.icons.owner_combo.currentData() == "p2"
    press(qtbot, window, Qt.Key_1, Qt.AltModifier)
    assert window.icons.owner_combo.currentData() == "p1"
    press(qtbot, window, Qt.Key_5, Qt.AltModifier)  # no fifth player: unchanged
    assert window.icons.owner_combo.currentData() == "p1"
    press(qtbot, window, Qt.Key_0, Qt.AltModifier)
    assert window.icons.owner_combo.currentData() is None


def test_owner_shortcut_updates_the_placing_hint(window, qtbot):
    window.icons._start_placing("town")
    press(qtbot, window, Qt.Key_1, Qt.AltModifier)
    assert "Alice" in window.icons.place_hint.text()
    assert window.icons.layer.placing == "town"


def test_v_picks_the_vision_view(window, qtbot, monkeypatch):
    answer_picker(monkeypatch, window, lambda p: "p1")
    press(qtbot, window, Qt.Key_V)
    assert window.vision_combo.currentData() == "p1"
    answer_picker(monkeypatch, window, lambda p: "")  # back to the GM view
    press(qtbot, window, Qt.Key_V)
    assert window.vision_combo.currentData() is None


def test_enter_opens_the_selected_icon(window, qtbot, monkeypatch):
    window.world.icons = [Icon(1, "town", 3, 3)]
    window.icons.refresh()
    window.icons.layer.select(1, window.map_view)
    window.icons._refresh_buttons()
    opened = []
    monkeypatch.setattr(icon_panel.IconDialog, "exec", lambda self: opened.append(1) or QDialog.Rejected)
    press(qtbot, window, Qt.Key_Return)
    assert opened == [1]


def test_quick_picker_filters_and_chooses(qtbot):
    entries = [(None, "Ocean", "ocean"), (None, "Plains", "plains"), (None, "Mountains", "mountains")]
    picker = QuickPicker("Terrain", entries, "plains")
    qtbot.addWidget(picker)
    assert picker.list.currentItem().text() == "Plains"
    qtbot.keyClicks(picker.filter, "mou")
    assert picker.visible_labels() == ["Mountains"]
    qtbot.keyClick(picker.filter, Qt.Key_Return)
    assert picker.chosen == "mountains" and picker.result() == QDialog.Accepted


def test_quick_picker_prefers_names_starting_with_the_text(qtbot):
    entries = [(None, "Mountains", "m"), (None, "Ocean", "o")]
    picker = QuickPicker("Terrain", entries)
    qtbot.addWidget(picker)
    qtbot.keyClicks(picker.filter, "o")  # both contain "o"
    assert picker.list.currentItem().text() == "Ocean"
    qtbot.keyClick(picker.filter, Qt.Key_Up)
    assert picker.list.currentItem().text() == "Mountains"


def test_shortcut_list_shows_the_new_keys(window):
    rows = window.shortcuts.shortcut_rows()
    keys = {(r[1], r[2]) for r in rows}
    for wanted in [("S or Esc", "Select"), ("T", "Pick terrain…"), ("I", "Pick icon type to place…"),
                   ("O", "Pick owner for new icons…"), ("V", "Pick vision view…")]:
        assert wanted in keys
    assert any(r[1].startswith("Alt+1") for r in rows)
    assert any(r[1].startswith("1 ") for r in rows)
    assert len(rows) > len(shortcuts.EXTRA_SHORTCUTS) + 20


def test_no_two_actions_share_a_shortcut(window):
    """A clash makes Qt ignore the key for both actions."""
    seen = {}
    for a in window.findChildren(type(window.undo_action)):
        for s in a.shortcuts():
            key = s.toString(QKeySequence.PortableText)
            if key:
                assert key not in seen, f"{key} is on both {seen[key]!r} and {a.text()!r}"
                seen[key] = a.text()


# ---- changing keys --------------------------------------------------------------------------
from hexmap.model.keybindings import keybindings_path, load_keybindings  # noqa: E402
from hexmap.ui.shortcuts import KeyBindingsDialog  # noqa: E402


@pytest.fixture
def keys_dialog(window, qtbot, monkeypatch):
    """Opening F1 gives a dialog that the test drives, then OK or Cancel."""
    holder = {}

    def open_dialog(edit, accept=True, confirm=True):
        def fake_exec(self):
            monkeypatch.setattr(self, "confirm", lambda question: holder.setdefault("asked", question) and confirm)
            edit(self)
            holder["dialog"] = self
            return QDialog.Accepted if accept else QDialog.Rejected

        monkeypatch.setattr(KeyBindingsDialog, "exec", fake_exec)
        window.shortcuts.show_shortcuts()
        return holder

    return open_dialog


def test_rebind_select_to_another_key(window, qtbot, keys_dialog):
    keys_dialog(lambda d: d.set_keys("Tools/select", ["Q"]))
    window.set_tool(Tool.BRUSH)
    press(qtbot, window, Qt.Key_S)
    assert window.map_view.tool is Tool.BRUSH  # S no longer selects
    press(qtbot, window, Qt.Key_Q)
    assert window.map_view.tool is Tool.SELECT
    assert load_keybindings() == {"Tools/select": ["Q"]}  # only the change is saved
    assert "(Q)" in window.tool_buttons[Tool.SELECT].toolTip()


def test_cancel_keeps_the_old_keys(window, qtbot, keys_dialog):
    keys_dialog(lambda d: d.set_keys("Tools/select", ["Q"]), accept=False)
    assert window.shortcuts.key_text("Tools/select") == "S or Esc"
    assert not keybindings_path().exists()


def test_taking_a_used_key_asks_and_moves_it(window, qtbot, keys_dialog, monkeypatch):
    opened = answer_picker(monkeypatch, window, lambda p: None)
    held = keys_dialog(lambda d: d.set_keys("Tools/pick_terrain", ["B"]))
    assert "Brush" in held["asked"]
    assert window.shortcuts.key_text("Tools/pick_terrain") == "B"
    assert window.shortcuts.key_text("Tools/brush") == ""
    window.set_tool(Tool.FILL)
    press(qtbot, window, Qt.Key_B)
    assert window.map_view.tool is Tool.FILL  # B is the terrain picker now, not the brush
    assert len(opened) == 1


def test_saying_no_to_a_used_key_changes_nothing(window, keys_dialog):
    held = {}
    keys_dialog(lambda d: held.setdefault("ok", d.set_keys("Tools/pick_terrain", ["B"])), confirm=False)
    assert held["ok"] is False
    assert window.shortcuts.key_text("Tools/brush") == "B"
    assert window.shortcuts.key_text("Tools/pick_terrain") == "T"


def test_fixed_and_map_keys_cannot_be_taken(window, keys_dialog):
    results = []

    def edit(d):
        results.append(d.set_keys("Tools/pick_terrain", ["3"]))
        results.append(d.message.text())
        results.append(d.set_keys("Tools/pick_terrain", ["Left"]))
        results.append(d.message.text())

    keys_dialog(edit)
    assert results[0] is False and "can't be changed" in results[1]
    assert results[2] is False and "map" in results[3]
    assert window.shortcuts.key_text("Tools/pick_terrain") == "T"


def test_reset_all_puts_back_the_defaults(window, keys_dialog):
    keys_dialog(lambda d: d.set_keys("Tools/select", ["Q"]))

    def reset(d):
        d.reset_all()

    keys_dialog(reset)
    assert window.shortcuts.key_text("Tools/select") == "S or Esc"
    assert load_keybindings() == {}


def test_saved_keys_load_in_a_new_window(window, qtbot, keys_dialog):
    from hexmap.ui.main_window import MainWindow

    keys_dialog(lambda d: d.set_keys("Icons/pick_icon_type_to_place", ["Ctrl+Shift+I", "J"]))
    other = MainWindow()
    qtbot.addWidget(other)
    assert other.shortcuts.key_text("Icons/pick_icon_type_to_place") == "Ctrl+Shift+I or J"


def test_a_key_can_be_added_to_a_command_without_one(window, keys_dialog, monkeypatch):
    called = []
    monkeypatch.setattr(window, "resize_map", lambda: called.append(1))
    keys_dialog(lambda d: d.set_keys("Map/resize", ["Ctrl+Shift+E"]))
    assert window.shortcuts.key_text("Map/resize") == "Ctrl+Shift+E"


def test_enter_on_the_keypad_follows_return(window, keys_dialog):
    action = window.icons.edit_action
    assert {k.toString() for k in action.shortcuts()} >= {"Return", "Enter"}
    keys_dialog(lambda d: d.set_keys("Icons/edit_selected_icon", ["Ctrl+E"]))
    assert {k.toString() for k in action.shortcuts()} == {"Ctrl+E"}


def test_a_broken_keys_file_is_ignored(window, qtbot):
    from hexmap.ui.main_window import MainWindow

    keybindings_path().parent.mkdir(parents=True, exist_ok=True)
    keybindings_path().write_text("{not json", "utf-8")
    other = MainWindow()
    qtbot.addWidget(other)
    assert other.shortcuts.key_text("Tools/select") == "S or Esc"


def test_unknown_actions_in_the_keys_file_are_ignored(window, qtbot):
    from hexmap.ui.main_window import MainWindow

    keybindings_path().parent.mkdir(parents=True, exist_ok=True)
    keybindings_path().write_text('{"Gone/old_command": ["Q"], "Tools/fill": ["G"]}', "utf-8")
    other = MainWindow()
    qtbot.addWidget(other)
    assert other.shortcuts.key_text("Tools/fill") == "G"


def test_dialog_lists_fixed_rows_greyed_and_not_editable(window, qtbot):
    dlg = KeyBindingsDialog(window.shortcuts, window)
    qtbot.addWidget(dlg)
    texts = [dlg.table.item(r, 2).text() for r in range(dlg.table.rowCount())]
    assert any("(fixed)" in t for t in texts)
    fixed_row = next(r for r, t in enumerate(texts) if "(fixed)" in t)
    dlg.table.setCurrentCell(fixed_row, 0)
    assert not dlg.edit_box.isEnabled()
    dlg.select("Tools/select")
    assert dlg.edit_box.isEnabled()
    assert dlg.key_edits[0].keySequence().toString() == "S"
    assert dlg.key_edits[1].keySequence().toString() == "Esc"
    dlg.filter.setText("vision")
    shown = [dlg.table.item(r, 1).text() for r in range(dlg.table.rowCount()) if not dlg.table.isRowHidden(r)]
    assert shown and all("vision" in s.lower() for s in shown)
