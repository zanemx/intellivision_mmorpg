from typing import Annotated

from pydantic import Field, NonNegativeInt, PositiveInt

from .base import SpriteRef, WorldDefinition, WorldId


class MonsterDefinition(WorldDefinition):
    sprite: SpriteRef | None = None
    level: PositiveInt = 1
    max_health: PositiveInt
    attack: NonNegativeInt
    move_seconds: Annotated[float, Field(gt=0, multiple_of=0.25)] = 2.0
    loot_table_id: WorldId
    respawn_seconds: PositiveInt = 180
    # Leaves a body for five minutes that skinning can take.
    skinnable: bool = False
