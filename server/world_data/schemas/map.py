from collections.abc import Mapping
from types import MappingProxyType
from typing import Literal, Annotated

from pydantic import AfterValidator, Field, PlainSerializer, model_validator

from .base import ContentModel, WorldDefinition, WorldId, WorldSequence


COLUMNS = 20
ROWS = 11
# The order is the tile index in a FujiNet map packet. S is drawn as a path.
PALETTE = ".:#T~FdgX"
WALKABLE = frozenset(".:S")
TerrainRow = Annotated[str, Field(min_length=COLUMNS, max_length=COLUMNS, pattern=rf"^[{PALETTE}SB]+$")]


class TilePosition(ContentModel):
    x: Annotated[int, Field(ge=0, lt=COLUMNS)]
    y: Annotated[int, Field(ge=0, lt=ROWS)]


class Transition(ContentModel):
    at: TilePosition
    required_quest_id: WorldId | None = None
    to_map_id: WorldId
    to_spawn_id: WorldId


class MonsterSpawn(ContentModel):
    monster_id: WorldId
    positions: Annotated[WorldSequence[TilePosition], Field(min_length=1)]
    # A pack fights together: hit or approach one and every monster in the
    # room's packs with the same number joins in.
    pack: Annotated[int, Field(ge=1, le=9)] | None = None


class FishingSpot(ContentModel):
    at: TilePosition
    bonus_percent: Annotated[int, Field(ge=1, le=100)]


# Preserve lookup by local spawn ID while keeping the validated mapping read-only.
SpawnPoints = Annotated[
    Mapping[WorldId, TilePosition],
    AfterValidator(MappingProxyType),
    PlainSerializer(dict, return_type=dict[str, TilePosition]),
]


class HarvestNode(ContentModel):
    at: TilePosition
    kind: Literal["copper_node", "honeyweed"]


class Sign(ContentModel):
    """A road marker: walking over it names the room the road leads to."""
    at: TilePosition
    text: Annotated[str, Field(pattern=r"^[ -~]{1,20}$")]


class Woodcutter(ContentModel):
    """A villager who walks from tree to tree, chopping at each station."""
    stations: Annotated[WorldSequence[TilePosition], Field(min_length=2)]


class EdgeLinks(ContentModel):
    """Rooms joined by an open edge: walking off any walkable card of that edge
    arrives at the same spot along the neighbour's opposite edge."""
    north: WorldId | None = None
    south: WorldId | None = None
    east: WorldId | None = None
    west: WorldId | None = None


class MapDefinition(WorldDefinition):
    zone_id: WorldId
    area_id: Annotated[int, Field(ge=1, le=99)] | None = None
    terrain: Annotated[WorldSequence[TerrainRow], Field(min_length=ROWS, max_length=ROWS)]
    fishing_loot_table_id: WorldId | None = None
    fishing_chance_percent: Annotated[int, Field(ge=0, le=100)] = 75
    fishing_spots: WorldSequence[FishingSpot] = ()
    fishable_water: bool = True  # Accepted for older maps. All water is now fishable.
    spawn_points: SpawnPoints
    transitions: WorldSequence[Transition] = ()
    monster_spawns: WorldSequence[MonsterSpawn] = ()
    # Gathering spots (mining, herbalism) heroes stand on and press a side button.
    harvest_nodes: WorldSequence[HarvestNode] = ()
    # Signposts beside roads (the ROM keeps up to four per room).
    signs: Annotated[WorldSequence[Sign], Field(max_length=4)] = ()
    # Woodcutters wolves go after; they never die (see combat.py).
    woodcutters: Annotated[WorldSequence[Woodcutter], Field(max_length=2)] = ()
    edges: EdgeLinks = EdgeLinks()

    def is_walkable(self, position: TilePosition) -> bool:
        return self.terrain[position.y][position.x] in WALKABLE

    def is_fishable(self, x: int, y: int) -> bool:
        return 0 <= x < COLUMNS and 0 <= y < ROWS and self.terrain[y][x] == "~"

    @property
    def fishing_table_id(self) -> str | None:
        if self.fishing_loot_table_id:
            return self.fishing_loot_table_id
        if any("~" in row or "B" in row for row in self.terrain):
            return "grobers_lake"
        return None

    @model_validator(mode="after")
    def validate_placements(self):
        gates = [transition.at for transition in self.transitions]
        monsters = [pos for spawn in self.monster_spawns for pos in spawn.positions]
        if len(set(gates)) != len(gates):
            raise ValueError("only one transition may start on a tile")
        if len(set(monsters)) != len(monsters):
            raise ValueError("monster spawn positions must be distinct")
        spots = [spot.at for spot in self.fishing_spots]
        if len(set(spots)) != len(spots):
            raise ValueError("fishing spots must be distinct")
        for pos in spots:
            if not self.is_fishable(pos.x, pos.y):
                raise ValueError(f"fishing spot at ({pos.x}, {pos.y}) requires fishable water")
        if self.area_id is not None and not any("S" in row for row in self.terrain):
            raise ValueError("a ROM area requires at least one S player spawn tile")
        nodes = [node.at for node in self.harvest_nodes]
        if len(set(nodes)) != len(nodes) or set(nodes) & set(gates):
            raise ValueError("harvest nodes must be distinct and off gates")
        signs = [sign.at for sign in self.signs]
        if len(set(signs)) != len(signs) or set(signs) & (set(gates) | set(nodes)):
            raise ValueError("signs must be distinct and off gates and harvest nodes")
        stations = [pos for woodcutter in self.woodcutters for pos in woodcutter.stations]
        for pos in (*self.spawn_points.values(), *monsters, *nodes, *signs, *stations):
            if not self.is_walkable(pos):
                raise ValueError(f"placement at ({pos.x}, {pos.y}) requires a walkable tile")
        for transition in self.transitions:
            pos = transition.at
            tile = self.terrain[pos.y][pos.x]
            if self.area_id is not None:
                if tile not in "dg":
                    raise ValueError(f"ROM transition at ({pos.x}, {pos.y}) requires a door or gate tile")
                if transition.to_map_id == self.id:
                    raise ValueError("a ROM gate must lead to a different area")
            elif tile not in "dg" and not self.is_walkable(pos):
                raise ValueError(f"transition at ({pos.x}, {pos.y}) requires a walkable tile, door or gate")
            if transition.to_map_id == self.id and transition.to_spawn_id not in self.spawn_points:
                raise ValueError(f"unknown spawn on this map: {transition.to_spawn_id}")
        return self
