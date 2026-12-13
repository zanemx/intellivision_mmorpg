from .base import IdList, SpriteRef, WorldDefinition, WorldId
from .map import TilePosition


class NpcDefinition(WorldDefinition):
    map_id: WorldId
    position: TilePosition
    sprite: SpriteRef | None = None
    dialogue_id: WorldId
    additional_dialogue_ids: IdList = ()
    quest_ids: IdList = ()
    fishing_shop: bool = False
    recipe_ids: IdList = ()

    @property
    def dialogue_ids(self) -> tuple[str, ...]:
        return (self.dialogue_id, *self.additional_dialogue_ids)
