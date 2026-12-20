"""The parts of exporting that need no drawing: file names, what area to crop to,
which remembered areas get a round number, where that number goes, and which way
each remembered area's hatching runs."""

from __future__ import annotations

import re
import unicodedata
from collections import deque

from hexmap.model.geometry import hex_center
from hexmap.model.hexgrid import neighbours
from hexmap.model.world import World

Hex = tuple[int, int]
FORMATS = ("png", "pdf", "jpg")  # the first is the default
CROP_MARGIN = 1  # hexes of margin around what a player sees or remembers
# Directions of the remembered-hex hatching, in degrees. Every area gets the first one
# unless it touches another remembered area, then areas that touch get different ones.
# Four always do on a hex map; the rest are spares for the odd case they do not.
HATCH_ANGLES = (45, 135, 0, 90, 22, 112, 67, 157)


def clean_name(name: str) -> str:
    """A player name made safe for a file name on Windows and Linux."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", s.strip()).strip("_.")
    if s.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        s = f"_{s}"
    return s[:60] or "player"


def world_folder_name(world_name: str) -> str:
    return clean_name(world_name) if world_name.strip() else "world"


def world_map_filename(world_name: str, rnd: int, fmt: str) -> str:
    return f"{world_folder_name(world_name)}_{rnd}_world.{fmt}"


def export_filename(world_name: str, rnd: int, name: str, fmt: str, taken: set[str] | None = None) -> str:
    """Eldoria_3_Alice.pdf; names that clean up the same get _2, _3, …"""
    base = f"{world_folder_name(world_name)}_{rnd}_{clean_name(name)}"
    taken = taken if taken is not None else set()
    fname, n = f"{base}.{fmt}", 2
    while fname.lower() in taken:
        fname, n = f"{base}_{n}.{fmt}", n + 1
    taken.add(fname.lower())
    return fname


def crop_range(world: World, hexes: set[Hex] | None) -> tuple[int, int, int, int]:
    """Inclusive (c0, r0, c1, r1) around the hexes plus a margin; the whole map for None."""
    if not hexes:
        return 0, 0, world.width - 1, world.height - 1
    cols = [c for c, _ in hexes]
    rows = [r for _, r in hexes]
    m = CROP_MARGIN
    return (
        max(0, min(cols) - m), max(0, min(rows) - m),
        min(world.width - 1, max(cols) + m), min(world.height - 1, max(rows) + m),
    )


def remembered_areas(world: World, remembered: dict[Hex, int]) -> list[tuple[int, list[Hex]]]:
    """Connected areas of remembered hexes that were last seen in the same round,
    largest first: each gets its round number written inside it once."""
    seen: set[Hex] = set()
    areas = []
    for start in sorted(remembered):
        if start in seen:
            continue
        rnd = remembered[start]
        area, queue = [], deque([start])
        seen.add(start)
        while queue:
            h = queue.popleft()
            area.append(h)
            for n in neighbours(world, *h):
                if n not in seen and remembered.get(n) == rnd:
                    seen.add(n)
                    queue.append(n)
        areas.append((rnd, area))
    areas.sort(key=lambda a: (-len(a[1]), a[0]))
    return areas


def area_hatch_angles(world: World, areas: list[tuple[int, list[Hex]]]) -> list[int]:
    """The hatching direction of each area (same order as *areas*), so that two
    remembered areas that touch never share one and stay easy to tell apart."""
    owner = {h: i for i, (_, area) in enumerate(areas) for h in area}
    angles: list[int] = []
    for i, (_, area) in enumerate(areas):
        taken = set()
        for h in area:
            for n in neighbours(world, *h):
                j = owner.get(n)
                if j is not None and j < i:
                    taken.add(angles[j])
        angles.append(next((a for a in HATCH_ANGLES if a not in taken), HATCH_ANGLES[0]))
    return angles


def hatch_angle_by_hex(world: World, remembered: dict[Hex, int]) -> dict[Hex, int]:
    """Hatching direction for every remembered hex, given the round each was last seen."""
    areas = remembered_areas(world, remembered)
    out: dict[Hex, int] = {}
    for (_, area), angle in zip(areas, area_hatch_angles(world, areas)):
        for h in area:
            out[h] = angle
    return out


def label_hex(world: World, area: list[Hex], avoid: set[Hex] = frozenset()) -> Hex:
    """The hex of an area where its round number is written: one without icons if
    there is one, as deep inside the area as possible, then nearest its middle."""
    inside = set(area)
    depth: dict[Hex, int] = {}
    queue: deque[Hex] = deque()
    for h in area:
        ns = list(neighbours(world, *h))
        if len(ns) < 6 or any(n not in inside for n in ns):  # on the edge of the area or map
            depth[h] = 0
            queue.append(h)
    while queue:
        h = queue.popleft()
        for n in neighbours(world, *h):
            if n in inside and n not in depth:
                depth[n] = depth[h] + 1
                queue.append(n)
    pts = {h: hex_center(*h, world.orientation, 1.0) for h in area}
    mx = sum(x for x, _ in pts.values()) / len(pts)
    my = sum(y for _, y in pts.values()) / len(pts)
    return min(area, key=lambda h: (
        h in avoid, -depth.get(h, 0), (pts[h][0] - mx) ** 2 + (pts[h][1] - my) ** 2, h,
    ))
