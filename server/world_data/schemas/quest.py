from enum import Enum
from typing import Annotated, Literal

from pydantic import Field, NonNegativeInt, PositiveInt

from .base import ContentModel, IdList, WorldDefinition, WorldId, WorldSequence


class ObjectiveType(str, Enum):
    DEFEAT = "defeat"
    SPEAK_TO = "speak_to"
    COLLECT = "collect"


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


class CollectObjective(ContentModel):
    type: Literal[ObjectiveType.COLLECT]
    item_id: WorldId
    count: PositiveInt


class RewardItem(ContentModel):
    item_id: WorldId
    quantity: PositiveInt


Objective = Annotated[QuestObjective | SpeakToObjective | CollectObjective, Field(discriminator="type")]


class QuestRewards(ContentModel):
    gold: NonNegativeInt
    experience: NonNegativeInt
    items: WorldSequence[RewardItem] = ()


class QuestRequirements(ContentModel):
    min_level: PositiveInt = 1
    completed_quest_ids: IdList = ()


class QuestDefinition(WorldDefinition):
    requirements: QuestRequirements = Field(default_factory=QuestRequirements)
    objectives: Annotated[WorldSequence[Objective], Field(min_length=1)]
    turn_in_npc_id: WorldId
    rewards: QuestRewards
