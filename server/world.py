"""Build the live ROM areas from a validated world registry."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from world_data.registry import WorldRegistry
from world_data.schemas.map import COLUMNS, ROWS, PALETTE, WALKABLE

# One background card. Card-grid ROMs move a whole card per step.
CARD = 8
MAX_X = (COLUMNS - 1) * CARD
MAX_Y = (ROWS - 1) * CARD
# The hero bitmap covers five columns and seven rows from its (x, y) corner.
HERO_WIDTH = 5
HERO_HEIGHT = 7


@dataclass(frozen=True)
class GameMap:
    rows: tuple[str, ...]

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


@dataclass(frozen=True)
class Exit:
    area: int
    arrival: tuple[int, int]


@dataclass(frozen=True)
class Area:
    name: str
    layout: GameMap
    spawns: tuple[tuple[int, int], ...]
    exits: Mapping[tuple[int, int], Exit]
    packet: str

    def exit_at(self, x: int, y: int) -> Exit | None:
        if not (0 <= x <= MAX_X and 0 <= y <= MAX_Y):
            return None
        # A legacy half-step can touch two gate tiles or overlap a wall.
        # Every solid tile under the hero must lead to the same exit.
        links = {self.exits.get((col, row))
                 for row in range(y // CARD, (y + HERO_HEIGHT - 1) // CARD + 1)
                 for col in range(x // CARD, (x + HERO_WIDTH - 1) // CARD + 1)
                 if self.layout.rows[row][col] not in WALKABLE}
        return links.pop() if len(links) == 1 else None


Areas = Mapping[int, Area]
START_AREA_ID = 1  # Shared by saved positions and the original training room routes.


def build_areas(world: WorldRegistry) -> Areas:
    """Compile only maps assigned a permanent ROM area ID."""
    areas = {}
    for room in world.maps.values():
        if room.area_id is None:
            continue
        layout = GameMap(room.terrain)
        tiles = [PALETTE.index(tile) for tile in "".join(layout.rows).replace("S", ":")]
        packet = f"{room.area_id:02d}" + "".join(
            chr(33 + first * 9 + second) for first, second in zip(tiles[::2], tiles[1::2]))
        exits = {}
        for gate in room.transitions:
            target = world.maps[gate.to_map_id]
            arrival = target.spawn_points[gate.to_spawn_id]
            exits[gate.at.x, gate.at.y] = Exit(target.area_id, (arrival.x * CARD, arrival.y * CARD))
        areas[room.area_id] = Area(room.name, layout, tuple(layout.spawn_points()),
                                   MappingProxyType(exits), packet)
    if START_AREA_ID not in areas:
        raise ValueError(f"World maps must define starting area_id {START_AREA_ID} for the ROM")
    return MappingProxyType(areas)
