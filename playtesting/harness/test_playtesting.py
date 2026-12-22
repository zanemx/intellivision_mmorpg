"""Exercise the harness offline. These tests do not launch a game or server."""
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from audit import audit, inventory
from bridge import boundary, keys, sample as bridge_frames, verify as verify_bridge
from duration import summarize as duration
from fish import perch
from metrics import summarize
from play import BASE, Pad, identifier
from progress import batches, checkpoints
from record import record, together as record_together, wait_for_xp
from reed import assert_cast, ready_to_cast, Reed
from PIL import Image
from session import replay
from trail import path, roster, Trail


class ControllerTest(unittest.TestCase):
    def test_profiles_and_keys(self):
        self.assertEqual(identifier("fresh-01_A"), "fresh-01_A")
        for unsafe in ("", "a b", "..", "a/b", "a\n"):
            with self.assertRaises(ValueError):
                identifier(unsafe)
        pad = object.__new__(Pad)
        for key, hold in [("q", 1), ("r", -1), ("d", float("inf")), ("e", float("nan"))]:
            with self.assertRaises(ValueError):
                pad.key(key, hold)

    def test_script_and_replay(self):
        pad = object.__new__(Pad)
        pad.key = Mock()
        pad.shot = Mock()
        pad.run("u:.2:.4*2 @gate")
        self.assertEqual(pad.key.call_count, 2)
        pad.key.assert_called_with("u", .2, .4)
        pad.shot.assert_called_once_with("gate")
        with TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.jsonl"
            trace.write_text(json.dumps(dict(t=10, key="3", hold=.3, rest=1)) + "\n")
            replay(pad, trace)
            pad.key.assert_called_with("3", .3, 1)
        with self.assertRaises(ValueError):
            pad.run("d*-1")

    @patch("play.time.sleep")
    def test_capture_and_frozen_frame(self, sleep):
        pad = object.__new__(Pad)
        pad.frame = struct.pack("IIII", 2, 1, 1, 7) + bytes([4, 12, 250])
        self.assertEqual(pad.shot().getpixel((0, 0)), (4, 12, 250))
        with self.assertRaisesRegex(RuntimeError, "heartbeat"):
            pad.check()
        pad.frame = struct.pack("IIII", 1, 1, 1, 7)
        with self.assertRaisesRegex(RuntimeError, "complete frame"):
            pad.shot()

    def test_parallel_time_counted_once(self):
        values = [dict(t=t, key=key, hold=1, rest=1) for t, key in
                  [(8, "d"), (0, "u"), (1, "r"), (5, "quit")]]
        info = duration(values)
        self.assertEqual(info["keys"], 3)
        self.assertEqual(info["interaction_seconds"], 5)
        self.assertEqual(info["elapsed_seconds"], 10)

    @patch("record.time.sleep")
    @patch("record.armory")
    def test_record_requires_live_frames_and_xp(self, armory, sleep):
        pad = Mock()
        armory.side_effect = [dict(experience=799), dict(experience=800)]
        wait_for_xp(pad, "ONE", 800, 2)
        self.assertEqual(pad.check.call_count, 2)
        sleep.assert_called_once_with(2)
        armory.side_effect = [dict(experience=800, inventory=[]),
                              dict(experience=800, inventory=[dict(name="Yellow Perch", quantity=6)])]
        wait_for_xp(pad, "ONE", 800, 2, fish=6)
        self.assertEqual(pad.check.call_count, 4)
        with self.assertRaisesRegex(RuntimeError, "Timed out"):
            wait_for_xp(pad, "ONE", 800, 0)
        for seconds, rate in [(0, 5), (1, 0), (1, 61)]:
            with self.assertRaises(ValueError):
                record(pad, seconds, rate)

    @patch("record.Pad", side_effect=lambda profile: profile)
    @patch("record.record")
    def test_recording_companions(self, capture, pad):
        with self.assertRaises(ValueError):
            record_together(["same", "same"], 10, 8)
        record_together(["first", "second"], 3, 10)
        self.assertEqual(capture.call_count, 2)
        capture.assert_any_call("first", 3, 10)
        capture.assert_any_call("second", 3, 10)


