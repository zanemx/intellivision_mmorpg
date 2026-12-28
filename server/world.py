"""Build the live ROM areas from a validated world registry."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from types import MappingProxyType

from world_data.registry import WorldRegistry
from world_data.schemas import MapDefinition, NpcDefinition
from world_data.schemas.map import COLUMNS, ROWS, PALETTE, WALKABLE

# One background card. Card-grid ROMs move a whole card per step.
CARD = 8
MAX_X = (COLUMNS - 1) * CARD
MAX_Y = (ROWS - 1) * CARD
# The hero bitmap covers five columns and seven rows from its (x, y) corner.
HERO_WIDTH = 5
HERO_HEIGHT = 7
COMBAT_MONSTER_IDS = frozenset({"forest_wolf", "grobers_wolf", "fenris", "cellar_rat",
                                "restless_servant", "drowned_spirit", "bone_warden", "wailing_spirit",
                                "mourning_shade", "crypt_keeper", "ghostly_priest", "chained_wraith",
                                "spectral_guard", "phantom_cook", "poltergeist", "lingering_shade",
                                "spectral_lieutenant", "grey_lady"})


@dataclass(frozen=True)
class GameMap:
    rows: tuple[str, ...]
    npc_tiles: frozenset[tuple[int, int]] = frozenset()
    # Gates on the room's border: a hero may stand on one and walks on
    # through it off the screen (a locked one the cartridge won't enter).
    gate_tiles: frozenset[tuple[int, int]] = frozenset()

    @cached_property
    def water_sizes(self) -> Mapping[tuple[int, int], int]:
        """Number of connected water tiles at each cast target, per bridge phase."""
        remaining = {(x, y) for y, row in enumerate(self.rows) for x, tile in enumerate(row) if tile == "~"}
        sizes = {}
        while remaining:
            body = [remaining.pop()]
            for x, y in body:
                for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if neighbor in remaining:
                        remaining.remove(neighbor)
                        body.append(neighbor)
            sizes.update(dict.fromkeys(body, len(body)))
        return MappingProxyType(sizes)

    def walkable(self, x: int, y: int) -> bool:
        """True when every tile under the hero's 5x7 box can be walked on."""
        if not (0 <= x <= MAX_X and 0 <= y <= MAX_Y):
            return False
        return all(
            (self.rows[row][column] in WALKABLE or (column, row) in self.gate_tiles)
            and (column, row) not in self.npc_tiles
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
    required_quest_id: str | None


@dataclass(frozen=True)
class Area:
    map_id: str
    name: str
    layout: GameMap
    spawns: tuple[tuple[int, int], ...]
    exits: Mapping[tuple[int, int], Exit]
    packet: str
    figure_packet: str
    objects_packet: str
    npcs: Mapping[tuple[int, int], NpcDefinition]
    dummy_tiles: frozenset[tuple[int, int]]
    fishing_bonuses: Mapping[tuple[int, int], int]
    # The same packets without spirit healers, for the living: only spirits
    # see the Angel of Rest, and the living walk through her tile.
    living_figure_packet: str | None = None
    living_objects_packet: str | None = None

    night: "Area | None" = None
    # Open edges: N, S, E or W to the neighbouring area ID.
    edges: Mapping[str, int] = MappingProxyType({})
    # The zone ID when each party plays its own copy of this room (instances.py).
    instance_zone: str | None = None

    def for_phase(self, phase: str) -> "Area":
        return self.night if phase == "N" and self.night else self

    @property
    def innkeeper(self) -> NpcDefinition | None:
        return next((npc for npc in self.npcs.values() if npc.role == "innkeeper"), None)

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

# Cartridge figure codes, independent of terrain and collision.
_FIGURES = MappingProxyType({
    "assets/sprites/npcs/village_elder.png": 1,
    "assets/sprites/monsters/forest_wolf.png": 2,
    "assets/sprites/monsters/cellar_rat.png": 2,
    "assets/sprites/classes/warrior.png": 3,
})


def _figure_code(sprite: str | None, category: str) -> int:
    if sprite is None:
        return 0
    if "/" not in sprite:
        sprite = f"assets/sprites/{category}/{sprite}.png"
    return _FIGURES.get(sprite, 0)


def _monster_tiles(world: WorldRegistry, room: MapDefinition) -> list[int]:
    tiles = [0] * (ROWS * COLUMNS)
    for group in room.monster_spawns:
        code = _figure_code(world.monsters[group.monster_id].sprite, "monsters")
        if code:
            for pos in group.positions:
                tiles[pos.y * COLUMNS + pos.x] = code
    return tiles


def _pack_cards(area_id: int, cards: list[int]) -> str:
    return f"{area_id:02d}" + "".join(
        chr(33 + first * 9 + second) for first, second in zip(cards[::2], cards[1::2]))


def _terrain_packet(area_id, rows):
    return _pack_cards(area_id, [PALETTE.index(tile) for tile in "".join(rows).replace("S", ":")])


def _drawbridge(area_id, area, terrain):
    # The south end of each span hinges up between the stone piers.
    night = [list(row) for row in terrain]
    for y, row in enumerate(terrain):
        for x, tile in enumerate(row):
            if tile != "B":
                continue
            if y + 1 < ROWS and terrain[y + 1][x] == "B":
                night[y][x] = "~"
            else:
                night[y][x] = "#"
    layout = GameMap(tuple("".join(row) for row in night), area.layout.npc_tiles, area.layout.gate_tiles)
    closed = replace(area, layout=layout, packet=_terrain_packet(area_id, layout.rows))
    return replace(area, night=closed)


EDGE_SIDES = {"north": ("N", "south"), "south": ("S", "north"), "east": ("E", "west"), "west": ("W", "east")}


def _edge_cells(terrain, side):
    """Which cards along one edge are walkable, in order."""
    if side in ("north", "south"):
        row = terrain[0 if side == "north" else ROWS - 1]
        return [tile in WALKABLE for tile in row]
    col = 0 if side == "west" else COLUMNS - 1
    return [row[col] in WALKABLE for row in terrain]


def _join_edges(world, areas):
    """Check each open edge against its neighbour (it must link back and line
    up card for card) and record it on both day and night areas."""
    for room in world.maps.values():
        if room.area_id not in areas:
            continue
        links = {}
        for side, (letter, opposite) in EDGE_SIDES.items():
            neighbour_id = getattr(room.edges, side)
            if neighbour_id is None:
                continue
            neighbour = world.maps[neighbour_id]
            if neighbour.area_id not in areas or getattr(neighbour.edges, opposite) != room.id:
                raise ValueError(f"{room.id}: the {side} edge needs {neighbour_id} to link its {opposite} edge back")
            if _edge_cells(room.terrain, side) != _edge_cells(neighbour.terrain, opposite):
                raise ValueError(f"{room.id}: the {side} edge must line up with {neighbour_id}'s {opposite} edge")
            if not any(_edge_cells(room.terrain, side)):
                raise ValueError(f"{room.id}: the {side} edge has no open card")
            links[letter] = neighbour.area_id
        if links:
            area = areas[room.area_id]
            edges = MappingProxyType(links)
            night = replace(area.night, edges=edges) if area.night else None
            areas[room.area_id] = replace(area, edges=edges, night=night)


def build_areas(world: WorldRegistry) -> Areas:
    """Compile only maps assigned a permanent ROM area ID."""
    areas = {}
    fenris_count = 0
    for room in world.maps.values():
        if room.area_id is None:
            continue
        fenris_count += sum(len(group.positions) for group in room.monster_spawns if group.monster_id == "fenris")
        if fenris_count > 1:
            raise ValueError(f"{room.id}: only one Fenris spawn is supported per realm")
        # The ROM has 28 slots for living monster coordinates.
        if sum(len(group.positions) for group in room.monster_spawns if group.monster_id in COMBAT_MONSTER_IDS) > 28:
            raise ValueError(f"{room.id}: the combat roster supports at most 28 monsters")
        figures = _monster_tiles(world, room)
        # Code 8 marks fishing on water, planks on a path and a raised gate
        # on a wall. The same packet covers both phases of the drawbridge.
        objects = [8 if tile in "~B" else figure for tile, figure in zip("".join(room.terrain), figures)]
        npcs = {}
        living_figures, living_objects = list(figures), list(objects)
        spirit_only = set()
        for npc in world.npcs.values():
            if npc.map_id != room.id:
                continue
            tile = (npc.position.x, npc.position.y)
            if tile in npcs:
                raise ValueError(f"{room.id}: multiple NPCs occupy {tile}")
            if npc.position in room.spawn_points.values():
                raise ValueError(f"{room.id}: NPC {npc.id} occupies a spawn point")
            npcs[tile] = npc
            cell = npc.position.y * COLUMNS + npc.position.x
            art = _figure_code(npc.sprite, "npcs")
            if art:
                figures[cell] = art
            objects[cell] = 4 + art
            if npc.role == "spirit_healer":
                spirit_only.add(tile)
            else:
                if art:
                    living_figures[cell] = art
                living_objects[cell] = 4 + art
        border_gates = frozenset((gate.at.x, gate.at.y) for gate in room.transitions
                                 if gate.at.x in (0, COLUMNS - 1) or gate.at.y in (0, ROWS - 1))
        layout = GameMap(tuple(row.replace("B", ":") for row in room.terrain), frozenset(npcs) - spirit_only,
                         border_gates)
        bonuses = {(spot.at.x, spot.at.y): spot.bonus_percent for spot in room.fishing_spots}
        for x, y in bonuses:
            if not any(layout.walkable(col * CARD, row * CARD)
                       for col, row in ((x-1, y), (x+1, y), (x, y-1), (x, y+1))):
                raise ValueError(f"{room.id}: fishing spot at ({x}, {y}) needs an adjacent free bank")
        exits = {}
        for gate in room.transitions:
            target = world.maps[gate.to_map_id]
            arrival = target.spawn_points[gate.to_spawn_id]
            exits[gate.at.x, gate.at.y] = Exit(
                target.area_id, (arrival.x * CARD, arrival.y * CARD), gate.required_quest_id)
        dummies = frozenset((x, y) for y, row in enumerate(layout.rows) for x, tile in enumerate(row) if tile == "X")
        areas[room.area_id] = Area(room.id, room.name, layout, tuple(layout.spawn_points()),
                                   MappingProxyType(exits), _terrain_packet(room.area_id, layout.rows),
                                   _pack_cards(room.area_id, figures), _pack_cards(room.area_id, objects),
                                   MappingProxyType(npcs), dummies, MappingProxyType(bonuses),
                                   _pack_cards(room.area_id, living_figures) if spirit_only else None,
                                   _pack_cards(room.area_id, living_objects) if spirit_only else None)
        if world.zones[room.zone_id].rules.instance:
            areas[room.area_id] = replace(areas[room.area_id], instance_zone=room.zone_id)
        if any("B" in row for row in room.terrain):
            areas[room.area_id] = _drawbridge(room.area_id, areas[room.area_id], room.terrain)
    _join_edges(world, areas)
    if START_AREA_ID not in areas:
        raise ValueError(f"World maps must define starting area_id {START_AREA_ID} for the ROM")
    if "training_grounds" in world.maps and areas[START_AREA_ID].map_id != "training_grounds":
        raise ValueError(f"Training Grounds must be starting area_id {START_AREA_ID} for the ROM")
    return MappingProxyType(areas)
