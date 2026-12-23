"""Subfolders of the GM's icons and patterns folders, which the app shows as groups.

A group is a folder path relative to the top folder, written with "/" on every
system: "animal" or "animal/big_cats".
"""

from __future__ import annotations

from pathlib import Path

from hexmap.model.icons import clean_group


def list_subfolders(root: Path) -> list[str]:
    """Every subfolder of *root* at any depth, hidden ones skipped, in name order."""
    if not root.is_dir():
        return []
    out = []
    for p in root.rglob("*"):
        rel = p.relative_to(root)
        if p.is_dir() and not any(part.startswith(".") for part in rel.parts):
            out.append(rel.as_posix())
    return sorted(out, key=str.lower)


def create_subfolder(root: Path, parent: str, name: str) -> str:
    """Make the folder *name* inside the group *parent* ("" for the top) and return its
    group. Names are tidied the same way as icon ids: "Big Cats" -> "big_cats"."""
    leaf = clean_group(name)
    if not leaf:
        raise ValueError("Give the folder a name.")
    group = "/".join(g for g in (clean_group(parent), leaf) if g)
    root.joinpath(*group.split("/")).mkdir(parents=True, exist_ok=True)
    return group
