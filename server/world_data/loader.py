"""Read and validate static world definitions independently of the running realm."""

import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from stat import S_ISREG
from types import MappingProxyType
from typing import TypeVar

import yaml
from pydantic import ValidationError
from yaml.composer import ComposerError

from .schemas import (
    ArmorDefinition, CharacterClassDefinition, ConsumableDefinition, DialogueDefinition,
    ItemDefinition, LootTableDefinition, ToolDefinition, MapDefinition, MonsterDefinition, NpcDefinition,
    QuestDefinition, SkillDefinition, TalentTreeDefinition, WeaponDefinition, WorldDefinition,
    ZoneDefinition,
)


_REPO_ROOT = Path(__file__).resolve().parents[2]
_ITEM_SCHEMAS = MappingProxyType({
    "weapons": WeaponDefinition,
    "armor": ArmorDefinition,
    "consumables": ConsumableDefinition,
    "accessories": ItemDefinition,
    "materials": ItemDefinition,
    "quest_items": ItemDefinition,
    "tools": ToolDefinition,
})


class WorldLoadError(ValueError):
    """A source file or directory could not be loaded."""

    def __init__(self, path: Path, reason: str):
        self.path = path
        super().__init__(f"{path}: {reason}")


@dataclass(frozen=True)
class LoadedContent:
    """Validated definitions grouped by category and keyed by absolute source path."""

    zones: Mapping[Path, ZoneDefinition]
    maps: Mapping[Path, MapDefinition]
    npcs: Mapping[Path, NpcDefinition]
    quests: Mapping[Path, QuestDefinition]
    dialogue: Mapping[Path, DialogueDefinition]
    monsters: Mapping[Path, MonsterDefinition]
    items: Mapping[Path, ItemDefinition]
    classes: Mapping[Path, CharacterClassDefinition]
    skills: Mapping[Path, SkillDefinition]
    talents: Mapping[Path, TalentTreeDefinition]
    loot_tables: Mapping[Path, LootTableDefinition]


class _WorldYamlLoader(yaml.SafeLoader):
    def compose_mapping_node(self, anchor):
        # Check the written keys before PyYAML expands merges or constructs a dict.
        node = super().compose_mapping_node(anchor)
        seen = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode) or key.tag not in (
                "tag:yaml.org,2002:str", "tag:yaml.org,2002:merge",
            ):
                raise ComposerError("in world definition", node.start_mark,
                                    "expected a string mapping key", key.start_mark)
            if key.value in seen:
                raise ComposerError("in world definition", node.start_mark,
                                    f"duplicate YAML key {key.value!r}", key.start_mark)
            seen.add(key.value)
        return node


T = TypeVar("T", bound=WorldDefinition)


def _read_definition(path: Path, schema: type[T]) -> T:
    try:
        if not S_ISREG(path.stat().st_mode):
            raise WorldLoadError(path, "expected a regular YAML file")
        source = path.read_bytes()
    except OSError as exc:
        raise WorldLoadError(path, f"cannot read file: {exc.strerror or exc}") from exc
    try:
        data = yaml.load(source, Loader=_WorldYamlLoader)
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark
        location = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise WorldLoadError(path, f"invalid YAML{location}: {exc.problem or exc}") from exc
    except Exception as exc:
        # PyYAML scalar constructors also raise native errors for malformed tagged values.
        raise WorldLoadError(path, f"invalid YAML: {exc}") from exc
    if data is None:
        raise WorldLoadError(path, "empty definition: expected one YAML mapping")
    if not isinstance(data, dict):
        raise WorldLoadError(path, f"expected one YAML mapping, got {type(data).__name__}")
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        raise WorldLoadError(path, str(exc)) from exc


class WorldLoader:
    """Load a world tree. Relative paths are anchored at the repository root."""

    def __init__(self, world_path: str | Path = "world"):
        self.world_path = (_REPO_ROOT / world_path).resolve()

    def _yaml_files(self) -> Iterator[Path]:
        def scan_error(exc: OSError) -> None:
            path = Path(exc.filename) if exc.filename else self.world_path
            raise WorldLoadError(path, f"cannot scan directory: {exc.strerror or exc}") from exc

        for directory, subdirs, filenames in os.walk(self.world_path, onerror=scan_error):
            subdirs.sort()
            for name in filenames:
                path = Path(directory, name)
                if path.suffix.lower() in (".yaml", ".yml") and path.stem.lower() != "readme":
                    yield path

    def load(self) -> LoadedContent:
        """Return a complete snapshot or raise WorldLoadError with the failing path."""
        paths = {category.name: [] for category in fields(LoadedContent)}
        for path in sorted(self._yaml_files(), key=lambda p: p.as_posix()):
            parts = path.relative_to(self.world_path).parts
            if len(parts) < 2 or parts[0] not in paths:
                raise WorldLoadError(path, "unsupported content location; expected a world category directory")
            paths[parts[0]].append(path)

        def group(category: str, schema: type[T]) -> Mapping[Path, T]:
            return MappingProxyType({path: _read_definition(path, schema) for path in paths[category]})

        items = {}
        for path in paths["items"]:
            parts = path.relative_to(self.world_path).parts
            if len(parts) < 3 or parts[1] not in _ITEM_SCHEMAS:
                raise WorldLoadError(path, f"unsupported item location; expected one of {', '.join(_ITEM_SCHEMAS)}")
            items[path] = _read_definition(path, _ITEM_SCHEMAS[parts[1]])
            if items[path].sell_price and (parts[1] == "quest_items" or items[path].id == "fine_pole"):
                raise WorldLoadError(path, "quest items and auto-equipped gear cannot have a sell_price")

        return LoadedContent(
            zones=group("zones", ZoneDefinition),
            maps=group("maps", MapDefinition),
            npcs=group("npcs", NpcDefinition),
            quests=group("quests", QuestDefinition),
            dialogue=group("dialogue", DialogueDefinition),
            monsters=group("monsters", MonsterDefinition),
            items=MappingProxyType(items),
            classes=group("classes", CharacterClassDefinition),
            skills=group("skills", SkillDefinition),
            talents=group("talents", TalentTreeDefinition),
            loot_tables=group("loot_tables", LootTableDefinition),
        )
