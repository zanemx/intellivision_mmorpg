from dataclasses import fields
import os
from pathlib import Path
from struct import unpack
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from world_data.loader import WorldLoader, WorldLoadError
from world_data.schemas import (
    ArmorDefinition, CharacterClassDefinition, ConsumableDefinition, DialogueDefinition,
    ItemDefinition, LootTableDefinition, MapDefinition, MonsterDefinition, NpcDefinition,
    QuestDefinition, SkillDefinition, TalentTreeDefinition, WeaponDefinition, ZoneDefinition,
)


WORLD = Path(__file__).resolve().parent.parent / "world"
ZONE = "id: village\nname: Village\nrules: {combat_allowed: false}\n"


class WorldLoaderTest(unittest.TestCase):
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

    def test_repository_world(self):
        content = WorldLoader().load()
        samples = (
            (content.zones, "zones/starting_village", ZoneDefinition),
            (content.zones, "zones/wolf_forest", ZoneDefinition),
            (content.maps, "maps/forest_entrance", MapDefinition),
            (content.maps, "maps/village_exterior", MapDefinition),
            (content.npcs, "npcs/village_elder", NpcDefinition),
            (content.quests, "quests/wolf_problem", QuestDefinition),
            (content.dialogue, "dialogue/village_elder", DialogueDefinition),
            (content.monsters, "monsters/forest_wolf", MonsterDefinition),
            (content.items, "items/armor/leather_armor", ArmorDefinition),
            (content.items, "items/consumables/health_potion", ConsumableDefinition),
            (content.items, "items/weapons/iron_sword", WeaponDefinition),
            (content.classes, "classes/warrior", CharacterClassDefinition),
            (content.skills, "skills/power_strike", SkillDefinition),
            (content.talents, "talents/warrior", TalentTreeDefinition),
            (content.loot_tables, "loot_tables/forest_wolf", LootTableDefinition),
        )
        for group, relative, model in samples:
            with self.subTest(relative=relative):
                self.assertIsInstance(group[WORLD / (relative + ".yaml")], model)
        for category in fields(content):
            for path, definition in getattr(content, category.name).items():
                with self.subTest(path=path):
                    self.assertEqual(definition.id, path.stem)

    def test_shipped_sprites_reference_packaged_pngs(self):
        content = WorldLoader(WORLD).load()
        for group, category, name in ((content.npcs, "npcs", "village_elder"),
                                      (content.monsters, "monsters", "forest_wolf"),
                                      (content.classes, "classes", "warrior")):
            with self.subTest(name=name):
                sprite = group[WORLD / category / f"{name}.yaml"].sprite
                self.assertEqual(sprite, f"assets/sprites/{category}/{name}.png")
                with (WORLD / sprite).open("rb") as image:
                    self.assertEqual(image.read(8), b"\x89PNG\r\n\x1a\n")
                    self.assertEqual(image.read(8), b"\x00\x00\x00\rIHDR")
                    self.assertEqual(unpack(">II", image.read(8)), (8, 8))

    def test_empty_world_and_non_content_files(self):
        self.assertTrue(all(not group for group in vars(self.loader.load()).values()))
        (self.root / "maps").mkdir()
        for relative in ("README.md", "zones/README.yaml", "spells/.gitkeep",
                         "other/notes.txt", "items/weapons/old.yaml.bak"):
            self.write(relative, "[invalid YAML")
        self.assertTrue(all(not group for group in vars(self.loader.load()).values()))

    def test_item_subdirectories_select_the_schema(self):
        for category, model, extra in (
            ("weapons", WeaponDefinition, "attack: 2"), ("armor", ArmorDefinition, "defense: 1"),
            ("consumables", ConsumableDefinition, "heal_amount: 3"),
            ("accessories", ItemDefinition, ""), ("materials", ItemDefinition, ""),
            ("quest_items", ItemDefinition, ""),
        ):
            with self.subTest(category=category):
                path = self.write(f"items/{category}/starter/sample.yml",
                                  f"id: sample\nname: Sample\n{extra}\n")
                self.assertIs(type(self.loader.load().items[path]), model)
        self.assertEqual(len(self.loader.load().items), 6)

    def test_sorted_paths_preserve_duplicate_ids_and_sources(self):
        paths = [self.write(name, ZONE) for name in
                 ("zones/z.yaml", "zones/north/hill.yml", "zones/a.yaml")]
        zones = self.loader.load().zones
        self.assertEqual(list(zones), sorted(paths))
        self.assertEqual([zone.id for zone in zones.values()], ["village"] * 3)
        self.assertEqual(list(self.loader.load().zones), list(zones))
        for path in paths:
            self.assertEqual(path.read_text(encoding="utf-8"), ZONE)
        with self.assertRaises(TypeError):
            zones[paths[0]] = zones[paths[1]]

    def test_sell_prices_protect_quest_goods_currency_and_auto_equipment(self):
        for kind, key in (("quest_items/story", "letter"), ("materials", "silver"), ("accessories", "fine_pole")):
            path = self.write(f"items/{kind}/{key}.yaml", f"id: {key}\nname: Example\nsell_price: 1\n")
            with self.assertRaisesRegex(WorldLoadError, "cannot have a sell_price"):
                self.loader.load()
            path.unlink()

    def test_paths_are_independent_of_working_directory(self):
        path = self.write("zones/village.yml", ZONE)
        # Use a repository-relative path to the temporary fixture, even outside the checkout.
        relative = os.path.relpath(self.root, WORLD.parent)
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root / "zones")
        self.assertEqual(WorldLoader(relative).load().zones, self.loader.load().zones)
        self.assertEqual(self.loader.load().zones[path].name, "Village")

    def test_missing_root_and_non_directory_root(self):
        for root in (self.root / "missing", self.write("plain_file", "")):
            with self.subTest(root=root), self.assertRaises(WorldLoadError) as error:
                WorldLoader(root).load()
            self.assertEqual(error.exception.path, root)
            self.assertIn("directory", str(error.exception))

    def test_unsupported_yaml_locations(self):
        for name in ("loose.yaml", "unknown/entry.yml", "spells/entry.yaml",
                     "items/loose.yml", "items/misspelled/nested/entry.yaml"):
            path = self.write(name, "id: entry\nname: Entry")
            with self.subTest(name=name), self.assertRaisesRegex(WorldLoadError, "unsupported") as error:
                self.loader.load()
            self.assertEqual(error.exception.path, path)
            path.unlink()

    def test_invalid_yaml_and_malformed_documents(self):
        for text, reason in (
            ("name: [unfinished", "line"), ("# only a comment", "empty definition"),
            ("[]", "expected one YAML mapping"), ("scalar", "expected one YAML mapping"),
            ("{}\n---\n{}", "invalid YAML"), ("!!python/tuple [a, b]", "invalid YAML"),
            ("name: !!timestamp bad", "invalid YAML"),
        ):
            path = self.write("zones/bad.yaml", text)
            with self.subTest(text=text), self.assertRaisesRegex(WorldLoadError, reason) as error:
                self.loader.load()
            self.assertIn(str(path), str(error.exception))

    def test_duplicate_keys_at_any_depth_report_the_line(self):
        for text, key, line in (
            (ZONE + "id: other\n", "id", 4),
            ('rules:\n  combat_allowed: true\n  "combat_allowed": false', "combat_allowed", 3),
            ("rules: {<<: {combat_allowed: false, combat_allowed: true}}", "combat_allowed", 1),
        ):
            path = self.write("zones/bad.yaml", text)
            with self.subTest(key=key, line=line), self.assertRaises(WorldLoadError) as error:
                self.loader.load()
            self.assertEqual(error.exception.path, path)
            self.assertIn(f"duplicate YAML key '{key}'", str(error.exception))
            self.assertIn(f"line {line},", str(error.exception))

    def test_schema_failure_and_clean_retry(self):
        good = self.write("zones/a.yaml", ZONE)
        bad = self.write("zones/b.yml", ZONE.replace("false", '"no"'))
        with self.assertRaisesRegex(WorldLoadError, r"rules\.combat_allowed") as error:
            self.loader.load()
        self.assertEqual(error.exception.path, bad)
        self.write("zones/b.yml", ZONE + "extra: 1")
        with self.assertRaisesRegex(WorldLoadError, "extra"):
            self.loader.load()
        bad.unlink()
        self.assertEqual(list(self.loader.load().zones), [good])

    def test_invalid_quest_level_reports_source_and_field(self):
        path = self.write("quests/hunt.yaml",
                          "id: hunt\nname: Hunt\nrequirements: {min_level: 0}\n"
                          "objectives: [{type: defeat, monster_id: wolf, zone_id: forest, count: 1}]\n"
                          "turn_in_npc_id: elder\nrewards: {gold: 0, experience: 0}\n")
        with self.assertRaisesRegex(WorldLoadError, r"requirements\.min_level") as caught:
            self.loader.load()
        self.assertEqual(caught.exception.path, path)
        self.assertIn(str(path), str(caught.exception))
        self.assertIn("greater than 0", str(caught.exception))

    def test_dangling_references_are_preserved(self):
        path = self.write("monsters/cub.yml", "id: cub\nname: Cub\nmax_health: 3\n"
                                              "attack: 1\nloot_table_id: future_loot")
        self.assertEqual(self.loader.load().monsters[path].loot_table_id, "future_loot")

    def test_unreadable_file(self):
        path = self.write("zones/village.yaml", ZONE)
        with patch.object(Path, "read_bytes", side_effect=PermissionError(13, "permission denied")):
            with self.assertRaisesRegex(WorldLoadError, "permission denied") as error:
                self.loader.load()
        self.assertEqual(error.exception.path, path)
