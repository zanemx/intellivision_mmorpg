from typing import Annotated, Literal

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
    # Elites (instances) keep a threat list, bring their pack and give more XP.
    # A brute fights at arm's length; a caster from up to `reach` cards along a
    # path; a healer also mends its most hurt pack-mate (or itself) by `heal`
    # every `heal_seconds`. A boss's wail hits every hero in the room for
    # `wail` every `wail_seconds` while it fights.
    elite: bool = False
    boss: bool = False
    role: Literal["brute", "caster", "healer"] = "brute"
    attack_seconds: Annotated[float, Field(gt=0, multiple_of=0.25)] = 1.0
    reach: Annotated[int, Field(ge=1, le=4)] = 1
    heal: NonNegativeInt = 0
    heal_seconds: Annotated[float, Field(gt=0, multiple_of=0.25)] = 3.0
    wail: NonNegativeInt = 0
    wail_seconds: Annotated[float, Field(gt=0, multiple_of=0.25)] = 8.0
    # Ghosts and skeletons: a priest's Shackle Undead can hold them.
    undead: bool = False
