from pydantic import NonNegativeInt, PositiveInt

from .base import WorldDefinition, WorldId


class MonsterDefinition(WorldDefinition):
    sprite: WorldId | None = None
    max_health: PositiveInt
    attack: NonNegativeInt
    loot_table_id: WorldId
