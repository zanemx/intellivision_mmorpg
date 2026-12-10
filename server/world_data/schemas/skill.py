from pydantic import PositiveInt

from .base import WorldDefinition


class SkillDefinition(WorldDefinition):
    bonus_damage: PositiveInt
