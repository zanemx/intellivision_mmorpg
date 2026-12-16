from pydantic import NonNegativeInt, PositiveInt

from .base import SpriteRef, WorldDefinition, WorldId


class MonsterDefinition(WorldDefinition):
    sprite: SpriteRef | None = None
    level: PositiveInt = 1
    max_health: PositiveInt
    attack: NonNegativeInt
    loot_table_id: WorldId
    respawn_seconds: PositiveInt = 180
