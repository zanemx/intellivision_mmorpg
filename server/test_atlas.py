"""The map screen's pages fit the cartridge's reader and show the hero."""
import unittest

import atlas
from world import build_areas
from world_data.initialization import initialize_world


class FakeDb:
    def __init__(self, area_id, party=(), visits=None):
        self.area_id, self.party = area_id, list(party)
        self.visits = visits

    def execute(self, sql, args=()):
        self.sql = sql
        return self

    def fetchone(self):
        if "player_positions WHERE" in self.sql:
            return (self.area_id,)
        return (1, 0, 1, 0, 0)

    def fetchall(self):
        return self.party

    def __iter__(self):
        return iter([(a,) for a in (self.visits or [])])


class AtlasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.areas = build_areas(initialize_world())

    def page(self, screen, area_id, selection=atlas.HERE, party=(), visits="all"):
        visits = list(self.areas) if visits == "all" else visits
        return atlas.map_screen(FakeDb(area_id, party, visits), self.areas, 1, screen, selection)

    def test_every_page_fits_in_one_reply_from_every_room(self):
        for area_id in self.areas:
            for screen in range(atlas.LANDS_SCREEN, atlas.ROOM_SCREEN + 1):
              for visits in ("all", []):
                reply = self.page(screen, area_id, party=[("ZBOT", 12)], visits=visits)
                self.assertLessEqual(len(reply), 255, (screen, area_id, reply))
                self.assertEqual(reply.count("|"), 11, (screen, area_id))
                self.assertTrue(reply.isascii())

    def test_every_room_is_on_the_lands_or_castle_page(self):
        for area_id, area in self.areas.items():
            spots = [atlas.placed(self.areas, layout, hosts, area_id)
                     for layout, hosts in ((atlas.LANDS, atlas.LANDS_HOSTS), (atlas.CASTLE, {}))]
            self.assertTrue(any(spots), area.map_id)

    def test_lands_page_starts_on_the_heros_room(self):
        village = next(i for i, a in self.areas.items() if a.map_id == "village_exterior")
        reply = self.page(atlas.LANDS_SCREEN, village)
        col, row, _ = atlas.LANDS["village_exterior"]
        self.assertTrue(reply[5:].startswith("@" + chr(48 + row * 5 + col)), reply)
        self.assertIn("VILLAGE EXTERIOR", reply)
        self.assertTrue(reply.startswith("We" + chr(48 + 25) + chr(48 + atlas.CASTLE_SCREEN) + atlas.ART_VERSION))

    def test_rooms_not_visited_are_gray_question_marks(self):
        village = next(i for i, a in self.areas.items() if a.map_id == "village_exterior")
        lake = next(i for i, a in self.areas.items() if a.map_id == "grobers_lake")
        col, row, _ = atlas.LANDS["grobers_lake"]
        fresh = self.page(atlas.LANDS_SCREEN, village, row * 5 + col, visits=[])
        self.assertIn("`3?", fresh)  # "???", as a run of three
        self.assertIn(atlas.UNSEEN, fresh)
        been = self.page(atlas.LANDS_SCREEN, village, row * 5 + col, visits=[lake])
        self.assertIn("GROBERS LAKE", been)
        # The hero's own room always shows.
        self.assertIn("VILLAGE EXTERIOR", self.page(atlas.LANDS_SCREEN, village, visits=[]))

    def test_the_lake_and_backlands_are_joined_by_a_road(self):
        joined = atlas.links(self.areas, atlas.LANDS, atlas.LANDS_HOSTS)
        self.assertIn(("castle_backlands", "grobers_lake"), joined)
        self.assertIn(("training_grounds", "village_exterior"), joined)

    def test_the_haunted_cellar_is_one_block(self):
        crypt = next(i for i, a in self.areas.items() if a.map_id == "haunted_old_crypt")
        self.assertEqual(atlas.placed(self.areas, atlas.CASTLE, {}, crypt), "haunted_cellar")

    def test_this_room_lists_its_exits_and_party(self):
        village = next(i for i, a in self.areas.items() if a.map_id == "village_exterior")
        inn = next(i for i, a in self.areas.items() if a.map_id == "copper_bell_inn")
        reply = self.page(atlas.ROOM_SCREEN, village, party=[("Zbot", inn)])
        self.assertIn("DOOR THE COPPER BELL", reply)
        self.assertIn("ZBOT: THE COPPER BEL", reply)

    def test_art_is_two_pages_of_sixteen_cards(self):
        self.assertEqual(len(atlas.art(6)), 128)
        self.assertEqual(atlas.art(7), bytes(128))
        self.assertEqual(atlas.art(6)[:8], b"\xff" * 8)


if __name__ == "__main__":
    unittest.main()
