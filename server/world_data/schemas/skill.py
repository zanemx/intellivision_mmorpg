from typing import Annotated, Literal

from pydantic import Field, NonNegativeInt, PositiveInt

from .base import WorldDefinition

# What a special move does when its key (4, 2 or 6) is pressed (combat.py,
# Forest.use_move). "Line" moves act on the first monster or hero along the
# way the hero faces, up to `reach` cards; "around" moves act on the eight
# cards touching the hero.
EFFECTS = ("strike", "charge", "taunt", "area_stun", "bleed", "interrupt",
           "frost_bolt", "blast", "area_freeze", "blink", "polymorph",
           "heal", "shield", "holy_sphere", "renew", "shackle")


class SkillDefinition(WorldDefinition):
    # A special move: the class that learns it, from its trainer, at `level`
    # (level 1 moves are known from the start), for 8 x level² copper.
    hero_class: Literal["warrior", "priest", "mage"] | None = None
    level: Annotated[int, Field(ge=1, le=60)] = 1
    effect: Literal[EFFECTS] | None = None
    energy: NonNegativeInt = 0
    cooldown_seconds: Annotated[float, Field(ge=0)] = 0
    reach: Annotated[int, Field(ge=1, le=6)] = 1
    damage: NonNegativeInt = 0
    heal: NonNegativeInt = 0
    seconds: Annotated[float, Field(ge=0)] = 0  # how long a stun, slow, hold or bleed lasts
    bonus_damage: PositiveInt | None = None
