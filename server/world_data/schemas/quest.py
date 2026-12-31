from enum import Enum
from typing import Annotated, Literal

from pydantic import Field, NonNegativeInt, PositiveInt, model_validator

from .base import ContentModel, IdList, WorldDefinition, WorldId, WorldSequence


class ObjectiveType(str, Enum):
    DEFEAT = "defeat"
    BREAK_DUMMY = "break_dummy"
    SPEAK_TO = "speak_to"
    COLLECT = "collect"
    CATCH = "catch"
    DELIVER = "deliver"
    PRACTICE = "practice"


class QuestObjective(ContentModel):
    type: Literal[ObjectiveType.DEFEAT]
    monster_id: WorldId
    zone_id: WorldId
    count: PositiveInt
    # Only kills in this room count (it must be in the zone).
    map_id: WorldId | None = None


class BreakDummyObjective(ContentModel):
    type: Literal[ObjectiveType.BREAK_DUMMY]
    map_id: WorldId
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
    include_owned: bool = False


class CatchObjective(ItemObjective):
    type: Literal[ObjectiveType.CATCH]


class DeliverObjective(ItemObjective):
    type: Literal[ObjectiveType.DELIVER]


class PracticeObjective(ContentModel):
    """Do something with the controls once (server/tutorial.py credits it)."""
    type: Literal[ObjectiveType.PRACTICE]
    action: Literal["read_journal", "open_character", "open_map", "open_bag", "equip_item", "use_item",
                    "second_stance", "set_home", "sell_goods", "buy_item", "open_party", "quick_chat",
                    "spend_talent", "learn_move", "use_move"]

    @property
    def count(self) -> int:
        return 1


class RewardItem(ContentModel):
    item_id: WorldId
    quantity: PositiveInt


Objective = Annotated[
    QuestObjective | BreakDummyObjective | SpeakToObjective | CollectObjective | CatchObjective | DeliverObjective
    | PracticeObjective,
    Field(discriminator="type"),
]


class QuestRewards(ContentModel):
    copper: NonNegativeInt  # 100 copper = 1 silver, 100 silver = 1 gold
    experience: NonNegativeInt
    items: WorldSequence[RewardItem] = ()


class QuestRequirements(ContentModel):
    min_level: PositiveInt = 1
    completed_quest_ids: IdList = ()
    # Trainings the hero must have (fishing: Fisherman Reed's lesson).
    trained: WorldSequence[Literal["fishing"]] = ()


class QuestDefinition(WorldDefinition):
    repeatable: bool = False
    complete_on_defeat: bool = False
    # A new player lesson: skipping the tutorial counts it as finished.
    tutorial: bool = False
    requirements: QuestRequirements = Field(default_factory=QuestRequirements)
    objectives: Annotated[WorldSequence[Objective], Field(min_length=1)]
    turn_in_npc_id: WorldId
    rewards: QuestRewards

    @model_validator(mode="after")
    def validate_defeat_completion(self):
        if self.complete_on_defeat and any(obj.type not in ("defeat", "break_dummy") for obj in self.objectives):
            raise ValueError("complete_on_defeat requires defeat or break_dummy objectives")
        return self

    @property
    def completes_by_talking(self) -> bool:
        return (len(self.objectives) == 1 and isinstance(self.objectives[0], SpeakToObjective)
                and self.objectives[0].npc_id == self.turn_in_npc_id)

    @property
    def delivery_items(self) -> dict[str, int]:
        items = {}
        for obj in self.objectives:
            if obj.type == ObjectiveType.DELIVER:
                items[obj.item_id] = items.get(obj.item_id, 0) + obj.count
        return items
