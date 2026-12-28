from math import prod
import unittest
from unittest.mock import Mock, patch

from combat import Forest, Hero, Wolf, fishing_weights, kill_experience, paths, radius, recover_health, recover_meter
from inventory import grant_loot, loot_summary
from world import build_areas
from world_data.initialization import initialize_world


class ForestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = initialize_world()
        cls.area = build_areas(cls.world)[4]

    def setUp(self):
        # Use the authored layout and spawn data with an empty persisted room.
        self.db = Mock()
        self.db.execute.return_value = []
        # Trained heroes with a rod: the realm tests cover training and rods.
        patcher = patch.object(Forest, "fishing_problem", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.forest = Forest(self.db, self.world, self.area, 4, 0)
        self.wolf = self.forest.wolves[0]

    def test_lake_wolf_leaves_west_bank_alone_and_engages_on_east_bank(self):
        lake = Forest(self.db, self.world, build_areas(self.world)[5], 5, 0)
        wolf, = lake.wolves
        lake.heroes[1] = Hero((6, 6), 1, 100, 17)
        lake.advance(0)
        self.assertEqual((wolf.pos, wolf.target), ((18, 5), None))
        lake.heroes[2] = Hero((17, 5), 1, 100, 18)
        lake.advance(0.25)
        self.assertEqual(wolf.target, 2)
        self.assertEqual(lake.heroes[2].health, 80)
        lake.advance(1.24)
        self.assertEqual(lake.heroes[2].health, 80)
        lake.advance(1.25)
        self.assertEqual(lake.heroes[2].health, 60)
        for tick, hp in ((2.25, 40), (3.25, 20)):
            lake.advance(tick)
            self.assertEqual(lake.heroes[2].health, hp)
        lake.advance(4.25)
        self.assertNotIn(2, lake.heroes)
        self.assertEqual(lake.defeated_players, {18})
        self.assertEqual(lake.heroes[1].health, 100)

    def test_big_lake_wolf_moves_faster_and_respawns_at_full_strength(self):
        lake = Forest(self.db, self.world, build_areas(self.world)[5], 5, 0)
        wolf, = lake.wolves
        self.assertEqual(wolf.health, 12)
        lake.heroes[1] = Hero((18, 1), 1, 100, 17)
        lake.advance(0)
        self.assertEqual(wolf.pos, (18, 4))
        lake.advance(1.749)
        self.assertEqual(wolf.pos, (18, 4))
        lake.advance(1.75)
        self.assertEqual(wolf.pos, (18, 3))
        with patch("combat.grant_loot"), patch("combat.credit_defeat", return_value=[]) as credit:
            for hit in range(1, 7):
                self.assertEqual(lake.attack((18, 2), 1, 0, 1, 2, hit + 2), 6)
                self.assertEqual(wolf.health, 12 - 2 * hit)
            credit.assert_called_once_with(self.db, self.world, 1, "grobers_wolf", "grobers_lake", "grobers_lake")
        lake.advance(187.99)
        self.assertEqual(wolf.health, 0)
        lake.advance(188)
        self.assertEqual((wolf.pos, wolf.health), (wolf.home, 12))

    def test_lake_rolls_one_species_and_an_independent_skill_gain(self):
        lake = Forest(self.db, self.world, build_areas(self.world)[5], 5, 0)
        entries = self.world.loot_tables[lake.room.fishing_loot_table_id].entries
        weights = [entry.chance_percent for entry in entries]
        self.assertEqual([e.item_id for e in entries], [
            "mud_minnow", "reed_darter", "yellow_perch", "lake_trout",
            "silver_pike", "moonfin_char", "gilded_sturgeon",
        ])
        self.assertEqual(weights, [32, 23, 18, 14, 9, 3.5, 0.5])
        for entry in entries:
            for roll, gain in ((0.19, True), (0.20, False)):
                with (
                    self.subTest(item=entry.item_id, roll=roll),
                    patch("combat.random.choices", return_value=[entry]) as choose,
                    patch("combat.random.random", return_value=roll),
                    patch("inventory.credit_objective") as credit,
                    patch("combat.credit_objective") as catch_credit,
                ):
                    lake.catch_fish(9, 1.0, lake.water_sizes[7, 6])
                    choose.assert_called_once_with(entries, weights=weights)
                    update, stack = self.db.execute.call_args_list[-2:]
                    self.assertEqual(update.args[1], (4.0, int(gain), entry.item_id, gain, 9))
                    self.assertEqual(stack.args[1], (9, entry.item_id, 1))
                    credit.assert_called_once_with(self.db, self.world, 9, f"collect/{entry.item_id}", 1)
                    catch_credit.assert_called_once_with(self.db, self.world, 9, f"catch/{entry.item_id}")

    def test_water_size_changes_species_odds_but_not_bite_chance(self):
        areas = build_areas(self.world)
        entries = self.world.loot_tables["grobers_lake"].entries
        for upgrades in range(3):
            previous = [0] * 5
            for size in (1, 2, 15, 34, 53, 80):
                weights = fishing_weights(self.world, entries, upgrades, size)
                # Each higher rarity threshold becomes more likely, even with tackle.
                for i, rank in enumerate(range(2, 7)):
                    chance = sum(w for w, e in zip(weights, entries)
                                 if self.world.items[e.item_id].rarity_rank >= rank) / sum(weights)
                    self.assertGreater(chance, previous[i])
                    previous[i] = chance
        for area_id, phase, target, size in ((2, "D", (9, 6), 2), (1, "D", (5, 8), 15),
                                             (1, "N", (9, 8), 32), (5, "D", (7, 6), 53)):
            room = Forest(self.db, self.world, areas[area_id].for_phase(phase), area_id, 0)
            with (self.subTest(area=area_id, phase=phase), patch.object(room, "catch_fish") as caught,
                  patch("combat.random.random", side_effect=[.75, .749])):
                self.assertEqual(room.cast_line(9, 1, target), 0)
                self.assertEqual(room.cast_line(9, 5, target), 5)
                caught.assert_called_once_with(9, 5, size, 0)

    def test_tackle_improves_bite_and_rarity_and_uses_bait_on_a_miss(self):
        lake = Forest(self.db, self.world, build_areas(self.world)[5], 5, 0)
        entries = self.world.loot_tables[lake.room.fishing_table_id].entries
        previous = 0
        for upgrades in range(3):
            weights = fishing_weights(self.world, entries, upgrades, lake.water_sizes[7, 6])
            rare = sum(w for w, e in zip(weights, entries) if self.world.items[e.item_id].rarity_rank >= 4)
            self.assertGreater(rare / sum(weights), previous)
            previous = rare / sum(weights)
        for bait, pole, threshold in ((0, 0, .75), (5, 0, .85), (0, 1, .80), (5, 1, .90)):
            tackle = {"fishing_bait": bait, "fine_pole": pole}
            self.db.execute.return_value = [(key, count) for key, count in tackle.items() if count]
            with (patch("combat.random.random", side_effect=[threshold, threshold - .001]),
                  patch.object(lake, "catch_fish") as caught, patch("combat.remove_from_stack") as consume):
                self.assertEqual(lake.cast_line(9, 1, (7, 6)), 0)
                self.assertEqual(self.db.execute.call_args.args[1], (4.0, 9))
                caught.assert_not_called()
                self.assertEqual(consume.call_count, int(bool(bait)))
                self.assertEqual(lake.cast_line(9, 2, (7, 6)), 5)
                caught.assert_called_once_with(9, 2, 53, int(bool(bait)) + pole)
                if bait:
                    consume.assert_called_with(self.db, 9, "fishing_bait", bait, 1)
                else:
                    consume.assert_not_called()

    def test_fishing_spot_boosts_bites_without_changing_species_weights(self):
        lake = Forest(self.db, self.world, build_areas(self.world)[5], 5, 0)
        for bait, pole, threshold in ((0, 0, .85), (1, 0, .95), (0, 1, .90), (1, 1, 1.0)):
            self.db.execute.return_value = [(k, v) for k, v in
                                            (("fishing_bait", bait), ("fine_pole", pole)) if v]
            with (self.subTest(bait=bait, pole=pole), patch("combat.remove_from_stack"),
                  patch.object(lake, "catch_fish") as caught,
                  patch("combat.random.random", side_effect=[threshold - .001, threshold - .001, threshold])):
                self.assertEqual(lake.cast_line(9, 1, (7, 6)), 0)
                self.assertEqual(lake.cast_line(9, 2, (6, 5)), 5)
                if threshold < 1:
                    self.assertEqual(lake.cast_line(9, 3, (6, 5)), 0)
                caught.assert_called_once_with(9, 2, 53, bait + pole)

    def test_woodcutters_walk_tree_to_tree_and_draw_free_wolves(self):
        forest = Forest(self.db, self.world, build_areas(self.world)[8], 8, 0)  # Briarwood
        # Each chops for six seconds at a station, then walks a card a second.
        self.assertEqual(forest.woodcutter_cells(0)[0], (7, 1))
        self.assertEqual(forest.woodcutter_cells(5.9)[0], (7, 1))
        self.assertNotEqual(forest.woodcutter_cells(7)[0], (7, 1))
        self.assertTrue(all(cell in forest.floor for t in range(60) for cell in forest.woodcutter_cells(t)))
        # With no hero in the room's reach, a wolf goes after a nearby woodcutter,
        # stands beside it and bites (shown as a flinch), but it never dies.
        wolf = next(w for w in forest.wolves if w.home == (4, 3))
        forest.bystanders.add((0, 0))  # someone is in the room, so wolves stay out
        forest.advance(14)  # the first woodcutter chops at (4, 4) from 12 to 18 seconds
        self.assertEqual(wolf.target, -1)
        cell = forest.woodcutter_cells(14)[0]
        self.assertEqual(cell, (4, 4))
        self.assertLessEqual(abs(wolf.pos[0] - cell[0]) + abs(wolf.pos[1] - cell[1]), 1)
        bitten = wolf.next_bite - 1
        self.assertIn((*cell, "woodcutter_hurt"), forest.harvest_spots(bitten + .1))
        self.assertIn((*cell, "woodcutter"), forest.harvest_spots(bitten + .7))
        # A hero in reach takes priority.
        forest.heroes[7] = Hero((wolf.pos[0], wolf.pos[1] + 1), 1, 100, 70)
        forest.advance(16)
        self.assertEqual(wolf.target, 7)

    def test_meal_recovery_only_counts_active_time(self):
        self.assertEqual(recover_health(10, 500, 1000, 11000, 10, 20, 6000), (16, 500))
        self.assertEqual(recover_health(10, 500, 1000, 11000, 10, 20, 306000), (16, 500))
        self.assertEqual(recover_health(10, 500, 1000, 11000, 10, 0, 0), (13, 500))

    def test_health_recovery_preserves_fraction_across_short_polls(self):
        # 15 Will gives 4.5 HP in ten seconds, even over many uneven intervals.
        hp, fraction = 40, 6000
        for start in range(7, 10007, 127):
            hp, fraction = recover_health(hp, fraction, start, min(start + 127, 10007), 15, 0, 0)
        self.assertEqual((hp, fraction), (45, 1000))
        self.assertEqual(recover_health(40, 6000, 7, 10007, 15, 0, 0), (hp, fraction))
        self.assertEqual(recover_health(40, 6000, 500, 400, 15, 0, 0), (40, 6000))
        self.assertEqual(recover_health(99, 6000, 0, 10000, 15, 0, 0), (100, 0))

    def test_wolf_experience_scales_with_level(self):
        self.assertEqual([kill_experience(level, 3) for level in range(1, 10)],
                         [66, 63, 60, 48, 36, 24, 12, 0, 0])

    def test_detection_and_target_retention(self):
        self.assertEqual([radius(level, 3) for level in range(1, 8)], [5, 4, 3, 2, 1, 0, 0])
        routes = paths(self.wolf.pos, self.forest.floor, set())
        for level, reach in enumerate((5, 4, 3, 2, 1, 0), start=1):
            for tile, (distance, _) in routes.items():
                self.wolf.target = None
                self.forest.heroes = {9: Hero(tile, level, 100, 17)}
                self.forest.acquire(self.wolf, routes)
                self.assertEqual(self.wolf.target == 9, reach > 0 and distance <= reach)
        # A closer bystander cannot take over an engaged wolf.
        self.wolf.target = 9
        self.forest.heroes = {9: Hero((17, 8), 6, 100, 17), 3: Hero((5, 4), 1, 100, 12)}
        self.forest.acquire(self.wolf, routes)
        self.assertEqual(self.wolf.target, 9)
        del self.forest.heroes[9]
        self.forest.acquire(self.wolf, routes)
        self.assertEqual(self.wolf.target, 3)

    def test_path_around_tree_and_poll_cadence(self):
        # The trees at (3,2) and (4,2) block the direct route.
        start, end = (3, 1), (3, 3)
        route = paths(start, self.forest.floor, set())[end]
        self.assertEqual(route[0], 4)
        def chase(times):
            wolf = Wolf(start, start, 6, 1, 0.5, 0)
            self.forest.wolves = [wolf]
            hero = Hero(end, 6, 100, 17)
            self.forest.heroes = {1: hero}
            for now in times:
                self.forest.advance(now)
            return wolf.pos, hero.health
        self.assertEqual(chase([0.49]), (start, 100))
        self.assertEqual(chase([0.5]), (route[1], 100))
        self.assertEqual(chase([2.49]), (route[1], 100))
        second = paths(route[1], self.forest.floor, set())[end][1]
        self.assertEqual(chase([2.5]), (second, 100))
        self.assertEqual(chase([4.49]), (second, 100))
        self.assertEqual(chase([5.0])[1], 98)
        self.assertEqual(chase([5.99])[1], 98)
        self.assertEqual(chase([6.0])[1], 96)
        self.assertEqual(chase([6.0]), chase([i / 20 for i in range(121)]))

    def test_weapon_reach_and_obstruction(self):
        wolf = self.wolf
        self.assertEqual(self.forest.attack((5, 1), 11, 0, 1, 2, 1), 1)
        self.assertEqual(wolf.health, 6)
        self.assertEqual(self.forest.attack((5, 1), 11, 1, 1, 2, 1), 7)
        self.assertEqual((wolf.health, wolf.target), (4, 11))
        self.assertEqual(self.forest.attack((5, 2), 12, 0, 1, 2, 2), 6)
        self.assertEqual((wolf.health, wolf.target), (2, 11))
        # Tree between the caster and wolf, then the same wolf outside range.
        wolf.pos = (3, 3)
        self.assertEqual(self.forest.attack((3, 1), 12, 2, 1, 2, 3), 0)
        wolf.pos = (8, 1)
        self.assertEqual(self.forest.attack((3, 1), 12, 2, 1, 4, 4), 4)
        self.assertEqual(wolf.health, 2)

    def test_ice_freezes_and_holy_heals(self):
        wolf = self.wolf
        wolf.pos, wolf.health, wolf.next_move, wolf.next_bite = (5, 3), 8, 0, 0
        # Fire (mage stance 0) does full damage; ice (stance 1) half, and freezes.
        self.assertEqual(self.forest.attack((5, 1), 12, 2, 1, 2, 10, 0), 7)
        self.assertEqual(wolf.health, 6)
        self.assertEqual(self.forest.attack((5, 1), 12, 2, 1, 2, 11, 1), 7)
        self.assertEqual((wolf.health, wolf.next_move, wolf.next_bite), (5, 13, 13))
        # A holy priest heals the first other hero in line; the wolf behind is untouched.
        self.forest.heroes = {12: Hero((5, 1), 1, 100, 1), 13: Hero((5, 3), 1, 60, 2)}
        wolf.pos = (5, 4)
        self.assertEqual(self.forest.attack((5, 1), 12, 1, 1, 2, 12, 1), 7)
        self.assertIn(self.forest.heroes[13].health, (63, 64))  # a heal is 3 or 4
        self.assertEqual(wolf.health, 5)
        self.assertIsNone(self.forest.healed)
        # A wolf in the way takes 25% of the heal, rounded up (1), and stops the bolt.
        healed = self.forest.heroes[13].health
        wolf.pos = (5, 2)
        self.assertEqual(self.forest.attack((5, 1), 12, 1, 1, 2, 12.5, 1), 6)
        self.assertEqual((self.forest.heroes[13].health, wolf.health), (healed, 4))
        wolf.health = 5
        # No one in line: the bolt heals the priest (applied by packet).
        self.assertEqual(self.forest.attack((5, 1), 12, 1, 1, 4, 13, 1), 4)  # flies its full range
        self.assertEqual(self.forest.healed, 12)
        # Shadow (priest stance 0) still harms.
        self.assertEqual(self.forest.attack((5, 1), 12, 1, 1, 2, 14, 0), 6)
        self.assertEqual(wolf.health, 3)

    def test_elite_bite_and_ten_minute_respawn_wait_for_clear_home(self):
        den = Forest(self.db, self.world, build_areas(self.world)[9], 9, 0)
        elite, = [wolf for wolf in den.wolves if wolf.monster_id == "fenris"]
        hero = Hero((5, 4), 1, 100, 17)
        den.heroes[1] = hero
        den.advance(0)
        self.assertEqual((elite.health, elite.target, hero.health), (54, 1, 90))
        for hit in range(27):
            self.assertEqual(den.attack(hero.pos, 1, 0, 1, 1, hit * .5), 6)
            self.assertEqual(elite.health, 54 - (hit + 1) * 2)
        self.assertEqual(elite.next_step, 613)
        den.heroes.clear()
        den.advance(612.999)
        self.assertEqual(elite.health, 0)
        den.bystanders.add(elite.home)
        den.advance(613)
        self.assertEqual(elite.health, 0)
        den.bystanders.clear()
        den.advance(613.5)
        self.assertEqual((elite.pos, elite.health, elite.target), (elite.home, 54, None))

    def test_wolf_drop_rates_and_hud(self):
        # Every kill drops coin; items are occasional.
        regular = self.world.loot_tables["forest_wolf"]
        self.assertGreater(regular.copper_min, 0)
        self.db.reset_mock()
        with patch("inventory.random.random", return_value=.99), patch("inventory.random.randint", return_value=5):
            grant_loot(self.db, self.world, 1, regular)
        coin = self.db.execute.call_args_list[0].args
        self.assertIn("copper = copper +", coin[0])
        self.assertEqual(coin[1], (5, 1))
        self.assertEqual(self.db.execute.call_args_list[-1].args[1][0], "+5C")
        elite = self.world.loot_tables["fenris"]
        with patch("inventory.random.random", return_value=.99), patch("inventory.grant_item") as grant:
            grant_loot(self.db, self.world, 1, elite)
            self.assertEqual([call.args[3:] for call in grant.call_args_list], [("wolf_pelt", 2)])
        self.assertEqual(loot_summary(self.world, elite.entries, 250), "+2S50C +FENRIS CL +4")
        self.assertEqual(loot_summary(self.world, regular.entries[:1], 3), "+3C +WOLF PELT")
        self.assertEqual(loot_summary(self.world, [], 7), "+7C")

    def test_individual_three_minute_respawn(self):
        wolf = self.wolf
        wolf.pos, wolf.health = (5, 4), 2
        self.forest.attack((5, 3), 11, 0, 1, 2, 10)
        self.assertEqual((wolf.health, wolf.next_step), (0, 190))
        self.assertEqual((wolf.body, wolf.body_until), ((5, 4), 310))  # skinnable: the body stays 5 minutes
        other = self.forest.wolves[1]
        x, y = other.home
        other.health = 2
        self.forest.attack((x, y - 1), 11, 0, 1, 2, 40)
        self.forest.advance(189.999)
        self.assertEqual((wolf.health, other.health), (0, 0))
        self.forest.advance(190)
        self.assertEqual((wolf.pos, wolf.health, wolf.target), (wolf.home, 6, None))
        self.assertEqual(other.health, 0)
        self.forest.advance(220)
        self.assertEqual((other.pos, other.health), (other.home, 6))

    def test_respawn_waits_for_free_spawn(self):
        wolf = self.wolf
        wolf.health, wolf.next_step = 0, 180
        hero = Hero(wolf.home, 6, 100, 19)
        self.forest.heroes = {12: hero}
        self.forest.advance(0)
        self.assertEqual(wolf.next_step, 180)
        self.forest.advance(180)
        self.assertEqual(wolf.health, 0)
        hero.pos = (6, 3)
        self.forest.advance(180.5)
        self.assertEqual((wolf.pos, wolf.health), (wolf.home, 6))

    def test_chase_stops_at_another_hero_in_a_corridor(self):
        self.forest.floor = {(x, 1) for x in range(5)}
        wolf = Wolf((0, 1), (0, 1), 6, 7, 0, 0)
        self.forest.wolves = [wolf]
        self.forest.heroes = {7: Hero((4, 1), 1, 100, 17), 8: Hero((2, 1), 6, 100, 18)}
        self.forest.advance(2)
        self.assertLess(wolf.pos[0], 2)
        del self.forest.heroes[8]
        self.forest.advance(6.5)
        self.assertEqual(wolf.pos, (3, 1))

    def test_will_scaling_energy_and_fractional_recovery(self):
        for rate, expected in [(0, 10), (5, 12), (10, 14), (15, 16), (50, 30)]:
            value, fraction = 10, 0
            for _ in range(32):
                value, fraction = recover_meter(value, fraction, 125, rate)
            self.assertEqual(value, expected)
        self.assertEqual(recover_meter(99, 0, 30000, 50), (100, 0))
        self.assertEqual(recover_meter(20, 7500, 3000, 0), (20, 0))


class WolvesGiveWayTest(unittest.TestCase):
    """A wolf never shares a card with a hero: it gives way as a hero would."""

    def forest(self, wolf, heroes=()):
        from combat import Forest, Hero
        forest = Forest.__new__(Forest)
        forest.floor = {(x, y) for x in range(10) for y in range(10)}
        forest.wolves, forest.bystanders = [wolf], set()
        forest.heroes = {cid: Hero(pos, 1, 100, cid) for cid, pos in heroes}
        return forest

    def test_a_wolf_that_stepped_in_carries_on_or_steps_back(self):
        from combat import Wolf
        wolf = Wolf((0, 0), (5, 5), 10, None, 0, 0, came_from=(4, 5))
        self.forest(wolf).make_room(1, (5, 5))
        self.assertEqual(wolf.pos, (6, 5))  # the card beyond the hero
        wolf = Wolf((0, 0), (5, 5), 10, None, 0, 0, came_from=(4, 5))
        self.forest(wolf, [(2, (6, 5))]).make_room(1, (5, 5))
        self.assertEqual(wolf.pos, (4, 5))  # beyond is taken: back where it came from

    def test_a_wolf_the_hero_walked_into_moves_along(self):
        from combat import Wolf
        wolf = Wolf((0, 0), (5, 5), 10, None, 0, 0)
        forest = self.forest(wolf, [(1, (5, 7))])
        forest.make_room(1, (5, 5), (5, 7))
        self.assertEqual(wolf.pos, (5, 4))
        self.assertEqual(forest.heroes[1].pos, (5, 5))


class HauntedCellarTest(unittest.TestCase):
    """Elites in the instance: packs, threat, casters, healers and boss wails."""
    @classmethod
    def setUpClass(cls):
        cls.world = initialize_world()
        cls.areas = build_areas(cls.world)

    def room(self, area_id):
        db = Mock()
        db.execute.return_value = []
        return Forest(db, self.world, self.areas[area_id], area_id, 0, 1, 7)

    def test_the_rooms_form_one_instanced_ring(self):
        self.assertEqual(self.areas[38].instance_zone, "haunted_cellar")
        self.assertIsNone(self.areas[37].instance_zone)
        self.assertEqual(self.room(38).store, 38 + 7 * 100_000)

    def test_a_pack_comes_together_and_a_loner_stays(self):
        forest = self.room(38)  # Cold Passage: a pack of two servants and one alone
        a, b, loner = forest.wolves
        forest.heroes[1] = Hero((11, 3), 8, 100, 17)
        forest.advance(0)
        self.assertEqual((a.target, b.target, loner.target), (1, 1, None))
        self.assertEqual((a.pack, b.pack, loner.pack), (1, 1, None))

    def test_a_warrior_holds_threat_over_a_mage(self):
        forest = self.room(38)
        a = forest.wolves[0]
        forest.wolves[1].health = 0  # keep its pack-mate out of the line of fire
        forest.wolves[1].next_step = 999
        forest.heroes[1] = Hero((13, 2), 8, 100, 17)  # warrior beside the servant at (13, 3)
        forest.heroes[2] = Hero((13, 6), 8, 100, 18)  # mage three cards below
        forest.attack((13, 2), 1, 0, 8, 2, 0)          # one swing south: 2 damage, 6 threat
        self.assertEqual(a.threat[1], 6)
        for t in (0.5, 1.0):
            forest.attack((13, 6), 2, 2, 8, 1, t)       # two bolts north: 4 threat
        forest.advance(1.0)
        self.assertEqual(a.target, 1)
        for t in (1.5, 2.0):
            forest.attack((13, 6), 2, 2, 8, 1, t)       # 8 threat now passes 6 by more than 10%
        forest.advance(2.0)
        self.assertEqual(a.target, 2)

    def test_casters_strike_from_a_distance(self):
        forest = self.room(39)  # Drowned Cistern
        spirit = forest.wolves[0]
        self.assertEqual(spirit.monster_id, "drowned_spirit")
        forest.heroes[1] = Hero((7, 4), 8, 100, 17)
        forest.advance(0)
        self.assertEqual(spirit.target, 1)
        self.assertLess(forest.heroes[1].health, 100)
        self.assertNotEqual(abs(spirit.pos[0] - 7) + abs(spirit.pos[1] - 4), 1)

    def test_a_healer_mends_its_pack(self):
        forest = self.room(41)  # Weeping Gallery: two wailing spirits and a mourning shade
        spirit = forest.wolves[0]
        shade = next(w for w in forest.wolves if w.monster_id == "mourning_shade")
        forest.heroes[1] = Hero((6, 3), 9, 100, 17)
        spirit.health = 8
        forest.advance(0)
        self.assertEqual(shade.target, 1)
        self.assertEqual(spirit.health, 14)
        forest.advance(1)
        self.assertEqual(spirit.health, 14)  # the next heal waits three seconds

    def test_a_boss_wail_reaches_every_hero_and_an_empty_room_resets_it(self):
        forest = self.room(42)  # Old Crypt
        keeper, = forest.wolves
        forest.heroes[1] = Hero((9, 3), 10, 100, 17)
        forest.heroes[2] = Hero((15, 9), 10, 100, 18)  # far off, still in the room
        keeper.threat[1] = 5
        forest.advance(0)
        self.assertEqual(forest.heroes[2].health, 96)
        self.assertEqual(forest.heroes[1].health, 100 - 4 - 6)
        keeper.health = 30
        forest.heroes.clear()
        forest.advance(1)
        self.assertEqual((keeper.health, keeper.threat, keeper.pos), (80, {}, (9, 2)))

    def test_elites_give_double_and_bosses_four_times_the_xp(self):
        from combat import BOSS_XP, ELITE_XP
        self.assertEqual((ELITE_XP, BOSS_XP), (2, 4))
