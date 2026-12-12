from enum import Enum
from typing import Annotated, Literal

from pydantic import Field, NonNegativeInt, PositiveInt

from .base import ContentModel, IdList, WorldDefinition, WorldId, WorldSequence


class ObjectiveType(str, Enum):
    DEFEAT = "defeat"
    SPEAK_TO = "speak_to"
    COLLECT = "collect"
    CATCH = "catch"
    DELIVER = "deliver"


class QuestObjective(ContentModel):
    type: Literal[ObjectiveType.DEFEAT]
    monster_id: WorldId
    zone_id: WorldId
    count: PositiveInt


class SpeakToObjective(ContentModel):
    type: Literal[ObjectiveType.SPEAK_TO]
    npc_id: WorldId

    @property
    def count(self) -> int:
        return 1


class ItemObjective(ContentModel):
    item_id: WorldId
    count: PositiveInt


class CollectObjective(ItemObjective):
    type: Literal[ObjectiveType.COLLECT]


class CatchObjective(ItemObjective):
    type: Literal[ObjectiveType.CATCH]


class DeliverObjective(ItemObjective):
    type: Literal[ObjectiveType.DELIVER]


class RewardItem(ContentModel):
    item_id: WorldId
    quantity: PositiveInt


Objective = Annotated[
    QuestObjective | SpeakToObjective | CollectObjective | CatchObjective | DeliverObjective,
    Field(discriminator="type"),
]


class QuestRewards(ContentModel):
    gold: NonNegativeInt
    experience: NonNegativeInt
    items: WorldSequence[RewardItem] = ()


class QuestRequirements(ContentModel):
    min_level: PositiveInt = 1
    completed_quest_ids: IdList = ()


class QuestDefinition(WorldDefinition):
    repeatable: bool = False
    requirements: QuestRequirements = Field(default_factory=QuestRequirements)
    objectives: Annotated[WorldSequence[Objective], Field(min_length=1)]
    turn_in_npc_id: WorldId
    rewards: QuestRewards

    @property
    def delivery_items(self) -> dict[str, int]:
        items = {}
        for obj in self.objectives:
            if obj.type == ObjectiveType.DELIVER:
                items[obj.item_id] = items.get(obj.item_id, 0) + obj.count
        return items
