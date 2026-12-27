import unittest
from pathlib import Path

from combat import paths
from world import CARD, GameMap, build_areas
from world_data.initialization import initialize_world


class RomAreasTest(unittest.TestCase):
    def test_copper_bell_inn(self):
        world = initialize_world()
        areas = build_areas(world)
        room = world.maps["copper_bell_inn"]
        inn = areas[12]
        self.assertEqual(inn.map_id, room.id)
        self.assertFalse(world.zones[room.zone_id].rules.combat_allowed)
        self.assertEqual(inn.innkeeper.id, "innkeeper_branst")
        self.assertEqual(inn.npcs[9, 5], inn.innkeeper)
        # The cartridge draws a five-card ridge and stoop, with wider eaves.
        village = areas[3]
        self.assertEqual([row[11:18] for row in village.layout.rows[1:5]],
                         [".#####.", "#######", "###d###", ".##:##."])
        self.assertTrue(village.layout.walkable(14 * CARD, 4 * CARD))
        self.assertTrue(all(village.layout.walkable(x * CARD, 5 * CARD) for x in range(11, 19)))
        village_floor = {(x // CARD, y // CARD) for x, y in village.spawns}
        self.assertEqual(set(paths((14, 4), village_floor, set())), village_floor)
        for source, gate, destination, arrival in (
            (3, (14, 3), 12, (9, 9)),
            (12, (9, 10), 3, (14, 4)),
            (12, (17, 9), 13, (14, 1)),
            (13, (14, 0), 12, (17, 8)),
        ):
            link = areas[source].exit_at(*(v * CARD for v in gate))
            self.assertEqual((link.area, link.arrival), (destination, tuple(v * CARD for v in arrival)))
        floor = {(x // CARD, y // CARD) for x, y in inn.spawns}
        self.assertNotIn((9, 5), floor)
        home = room.spawn_points["home"]
        self.assertIn((home.x, home.y), floor)
        self.assertIn((9, 6), floor)  # Speak to Branst from the center aisle.
        self.assertIn((17, 8), floor)
        self.assertEqual(set(paths((9, 9), floor, set())), floor)
        cellar = areas[13]
        self.assertEqual(cellar.map_id, "copper_bell_basement")
        basement = world.maps[cellar.map_id]
        self.assertTrue(world.zones[basement.zone_id].rules.combat_allowed)
        rats, = basement.monster_spawns
        self.assertEqual(rats.monster_id, "cellar_rat")
        self.assertEqual(len({(p.x, p.y) for p in rats.positions}), 5)
        self.assertIsNone(cellar.innkeeper)
        floor = {(x // CARD, y // CARD) for x, y in cellar.spawns}
        self.assertEqual(set(paths((14, 1), floor, set())), floor)

    def test_npc_blocks_intermediate_steps_and_spawns(self):
        # The only route between these open cards goes through the NPC.
        alley = GameMap(("#" * 20, "#S.." + "#" * 16, "#" * 20) + ("#" * 20,) * 8, frozenset({(2, 1)}))
        self.assertFalse(alley.card_path((8, 8), (24, 8), 4))
        self.assertFalse(alley.walkable(12, 8))
        self.assertNotIn((16, 8), alley.spawn_points())

    def test_wolf_forest_loop(self):
        world = initialize_world()
        areas = build_areas(world)
        for source, gate, destination, arrival in (
            (4, (9, 0), 7, (9, 9)), (7, (9, 10), 4, (9, 1)),
            (7, (0, 4), 9, (18, 4)), (9, (19, 4), 7, (1, 4)),
            (8, (12, 0), 9, (12, 9)), (9, (12, 10), 8, (12, 1)),
        ):
            with self.subTest(source=source, destination=destination):
                link = areas[source].exits[gate]
                self.assertEqual((link.area, link.arrival), (destination, tuple(n * CARD for n in arrival)))
                area = areas[destination]
                room = world.maps[area.map_id]
                self.assertEqual(room.zone_id, "wolf_forest")
                self.assertTrue(world.zones[room.zone_id].rules.combat_allowed)
                floor = {(x // CARD, y // CARD) for x, y in area.spawns}
                self.assertEqual(set(paths(arrival, floor, set())), floor)
                homes = {(p.x, p.y) for group in room.monster_spawns for p in group.positions}
                self.assertEqual(len(homes), 3)
                self.assertNotIn(arrival, homes)

    def test_open_edge_between_forest_entrance_and_briarwood(self):
        from main import edge_exit
        areas = build_areas(initialize_world())
        self.assertEqual((dict(areas[4].edges), dict(areas[8].edges)), ({"W": 8, "E": 14}, {"E": 4}))
        # Any open card of the edge leads to the same spot along the other side.
        for row in (3, 4, 5):
            link = edge_exit(areas[4], 0, row * CARD, "W")
            self.assertEqual((link.area, link.arrival), (8, (19 * CARD, row * CARD)))
            link = edge_exit(areas[8], 19 * CARD, row * CARD, "E")
            self.assertEqual((link.area, link.arrival), (4, (0, row * CARD)))
        self.assertIsNone(edge_exit(areas[4], 0, 2 * CARD, "W"))  # a tree
        self.assertIsNone(edge_exit(areas[4], CARD, 4 * CARD, "W"))  # not on the edge
        self.assertIsNone(edge_exit(areas[4], 9 * CARD, 10 * CARD, "S"))  # no open south edge

    def test_live_maps_and_gates(self):
        world = initialize_world(Path(__file__).resolve().parent.parent / "world")
        areas = build_areas(world)
        for area_id, map_id in ((1, "training_grounds"), (2, "finkeep_courtyard"),
                                (3, "village_exterior"), (4, "forest_entrance"), (5, "grobers_lake")):
            with self.subTest(map_id=map_id):
                area = areas[area_id]
                self.assertEqual(len(area.packet), 112)
                self.assertEqual(area.packet[:2], f"{area_id:02d}")
                tiles = [i for pair in area.packet[2:] for i in divmod(ord(pair) - 33, 9)]
                terrain = "".join(".:#T~FdgX"[i] for i in tiles)
                self.assertEqual(terrain, "".join(world.maps[map_id].terrain).replace("S", ":").replace("B", ":"))
        for source, gate_y, gate_xs, destination, arrival in (
            (1, 0, (72, 76, 80), 3, (72, 72)),
            (3, 80, (72,), 1, (72, 8)),
            (3, 0, (72,), 2, (72, 72)),
            (2, 80, (72, 76, 80), 3, (72, 8)),
        ):
            with self.subTest(source=source, destination=destination):
                area = areas[source]
                for gate_x in gate_xs:
                    link = area.exit_at(gate_x, gate_y)
                    self.assertEqual((link.area, link.arrival), (destination, arrival))
                self.assertIsNone(area.exit_at(68, gate_y))  # overlaps gate and wall
                self.assertTrue(area.layout.walkable(72, gate_y))  # a hero may stand on a gate at the edge
        # The courtyard's corner gate leads out to the Castle Backlands, whose
        # open edges join Wolf Forest, Grobers Lake and the Old Mine Road.
        link = areas[2].exit_at(136, 0)
        self.assertEqual((link.area, link.arrival), (14, (88, 72)))
        link = areas[14].exit_at(88, 80)
        self.assertEqual((link.area, link.arrival), (2, (136, 8)))
        self.assertEqual(dict(areas[14].edges), {"N": 15, "W": 4, "E": 5})
        self.assertEqual((dict(areas[6].edges), dict(areas[16].edges)), ({"N": 16}, {"S": 6}))
        self.assertEqual((dict(areas[10].edges), dict(areas[17].edges)), ({"N": 17}, {"S": 10}))
        lake = world.maps["grobers_lake"]
        self.assertTrue(world.zones[lake.zone_id].rules.combat_allowed)
        self.assertEqual([(group.monster_id, pos.x, pos.y)
                          for group in lake.monster_spawns for pos in group.positions],
                         [("grobers_wolf", 18, 5)])
        self.assertTrue(areas[5].layout.walkable(48, 48))  # Shore at the end of the trail.
        self.assertFalse(areas[5].layout.walkable(56, 48))  # First water tile.

    def test_water_sizes_follow_the_live_terrain_and_bridge(self):
        areas = build_areas(initialize_world())
        for area in areas.values():
            for phase in ("D", "N"):
                room = area.for_phase(phase)
                objects = [code for pair in room.objects_packet[2:] for code in divmod(ord(pair) - 33, 9)]
                water = {(x, y) for y, row in enumerate(room.layout.rows) for x, tile in enumerate(row)
                         if tile == "~"}
                self.assertEqual(set(room.layout.water_sizes), water)
                self.assertTrue(all(objects[y * 20 + x] == 8 for x, y in water))
        self.assertEqual(set(areas[1].layout.water_sizes.values()), {15})
        self.assertEqual(set(areas[1].night.layout.water_sizes.values()), {32})
        self.assertNotIn((9, 8), areas[1].layout.water_sizes)
        self.assertEqual(areas[1].night.layout.water_sizes[9, 8], 32)
        self.assertNotIn((9, 9), areas[1].night.layout.water_sizes)
        self.assertEqual(GameMap(("~~..", "..~.", "~.~~")).water_sizes,
                         {(0, 0): 2, (1, 0): 2, (2, 1): 3, (2, 2): 3, (3, 2): 3, (0, 2): 1})
