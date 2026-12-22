from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yaml

from world_data.loader import WorldLoadError, WorldLoader
from world_data.registry import WorldRegistry
from world_data.validator import WorldValidationError, WorldValidator


WORLD = Path(__file__).resolve().parent.parent / "world"


class WorldValidatorTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.loader = WorldLoader(self.root)

    def write(self, relative, **fields):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"id": path.stem, "name": path.stem, **fields}
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return path

    def write_map(self, name, **fields):
        # The first tile of each row is a wall.
        data = {"terrain": ["#" + "." * 19] * 11, "spawn_points": {}, "zone_id": "woods"}
        self.write(f"maps/{name}.yaml", **{**data, **fields})

    def write_npc(self, name, **fields):
        data = {"map_id": "clearing", "position": {"x": 1, "y": 0}, "dialogue_id": "offer"}
        self.write(f"npcs/{name}.yaml", **{**data, **fields})

    def write_dialogue(self, quest_id):
        section = {"lines": ["Hello"]}
        self.write("dialogue/offer.yaml", quest_id=quest_id,
                   offer={**section, "choices": {"accept": "Yes", "decline": "No"}},
                   active=section, turn_in=section, completed=section)

    def write_quest(self, name="hunt", **fields):
        data = {"turn_in_npc_id": "warden", "rewards": {"copper": 1, "experience": 1},
                "objectives": [{"type": "defeat", "monster_id": "wolf", "zone_id": "woods", "count": 1}]}
        self.write(f"quests/{name}.yaml", **{**data, **fields})

    def write_hunt(self):
        self.write("zones/woods.yaml", rules={"combat_allowed": True})
        self.write_map("clearing", monster_spawns=[{"monster_id": "wolf", "positions": [{"x": 2, "y": 0}]}])
        self.write("items/materials/pelt.yaml")
        self.write("loot_tables/wolf.yaml", entries=[{"item_id": "pelt", "quantity": 1, "chance_percent": 100}])
        self.write("monsters/wolf.yaml", max_health=1, attack=1, loot_table_id="wolf")
        self.write_dialogue("hunt")
        self.write_npc("elder", quest_ids=["hunt"])
        self.write_npc("warden")
        self.write_quest()

    def validate(self):
        WorldValidator(WorldRegistry(self.loader.load())).validate()

    def test_sample_world(self):
        world = WorldRegistry(WorldLoader(WORLD).load())
        self.assertTrue(world.quests)
        self.assertIsNone(WorldValidator(world).validate())

    def test_innkeeper_requires_a_playable_home_spawn(self):
        self.write("zones/woods.yaml", rules={"combat_allowed": False})
        self.write("npcs/host.yaml", role="innkeeper", map_id="clearing", position={"x": 1, "y": 0})
        self.write_map("clearing")
        with self.assertRaisesRegex(WorldValidationError, "numbered map with a home spawn"):
            self.validate()
        self.write_map("clearing", area_id=2, terrain=["#S" + "." * 18] * 11,
                       spawn_points={"home": {"x": 2, "y": 1}})
        self.validate()

    def test_additional_dialogues_bind_distinct_offered_quests(self):
        self.write_hunt()
        self.write_quest("second")
        path = self.root / "dialogue/offer.yaml"
        second = yaml.safe_load(path.read_text())
        second.update(id="extra", quest_id="second")
        self.write("dialogue/extra.yaml", **second)
        self.write_npc("elder", quest_ids=["hunt", "second"], additional_dialogue_ids=["extra"])
        self.validate()

        for offers, dialogues, message in (
            (["hunt", "second"], ["missing"], "Dialogue 'missing' does not exist"),
            (["hunt", "second"], [], "Offered quest 'second' needs dialogue"),
            (["hunt"], ["offer"], "already has dialogue for quest 'hunt'"),
            (["hunt"], ["extra"], "neither offers nor receives"),
        ):
            with self.subTest(offers=offers, dialogues=dialogues):
                self.write_npc("elder", quest_ids=offers, additional_dialogue_ids=dialogues)
                with self.assertRaisesRegex(WorldValidationError, message):
                    self.validate()

    def test_rom_area_ids_and_gate_destinations(self):
        self.write("zones/woods.yml", rules={"combat_allowed": False})
        self.write_map("draft", spawn_points={"entry": {"x": 1, "y": 1}})
        terrain = ["Sg" + "." * 18] + ["." * 20] * 10
        self.write_map("south", terrain=terrain, area_id=1)
        self.write_map("north", terrain=terrain, area_id=1, transitions=[
            {"at": {"x": 1, "y": 0}, "to_map_id": "draft", "to_spawn_id": "entry"}])
        with self.assertRaises(WorldValidationError) as caught:
            self.validate()
        report = str(caught.exception)
        for detail in ("Area ID 1", "north.yaml", "south.yaml", "destination 'draft' requires an area_id"):
            self.assertIn(detail, report)

    def test_lake_requires_a_table_that_awards_one_fish(self):
        self.write_hunt()
        self.write_map("clearing", fishing_loot_table_id="missing")
        with self.assertRaisesRegex(WorldValidationError, "Loot table 'missing'"):
            self.validate()
        self.write_map("clearing", fishing_loot_table_id="wolf")
        for quantity, chance in ((1, 0), (1, 99), (2, 100)):
            self.write("loot_tables/wolf.yaml", entries=[dict(item_id="pelt", quantity=quantity, chance_percent=chance)])
            with self.subTest(quantity=quantity, chance=chance), self.assertRaisesRegex(WorldValidationError, "single fish"):
                self.validate()

    def test_empty_and_unreferenced_categories(self):
        self.validate()
        self.write("skills/strike.yaml", bonus_damage=2)
        self.validate()

    def test_giver_and_turn_in_can_differ_and_validation_uses_only_the_snapshot(self):
        self.write_hunt()
        world = WorldRegistry(self.loader.load())
        validator = WorldValidator(world)
        before = {
            (category, key): definition.model_dump(mode="json")
            for category in world.counts for key, definition in getattr(world, category).items()
        }
        with ExitStack() as stack:
            for name in ("builtins.open", "pathlib.Path.open", "os.scandir", "os.stat"):
                stack.enter_context(patch(name, side_effect=AssertionError(f"unexpected {name}")))
            self.assertIsNone(validator.validate())
            self.assertIsNone(validator.validate())
            for (category, key), data in before.items():
                self.assertEqual(getattr(world, category)[key].model_dump(mode="json"), data)

    def test_map_zone_destination_spawn_and_monster_references(self):
        self.write("zones/woods.yaml", rules={"combat_allowed": True})
        self.write_map("south")
        self.write_map("north", zone_id="nowhere", spawn_points={"gate": {"x": 2, "y": 1}},
                       transitions=[
                           {"at": {"x": 1, "y": 0}, "to_map_id": "absent", "to_spawn_id": "gate"},
                           {"at": {"x": 2, "y": 0}, "to_map_id": "south", "to_spawn_id": "gate"},
                       ], monster_spawns=[{"monster_id": "absent", "positions": [{"x": 3, "y": 1}]}])
        with self.assertRaises(WorldValidationError) as caught:
            self.validate()
        self.assertEqual([issue.field for issue in caught.exception.issues], [
            "zone_id", "transitions[0].to_map_id", "transitions[1].to_spawn_id", "monster_spawns[0].monster_id",
        ])
        self.assertIn("Map 'south' has no spawn point 'gate'", str(caught.exception))

    def test_missing_npc_quest_dialogue_map_objective_and_loot_table_references(self):
        self.write_hunt()
        self.write_npc("elder", map_id="absent", dialogue_id="absent", quest_ids=["lost"])
        self.write_dialogue("lost")
        self.write_quest(turn_in_npc_id="absent", rewards={"copper": 0, "experience": 0,
                        "items": [{"item_id": "lost", "quantity": 1}]}, objectives=[
            {"type": "defeat", "count": 1, "monster_id": "cub", "zone_id": "grove"}])
        self.write("monsters/wolf.yaml", max_health=1, attack=1, loot_table_id="absent")
        with self.assertRaises(WorldValidationError) as caught:
            self.validate()
        self.assertCountEqual(
            [(issue.category, issue.definition_id, issue.field) for issue in caught.exception.issues],
            [("dialogue", "offer", "quest_id"), ("monsters", "wolf", "loot_table_id"),
             ("npcs", "elder", "map_id"), ("npcs", "elder", "dialogue_id"), ("npcs", "elder", "quest_ids[0]"),
             ("quests", "hunt", "rewards.items[0].item_id"), ("quests", "hunt", "turn_in_npc_id"), ("quests", "hunt", "objectives[0].zone_id"),
             ("quests", "hunt", "objectives[0].monster_id")],
        )

    def test_contradictory_quest_dialogue_noncombat_zone_and_blocked_npc(self):
        self.write_hunt()
        self.write("zones/woods.yaml", rules={"combat_allowed": False})
        self.write_npc("bystander", position={"x": 0, "y": 2})
        with self.assertRaises(WorldValidationError) as caught:
            self.validate()
        self.assertEqual([(issue.definition_id, issue.field) for issue in caught.exception.issues], [
            ("bystander", "position"), ("bystander", "dialogue_id"), ("hunt", "objectives[0].zone_id"),
        ])
        self.assertIn("(0, 2)", str(caught.exception))
        self.assertIn("combat", str(caught.exception))

    def test_source_fields_and_report_order_are_stable_across_registry_orders_and_retries(self):
        first = self.write("classes/starter.yml", id="archer", max_health=5,
                           starting_item_ids=["bow"], skill_ids=["aim"])
        self.write("classes/another.yml", id="warrior", max_health=8, starting_item_ids=[], skill_ids=["strike"])
        self.write("loot_tables/chest.yaml", entries=[{"item_id": "gem", "quantity": 1, "chance_percent": 5}])
        content = self.loader.load()
        reversed_classes = dict(reversed(list(content.classes.items())))
        reports = []
        for snapshot in (content, replace(content, classes=reversed_classes)):
            validator = WorldValidator(WorldRegistry(snapshot))
            for _ in range(2):
                with self.assertRaises(WorldValidationError) as caught:
                    validator.validate()
                reports.append(str(caught.exception))
                issues = caught.exception.issues
                self.assertEqual([(issue.definition_id, issue.field) for issue in issues], [
                    ("archer", "starting_item_ids[0]"), ("archer", "skill_ids[0]"),
                    ("warrior", "skill_ids[0]"), ("chest", "entries[0].item_id"),
                ])
                self.assertEqual((issues[0].category, issues[0].source), ("classes", first))
                self.assertIn(f"{first} [classes/archer]", reports[-1])
                self.assertIn("Skill 'aim' does not exist.", reports[-1])
                self.assertIn("4 validation errors found.", reports[-1])
        self.assertEqual(len(set(reports)), 1)

    def test_off_grid_npc_position_is_rejected_by_the_existing_schema(self):
        self.write_npc("elder", position={"x": 20, "y": 0})
        with self.assertRaisesRegex(WorldLoadError, r"position\.x"):
            self.loader.load()

    def test_quest_chains_can_share_prerequisites(self):
        self.write_hunt()
        self.write_quest("road", requirements={"completed_quest_ids": ["hunt"]})
        self.write_quest("lake", requirements={"completed_quest_ids": ["hunt"]})
        self.write_quest("home", requirements={"completed_quest_ids": ["road", "lake"]})
        self.validate()

    def test_conversation_and_collection_objectives_validate_their_targets(self):
        self.write_hunt()
        self.write_quest(objectives=[{"type": "speak_to", "npc_id": "absent"},
                                    {"type": "collect", "item_id": "missing", "count": 2},
                                    {"type": "catch", "item_id": "missing_fish", "count": 6},
                                    {"type": "deliver", "item_id": "missing_perch", "count": 3}])
        with self.assertRaises(WorldValidationError) as caught:
            self.validate()
        self.assertEqual([issue.field for issue in caught.exception.issues],
                         ["objectives[0].npc_id", "objectives[1].item_id", "objectives[2].item_id", "objectives[3].item_id"])
        self.write_npc("scout", dialogue_id="offer")
        self.write_quest(objectives=[{"type": "speak_to", "npc_id": "scout"},
                                    {"type": "collect", "item_id": "pelt", "count": 2}])
        self.validate()
        self.write_npc("scout", dialogue_id="missing")
        with self.assertRaisesRegex(WorldValidationError, "needs dialogue for quest 'hunt'"):
            self.validate()

    def test_delivery_requires_dialogue_at_recipient(self):
        self.write_hunt()
        self.write_quest(objectives=[{"type": "deliver", "item_id": "pelt", "count": 2}])
        self.validate()
        self.write_npc("warden", dialogue_id="missing")
        with self.assertRaisesRegex(WorldValidationError, "needs dialogue to receive delivery quest 'hunt'"):
            self.validate()

    def test_quest_chains_report_missing_ids_self_references_and_cycles(self):
        self.write_hunt()
        self.write_quest("hunt", requirements={"completed_quest_ids": ["hunt", "missing"]})
        self.write_quest("road", requirements={"completed_quest_ids": ["lake"]})
        self.write_quest("lake", requirements={"completed_quest_ids": ["home"]})
        self.write_quest("home", requirements={"completed_quest_ids": ["road"]})
        with self.assertRaises(WorldValidationError) as caught:
            self.validate()
        issues = caught.exception.issues
        self.assertEqual(len(issues), 3)
        for issue in issues:
            self.assertEqual(issue.source, self.root / "quests" / (issue.definition_id + ".yaml"))
        self.assertIn(("requirements.completed_quest_ids[1]", "Quest 'missing' does not exist."),
                      [(issue.field, issue.message) for issue in issues])
        cycles = [issue.message for issue in issues if issue.field == "requirements.completed_quest_ids[0]"]
        self.assertEqual(cycles, ["Quest prerequisite cycle: hunt -> hunt",
                                  "Quest prerequisite cycle: home -> road -> lake -> home"])

    def test_top_level_quest_prerequisites_and_skill_ranks_are_outside_the_schemas(self):
        for name, other in (("first", "second"), ("second", "first")):
            self.write_quest(name, prerequisite_quest_ids=[other])
        with self.assertRaisesRegex(WorldLoadError, "prerequisite_quest_ids"):
            self.loader.load()
        for path in (self.root / "quests").iterdir():
            path.unlink()
        for name, other in (("first", "second"), ("second", "first")):
            self.write(f"skills/{name}.yaml", bonus_damage=1, max_rank=1,
                       prerequisites=[{"skill_id": other, "rank": 2}])
        with self.assertRaises(WorldLoadError) as caught:
            self.loader.load()
        self.assertIn("prerequisites", str(caught.exception))
        self.assertIn("max_rank", str(caught.exception))
