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
