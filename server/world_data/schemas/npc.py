from typing import Literal

from .base import IdList, SpriteRef, WorldDefinition, WorldId
from .dialogue import DialogueLines, HeroClass
from .map import TilePosition


class NpcDefinition(WorldDefinition):
    map_id: WorldId
    position: TilePosition
    sprite: SpriteRef | None = None
    # Quest givers name their first dialogue; vendors and trainers need none.
    dialogue_id: WorldId | None = None
    additional_dialogue_ids: IdList = ()
    quest_ids: IdList = ()
    # Offers to skip every tutorial lesson the hero has left.
    skips_tutorial: bool = False
    fishing_shop: bool = False
    # Teaches fishing (heroes must train before they can fish).
    fishing_trainer: bool = False
    # Buys fish for their sell_price ("Sell fish").
    buys_fish: bool = False
    recipe_ids: IdList = ()
    # Services in the NPC's menu: a vendor's wares, a class trainer (new moves, and resetting talents), or a spirit
    # healer who returns a spirit to life where it stands.
    role: Literal["weapon_vendor", "armor_vendor", "potion_vendor", "fishmonger", "trainer", "innkeeper",
                  "spirit_healer"] | None = None
    # Items a vendor sells, each at its item price (in copper).
    wares: IdList = ()
    trainer_class: HeroClass | None = None
    # What a vendor or trainer says when there is nothing to offer yet.
    greeting: DialogueLines | None = None

    @property
    def dialogue_ids(self) -> tuple[str, ...]:
        first = (self.dialogue_id,) if self.dialogue_id else ()
        return (*first, *self.additional_dialogue_ids)
