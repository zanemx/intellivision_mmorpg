import unittest

from pydantic import ValidationError

from world_data.schemas import (
    ArmorDefinition, CharacterClassDefinition, ConsumableDefinition,
    MapDefinition, MonsterDefinition, QuestDefinition,
    SkillDefinition, WeaponDefinition, ZoneDefinition,
)
from world_data.schemas.dialogue import DialogueOffer, DialogueSection
from world_data.schemas.loot_table import LootEntry
from world_data.schemas.quest import ObjectiveType, QuestObjective, QuestRewards


COMMON = {"id": "sample_1", "name": "Sample"}


def map_fields():
    return {
        **COMMON, "zone_id": "some_zone", "terrain": ["#T" + "." * 18] * 11,
        "spawn_points": {"arrival": {"x": 2, "y": 0}},
    }


class WorldSchemaTest(unittest.TestCase):
    def test_fishing_spots_require_distinct_fishable_water_and_valid_bonuses(self):
        fields = map_fields()
        fields["terrain"][1] = "#T.~" + "." * 16
        spot = {"at": {"x": 3, "y": 1}, "bonus_percent": 10}
        for legacy in ({}, {"fishable_water": True}, {"fishable_water": False}):
            room = MapDefinition(**fields, **legacy, fishing_spots=[spot])
            self.assertTrue(room.is_fishable(3, 1))
            self.assertFalse(room.is_fishable(2, 1))
            self.assertFalse(room.is_fishable(-1, 1))
            self.assertEqual(room.fishing_table_id, "grobers_lake")
        for spots in ([spot, spot], [dict(spot, at={"x": 2, "y": 1})],
                      [dict(spot, bonus_percent=0)], [dict(spot, bonus_percent=101)]):
            with self.subTest(spots=spots), self.assertRaises(ValidationError):
                MapDefinition(**fields, fishing_spots=spots)

    def test_required_fields(self):
        fields = {**COMMON, "rules": {"combat_allowed": False}}
        for key in fields:
            with self.subTest(missing=key), self.assertRaises(ValidationError):
                ZoneDefinition.model_validate({k: v for k, v in fields.items() if k != key})
        with self.assertRaises(ValidationError):
            QuestObjective(type="defeat", monster_id="wolf", zone_id="forest")
        for model in (WeaponDefinition, ArmorDefinition, ConsumableDefinition):
            with self.subTest(model=model), self.assertRaises(ValidationError):
                model.model_validate(COMMON)

    def test_scalar_types_and_unexpected_fields(self):
        for rules in (False, {}, {"combat_allowed": "false"}, {"combat_allowed": 1},
                      {"combat_allowed": False, "extra": 0}):
            with self.subTest(rules=rules), self.assertRaises(ValidationError):
                ZoneDefinition(**COMMON, rules=rules)
        for name in (None, True, 1, "", "  "):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                SkillDefinition(id="strike", name=name, bonus_damage=1)
        with self.assertRaises(ValidationError):
            SkillDefinition(**COMMON, bonus_damage=1, current_level=2)
        with self.assertRaises(ValidationError):
            WeaponDefinition(**COMMON, attack=2, heal_amount=5)

    def test_ids_and_membership_lists(self):
        for bad in ("", "Bad", "some-id", "_start", "end_", "two__words", "1wolf", "wolf\n", 42):
            with self.subTest(id=bad), self.assertRaises(ValidationError):
                SkillDefinition(id=bad, name="Strike", bonus_damage=1)
            with self.subTest(reference=bad), self.assertRaises(ValidationError):
                LootEntry(item_id=bad, quantity=1, chance_percent=1)
        for ids in ("wolf", {"wolf"}, ["wolf", "wolf"], ["Bad ID"]):
            with self.subTest(ids=ids), self.assertRaises(ValidationError):
                CharacterClassDefinition(**COMMON, max_health=1, skill_ids=ids, starting_item_ids=[])
        with self.assertRaises(ValidationError):
            MapDefinition.model_validate({**map_fields(), "spawn_points": {"Bad ID": {"x": 3, "y": 0}}})

    def test_sprite_accepts_world_png_paths_and_legacy_ids(self):
        fields = {**COMMON, "max_health": 6, "attack": 2, "loot_table_id": "wolf"}
        for ref in (None, "forest_wolf", "assets/sprites/monsters/forest_wolf.png"):
            self.assertEqual(MonsterDefinition(**fields, sprite=ref).sprite, ref)
        for ref in ("/assets/sprites/monsters/wolf.png", "assets/sprites/../wolf.png",
                    "assets/sprites/monsters/ForestWolf.png", "assets/sprites/monsters/wolf.jpg"):
            with self.subTest(ref=ref), self.assertRaises(ValidationError):
                MonsterDefinition(**fields, sprite=ref)

    def test_quest_objective_and_rewards(self):
        objective = {"type": "defeat", "zone_id": "forest", "monster_id": "wolf", "count": 3}
        quest = QuestDefinition(**COMMON, objectives=[objective], turn_in_npc_id="elder",
                                rewards={"copper": 0, "experience": 0})
        self.assertIs(quest.objectives[0].type, ObjectiveType.DEFEAT)
        for override in ({"type": "fetch"}, {"count": 0}, {"count": True}, {"count": "3"}):
            with self.subTest(override=override), self.assertRaises(ValidationError):
                QuestObjective.model_validate({**objective, **override})
        with self.assertRaises(ValidationError):
            QuestDefinition.model_validate({**quest.model_dump(), "objectives": []})
        for key in ("copper", "experience"):
            with self.subTest(key=key), self.assertRaises(ValidationError):
                QuestRewards.model_validate({"copper": 0, "experience": 0, key: -1})

    def test_talk_and_collect_objective_fields_are_type_specific(self):
        fields = {**COMMON, "turn_in_npc_id": "elder", "rewards": {"copper": 0, "experience": 0}}
        speech = {"type": "speak_to", "npc_id": "bash"}
        collect = {"type": "collect", "item_id": "mud_minnow", "count": 2}
        catch = {"type": "catch", "item_id": "yellow_perch", "count": 6}
        deliver = {"type": "deliver", "item_id": "yellow_perch", "count": 3}
        quest = QuestDefinition(**fields, objectives=[speech, collect, catch, deliver])
        self.assertEqual([obj.count for obj in quest.objectives], [1, 2, 6, 3])
        for invalid in ({**speech, "count": 2}, {"type": "speak_to"}, {**collect, "count": False},
                        {**collect, "count": 0}, {**collect, "monster_id": "wolf"}, {"type": "collect", "count": 2},
                        {**catch, "count": 0}, {**catch, "count": "6"}, {"type": "catch", "count": 6},
                        {**deliver, "count": -1}, {**deliver, "count": 1.5}, {"type": "deliver", "count": 3}):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                QuestDefinition(**fields, objectives=[invalid])

    def test_quest_requirements(self):
        fields = {
            **COMMON, "turn_in_npc_id": "elder", "rewards": {"copper": 0, "experience": 0},
            "objectives": [{"type": "defeat", "zone_id": "forest", "monster_id": "wolf", "count": 1}],
        }
        for authored, expected in (({}, 1), ({"requirements": {}}, 1),
                                   ({"requirements": {"min_level": 3}}, 3)):
            with self.subTest(authored=authored):
                quest = QuestDefinition.model_validate({**fields, **authored})
                self.assertEqual(quest.requirements.min_level, expected)
                self.assertEqual(quest.requirements.completed_quest_ids, ())
                self.assertFalse(quest.repeatable)
        self.assertTrue(QuestDefinition(**fields, repeatable=True).repeatable)
        with self.assertRaises(ValidationError):
            QuestDefinition(**fields, repeatable="true")

        for parents in ([], ["intro", "hunt"]):
            with self.subTest(parents=parents):
                quest = QuestDefinition(**fields, requirements={"completed_quest_ids": parents})
                self.assertEqual(quest.requirements.completed_quest_ids, tuple(parents))
                self.assertEqual(quest.requirements.min_level, 1)
        for parents in ("hunt", ["hunt", "hunt"], ["Bad ID"], [1], None):
            with self.subTest(parents=parents), self.assertRaises(ValidationError) as caught:
                QuestDefinition(**fields, requirements={"completed_quest_ids": parents})
            self.assertEqual(caught.exception.errors()[0]["loc"][:2], ("requirements", "completed_quest_ids"))

        for level in (0, -1, 1.5, 3.0, "3", True, None):
            with self.subTest(level=level):
                with self.assertRaises(ValidationError) as caught:
                    QuestDefinition(**fields, requirements={"min_level": level})
                self.assertEqual(caught.exception.errors()[0]["loc"], ("requirements", "min_level"))

        for requirements in (None, [], 3, {"min_lvl": 3}):
            with self.subTest(requirements=requirements), self.assertRaises(ValidationError):
                QuestDefinition(**fields, requirements=requirements)

    def test_item_prices_and_combat_values(self):
        self.assertEqual(WeaponDefinition(**COMMON, attack=1, price=0).price, 0)
        self.assertIsNone(ArmorDefinition(**COMMON, defense=1).price)
        for model, fields in (
            (WeaponDefinition, {"attack": 1, "price": -1}), (WeaponDefinition, {"attack": True}),
            (ArmorDefinition, {"defense": -1}), (ConsumableDefinition, {"heal_amount": 0}),
            (SkillDefinition, {"bonus_damage": 1.5}),
            (MonsterDefinition, {"max_health": 0, "attack": 2, "loot_table_id": "wolf"}),
        ):
            with self.subTest(model=model, fields=fields), self.assertRaises(ValidationError):
                model.model_validate({**COMMON, **fields})

    def test_loot_quantity_and_probability(self):
        for chance in (0, 0.25, 100):
            self.assertEqual(LootEntry(item_id="potion", quantity=1, chance_percent=chance).chance_percent, chance)
        for chance in (-0.1, 101, float("nan"), float("inf"), "25", True):
            with self.subTest(chance=chance), self.assertRaises(ValidationError):
                LootEntry(item_id="potion", quantity=1, chance_percent=chance)
        for quantity in (0, -1, 1.5, "1", True):
            with self.subTest(quantity=quantity), self.assertRaises(ValidationError):
                LootEntry(item_id="potion", quantity=quantity, chance_percent=50)

    def test_dialogue_display_limits(self):
        line = "!" * 20
        offer = DialogueOffer(lines=[line], choices={"accept": line, "decline": "No"})
        self.assertEqual(offer.lines, (line,))
        for bad in ("", "!" * 21, "café", "a\nb", "end\n", "a\tb", 1):
            with self.subTest(line=bad), self.assertRaises(ValidationError):
                DialogueSection(lines=[bad])
            with self.subTest(choice=bad), self.assertRaises(ValidationError):
                DialogueOffer(lines=["Offer"], choices={"accept": bad, "decline": "No"})
        for lines in ([], "one line", {"one line"}):
            with self.subTest(lines=lines), self.assertRaises(ValidationError):
                DialogueSection(lines=lines)

    def test_rom_map_tiles_and_area_constraints(self):
        terrain = ["S.:#T~FdgX" + "." * 10] * 11
        gate = {"at": {"x": 8, "y": 0}, "to_map_id": "other", "to_spawn_id": "entry"}
        fields = {**map_fields(), "terrain": terrain, "area_id": 99, "transitions": [gate]}
        MapDefinition.model_validate(fields)
        for override in ({"area_id": 0}, {"area_id": 100}, {"area_id": "1"}, {"area_id": True},
                         {"terrain": [row.replace("S", ".") for row in terrain]},
                         {"transitions": [{**gate, "at": {"x": 0, "y": 0}}]},
                         {"transitions": [{**gate, "to_map_id": fields["id"]}]}):
            with self.subTest(override=override), self.assertRaises(ValidationError):
                MapDefinition.model_validate({**fields, **override})

    def test_map_dimensions_tiles_and_placements(self):
        fields = map_fields()
        for terrain in (["." * 20] * 10, ["." * 20] * 12, ["." * 19] * 11,
                        ["." * 21] * 11, ["?" * 20] * 11):
            with self.subTest(terrain=terrain), self.assertRaises(ValidationError):
                MapDefinition.model_validate({**fields, "terrain": terrain})

        for x, y in ((0, 0), (1, 0), (-1, 1), (20, 0), (2, 11), (2, -1), ("2", 1)):
            with self.subTest(position=(x, y)), self.assertRaises(ValidationError):
                MapDefinition.model_validate({**fields, "spawn_points": {"arrival": {"x": x, "y": y}}})
        gate = {"at": {"x": 19, "y": 10}, "to_map_id": "other", "to_spawn_id": "there"}
        spawn = {"monster_id": "wolf", "positions": [{"x": 5, "y": 1}]}
        MapDefinition(**fields, transitions=[gate], monster_spawns=[spawn])
        for changes in (
            {"transitions": [gate, gate]}, {"transitions": [{**gate, "to_map_id": fields["id"]}]},
            {"transitions": [{**gate, "at": {"x": 0, "y": 1}}]},
            {"monster_spawns": [spawn, spawn]}, {"monster_spawns": [{**spawn, "positions": []}]},
            {"monster_spawns": [{**spawn, "positions": [{"x": 1, "y": 1}]}]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                MapDefinition.model_validate({**fields, **changes})

    def test_deep_immutability_and_serialization(self):
        fields = map_fields()
        definition = MapDefinition.model_validate(fields)
        fields["spawn_points"]["arrival"]["x"] = 10
        fields["terrain"].clear()
        self.assertEqual(definition.spawn_points["arrival"].x, 2)
        self.assertEqual(len(definition.terrain), 11)
        with self.assertRaises(ValidationError):
            definition.name = "Edited"
        with self.assertRaises(ValidationError):
            definition.spawn_points["arrival"].x = 3
        with self.assertRaises(TypeError):
            definition.spawn_points["other"] = definition.spawn_points["arrival"]
        with self.assertRaises(TypeError):
            definition.terrain[0] = "." * 20
        self.assertEqual(MapDefinition.model_validate(definition.model_dump()), definition)
        self.assertEqual(MapDefinition.model_validate_json(definition.model_dump_json()), definition)