class ObserverTest(unittest.TestCase):
    def test_three_views_of_bridge(self):
        pads = [Mock() for _ in "ABC"]
        self.assertEqual(boundary("dusk", 176), 900)
        self.assertEqual(boundary("dusk", 888), 2100)
        self.assertEqual(boundary("dawn", 1131), 1200)
        self.assertEqual(boundary("cross", 1199), 2400)
        self.assertEqual(keys("dusk", pads, 18), [])
        self.assertEqual([p for p, _ in keys("dawn", pads, 18)], pads[:2])
        self.assertEqual([p for p, _ in keys("cross", pads, 18)], pads)
        casts = keys("cast", pads, 18)
        self.assertEqual(casts[0][1], casts[2][1])
        self.assertIn("9:", casts[1][1])
        for pad in pads:
            pad.shot.return_value = Image.new("RGB", (1, 1), "green")
        with TemporaryDirectory() as tmp, patch("bridge.time.sleep"):
            bridge_frames(pads, 0, Path(tmp), 2)
            index = (Path(tmp)/"index.jsonl").read_text().splitlines()
            self.assertEqual(len(index), 6)
            for line in index:
                self.assertTrue((Path(tmp)/(json.loads(line)[0] + ".png")).exists())

    @patch("bridge.time.time", return_value=23)
    @patch("bridge.roster")
    @patch("builtins.print")
    def test_bridge_aborts_before_input(self, output, roster, now):
        pads = [Mock() for _ in "ABC"]
        for area, pos, hp, stamp in [(5, (9, 7), 100, 23), (1, (7, 7), 100, 23),
                                      (1, (9, 7), 0, 23), (1, (9, 7), 100, 17)]:
            roster.return_value = area, pos, hp, {}, stamp
            with self.assertRaises(RuntimeError):
                verify_bridge("cross", pads)
        roster.side_effect = [(1, (x, 7), 100, {}, 21) for x in (9, 10, 11)]
        verify_bridge("cross", pads)
        roster.side_effect = [(1, (x, 7), 100, {}, 21) for x in (9, 10, 8)]
        with self.assertRaisesRegex(RuntimeError, "Move C"):
            verify_bridge("cast", pads)
        for pad in pads:
            pad.run.assert_not_called()

    def test_crossing_stays_with_level_that_earned_it(self):
        sample = [
            [0, "ONE", 1, 300, 30, 0, 1, None, ["gate"]],
            [3, "TWO", 1, 0, 0, 0, 1, None, []],
            [5, "ONE", 1, 366, 30, 0, 1, None, ["gate"]],
            [8, "ONE", 2, 432, 30, 0, 1, None, ["gate"]],
            [9, "ONE", 2, 495, 30, 0, 1, None, ["gate"]],
        ]
        first, second = checkpoints(sample, "ONE")
        self.assertEqual((first["seconds"], first["changes"]), (8, {66: 2}))
        self.assertEqual((second["initial_xp"], second["changes"]), (432, {63: 1}))
        self.assertEqual(list(checkpoints(sample, "OTHER")), [])
        with self.assertRaises(ValueError):
            list(checkpoints(reversed(sample), "ONE"))

    def test_count_only_finished_deliveries(self):
        start = dict(t=0, hero="ONE", kind="start", level=7, xp=15600)
        paid = dict(t=1, hero="ONE", kind="paid", level=8, xp=15720,
                    casts=13, catches=10, seconds=75)
        row, = batches([start, paid, paid | dict(kind="fishing")], "ONE")
        self.assertEqual((row["level"], row["deliveries"], row["median"]), (7, 1, 13))
        with self.assertRaisesRegex(ValueError, "Payment"):
            list(batches([start, paid, paid], "ONE"))

    def test_gate_must_reach_dest_within_window(self):
        gates, npcs = inventory()
        self.assertTrue(gates and npcs)
        area, x, y, dest = next(iter(gates))
        attempt = dict(t=1, status=200, query="h=ONE",
                       path=f"/v1/cross/{area}/{x*8}/{y*8}/{dest}")
        arrival = dict(t=4, status=200, query="h=ONE", path=f"/v1/play/{dest}", reply="%100")
        self.assertEqual(audit([attempt, arrival])["gates"], 1)
        for override in [dict(t=41), dict(query="h=TWO"), dict(reply="FULL"),
                         dict(status=500), dict(path=f"/v1/play/{area}")]:
            self.assertEqual(audit([attempt, arrival | override])["gates"], 0)

    def test_metrics_use_the_play_window(self):
        marks = [dict(t=1, action="start", clients=2),
                 dict(t=4, action="move", clients=2, online=1)]
        event = dict(t=1, path="/v1/play/001/072/040", ms=15, query="h=AAA&d=0")
        requests = [event, event | dict(t=2, ms=25, path="/v1/play/001", reply="FULL"),
                    event | dict(t=3, ms=1000, path="/v1/talk/001/010/005/001"),
                    event | dict(t=5, ms=1000)]
        row, = summarize(marks, requests)
        self.assertEqual((row["median_ms"], row["p95_ms"]), (20, 25))
        self.assertEqual((row["moving_profiles"], row["full_replies"], row["waiting"]), (1, 1, 1))

    def test_route_avoids_walls_and_stale_rosters(self):
        self.assertEqual(path({(0, 1), (1, 1), (2, 1)}, (0, 0), {(2, 0)}), "drru")
        with self.assertRaises(ValueError):
            path(set(), (1, 1), {(2, 2)})
        trail = Trail(Mock(), "ADA")
        with patch("trail.roster", return_value=(4, (2, 2), 100, {}, 100)):
            with self.assertRaisesRegex(RuntimeError, "Stale roster"):
                trail.state()

    def test_roster_ignores_other_names_and_partial_lines(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            logs = root / "logs"
            logs.mkdir()
            command = dict(t=4, query="h=ADA", path="/v1/play/009", reply="%09210052400rGHL!$-------A#)2")
            events = [command, command | dict(t=5, query="h=BEA"), command | dict(reply="???")]
            (logs / "requests.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events) + "{")
            with patch("trail.BASE", root), patch.dict("os.environ", QA_AUDIENCE="0"):
                self.assertEqual(roster("ADA"), (9, (1, 4), 92, {(17, 6):True, (7, 11):False}, 4))
                with self.assertRaises(RuntimeError):
                    roster("ABSENT")


class FishingTest(unittest.TestCase):
    def test_perch_count(self):
        fish = [{"name":"Silver Pike","quantity":1}, {"name":"Yellow Perch","quantity":6}]
        self.assertEqual(perch(dict(inventory=fish)), 6)
        self.assertEqual(perch(dict(inventory=fish[:1])), 0)

    def test_count_only_confirmed_fishing(self):
        event = dict(path="/v1/play/005/048/048", query="h=ADA&d=5&s=1",
                     status=200, reply="%10010000250!$-------A--2")
        self.assertIsNone(assert_cast([event], "BEA"))
        self.assertIsNone(assert_cast([event | dict(query="h=ADA&d=2")], "ADA"))
        self.assertEqual(assert_cast([event], "ADA"), 1)
        self.assertEqual(assert_cast([event, event], "ADA"), 1)
        self.assertEqual(assert_cast([event | dict(query="h=ADA&d=5&s=999",
                                                  reply="%10010000050!$-------A--2")], "ADA"), 1)
        next_cast = event | dict(query="h=ADA&d=5&s=2")
        with self.assertRaisesRegex(RuntimeError, "serial"):
            assert_cast([event, next_cast], "ADA")
        with self.assertRaisesRegex(RuntimeError, "Unexpected"):
            assert_cast([next_cast], "ADA")
        self.assertEqual(assert_cast([event | dict(reply="%10010000200!$-------A--2")], "ADA"), 0)
        for invalid in ("FULL", "%100", "%1001000029"):
            with self.assertRaises(RuntimeError):
                assert_cast([event | dict(reply=invalid)], "ADA")

    @patch("reed.time.sleep")
    @patch("reed.recent")
    def test_cast_retries_only_on_fishing_banner(self, recent, sleep):
        driver = object.__new__(Reed)
        driver.hero = "ADA"
        driver.pad, driver.at, driver.snapshot = Mock(), Mock(), Mock()
        folder = BASE.parent / "server/dashboard/public/playtesting/finkeep"
        event = dict(path="/v1/play/005/048/048", query="h=ADA&d=5&s=42",
                     status=200, reply="%10010004350!$-------A--2")
        with patch("reed.LOG"), Image.open(folder / "bank-again.png") as ready:
            driver.pad.shot.return_value = ready.convert("RGB")
            recent.side_effect = [[], [], [event]]
            with patch("builtins.print"):
                self.assertEqual(driver.cast(), 1)
            self.assertEqual(driver.pad.key.call_count, 2)
            driver.pad.key.reset_mock()
            with Image.open(folder / "perch-first.png") as prompt:
                self.assertFalse(ready_to_cast(prompt))
                driver.pad.shot.return_value = prompt.convert("RGB")
                recent.side_effect = [[], []]
                with self.assertRaisesRegex(RuntimeError, "No cast"):
                    driver.cast()
                self.assertEqual(driver.pad.key.call_count, 1)

    def test_reed_respects_level_and_cast_limits(self):
        driver = object.__new__(Reed)
        driver.hero = "ADA"
        driver.save = Mock()
        driver.at = Mock()
        driver.cast = Mock(return_value=1)
        driver.deliver = Mock()
        sheet = dict(chapter=1, level=8, inventory=[])
        with patch("reed.armory", return_value=sheet):
            driver.run(8, 2, 2)
            driver.cast.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, "budget"):
                driver.run(9, 2, 2)
            self.assertEqual(driver.cast.call_count, 2)
            driver.deliver.assert_not_called()
        with patch("reed.armory", return_value=sheet | dict(level=11)):
            with self.assertRaisesRegex(RuntimeError, "Earlier chapter"):
                driver.run(12, 1, 5)
        with patch("reed.armory", return_value=sheet | dict(level=10, chapter_capped=True)):
            with self.assertRaisesRegex(RuntimeError, "Earlier chapter"):
                driver.run(12, 1, 5)

    def test_reed_refuses_unexpected_rewards(self):
        driver = object.__new__(Reed)
        driver.hero = "ADA"
        driver.pad, driver.at, driver.snapshot = Mock(), Mock(), Mock()
        driver.page = Mock(side_effect=["? Six Yellow Perch", "Six yellow perch!", "60 gold / 120 XP"])
        before = dict(experience=12000, inventory=[dict(name="Yellow Perch", quantity=6)])
        with patch("reed.armory", return_value=before):
            with self.assertRaisesRegex(RuntimeError, "delta"):
                driver.deliver(before)
            driver.pad.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
