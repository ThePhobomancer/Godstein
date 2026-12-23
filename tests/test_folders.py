"""Icon and pattern subfolders: found at any depth, shown as groups, made from the app."""

import json

import pytest

from hexmap.model.folders import create_subfolder, list_subfolders
from hexmap.model.icons import (
    IconType, clean_group, group_of, group_title, load_icon_folder, load_library, sort_types, type_groups,
    unique_type_id, user_icons_dir, write_icon_type,
)
from hexmap.model.patterns import available_patterns, import_pattern, pattern_label, user_patterns_dir

PNG = b"\x89PNG\r\n\x1a\n fake"


def _icon(folder, rel, name):
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".json").write_text(json.dumps({"name": name}))
    path.with_suffix(".png").write_bytes(PNG)


def test_icons_in_subfolders_are_found_with_their_folder_in_the_id(tmp_path):
    _icon(tmp_path, "wolf", "Grey wolf")
    _icon(tmp_path, "animal/wolf", "Wolf")
    _icon(tmp_path, "animal/big_cats/lion", "Lion")
    _icon(tmp_path, ".hidden/ghost", "Ghost")
    types, problems = load_icon_folder(tmp_path)
    assert set(types) == {"wolf", "animal/wolf", "animal/big_cats/lion"}  # no clash, hidden skipped
    assert types["animal/wolf"].image_data == PNG and not problems
    assert group_of("animal/big_cats/lion") == "animal/big_cats"
    assert group_title("animal/big_cats") == "Animal / Big cats"
    ordered = list(sort_types(types))
    assert ordered[0] == "wolf"  # top level first, then each group
    assert type_groups(types) == ["", "animal", "animal/big_cats"]


def test_user_subfolder_icons_join_the_built_in_ones(tmp_path):
    _icon(tmp_path, "animal/wolf", "Wolf")
    lib, _ = load_library(tmp_path)
    assert "animal/wolf" in lib and "town" in lib


def test_new_icon_types_are_saved_in_their_folder(tmp_path):
    tid = unique_type_id("Wolf", {"animal/wolf"}, "Animal")
    assert tid == "animal/wolf_2"
    write_icon_type(tmp_path, IconType(tid, "Wolf", image_name="x.png", image_data=PNG))
    assert (tmp_path / "animal" / "wolf_2.json").exists() and (tmp_path / "animal" / "wolf_2.png").exists()
    assert "animal/wolf_2" in load_icon_folder(tmp_path)[0]


def test_folder_names_are_tidied_and_made_on_disk(tmp_path):
    assert clean_group(" Animals / Big Cats ") == "animals/big_cats"
    assert clean_group("a\\b") == "a/b"
    assert create_subfolder(tmp_path, "", "Animals") == "animals"
    assert create_subfolder(tmp_path, "animals", "Big Cats") == "animals/big_cats"
    assert (tmp_path / "animals" / "big_cats").is_dir()
    (tmp_path / ".git").mkdir()
    assert list_subfolders(tmp_path) == ["animals", "animals/big_cats"]
    with pytest.raises(ValueError):
        create_subfolder(tmp_path, "", "  ")


def test_patterns_in_subfolders(tmp_path):
    folder = user_patterns_dir() / "animal"
    folder.mkdir(parents=True)
    (folder / "big_fur.png").write_bytes(PNG)
    assert "animal/big_fur" in available_patterns()
    assert pattern_label("animal/big_fur") == "big fur"
    src = tmp_path / "scales.png"
    src.write_bytes(PNG)
    assert import_pattern(src, "animal/reptile") == "animal/reptile/scales"
    assert (user_patterns_dir() / "animal" / "reptile" / "scales.png").exists()
    assert "animal/reptile/scales" in available_patterns()


# ---- in the app ---------------------------------------------------------------------------
pytest.importorskip("pytestqt")


def test_add_icon_type_into_a_new_folder(window, monkeypatch, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog

    from hexmap.ui import folder_dialogs, icon_dialogs, icon_panel

    img = tmp_path / "wolf.svg"
    img.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>')

    def fake_folder_exec(dlg):
        dlg.name_edit.setText("Animals")
        dlg._accept()
        return QDialog.Accepted

    def fake_exec(dlg):
        assert dlg.load_image_file(img)
        dlg.name_edit.setText("Wolf")
        dlg._new_folder()  # makes animals and picks it
        assert dlg.group() == "animals"
        return QDialog.Accepted

    monkeypatch.setattr(folder_dialogs.NewFolderDialog, "exec", fake_folder_exec)
    monkeypatch.setattr(icon_panel.IconTypeDialog, "exec", fake_exec)
    window.icons.import_type()
    assert (user_icons_dir() / "animals" / "wolf.json").exists()
    assert window.icons.layer.placing == "animals/wolf"
    pal = window.icons.palette
    texts = [pal.item(i).text() for i in range(pal.count())]
    head = texts.index("Animals")
    assert pal.item(head).flags() == Qt.NoItemFlags and pal.item(head).data(Qt.UserRole) is None
    assert texts[head + 1] == "Wolf"
    window.icons._on_palette_click(pal.item(head))  # a heading does nothing
    assert window.icons.layer.placing == "animals/wolf"
    assert icon_dialogs  # imported for the dialog class used above


def test_new_icon_folder_from_the_menu(window, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from hexmap.ui import folder_dialogs

    def fake_exec(dlg):
        dlg.name_edit.setText("Monsters")
        dlg._accept()
        return QDialog.Accepted

    monkeypatch.setattr(folder_dialogs.NewFolderDialog, "exec", fake_exec)
    assert window.icons.new_folder() == "monsters"
    assert (user_icons_dir() / "monsters").is_dir()
    assert "monsters" in window.icons.folders()


def test_pattern_list_is_grouped_by_folder(window, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QDialog, QMessageBox

    from hexmap.ui import folder_dialogs, terrain_dialog

    def fake_exec(dlg):
        dlg.name_edit.setText("Animal")
        dlg._accept()
        return QDialog.Accepted

    monkeypatch.setattr(folder_dialogs.NewFolderDialog, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.Ok)
    src = tmp_path / "fur.png"
    src.write_bytes(PNG)
    monkeypatch.setattr(terrain_dialog.QFileDialog, "getOpenFileName", lambda *a, **k: (str(src), ""))
    dlg = terrain_dialog.TerrainTypesDialog(window.world, window.do, parent=window)
    dlg._new_pattern_folder()
    assert dlg.pattern_folder.currentData() == "animal"
    dlg._add_pattern()
    assert (user_patterns_dir() / "animal" / "fur.png").exists()
    items = [(dlg.pattern.itemText(i), dlg.pattern.itemData(i)) for i in range(dlg.pattern.count())]
    head = [t for t, d in items].index("— Animal —")
    assert items[head][1] is None and items[head + 1] == ("    fur", "animal/fur")
    assert dlg.pattern.currentData() == "animal/fur"
