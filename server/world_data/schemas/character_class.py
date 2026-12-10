from pydantic import PositiveInt

from .base import IdList, SpriteRef, WorldDefinition


class CharacterClassDefinition(WorldDefinition):
    sprite: SpriteRef | None = None
    max_health: PositiveInt
    starting_item_ids: IdList
    skill_ids: IdList
