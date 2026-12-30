"""Special moves: learning them from trainers and what each does in a fight."""
import unittest
from unittest.mock import Mock, patch

import moves
from combat import AROUND, JUMPED, Forest, Hero
from world import build_areas
from world_data.initialization import initialize_world


class MoveDefinitionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = initialize_world()

    def test_each_class_learns_a_move_every_two_levels_to_ten(self):
        for hero_class, first in ((0, ["power_strike"]), (1, []), (2, [])):
            chapter_one = [m for m in moves.class_moves(self.world, hero_class) if m.level <= 10]
            self.assertEqual([m.level for m in chapter_one], [1] * len(first) + [2, 4, 6, 8, 10])
            self.assertEqual([m.id for m in chapter_one if m.level == 1], first)

    def test_taunt_comes_before_rend_and_area_moves_start_on_the_eight_cards(self):
        warrior = [m.id for m in moves.class_moves(self.world, 0)]
        self.assertLess(warrior.index("taunt"), warrior.index("rend"))
        for move_id in ("thunder_clap", "frost_nova", "holy_sphere"):
            self.assertEqual(self.world.skills[move_id].reach, 1)

    def test_prices_climb_with_level(self):
        self.assertEqual([moves.price(level) for level in (1, 2, 4, 6, 8, 10)], [0, 32, 128, 288, 512, 800])

    def test_each_description_fits_the_move_screen(self):
        import textwrap
        for move in self.world.skills.values():
            self.assertLessEqual(len(textwrap.wrap(move.description.upper(), 20)), 4, move.id)

    def test_ghosts_are_undead_and_wolves_are_not(self):
        self.assertTrue(self.world.monsters["grey_lady"].undead)
        self.assertFalse(self.world.monsters["forest_wolf"].undead)


class FightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = initialize_world()
        cls.areas = build_areas(cls.world)

    def setUp(self):
        self.db = Mock()
        self.db.execute.return_value = []
        self.forest = Forest(self.db, self.world, self.areas[4], 4, 0)
        self.wolf = self.forest.wolves[0]
        for other in self.forest.wolves[1:]:
            other.health, other.next_step = 0, 999
        # A hero on open floor with three free cards to its east.
        self.hero_pos = next(p for p in sorted(self.forest.floor)
                             if all((p[0] + n, p[1]) in self.forest.floor for n in range(1, 4))
                             and all((p[0] + dx, p[1] + dy) in self.forest.floor for dx, dy in AROUND))
        self.forest.heroes[1] = Hero(self.hero_pos, 10, 100, 17)

    def east(self, n):
        return self.hero_pos[0] + n, self.hero_pos[1]

    def use(self, move_id, direction=4, now=10, energy=100):
        move = self.world.skills[move_id]
        with patch("moves.on_key", return_value=(move, 0)), \
                patch("combat.grant_loot"), patch("combat.credit_defeat", return_value=[]):
            return self.forest.use_move(1, 17, 0, 10, self.hero_pos, direction, now, 0, energy)

    def test_thunder_clap_hits_and_stuns_only_the_eight_cards(self):
        self.wolf.pos = self.east(1)
        result, spent, message = self.use("thunder_clap")
        self.assertEqual((spent, message), (20, "THUNDER CLAP"))
        self.assertEqual(self.wolf.health, self.world.monsters["forest_wolf"].max_health - 1)
        self.assertEqual(self.wolf.next_bite, 11)
        self.wolf.pos = self.east(2)
        self.assertEqual(self.use("thunder_clap")[2], "NOTHING AROUND YOU")

    def test_charge_dashes_beside_the_monster(self):
        self.wolf.pos = self.east(3)
        result, spent, _ = self.use("charge")
        self.assertEqual((result, spent), (JUMPED + 2, 10))
        self.assertEqual(self.forest.heroes[1].pos, self.east(2))
        self.assertEqual(self.wolf.next_move, 11)

    def test_charge_needs_a_free_line_and_a_gap(self):
        self.wolf.pos = self.east(3)
        self.forest.bystanders.add(self.east(1))
        self.assertEqual(self.use("charge")[2], "THE WAY IS BLOCKED")
        self.forest.bystanders.clear()
        self.wolf.pos = self.east(1)
        self.assertEqual(self.use("charge")[2], "TOO CLOSE TO CHARGE")

    def test_blink_jumps_two_cards(self):
        self.wolf.pos = (0, 0)
        result, _, _ = self.use("blink")
        self.assertEqual(result, JUMPED + 2)
        self.assertEqual(self.forest.heroes[1].pos, self.east(2))

    def test_shackle_holds_only_the_undead(self):
        self.wolf.pos = self.east(2)
        self.assertEqual(self.use("shackle_undead")[2], "ONLY THE UNDEAD")

    def test_polymorph_holds_until_a_hit_wakes_it(self):
        self.wolf.pos = self.east(2)
        self.wolf.target = 1
        self.use("polymorph")
        self.assertEqual((self.wolf.hold_until, self.wolf.target), (20, None))
        self.forest.damage_wolf(self.wolf, 1, 1, 12, 10)
        self.assertEqual((self.wolf.hold_until, self.wolf.next_move), (0, 12))

    def test_rend_bleeds_one_every_three_seconds_for_nine(self):
        self.wolf.pos = self.east(1)
        self.wolf.health = 10
        self.use("rend")
        with patch("combat.grant_loot"), patch("combat.credit_defeat", return_value=[]):
            self.forest.bleed(self.wolf, 15.9)
            self.assertEqual(self.wolf.health, 9)
            self.forest.bleed(self.wolf, 30)
        self.assertEqual((self.wolf.health, self.wolf.bleed_until), (7, 0))

    def test_frost_bolt_slows(self):
        self.wolf.pos = self.east(3)
        result, _, _ = self.use("frost_bolt")
        self.assertEqual((result, self.wolf.slow_until), (8, 15))

    def test_a_shield_soaks_a_bite(self):
        self.use("power_word_shield")
        hero = self.forest.heroes[1]
        self.assertEqual(hero.shield, 15)
        self.forest.bite(self.wolf, hero, 20)
        self.assertEqual((hero.shield, hero.health), (0, 95))

    def test_a_move_waits_out_its_cooldown_quietly_and_needs_energy(self):
        move = self.world.skills["thunder_clap"]
        with patch("moves.on_key", return_value=(move, 50)):
            self.assertEqual(self.forest.use_move(1, 17, 0, 10, self.hero_pos, 4, 10, 0, 100), (0, 0, None))
        self.wolf.pos = self.east(1)
        self.assertEqual(self.use("thunder_clap", energy=5)[2], "NOT ENOUGH ENERGY")


if __name__ == "__main__":
    unittest.main()
