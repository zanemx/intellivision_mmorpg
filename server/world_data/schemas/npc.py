from .base import IdList, WorldDefinition, WorldId
from .map import TilePosition


class NpcDefinition(WorldDefinition):
    map_id: WorldId
    position: TilePosition
    sprite: WorldId | None = None
    dialogue_id: WorldId
    quest_ids: IdList = ()
