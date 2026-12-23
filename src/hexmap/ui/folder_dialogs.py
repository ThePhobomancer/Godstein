"""Small dialogs for making and choosing subfolders of the icons and patterns folders."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QMessageBox, QVBoxLayout

from hexmap.model.folders import create_subfolder
from hexmap.model.icons import group_title

TOP = "(top level)"


def folder_combo(folders: list[str], current: str = "") -> QComboBox:
    """A list of "(top level)" and every folder, shown as "Animal / Big cats"."""
    combo = QComboBox()
    combo.addItem(TOP, "")
    for g in folders:
        if g:
            combo.addItem(group_title(g), g)
    combo.setCurrentIndex(max(0, combo.findData(current)))
    return combo


class NewFolderDialog(QDialog):
    """Name a new folder and pick the folder it goes inside."""

    def __init__(self, what: str, root: Path, folders: list[str], parent_group: str = "", parent=None) -> None:
        super().__init__(parent)
        self.root = root
        self.group = ""
        self.setWindowTitle(f"New {what} folder")
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("for example: animals")
        self.parent_combo = folder_combo(folders, parent_group)
        form.addRow("Folder name", self.name_edit)
        form.addRow("Inside", self.parent_combo)
        note = QLabel(f"Each folder shows as its own group. Folders can go inside folders. "
                      f"The folder is made in {root}.")
        note.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addWidget(buttons)

    def _accept(self) -> None:
        try:
            self.group = create_subfolder(self.root, self.parent_combo.currentData(), self.name_edit.text())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Could not make the folder", str(exc))
            return
        self.accept()
