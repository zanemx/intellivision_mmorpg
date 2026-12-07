"""Server-owned room layouts (see content/maps/README.md)."""

from dataclasses import dataclass
import json
from pathlib import Path

COLUMNS = 20
ROWS = 11
MAX_X = 152
MAX_Y = 80
STRIDE = 4
# One background card. Card-grid ROMs move a whole card per step.
CARD = 8
# The hero bitmap covers five columns and seven rows from its (x, y) corner.
HERO_WIDTH = 5
HERO_HEIGHT = 7
WALKABLE = frozenset(".:S")
LEGEND = frozenset(".:S#T~FdgX")
MAPS_DIR = Path(__file__).resolve().parent.parent / "content" / "maps"


@dataclass(frozen=True)
class GameMap:
    name: str
    rows: tuple[str, ...]

    @classmethod
    def load(cls, path: Path) -> "GameMap":
        rows = tuple(path.read_text(encoding="ascii").splitlines())
        if len(rows) != ROWS or any(len(row) != COLUMNS for row in rows):
            raise ValueError(f"{path} must be {COLUMNS} characters wide and {ROWS} rows tall")
        unknown = set("".join(rows)) - LEGEND
        if unknown:
            raise ValueError(f"{path} uses unknown tiles: {''.join(sorted(unknown))}")
        return cls(path.stem, rows)

    def walkable(self, x: int, y: int) -> bool:
        """True when every tile under the hero's 5x7 box can be walked on."""
        if not (0 <= x <= MAX_X and 0 <= y <= MAX_Y):
            return False
        return all(
            self.rows[row][column] in WALKABLE
            for row in range(y // 8, (y + HERO_HEIGHT - 1) // 8 + 1)
            for column in range(x // 8, (x + HERO_WIDTH - 1) // 8 + 1)
        )

    def spawn_points(self) -> list[tuple[int, int]]:
        """Walkable grid positions, nearest the map's S tiles first."""
        marks = [(column * 8, row * 8) for row, line in enumerate(self.rows)
                 for column, tile in enumerate(line) if tile == "S"]
        if not marks:
            raise ValueError(f"map {self.name} has no S spawn tile")
        center_x = sum(x for x, _ in marks) / len(marks)
        center_y = sum(y for _, y in marks) / len(marks)
        # Whole cards, so card-grid ROMs start aligned (older ROMs accept these too).
        points = [(x, y) for y in range(0, MAX_Y + 1, CARD)
                  for x in range(0, MAX_X + 1, CARD) if self.walkable(x, y)]
        return sorted(points, key=lambda p: ((p[0] - center_x) ** 2 + (p[1] - center_y) ** 2, p))

    def card_path(self, start: tuple[int, int], end: tuple[int, int], limit: int) -> bool:
        """True when end is a card reachable from start in at most `limit` one-card
        steps (up, down, left or right) through walkable cards. An off-grid start
        (saved by an older ROM) begins from the card holding its top-left corner."""
        if end[0] % CARD or end[1] % CARD or not self.walkable(*end):
            return False
        goal = (end[0] // CARD, end[1] // CARD)
        frontier = {(start[0] // CARD, start[1] // CARD)}
        seen = set(frontier)
        for _ in range(limit + 1):
            if goal in frontier:
                return True
            frontier = {(c + dc, r + dr) for c, r in frontier
                        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1))
                        if (c + dc, r + dr) not in seen
                        and self.walkable((c + dc) * CARD, (r + dr) * CARD)}
            seen |= frontier
        return False


# Two base-nine tiles fit into one printable byte of a FujiNet reply.
PALETTE = ".:#T~FdgX"


@dataclass(frozen=True)
class Exit:
    area: int
    arrival: tuple[int, int]


@dataclass(frozen=True)
class Area:
    name: str
    layout: GameMap
    spawns: list[tuple[int, int]]
    exits: dict[str, Exit]
    packet: str

    def exit_at(self, x: int, y: int) -> Exit | None:
        if not (0 <= x <= MAX_X and 0 <= y <= MAX_Y):
            return None
        blocked = {self.layout.rows[row][col]
                   for row in range(y // 8, (y + HERO_HEIGHT - 1) // 8 + 1)
                   for col in range(x // 8, (x + HERO_WIDTH - 1) // 8 + 1)} - WALKABLE
        return self.exits.get(blocked.pop()) if len(blocked) == 1 else None


def load_areas(directory: Path) -> dict[int, Area]:
    areas = {}
    for key, spec in json.loads((directory / "areas.json").read_text()).items():
        area_id = int(key)
        if not 1 <= area_id <= 99 or area_id in areas:
            raise ValueError(f"Invalid area ID {key}")
        layout = GameMap.load(directory / (spec["map"] + ".txt"))
        tiles = [PALETTE.index(t) for t in "".join(layout.rows).replace("S", ":")]
        packet = f"{area_id:02d}" + "".join(
            chr(33 + first * 9 + second) for first, second in zip(tiles[::2], tiles[1::2]))
        exits = {tile: Exit(link["area"], tuple(link["arrival"])) for tile, link in spec["exits"].items()}
        if any(tile not in {"d", "g"} or not any(tile in row for row in layout.rows) for tile in exits):
            raise ValueError(f"Invalid exit tile in {layout.name}")
        name = spec.get("name", layout.name.replace("_", " ").title())
        areas[area_id] = Area(name, layout, layout.spawn_points(), exits, packet)
    for area in areas.values():
        for link in area.exits.values():
            if (link.area not in areas or areas[link.area] is area or
                    any(n % CARD for n in link.arrival) or not areas[link.area].layout.walkable(*link.arrival)):
                raise ValueError(f"Invalid exit destination in {area.layout.name}")
    return areas


AREAS = load_areas(MAPS_DIR)
TRAINING_GROUNDS = AREAS[1].layout
TRAINING_SPAWNS = AREAS[1].spawns
