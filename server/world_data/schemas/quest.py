from enum import Enum
from typing import Annotated

from pydantic import BeforeValidator, Field, NonNegativeInt, PositiveInt

from .base import ContentModel, IdList, WorldDefinition, WorldId, WorldSequence


class ObjectiveType(str, Enum):
    DEFEAT = "defeat"


class QuestObjective(ContentModel):
    type: Annotated[ObjectiveType, BeforeValidator(lambda value: ObjectiveType(value))]
    monster_id: WorldId
    zone_id: WorldId
    count: PositiveInt


class RewardItem(ContentModel):
    item_id: WorldId
    quantity: PositiveInt


class QuestRewards(ContentModel):
    gold: NonNegativeInt
    experience: NonNegativeInt
    items: WorldSequence[RewardItem] = ()


class QuestRequirements(ContentModel):
    min_level: PositiveInt = 1
    completed_quest_ids: IdList = ()


class QuestDefinition(WorldDefinition):
    requirements: QuestRequirements = Field(default_factory=QuestRequirements)
    objectives: Annotated[WorldSequence[QuestObjective], Field(min_length=1)]
    turn_in_npc_id: WorldId
    rewards: QuestRewards
