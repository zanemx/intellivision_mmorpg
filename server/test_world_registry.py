from contextlib import ExitStack
from dataclasses import FrozenInstanceError
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from world_data.loader import WorldLoader
from world_data.registry import DuplicateWorldIdError, WorldRegistry
from world_data.schemas import WeaponDefinition


WORLD = Path(__file__).resolve().parent.parent / "world"
ZONE = "id: village\nname: Village\nrules: {combat_allowed: false}\n"


class WorldRegistryTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.loader = WorldLoader(self.root)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_registers_every_category_from_the_repository(self):
        content = WorldLoader(WORLD).load()
        world = WorldRegistry(content)
        samples = {
            "zones": "starting_village", "maps": "village_exterior", "npcs": "village_elder",
            "quests": "wolf_problem", "dialogue": "village_elder", "monsters": "forest_wolf",
            "items": "iron_sword", "classes": "warrior", "skills": "power_strike",
            "talents": "warrior", "loot_tables": "forest_wolf",
        }
        self.assertEqual(world.counts.keys(), samples.keys())
        for category, sample_id in samples.items():
            with self.subTest(category=category):
                loaded = getattr(content, category)
                index = getattr(world, category)
                self.assertEqual(index[sample_id].id, sample_id)
                self.assertEqual(world.counts[category], len(loaded))
                self.assertEqual(list(index.values()), list(loaded.values()))
                for source, definition in loaded.items():
                    self.assertIs(index[definition.id], definition)
                    self.assertEqual(world.sources[category][definition.id], source)
        self.assertIsInstance(world.items["iron_sword"], WeaponDefinition)

    def test_missing_ids_and_empty_counts(self):
        world = WorldRegistry(self.loader.load())
        for category, count in world.counts.items():
            with self.subTest(category=category):
                index = getattr(world, category)
                self.assertEqual(count, 0)
                self.assertEqual(len(index), 0)
                self.assertEqual(world.sources[category], {})
                self.assertIsNone(index.get("missing"))
                with self.assertRaises(KeyError):
                    index["missing"]

    def test_duplicate_id_reports_both_files_and_preserves_prior_registry(self):
        first = self.write("zones/a.yaml", ZONE)
        original = WorldRegistry(self.loader.load())
        second = self.write("zones/b.yml", ZONE)
        with self.assertRaises(DuplicateWorldIdError) as caught:
            WorldRegistry(self.loader.load())
        error = caught.exception
        self.assertEqual((error.category, error.definition_id), ("zones", "village"))
        self.assertEqual((error.first_source, error.second_source), (first, second))
        for detail in ("zones", "village", str(first), str(second)):
            self.assertIn(detail, str(error))
        self.assertEqual(list(original.zones), ["village"])
        self.assertEqual(original.sources["zones"]["village"], first)

    def test_duplicate_items_across_subcategories(self):
        armor = self.write("items/armor/iron.yaml", "id: iron\nname: Armor\ndefense: 1")
        sword = self.write("items/weapons/iron.yaml", "id: iron\nname: Sword\nattack: 2")
        with self.assertRaises(DuplicateWorldIdError) as caught:
            WorldRegistry(self.loader.load())
        error = caught.exception
        self.assertEqual((error.category, error.definition_id), ("items", "iron"))
        self.assertEqual({error.first_source, error.second_source}, {armor, sword})

    def test_read_only_indexes_metadata_and_nested_definitions(self):
        terrain = "\n".join('  - "...................."' for _ in range(11))
        self.write("maps/test.yaml", f"id: test\nname: Test\nzone_id: future_zone\n"
                   f"terrain:\n{terrain}\nspawn_points: {{start: {{x: 2, y: 3}}}}")
        world = WorldRegistry(self.loader.load())
        room = world.maps["test"]
        with self.assertRaises(FrozenInstanceError):
            world.maps = {}
        with self.assertRaises(TypeError):
            world.maps["copy"] = room
        with self.assertRaises(TypeError):
            del world.maps["test"]
        with self.assertRaises(TypeError):
            world.counts["maps"] = 0
        with self.assertRaises(TypeError):
            world.sources["maps"] = {}
        with self.assertRaises(TypeError):
            del world.sources["maps"]["test"]
        with self.assertRaises(ValidationError):
            room.name = "Edited"
        with self.assertRaises(TypeError):
            room.terrain[0] = "#" * 20
        with self.assertRaises(TypeError):
            del room.spawn_points["start"]
        with self.assertRaises(ValidationError):
            room.spawn_points["start"].x = 1

    def test_independent_registries(self):
        self.write("zones/village.yaml", ZONE)
        first = WorldRegistry(self.loader.load())
        self.write("zones/village.yaml", ZONE.replace("Village", "New Village"))
        self.write("zones/forest.yaml", ZONE.replace("village", "forest").replace("Village", "Forest"))
        second = WorldRegistry(self.loader.load())
        self.assertEqual([zone.name for zone in first.zones.values()], ["Village"])
        self.assertEqual([zone.name for zone in second.zones.values()], ["Forest", "New Village"])
        self.assertEqual((first.counts["zones"], second.counts["zones"]), (1, 2))

    def test_construction_and_lookups_use_only_loaded_content(self):
        source = self.write("zones/village.yaml", ZONE)
        content = self.loader.load()
        source.unlink()
        with ExitStack() as stack:
            for name in ("builtins.open", "pathlib.Path.open", "os.stat", "os.scandir"):
                stack.enter_context(patch(name, side_effect=AssertionError(f"unexpected call to {name}")))
            world = WorldRegistry(content)
            self.assertEqual(world.zones["village"].name, "Village")
            self.assertIsNone(world.zones.get("unknown"))
            self.assertEqual(world.sources["zones"]["village"], source)
            self.assertEqual(world.counts["zones"], 1)
