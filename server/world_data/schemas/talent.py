from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from .base import ContentModel, DisplayText, WorldDefinition, WorldId, WorldSequence

# Stats a rank can raise. The first group adds to the character sheet; the
# second is shown on the COMBAT page until combat formulas use it.
SHEET_STATS = ("health", "armor", "strength", "agility", "intelligence", "will", "stamina", "luck",
               "damage_rate", "hit_rate", "critical_strike", "dodge", "resist_magic", "skill_chance")
TALENT_STATS = ("spell_power", "heal_power", "cast_speed", "energy_cost", "energy_regen", "threat")
TalentStat = Literal[SHEET_STATS + TALENT_STATS]  # type: ignore[valid-type]
# 8x8 boxed icons drawn by the realm (server/talents.py).
TalentIcon = Literal["sword", "crit", "target", "shield", "heart", "boot", "fist", "drop",
                     "bolt", "flame", "cross", "skull", "swirl", "book", "crown"]
PathName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=11)]

PATHS = 3
TIERS = 5


class Talent(ContentModel):
    id: WorldId
    name: DisplayText = Field(max_length=22)  # two lines of eleven on the cartridge
    path: int = Field(ge=0, lt=PATHS)
    tier: int = Field(ge=1, le=TIERS)
    max_rank: int = Field(ge=1, le=5)
    icon: TalentIcon
    bonuses: dict[TalentStat, int] = Field(min_length=1, max_length=2)  # per rank


class TalentTreeDefinition(WorldDefinition):
    """One class's tree; the ID is the class name in lower case. Tier 1 is
    the bottom of the ladder, and each talent above it needs a rank in the
    talent below it on the same path."""

    paths: WorldSequence[PathName] = Field(min_length=PATHS, max_length=PATHS)
    talents: WorldSequence[Talent] = Field(min_length=1, max_length=PATHS * TIERS)

    @model_validator(mode="after")
    def _one_talent_per_box(self):
        ids, boxes = set(), set()
        for talent in self.talents:
            if talent.id in ids:
                raise ValueError(f"talent ID {talent.id!r} appears twice")
            if (talent.path, talent.tier) in boxes:
                raise ValueError(f"two talents share path {talent.path} tier {talent.tier}")
            ids.add(talent.id)
            boxes.add((talent.path, talent.tier))
        return self
