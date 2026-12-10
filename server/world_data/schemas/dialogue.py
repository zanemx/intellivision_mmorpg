from typing import Annotated

from pydantic import Field

from .base import ContentModel, WorldDefinition, WorldId, WorldSequence


DisplayLine = Annotated[str, Field(pattern=r"^[ -~]{1,20}$")]


class DialogueSection(ContentModel):
    lines: Annotated[WorldSequence[DisplayLine], Field(min_length=1)]


class OfferChoices(ContentModel):
    accept: DisplayLine
    decline: DisplayLine


class DialogueOffer(DialogueSection):
    choices: OfferChoices


class DialogueDefinition(WorldDefinition):
    quest_id: WorldId
    offer: DialogueOffer
    active: DialogueSection
    turn_in: DialogueSection
    completed: DialogueSection
