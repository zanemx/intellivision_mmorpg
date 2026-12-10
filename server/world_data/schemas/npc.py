from .base import IdList, SpriteRef, WorldDefinition, WorldId
from .map import TilePosition


class NpcDefinition(WorldDefinition):
    map_id: WorldId
    position: TilePosition
    sprite: SpriteRef | None = None
    dialogue_id: WorldId
    quest_ids: IdList = ()
