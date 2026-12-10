from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated

from pydantic import AfterValidator, Field, PlainSerializer, model_validator

from .base import ContentModel, WorldDefinition, WorldId, WorldSequence


COLUMNS = 20
ROWS = 11
TerrainRow = Annotated[str, Field(min_length=COLUMNS, max_length=COLUMNS, pattern=r"^[.:#T]+$")]


class TilePosition(ContentModel):
    x: Annotated[int, Field(ge=0, lt=COLUMNS)]
    y: Annotated[int, Field(ge=0, lt=ROWS)]


class Transition(ContentModel):
    at: TilePosition
    to_map_id: WorldId
    to_spawn_id: WorldId


class MonsterSpawn(ContentModel):
    monster_id: WorldId
    positions: Annotated[WorldSequence[TilePosition], Field(min_length=1)]


# Preserve lookup by local spawn ID while keeping the validated mapping read-only.
SpawnPoints = Annotated[
    Mapping[WorldId, TilePosition],
    AfterValidator(MappingProxyType),
    PlainSerializer(dict, return_type=dict[str, TilePosition]),
]


class MapDefinition(WorldDefinition):
    zone_id: WorldId
    terrain: Annotated[WorldSequence[TerrainRow], Field(min_length=ROWS, max_length=ROWS)]
    spawn_points: SpawnPoints
    transitions: WorldSequence[Transition] = ()
    monster_spawns: WorldSequence[MonsterSpawn] = ()

    def is_walkable(self, position: TilePosition) -> bool:
        return self.terrain[position.y][position.x] in ".:"

    @model_validator(mode="after")
    def validate_placements(self):
        gates = [transition.at for transition in self.transitions]
        monsters = [pos for spawn in self.monster_spawns for pos in spawn.positions]
        if len(set(gates)) != len(gates):
            raise ValueError("only one transition may start on a tile")
        if len(set(monsters)) != len(monsters):
            raise ValueError("monster spawn positions must be distinct")
        for pos in (*self.spawn_points.values(), *gates, *monsters):
            if not self.is_walkable(pos):
                raise ValueError(f"placement at ({pos.x}, {pos.y}) requires a walkable tile")
        for transition in self.transitions:
            if transition.to_map_id == self.id and transition.to_spawn_id not in self.spawn_points:
                raise ValueError(f"unknown spawn on this map: {transition.to_spawn_id}")
        return self
