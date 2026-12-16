import unittest
from pathlib import Path

from world import GameMap, build_areas
from world_data.initialization import initialize_world


class RomAreasTest(unittest.TestCase):
    def test_npc_blocks_intermediate_steps_and_spawns(self):
        # The only route between these open cards goes through the NPC.
        alley = GameMap(("#" * 20, "#S.." + "#" * 16, "#" * 20) + ("#" * 20,) * 8, frozenset({(2, 1)}))
        self.assertFalse(alley.card_path((8, 8), (24, 8), 4))
        self.assertFalse(alley.walkable(12, 8))
        self.assertNotIn((16, 8), alley.spawn_points())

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
            (1, 0, (72, 76, 80), 2, (72, 72)),
            (2, 80, (72, 76, 80), 1, (72, 8)),
            (2, 0, (72, 76, 80), 3, (72, 72)),
            (3, 80, (72,), 2, (72, 8)),
            (3, 0, (72,), 4, (72, 72)),
            (4, 80, (72,), 3, (72, 8)),
        ):
            with self.subTest(source=source, destination=destination):
                area = areas[source]
                for gate_x in gate_xs:
                    link = area.exit_at(gate_x, gate_y)
                    self.assertEqual((link.area, link.arrival), (destination, arrival))
                self.assertIsNone(area.exit_at(68, gate_y))  # overlaps gate and wall
                self.assertFalse(area.layout.walkable(72, gate_y))
        lake = world.maps["grobers_lake"]
        self.assertTrue(world.zones[lake.zone_id].rules.combat_allowed)
        self.assertEqual([(group.monster_id, pos.x, pos.y)
                          for group in lake.monster_spawns for pos in group.positions],
                         [("grobers_wolf", 18, 5)])
        self.assertTrue(areas[5].layout.walkable(48, 48))  # Shore at the end of the trail.
        self.assertFalse(areas[5].layout.walkable(56, 48))  # First water tile.
        for map_id in ("grobers_lake", "finkeep_courtyard"):
            room = world.maps[map_id]
            for y, row in enumerate(room.terrain):
                for x, tile in enumerate(row):
                    self.assertEqual(room.is_fishable(x, y),
                                     map_id == "grobers_lake" and tile == "~")
