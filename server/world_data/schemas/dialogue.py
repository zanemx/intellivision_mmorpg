from typing import Annotated, Literal

from pydantic import Field

from .base import ContentModel, WorldDefinition, WorldId, WorldSequence


DisplayLine = Annotated[str, Field(pattern=r"^[ -~]{1,20}$")]
DialogueLines = Annotated[WorldSequence[DisplayLine], Field(min_length=1)]
HeroClass = Literal["warrior", "priest", "mage"]


class DialogueSection(ContentModel):
    lines: DialogueLines
    # Lines shown instead of `lines` to heroes of one class.
    class_lines: dict[HeroClass, DialogueLines] = Field(default_factory=dict)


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
