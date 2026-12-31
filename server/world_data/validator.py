"""Check relationships in a fully loaded world registry."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from itertools import groupby
from math import isclose
from operator import attrgetter
from pathlib import Path
from typing import TypeVar

from .registry import WorldRegistry
from .schemas import (
    CharacterClassDefinition, ConsumableDefinition, DialogueDefinition, LootTableDefinition, MapDefinition,
    MonsterDefinition, NpcDefinition, QuestDefinition, WorldDefinition,
)


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    category: str
    definition_id: str
    source: Path
    field: str
    message: str


class WorldValidationError(ValueError):
    """All independent relationship errors found in a registry."""

    def __init__(self, issues: list[ValidationIssue]):
        by_definition = attrgetter("category", "definition_id", "source")
        self.issues = tuple(sorted(issues, key=by_definition))
        lines = ["[WORLD VALIDATION FAILED]"]
        for (category, definition_id, source), group in groupby(self.issues, key=by_definition):
            lines.extend(("", f"{source} [{category}/{definition_id}]"))
            lines.extend(f"  {issue.field}: {issue.message}" for issue in group)
        count = len(self.issues)
        noun = "error" if count == 1 else "errors"
        lines.extend(("", f"{count} validation {noun} found."))
        super().__init__("\n".join(lines))


Findings = Iterator[tuple[str, str]]
T = TypeVar("T", bound=WorldDefinition)


def _reference(field: str, target: str, definitions: Mapping[str, WorldDefinition], kind: str) -> Findings:
    if target not in definitions:
        yield field, f"{kind} {target!r} does not exist."


class WorldValidator:
    def __init__(self, world: WorldRegistry):
        self.world = world

    def validate(self) -> None:
        """Return on success or raise WorldValidationError with the complete report."""
        issues: list[ValidationIssue] = []

        def check(category: str, definitions: Mapping[str, T], rule: Callable[[T], Findings]) -> None:
            for definition_id, definition in definitions.items():
                for field, message in rule(definition):
                    source = self.world.sources[category][definition_id]
                    issues.append(ValidationIssue(category, definition_id, source, field, message))

        check("maps", self.world.maps, self._map)
        area_ids: dict[int, str] = {}
        for map_id, area in sorted(self.world.maps.items()):
            if area.area_id is None:
                continue
            if area.area_id in area_ids:
                other = area_ids[area.area_id]
                issues.append(ValidationIssue(
                    "maps", map_id, self.world.sources["maps"][map_id], "area_id",
                    f"Area ID {area.area_id} also belongs to {other!r} ({self.world.sources['maps'][other]}).",
                ))
            else:
                area_ids[area.area_id] = map_id
        check("npcs", self.world.npcs, self._npc)
        check("dialogue", self.world.dialogue, self._dialogue)
        check("quests", self.world.quests, self._quest)
        issues.extend(self._quest_cycles())
        check("monsters", self.world.monsters, self._monster)
        check("classes", self.world.classes, self._character_class)
        check("loot_tables", self.world.loot_tables, self._loot_table)
        if issues:
            raise WorldValidationError(issues)

    def _map(self, area: MapDefinition) -> Findings:
        yield from _reference("zone_id", area.zone_id, self.world.zones, "Zone")
        if table_id := area.fishing_table_id:
            table = self.world.loot_tables.get(table_id)
            if table is None:
                yield "fishing_loot_table_id", f"Loot table {table_id!r} does not exist."
            elif any(entry.quantity != 1 for entry in table.entries) or not isclose(
                sum(entry.chance_percent for entry in table.entries), 100
            ):
                yield "fishing_loot_table_id", f"Fishing table {table.id!r} needs single fish with chances totaling 100%."
        for i, transition in enumerate(area.transitions):
            field = f"transitions[{i}]"
            if transition.required_quest_id:
                yield from _reference(f"{field}.required_quest_id", transition.required_quest_id, self.world.quests, "Quest")
            destination = self.world.maps.get(transition.to_map_id)
            if destination is None:
                yield f"{field}.to_map_id", f"Map {transition.to_map_id!r} does not exist."
                continue
            if area.area_id is not None and destination.area_id is None:
                yield f"{field}.to_map_id", f"ROM gate destination {destination.id!r} requires an area_id."
            if transition.to_spawn_id not in destination.spawn_points:
                yield f"{field}.to_spawn_id", (
                    f"Map {destination.id!r} has no spawn point {transition.to_spawn_id!r}."
                )
        for i, spawn in enumerate(area.monster_spawns):
            field = f"monster_spawns[{i}].monster_id"
            yield from _reference(field, spawn.monster_id, self.world.monsters, "Monster")

    def _npc(self, npc: NpcDefinition) -> Findings:
        area = self.world.maps.get(npc.map_id)
        if area is None:
            yield "map_id", f"Map {npc.map_id!r} does not exist."
        elif not area.is_walkable(npc.position):
            yield "position", f"Tile ({npc.position.x}, {npc.position.y}) on map {area.id!r} is blocked."
        if area and npc.role == "innkeeper" and (area.area_id is None or "home" not in area.spawn_points):
            yield "map_id", "An innkeeper requires a numbered map with a home spawn point."

        if npc.fishing_shop:
            for item_id in ("fishing_bait", "fine_pole"):
                item = self.world.items.get(item_id)
                if not item or not item.price:
                    yield "fishing_shop", f"Fishing shop requires a positive price on {item_id!r}."
        for i, item_id in enumerate(npc.wares):
            item = self.world.items.get(item_id)
            if not item or not item.price:
                yield f"wares[{i}]", f"Wares require an item with a positive price: {item_id!r}."
        if npc.wares and npc.role not in ("weapon_vendor", "armor_vendor", "potion_vendor", "fishmonger"):
            yield "wares", "Only vendors sell wares."
        for i, recipe_id in enumerate(npc.recipe_ids):
            dish = self.world.items.get(recipe_id)
            if not isinstance(dish, ConsumableDefinition) or not dish.ingredient_id:
                yield f"recipe_ids[{i}]", f"Recipe {recipe_id!r} requires a consumable with an ingredient."
            elif dish.ingredient_id == dish.id or dish.ingredient_id not in self.world.items:
                yield f"recipe_ids[{i}]", f"Invalid ingredient {dish.ingredient_id!r} for {recipe_id!r}."

        if npc.dialogue_id is None and npc.additional_dialogue_ids:
            yield "dialogue_id", "Name the first dialogue in dialogue_id."
        if (npc.dialogue_id is None and npc.role is None and not npc.fishing_shop and not npc.recipe_ids
                and not npc.fishing_trainer and not npc.buys_fish and npc.greeting is None):
            yield "dialogue_id", "An NPC needs a dialogue, a service role or a greeting."
        if (npc.role == "trainer") != (npc.trainer_class is not None):
            yield "trainer_class", "A trainer names the one class it trains; other NPCs have none."
        for i, quest_id in enumerate(npc.quest_ids):
            yield from _reference(f"quest_ids[{i}]", quest_id, self.world.quests, "Quest")
        bound = set()
        for index, dialogue_id in enumerate(npc.dialogue_ids):
            field = "dialogue_id" if index == 0 else f"additional_dialogue_ids[{index - 1}]"
            dialogue = self.world.dialogue.get(dialogue_id)
            if dialogue is None:
                yield field, f"Dialogue {dialogue_id!r} does not exist."
                continue
            if dialogue.quest_id in bound:
                yield field, f"This NPC already has dialogue for quest {dialogue.quest_id!r}."
            bound.add(dialogue.quest_id)
            quest = self.world.quests.get(dialogue.quest_id)
            if (quest is not None and quest.id not in npc.quest_ids and quest.turn_in_npc_id != npc.id
                    and not any(obj.type == "speak_to" and obj.npc_id == npc.id for obj in quest.objectives)):
                yield field, (
                    f"Dialogue {dialogue.id!r} concerns quest {quest.id!r}, "
                    f"which this NPC neither offers nor receives for turn-in."
                )
        for index, quest_id in enumerate(npc.quest_ids):
            if quest_id in self.world.quests and quest_id not in bound:
                yield f"quest_ids[{index}]", f"Offered quest {quest_id!r} needs dialogue on this NPC."

    def _dialogue(self, dialogue: DialogueDefinition) -> Findings:
        yield from _reference("quest_id", dialogue.quest_id, self.world.quests, "Quest")

    def _quest(self, quest: QuestDefinition) -> Findings:
        yield from _reference("turn_in_npc_id", quest.turn_in_npc_id, self.world.npcs, "NPC")
        for i, quest_id in enumerate(quest.requirements.completed_quest_ids):
            yield from _reference(f"requirements.completed_quest_ids[{i}]", quest_id, self.world.quests, "Quest")
        for i, reward in enumerate(quest.rewards.items):
            yield from _reference(f"rewards.items[{i}].item_id", reward.item_id, self.world.items, "Item")
        recipient = self.world.npcs.get(quest.turn_in_npc_id)
        if quest.delivery_items and recipient and not any(
            self.world.dialogue[key].quest_id == quest.id for key in recipient.dialogue_ids if key in self.world.dialogue
        ):
            yield "turn_in_npc_id", f"NPC {recipient.id!r} needs dialogue to receive delivery quest {quest.id!r}."
        for i, objective in enumerate(quest.objectives):
            field = f"objectives[{i}]"
            if objective.type == "break_dummy":
                room = self.world.maps.get(objective.map_id)
                if room is None or not any("X" in row for row in room.terrain):
                    yield f"{field}.map_id", f"Map {objective.map_id!r} must contain a training dummy (X)."
                continue
            if objective.type == "practice":
                continue  # The schema lists the actions the server can see.
            if objective.type in ("collect", "catch", "deliver"):
                yield from _reference(f"{field}.item_id", objective.item_id, self.world.items, "Item")
                continue
            if objective.type == "speak_to":
                npc = self.world.npcs.get(objective.npc_id)
                if npc is None:
                    yield field + ".npc_id", f"NPC {objective.npc_id!r} does not exist."
                elif not any(self.world.dialogue[key].quest_id == quest.id for key in npc.dialogue_ids
                             if key in self.world.dialogue):
                    yield field + ".npc_id", f"NPC {npc.id!r} needs dialogue for quest {quest.id!r}."
                continue
            yield from _reference(f"{field}.monster_id", objective.monster_id, self.world.monsters, "Monster")
            zone = self.world.zones.get(objective.zone_id)
            if zone is None:
                yield f"{field}.zone_id", f"Zone {objective.zone_id!r} does not exist."
            elif not zone.rules.combat_allowed:
                yield f"{field}.zone_id", f"A defeat objective requires combat, which zone {zone.id!r} disables."

    def _quest_cycles(self) -> Iterator[ValidationIssue]:
        quests = self.world.quests
        visited = set()
        for root in quests:
            if root in visited:
                continue
            # Track the current chain separately so two branches can share a prerequisite.
            chain = {root: 0}
            stack = [(root, enumerate(quests[root].requirements.completed_quest_ids))]
            while stack:
                quest_id, parents = stack[-1]
                for index, parent in parents:
                    if parent in chain:
                        cycle = [*list(chain)[chain[parent]:], parent]
                        yield ValidationIssue("quests", quest_id, self.world.sources["quests"][quest_id],
                                              f"requirements.completed_quest_ids[{index}]",
                                              "Quest prerequisite cycle: " + " -> ".join(cycle))
                    elif parent in quests and parent not in visited:
                        chain[parent] = len(chain)
                        stack.append((parent, enumerate(quests[parent].requirements.completed_quest_ids)))
                        break
                else:
                    stack.pop()
                    del chain[quest_id]
                    visited.add(quest_id)

    def _monster(self, monster: MonsterDefinition) -> Findings:
        yield from _reference("loot_table_id", monster.loot_table_id, self.world.loot_tables, "Loot table")

    def _character_class(self, character_class: CharacterClassDefinition) -> Findings:
        for i, item_id in enumerate(character_class.starting_item_ids):
            yield from _reference(f"starting_item_ids[{i}]", item_id, self.world.items, "Item")
        for i, skill_id in enumerate(character_class.skill_ids):
            yield from _reference(f"skill_ids[{i}]", skill_id, self.world.skills, "Skill")

    def _loot_table(self, table: LootTableDefinition) -> Findings:
        if table.copper_max < table.copper_min:
            yield "copper_max", "copper_max must be at least copper_min."
        if not table.entries and not table.copper_max:
            yield "entries", "A loot table drops coin, items or both."
        for i, entry in enumerate(table.entries):
            yield from _reference(f"entries[{i}].item_id", entry.item_id, self.world.items, "Item")
