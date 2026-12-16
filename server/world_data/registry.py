"""Read-only, in-memory indexes for a validated world content snapshot."""

from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from types import MappingProxyType

from .loader import LoadedContent
from .schemas import (
    CharacterClassDefinition, DialogueDefinition, ItemDefinition, LootTableDefinition,
    MapDefinition, MonsterDefinition, NpcDefinition, QuestDefinition, SkillDefinition,
    TalentTreeDefinition, WorldDefinition, ZoneDefinition,
)


class DuplicateWorldIdError(ValueError):
    def __init__(self, category: str, definition_id: str, first_source: Path, second_source: Path):
        self.category = category
        self.definition_id = definition_id
        self.first_source = first_source
        self.second_source = second_source
        super().__init__(f"Duplicate ID {definition_id!r} in {category}: {first_source} and {second_source}")


@dataclass(frozen=True, slots=True, init=False, eq=False)
class WorldRegistry:
    """Index loaded definitions by category and permanent ID, retaining their source paths."""

    zones: Mapping[str, ZoneDefinition]
    maps: Mapping[str, MapDefinition]
    npcs: Mapping[str, NpcDefinition]
    quests: Mapping[str, QuestDefinition]
    dialogue: Mapping[str, DialogueDefinition]
    monsters: Mapping[str, MonsterDefinition]
    items: Mapping[str, ItemDefinition]
    classes: Mapping[str, CharacterClassDefinition]
    skills: Mapping[str, SkillDefinition]
    talents: Mapping[str, TalentTreeDefinition]
    loot_tables: Mapping[str, LootTableDefinition]
    sources: Mapping[str, Mapping[str, Path]]
    counts: Mapping[str, int]

    def __init__(self, content: LoadedContent):
        indexes = {}
        sources = {}
        for field in fields(LoadedContent):
            category = field.name
            loaded: Mapping[Path, WorldDefinition] = getattr(content, category)
            by_id = {}
            source_by_id = {}
            for source, definition in loaded.items():
                if definition.id in source_by_id:
                    raise DuplicateWorldIdError(category, definition.id, source_by_id[definition.id], source)
                by_id[definition.id] = definition
                source_by_id[definition.id] = source
            indexes[category] = MappingProxyType(by_id)
            sources[category] = MappingProxyType(source_by_id)

        # Publish the snapshot only once all categories have passed the duplicate check.
        for category, index in indexes.items():
            object.__setattr__(self, category, index)
        counts = {category: len(index) for category, index in indexes.items()}
        object.__setattr__(self, "sources", MappingProxyType(sources))
        object.__setattr__(self, "counts", MappingProxyType(counts))
