from typing import Annotated

from pydantic import Field, NonNegativeInt, PositiveInt

from .base import ContentModel, WorldDefinition, WorldId, WorldSequence


class LootEntry(ContentModel):
    item_id: WorldId
    quantity: PositiveInt
    chance_percent: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]


class LootTableDefinition(WorldDefinition):
    # Every kill drops copper_min to copper_max copper (both 0: no coin).
    copper_min: NonNegativeInt = 0
    copper_max: NonNegativeInt = 0
    entries: WorldSequence[LootEntry] = ()
