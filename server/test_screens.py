"""Character screen pages fit the cartridge's reader."""
import unittest

import screens


class ScreenPackingTest(unittest.TestCase):
    def test_repeated_colors_are_dropped(self):
        self.assertEqual(screens.pack("W10", ["~7A~7B", "~7C~2D"]), "W10~7AB|C~2D")

    def test_inventory_page_stays_within_one_reply(self):
        class Item:
            name, rarity_code = "Gilded Sturgeon Deluxe", 5

        class World:
            items = {"x": Item()}

        rows = screens.inventory_rows(World(), [("x", 99999)] * 20)
        self.assertLessEqual(len(rows), 10)
        for row in rows:
            visible = row.replace("~7", "").replace("^8", "#")
            self.assertLessEqual(len(visible), 20)


if __name__ == "__main__":
    unittest.main()


class GearScreenTest(unittest.TestCase):
    def test_inventory_gems_match_gear_in_rarity_order(self):
        import gear
        from pathlib import Path
        from world_data.schemas.item import ItemDefinition, RARITIES

        source = (Path(__file__).parent.parent / "client/source/fujinet-controller.bas").read_text()
        data = source.split("rarity_cards:", 1)[1].split("DATA ", 1)[1].splitlines()[0]
        cards = [int(value.lstrip("$"), 16) for value in data.split(",")]
        self.assertEqual(RARITIES, ("poor", "common", "uncommon", "rare", "epic", "legendary"))
        for rank, (rarity, color) in enumerate(zip(RARITIES, (8, 7, 5, 1, 13, 6)), 1):
            item = ItemDefinition(id="sample", name="Sample", rarity=rarity)
            self.assertEqual(item.rarity_rank, rank)
            self.assertEqual(gear.RARITY_COLOR[rarity], color)
            self.assertEqual(cards[item.rarity_code], 0x0930 | (color & 7) | ((color & 8) << 9))

    def test_icon_art_is_four_cards(self):
        import gear
        art = gear.icon_art(gear.EMPTY_ICONS[0])
        self.assertEqual(len(art), 32)
        self.assertEqual(art[1], 0b00000111)  # row 1, top-left card: ".....###"

    def test_gear_page_fits_one_reply_with_every_slot_filled(self):
        import gear
        from world_data.loader import WorldLoader
        from world_data.registry import WorldRegistry
        world = WorldRegistry(WorldLoader().load())
        equipped = {slot: ("iron_sword" if slot > 5 else "leather_cap", 15) for slot in range(8)}
        for selected in range(8):
            rows = [screens.title_row(5, 7)] + screens.grid_rows(screens.gear_cells(world, equipped, selected))
            reply = screens.pack("W782A", rows + ["~2DISC:SLOT ENTER:VIEW"])
            self.assertLessEqual(len(reply), 255)


class SocialPhraseTest(unittest.TestCase):
    def test_rom_phrases_match_the_server(self):
        import social
        from pathlib import Path
        source = (Path(__file__).parent.parent / "client/source/fujinet-controller.bas").read_text()
        lines = source[source.index("chat_text:"):].splitlines()[1:9]
        rom = ["".join(chr(int(n)) for n in line.split("DATA")[1].split(",")).rstrip() for line in lines]
        self.assertEqual(rom, ["PARTY..."] + list(social.PHRASES))


class TalentTreeTest(unittest.TestCase):
    """Every class tree fits the cartridge: 255-byte replies, 128-byte art."""

    @classmethod
    def setUpClass(cls):
        from world_data.loader import WorldLoader
        from world_data.registry import WorldRegistry
        cls.world = WorldRegistry(WorldLoader().load())

    class FakeDb:
        def __init__(self, hero_class, ranks, level):
            self.hero_class, self.ranks, self.level = hero_class, ranks, level

        def execute(self, query, args=()):
            class Rows:
                def __init__(self, rows):
                    self.rows = rows

                def fetchone(self):
                    return self.rows[0] if self.rows else None

                def fetchall(self):
                    return self.rows
            if "FROM character_talents" in query:
                return Rows(list(self.ranks.items()))
            if "SELECT level" in query:
                return Rows([(self.level,)])
            if "INSERT" in query:
                return Rows([])
            return Rows([(1, self.hero_class, 0, 0, 0)])

    def test_every_class_has_a_full_tree(self):
        for name in ("warrior", "priest", "mage"):
            tree = self.world.talents[name]
            self.assertEqual(len(tree.talents), 15)
            self.assertEqual(len({(t.path, t.tier) for t in tree.talents}), 15)

    def test_replies_fit_the_mailbox(self):
        import random
        import talents
        rng = random.Random(7)
        self.assertEqual([len(talents.art(page)) for page in (2, 3)], [128, 128])
        for hero_class, name in enumerate(("warrior", "priest", "mage")):
            tree = self.world.talents[name]
            for _ in range(60):
                share = rng.random()
                ranks = {t.id: rng.randint(1, t.max_rank) for t in tree.talents if rng.random() < share}
                for box in range(15):
                    reply = screens.talent_screen(self.FakeDb(hero_class, dict(ranks), 60), self.world, 1, 0, box)
                    self.assertLessEqual(len(reply), 255)
                    self.assertEqual(reply.count("|"), 11)

    def test_ladder_rules(self):
        import talents
        tree = self.world.talents["warrior"]
        boxes = talents.boxes(tree)
        bottom, above = boxes[0], boxes[3]
        self.assertEqual(talents.state(tree, {}, above, 5), "LOCKED")
        self.assertEqual(talents.state(tree, {}, bottom, 0), "NO POINTS")
        self.assertEqual(talents.state(tree, {bottom.id: 1}, above, 1), "OPEN")
        self.assertEqual(talents.state(tree, {bottom.id: bottom.max_rank}, bottom, 3), "MAXED")
        self.assertEqual(talents.bonuses(self.world, "Warrior", {bottom.id: 2}), {"damage_rate": 2})


class StatSourceTest(unittest.TestCase):
    def test_raises_are_green_and_drops_red_per_source(self):
        lines = screens.source_lines([("GEAR", {"strength": 2, "stamina": -1, "armor": 3}),
                                      ("TALENTS", {"damage_rate": 2}),
                                      ("MEAL 5M", {"will": 3})],
                                     {"strength", "stamina", "will"})
        self.assertEqual(lines, ["~5GEAR STR+2", "~2GEAR STA-1", "~5MEAL 5M WIL+3"])

    def test_long_sources_wrap_within_twenty_cards(self):
        lines = screens.source_lines([("TALENTS", {"spell_power": 2, "heal_power": 3, "cast_speed": 5,
                                                   "energy_cost": 4})],
                                     {"spell_power", "heal_power", "cast_speed", "energy_cost"})
        self.assertTrue(all(len(line) - 2 <= 20 for line in lines))
        self.assertIn("EN COST-4%", "".join(lines))
