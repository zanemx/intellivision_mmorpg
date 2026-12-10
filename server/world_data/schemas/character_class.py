from pydantic import PositiveInt

from .base import IdList, WorldDefinition, WorldId


class CharacterClassDefinition(WorldDefinition):
    sprite: WorldId | None = None
    max_health: PositiveInt
    starting_item_ids: IdList
    skill_ids: IdList
