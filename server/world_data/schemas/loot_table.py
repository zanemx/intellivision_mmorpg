from typing import Annotated

from pydantic import Field, PositiveInt

from .base import ContentModel, WorldDefinition, WorldId, WorldSequence


class LootEntry(ContentModel):
    item_id: WorldId
    quantity: PositiveInt
    chance_percent: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]


class LootTableDefinition(WorldDefinition):
    entries: Annotated[WorldSequence[LootEntry], Field(min_length=1)]
