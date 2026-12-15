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
