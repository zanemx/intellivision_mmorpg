"""Models for validating one static world definition at a time."""

from .base import WorldDefinition
from .character_class import CharacterClassDefinition
from .dialogue import DialogueDefinition
from .item import ArmorDefinition, ConsumableDefinition, ItemDefinition, ToolDefinition, WeaponDefinition
from .loot_table import LootTableDefinition
from .map import MapDefinition
from .monster import MonsterDefinition
from .npc import NpcDefinition
from .quest import QuestDefinition
from .skill import SkillDefinition
from .talent import TalentTreeDefinition
from .zone import ZoneDefinition

__all__ = [
    "ArmorDefinition",
    "CharacterClassDefinition",
    "ConsumableDefinition",
    "ToolDefinition",
    "DialogueDefinition",
    "ItemDefinition",
    "LootTableDefinition",
    "MapDefinition",
    "MonsterDefinition",
    "NpcDefinition",
    "QuestDefinition",
    "SkillDefinition",
    "TalentTreeDefinition",
    "WeaponDefinition",
    "WorldDefinition",
    "ZoneDefinition",
]
