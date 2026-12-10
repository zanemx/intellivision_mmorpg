from pydantic import NonNegativeInt, PositiveInt

from .base import SpriteRef, WorldDefinition, WorldId


class MonsterDefinition(WorldDefinition):
    sprite: SpriteRef | None = None
    max_health: PositiveInt
    attack: NonNegativeInt
    loot_table_id: WorldId
