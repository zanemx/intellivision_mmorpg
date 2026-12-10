import unittest
from pathlib import Path

from world import build_areas
from world_data.initialization import initialize_world


class RomAreasTest(unittest.TestCase):
    def test_live_maps_and_two_tile_gates(self):
        world = initialize_world(Path(__file__).resolve().parent.parent / "world")
        areas = build_areas(world)
        self.assertEqual(set(areas), {1, 2})
        for area_id, map_id, gate_y, destination, arrival in (
            (1, "training_grounds", 0, 2, (72, 72)),
            (2, "finkeep_courtyard", 80, 1, (72, 8)),
        ):
            with self.subTest(map_id=map_id):
                area = areas[area_id]
                self.assertEqual(len(area.packet), 112)
                self.assertEqual(area.packet[:2], f"{area_id:02d}")
                tiles = [i for pair in area.packet[2:] for i in divmod(ord(pair) - 33, 9)]
                terrain = "".join(".:#T~FdgX"[i] for i in tiles)
                self.assertEqual(terrain, "".join(world.maps[map_id].terrain).replace("S", ":"))
                for gate_x in (72, 76, 80):
                    link = area.exit_at(gate_x, gate_y)
                    self.assertEqual((link.area, link.arrival), (destination, arrival))
                self.assertIsNone(area.exit_at(68, gate_y))  # overlaps gate and wall
                self.assertFalse(area.layout.walkable(72, gate_y))
        self.assertIsNone(areas[2].exit_at(72, 0))  # courtyard door is closed
