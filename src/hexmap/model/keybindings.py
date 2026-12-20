"""The keys the GM has changed, stored as JSON in the user's config folder.

Only changes are stored: {action id: [key, ...]} with keys written the portable
Qt way ("Ctrl+Shift+N"). An empty list means the action has no key. Actions not in
the file keep their built-in keys, so new shortcuts in later versions still work."""

from __future__ import annotations

import json
from pathlib import Path

from hexmap.model.app_settings import config_dir


def keybindings_path() -> Path:
    return config_dir() / "keybindings.json"


def load_keybindings() -> dict[str, list[str]]:
    try:
        data = json.loads(keybindings_path().read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, list[str]] = {}
    for action_id, keys in data.items():
        if isinstance(action_id, str) and isinstance(keys, list):
            out[action_id] = [k for k in keys if isinstance(k, str) and k]
    return out


def save_keybindings(bindings: dict[str, list[str]]) -> None:
    path = keybindings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(bindings, indent=2, sort_keys=True), "utf-8")


def changed_bindings(current: dict[str, list[str]], defaults: dict[str, list[str]]) -> dict[str, list[str]]:
    """Only the actions whose keys differ from the built-in ones."""
    return {aid: keys for aid, keys in current.items() if keys != defaults.get(aid, [])}


def find_clash(bindings: dict[str, list[str]], key: str, except_id: str | None = None) -> str | None:
    """The action that already uses this key, if any."""
    for aid, keys in bindings.items():
        if aid != except_id and key in keys:
            return aid
    return None
