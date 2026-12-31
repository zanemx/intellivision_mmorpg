"""Run only against a newly created disposable PostgreSQL database."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from hashlib import sha256
import os
from pathlib import Path
from shutil import copytree
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import re
import time
import unittest

import psycopg
import yaml

from migrate import migrate
from quest_dialogue import choice_key
from inventory import grant_item
import tools
from world_data.initialization import initialize_world


@contextmanager
def server(world_path=None, json_base="/v1/dashboard"):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        env = {k: v for k, v in os.environ.items() if k not in ("INVOCATION_ID", "INTV_GOOGLE_CLIENT_ID")}
        # The default helper reads private realm snapshots in disposable realms.
        if json_base == "/v1/dashboard":
            password = uuid4().hex
            env["INTV_BETA_ADMIN_SHA256"] = sha256(password.encode()).hexdigest()
        if world_path is not None:
            env["WORLD_PATH"] = str(world_path)
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--fd", str(listener.fileno()),
             "--no-access-log"], pass_fds=(listener.fileno(),),
            env=env)
        try:
            with urlopen(base + "/readyz", timeout=8) as response:
                assert json.load(response) == {"status": "ready"}

            def post(path, body=b"", headers=None):
                with urlopen(Request(base + "/v1/" + path, data=body, headers=headers or {}), timeout=8) as r:
                    return r.read()
            def get_json(suffix="", headers=None):
                if headers is None and json_base == "/v1/dashboard":
                    headers = {"Authorization": "Bearer " + password}
                with urlopen(Request(base + json_base + suffix, headers=headers or {}), timeout=8) as response:
                    return json.load(response)
            yield post, get_json
        finally:
            process.terminate()
            process.wait(timeout=8)


def race(jobs):
    gate = Barrier(len(jobs))

    def run(job):
        gate.wait()
        return job()

    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(run, jobs))


def fishers(db):
    """Every hero can fish: trained by Reed, with a rod in the bag."""
    db.execute("UPDATE characters SET fishing_trained = true")
    db.execute("""INSERT INTO character_inventory (character_id, item_id, quantity)
                  SELECT character_id, 'fishing_rod', 1 FROM characters ON CONFLICT DO NOTHING""")


def greeted(db):
    """Every hero has already read the TALK TO VALE line that greets a new one."""
    db.execute("UPDATE characters SET loot_notice_id=NULL, loot_message=NULL")


def finish(db, name, *quest_ids):
    """The named hero has turned these quests in."""
    for quest_id in quest_ids:
        db.execute("""INSERT INTO character_quests(character_id,quest_id,completed)
                      SELECT character_id,%s,true FROM characters WHERE name=%s""", (quest_id, name))


@unittest.skipUnless(os.getenv("PARALELLIA_TEST_DATABASE") == "1", "requires disposable database")
class RealmTest(unittest.TestCase):
    @patch.dict(os.environ, INTV_NIGHT_SECONDS="0")
    def test_rom_and_concurrency(self):
        with server() as (post, dashboard):
            self.assertEqual(post("realms"), b"10100FINKEEP     ")
            self.assertEqual(post("realms/1"), b"=")
            empty = dashboard("/database/characters")
            self.assertEqual((empty["total"], empty["page"], empty["rows"]), (0, 1, []))
            tokens = [post("players") for _ in range(16)]
            profile_page = dashboard("/database/profiles?page=2")
            self.assertEqual(profile_page["rows"], [{"name": None}] * 6)

            create = lambda n, t: post("characters/0/0/0/0/" + n, t)
            replies = race([lambda t=t: create("HERO", t) for t in tokens[:2]])
            self.assertEqual(replies.count(b"TAKEN"), 1)
            winner = 1 - replies.index(b"TAKEN")
            self.assertEqual(create("HERO", tokens[winner]), replies[winner])
            loser = tokens[1-winner]
            # Four racing creations for one player: three slots fill, one is refused.
            replies = race([lambda n=n: create(n, loser) for n in ("BLUE", "RED", "GOLD", "JADE")])
            self.assertEqual(replies.count(b"LIMIT"), 1)
            listing = post("characters", loser)
            self.assertEqual(listing[:1], b"3")
            # The first hero saved is active, so cartridges without slots play it.
            loser_name = listing[11:19].decode().strip()
            for i, token in enumerate(tokens[2:]):
                self.assertEqual(len(create(f"P{i}", token)), 19)
            for token in tokens[:3]:
                post("room", token)
            views = [post("room", t) for t in tokens[:3]]
            first = dashboard("/database/characters")
            last = dashboard("/database/characters?page=999")
            self.assertEqual([first["pages"], last["page"], last["total"]], [2, 2, 18])
            names = [r["name"] for r in first["rows"] + last["rows"]]
            self.assertEqual(names, sorted(set(names)))
            self.assertEqual(len(names), 18)
            for collection, fields in (("colors", {"name", "slot"}), ("positions", {"name", "x", "y"}),
                                       ("presence", {"name", "last_seen"})):
                records = dashboard("/database/" + collection)
                self.assertEqual(records["total"], 3)
                self.assertTrue(all(set(row) == fields for row in records["rows"]))
            self.assertIn({"version": "001_realm.sql"}, dashboard("/database/migrations")["rows"])
            snapshot = dashboard()
            self.assertEqual(sum(e["kind"] == "registration" and e["name"] is None
                                 for e in snapshot["events"]), 16)
            arrival_names = [e["name"] for e in snapshot["events"] if e["kind"] == "arrival"]
            self.assertCountEqual(arrival_names, ["HERO", "P0", loser_name])
            instance = snapshot["server_instance"]
            self.assertEqual(snapshot["profiles"], 16)
            self.assertEqual(snapshot["heroes"], 18)
            self.assertEqual(snapshot["capacity"], 15)
            self.assertEqual(len(snapshot["players"]), 3)
            self.assertTrue(all(p["area_id"] == 1 for p in snapshot["players"]))
            areas = {a["id"]: a for a in snapshot["areas"]}
            self.assertEqual(areas[1]["map"], snapshot["map"])
            for area_id, name, neighbors in (
                (1, "Training Grounds", [3, 18]), (2, "Finkeep Courtyard", [3, 14, 16, 17, 19]),
                (3, "Village Exterior", [1, 2, 6, 10, 12]), (4, "Forest Entrance", [7, 8, 14]), (5, "Grobers Lake", [14]),
                (6, "Graveyard", [3, 16]), (7, "Pine Hollow", [4, 9]),
                (8, "Briarwood", [4, 9]), (9, "Fenris Den", [7, 8]),
                (10, "Village Market", [3, 11, 17, 18]), (11, "Trainers Hall", [10]), (12, "The Copper Bell Inn", [3, 13]),
                (13, "Copper Bell Basement", [12]), (14, "Castle Backlands", [2, 4, 5, 15]), (15, "Old Mine Road", [14]),
                (16, "West Fields", [2, 6]), (17, "East Pasture", [2, 10]), (18, "Crafters' Yard", [1, 10]),
                (19, "Castle Gatehouse", [2, 20, 27]), (20, "Great Hall", [19, 21, 24, 25, 28]),
                (21, "Throne Room", [20, 22, 23]), (22, "Arcane Study", [21, 24]), (23, "Workshop", [21]),
                (24, "Dining Hall", [20, 22, 26]), (25, "Physician's Ward", [20, 27]), (26, "Kitchen", [24, 34]),
                (27, "Guardroom", [19, 25, 33]), (28, "Upper Gallery", [20, 30, 32, 33]),
                (29, "West Guard Tower", [32]), (30, "Royal Quarters", [28]), (31, "East Guard Tower", [33]),
                (32, "Guest Rooms", [28, 29]), (33, "Barracks", [27, 28, 31]),
                (34, "Cellar Stairs", [26, 35, 36]), (35, "Larder", [34, 37]), (36, "Grain Store", [34, 37]),
                (37, "Wine Cellar", [35, 36, 38]), (38, "Cold Passage", [37, 39]), (39, "Drowned Cistern", [38, 40]),
                (40, "Ossuary", [39, 41]), (41, "Weeping Gallery", [40, 42]), (42, "Old Crypt", [41, 43]),
                (43, "Chapel of Ash", [42, 44]), (44, "Hall of Chains", [43, 45]), (45, "Forgotten Armory", [44, 46]),
                (46, "Ghost Kitchen", [45, 47]), (47, "Servants' Rest", [46, 48]), (48, "Vault Stair", [47, 49]),
                (49, "Grey Lady's Chamber", [35, 48]),
            ):
                self.assertEqual(areas[area_id]["name"], name)
                self.assertEqual(areas[area_id]["connections"], neighbors)
                self.assertEqual([len(row) for row in areas[area_id]["map"]], [20] * 11)
            self.assertIn({"x": 17, "y": 0, "to": 14}, areas[2]["exits"])
            self.assertIn({"x": 11, "y": 10, "to": 2}, areas[14]["exits"])
            self.assertIn({"x": 14, "y": 3, "to": 12}, areas[3]["exits"])
            self.assertCountEqual(areas[12]["exits"], [{"x": 9, "y": 10, "to": 3}, {"x": 17, "y": 9, "to": 13}])
            self.assertEqual(areas[13]["exits"], [{"x": 14, "y": 0, "to": 12}])
            self.assertEqual(areas[12]["innkeeper"], {"name": "Innkeeper Branst", "x": 9, "y": 5})
            self.assertNotEqual(areas[2]["map"], areas[1]["map"])
            self.assertTrue(all(set(p) == {"name", "class", "level", "slot", "x", "y", "area_id"}
                                for p in snapshot["players"]))
            self.assertEqual({(p["slot"], p["x"], p["y"]) for p in snapshot["players"]},
                             {(v[0]-65, int(v[1:4]), int(v[4:7])) for v in views})
            records = lambda v: {v[i:i+8] for i in range(0, len(v), 8)}
            self.assertTrue(all(records(v) == records(views[0]) for v in views))
            self.assertEqual(len({v[:1] for v in views}), 3)
            x, y = int(views[0][1:4]), int(views[0][4:7])
            self.assertEqual([(int(v[1:4]), int(v[4:7])) for v in views],
                             [(72, 32), (80, 32), (72, 24)])
            nx, ny = x + 4, y
            move = f"room/{nx}/{ny}"
            saved = post(move, tokens[0])[:8]
            self.assertEqual(saved[1:7], f"{nx:03}{ny:03}".encode())
            self.assertEqual(post(move, tokens[0])[:8], saved)
            for token in tokens[3:14]:
                post("room", token)
            joins = race([lambda t=t: post("room", t) for t in tokens[14:]])
            self.assertEqual(joins.count(b"FULL"), 1)
            roster = next(r for r in joins if r != b"FULL")
            self.assertEqual(len(roster), 120)
            self.assertEqual(len(set(roster[::8])), 15)
        with server() as (post, dashboard):
            self.assertEqual(post("room", tokens[0])[:8], saved)
            after = dashboard()
            self.assertNotEqual(after["server_instance"], instance)
            self.assertEqual(sum(e["kind"] == "arrival" for e in after["events"]), 15)

            # Newer cartridges share the same hero, color and saved position.
            token = tokens[0]
            self.assertEqual(post("gate/1/76/4", token), b"BLOCKED")
            room = post("play/1", token)
            x, y = int(room[1:4]), int(room[4:7])
            for axis, goal in (("y", 32), ("x", 76), ("y", 8)):
                while (x if axis == "x" else y) != goal:
                    if axis == "x":
                        x += 4 if x < goal else -4
                    else:
                        y += 4 if y < goal else -4
                    self.assertEqual(post(f"play/1/{x}/{y}", token)[1:7], f"{x:03}{y:03}".encode())
            # This legacy cartridge tests crossing with a veteran who finished the trial.
            name = post("characters", token)[11:19].decode().strip()
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                db.execute("""INSERT INTO character_quests(character_id,quest_id,completed)
                              SELECT character_id,'gate_trial',true FROM characters WHERE name=%s""", (name,))
            training = post("map", token)
            village = post("gate/1/76/4", token)
            self.assertEqual(len(village), 112)
            self.assertEqual(village[:2], b"03")
            self.assertTrue(all(33 <= c <= 113 for c in village[2:]))
            self.assertEqual(post("map", token), training)
            self.assertEqual(post("cross/1/76/4/2", token), b"BLOCKED")
            for attempt in range(2):
                self.assertEqual(post("cross/1/76/4/3", token), b"OK")
            self.assertEqual(post("play/1/76/8", token), b"RELOAD")
            self.assertEqual(post("play/3", token), room[:1] + b"072072" + room[7:8])
            self.assertNotIn(room[:1], post("play/1", tokens[1])[::8])
        with server() as (post, dashboard):
            training_roster = post("play/1", tokens[1])
            online = dashboard()["players"]
            hero = next(p for p in online if p["slot"] == room[0] - 65)
            self.assertEqual((hero["area_id"], hero["x"], hero["y"]), (3, 72, 72))
            self.assertEqual({p["slot"] for p in online},
                             {slot - 65 for slot in training_roster[::8]} | {hero["slot"]})
            self.assertTrue(all(p["area_id"] == 1 for p in online if p != hero))
            self.assertEqual(post("map", token), village)
            self.assertEqual(post("gate/3/72/80", token), training)
            self.assertEqual(post("cross/3/72/80/1", token), b"OK")
            self.assertEqual(post("play/1", token)[:8], room[:1] + b"072008" + room[7:8])

            # Card-grid cartridges step whole cards and may report a short walk at once.
            def at(path):
                return post(path, token)[1:7]
            self.assertEqual(at("play/1/72/16"), b"072016")  # one card
            self.assertEqual(at("play/1/72/40"), b"072040")  # three cards along the path
            self.assertEqual(at("play/1/8/40"), b"072040")  # eight cards is too far
            self.assertEqual(at("play/1/64/64"), b"072040")  # water is never walkable
            self.assertEqual(at("play/1/76/40"), b"072040")  # overlaps Vale
            self.assertEqual(at("play/1/68/40"), b"068040")  # older half steps still work
            self.assertEqual(at("play/1/72/40"), b"072040")
            self.assertEqual(at("play/1/72/8"), b"072008")  # four cards back to the gate
            self.assertEqual(post("gate/1/72/0", token)[:2], b"03")  # one card onto the gate
            self.assertEqual(post("cross/1/72/0/3", token), b"OK")
            self.assertEqual(post("play/3", token)[1:7], b"072072")

            # Follow the village road north into the courtyard, round the fountain to
            # the corner gate, out to the Castle Backlands and back.
            for source, path, (gate_x, gate_y), target, arrival in (
                (3, [(72, 40), (72, 32), (72, 8)], (72, 0), 2, b"072072"),
                (2, [(72, 64), (104, 64), (128, 64), (128, 32), (136, 32), (136, 8)], (136, 0), 14, b"088072"),
                (14, [], (88, 80), 2, b"136008"),
            ):
                for x, y in path:
                    self.assertEqual(at(f"play/{source}/{x}/{y}"), f"{x:03}{y:03}".encode())
                    if (source, target, x, y) == (3, 2, 72, 32):
                        offer = post("talk/3/8/4/0", token)
                        self.assertEqual(len(offer), 121)
                        self.assertEqual(offer[:21].rstrip(), b"OVillage Elder")
                        self.assertIn(b"I'll help.", offer)
                        self.assertEqual(at("play/3/64/32"), b"072032")
                        self.assertEqual(at("play/3/68/32"), b"072032")  # half-step overlaps Elder
                        self.assertEqual(post("talk/3/8/4/0", token), offer)
                        self.assertEqual(post("accept/3/8/4", tokens[1]), b"BLOCKED")
                        self.assertEqual(at("play/3/72/40"), b"072040")
                        self.assertEqual(post("accept/3/8/4", token), b"BLOCKED")  # diagonal
                        self.assertEqual(at("play/3/72/32"), b"072032")
                        active, retry = race([lambda: post("accept/3/8/4", token)] * 2)
                        self.assertEqual(retry, active)
                        self.assertEqual(active[:1], b"A")
                        self.assertIn(b"Go behind the castle", active)
                        self.assertEqual(post("talk/3/8/4/0", token), active)
                preview = post(f"gate/{source}/{gate_x}/{gate_y}", token)
                self.assertEqual((len(preview), preview[:2]), (112, f"{target:02}".encode()))
                self.assertEqual(post(f"cross/{source}/{gate_x}/{gate_y}/{target}", token), b"OK")
                self.assertEqual(at(f"play/{target}"), arrival)
                self.assertEqual(post("map", token), preview)
            for x in (104, 72):
                self.assertEqual(at(f"play/2/{x}/8"), f"{x:03}008".encode())
            courtyard = post("map", token)

        # Restart the same saved heroes with an edited, independently located world.
        with TemporaryDirectory() as folder:
            custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(folder) / "world")
            source = custom / "maps/finkeep_courtyard.yaml"
            definition = yaml.safe_load(source.read_text())
            row = definition["terrain"][0]
            replacement = "#" if row[0] == "T" else "T"
            definition["terrain"][0] = replacement + row[1:]
            definition["monster_spawns"] = [
                {"monster_id": "forest_wolf", "positions": [{"x": 1, "y": 1}, {"x": 2, "y": 1}]}]
            source.write_text(yaml.safe_dump(definition))
            elder = custom / "npcs/village_elder.yaml"
            npc = yaml.safe_load(elder.read_text())
            npc.update(map_id="finkeep_courtyard", position={"x": 2, "y": 1})
            elder.write_text(yaml.safe_dump(npc))
            with server(custom) as (post, dashboard):
                second_tile = (courtyard[2] - 33) % 9
                pair = 33 + ".:#T~FdgX".index(replacement) * 9 + second_tile
                expected = courtyard[:2] + bytes([pair]) + courtyard[3:]
                self.assertEqual(post("map", token), expected)
                self.assertEqual(post("map", tokens[1]), training)
                self.assertEqual(post("play/2", token)[1:7], b"072008")
                maps = {area["id"]: area for area in dashboard()["areas"]}
                self.assertEqual(maps[2]["map"][0][0], replacement)
                figures = post("figures/2", token)
                self.assertEqual((len(figures), figures[:2]), (112, b"02"))
                cards = [code for pair in figures[2:] for code in divmod(pair - 33, 9)]
                self.assertEqual(cards[21:23], [2, 1])  # The Elder draws over the second wolf.
                objects = post("objects/2", token)
                cards = [code for pair in objects[2:] for code in divmod(pair - 33, 9)]
                self.assertEqual(cards[21:23], [2, 5])
                for x in (48, 24):
                    self.assertEqual(post(f"play/2/{x}/8", token)[1:7], f"{x:03}008".encode())
                self.assertEqual(post("talk/2/2/1/0", token), active)

    def test_saved_quest_journal(self):
        with server() as (post, _):
            owner, visitor = post("players"), post("players")
            post("characters/0/0/0/0/JOURNL", owner)
            self.assertEqual(post("journal/0", owner), b"L0")
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                character, player = db.execute(
                    "SELECT character_id, player_id FROM characters WHERE name = 'JOURNL'"
                ).fetchone()
                db.execute("INSERT INTO player_positions (player_id, area_id, x, y) VALUES (%s,3,72,32)", (player,))
            self.assertTrue(post("talk/3/8/4/0", owner).startswith(b"O"))
            post("accept/3/8/4", owner)
            record = post("journal/0", owner)
            self.assertEqual(record[12:].rstrip(), b"The Wolf Problem 0/6")
            entry = record[2:12].decode()
            review = post(f"quest/{entry}/0", owner)
            self.assertEqual((len(review), review[:1]), (121, b"D"))
            for field in (b"Forest Wolf", b"0/6 in Wolf Forest", b"Village Elder", b"2s 50c / 100 XP"):
                self.assertIn(field, review)
            self.assertEqual(post(f"quest/{entry}/0", visitor), b"GONE")
            post(f"abandon/{entry}", visitor)
            self.assertEqual(post("journal/0", owner), record)
            self.assertEqual(post(f"abandon/{entry}", owner), b"OK")
            self.assertEqual(post("journal/0", owner), b"L0")
            self.assertTrue(post("talk/3/8/4/0", owner).startswith(b"O"))
            post("accept/3/8/4", owner)
            post(f"abandon/{entry}", owner)  # Replay from the previous acceptance.
            current = post("journal/0", owner)
            self.assertNotEqual(current[2:12], record[2:12])
            self.assertEqual(current[12:], record[12:])

            # Saved quests can survive a content edit that removes their definitions.
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                for i in range(4):
                    db.execute("INSERT INTO character_quests (character_id, quest_id) VALUES (%s,%s)",
                               (character, f"retired_{i}"))
            first, last = post("journal/0", owner), post("journal/1", owner)
            self.assertEqual((len(first), first[:2], last[:2]), (122, b"L1", b"L0"))
            self.assertEqual(last[12:].rstrip(), b"retired_3")
            self.assertIn(b"unavailable", post(f"quest/{last[2:12].decode()}/0", owner))
            self.assertEqual(post("journal/0", visitor), b"L0")

    def test_world_clock(self):
        with server() as (post, _):
            token = post("players")
            reply = post("clock", token)
            self.assertRegex(reply, rb"^[DN][0-9]{4}$")
            self.assertTrue(0 < int(reply[1:]) <= 900)
        from main import daylight
        self.assertEqual(daylight(0), ("D", 900))
        self.assertEqual(daylight(899), ("D", 1))
        self.assertEqual(daylight(900), ("N", 300))
        self.assertEqual(daylight(1199), ("N", 1))
        self.assertEqual(daylight(1200), ("D", 900))

    def test_three_character_slots(self):
        with server() as (post, dashboard), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            db.execute("UPDATE room_presence SET last_seen=0")  # Release earlier rosters.
            me, other = post("players"), post("players")
            for path in ("0/0/0/0/SLOTA", "1/2/2/2/SLOTB", "0/1/1/1/SLOTC"):
                listing = post("characters/" + path, me)
            self.assertEqual(post("characters/0/0/0/0/SLOTD", me), b"LIMIT")
            post("characters/0/0/0/0/SLOTX", other)
            # Slots list in creation order; the first hero is active until another is entered.
            self.assertEqual(listing[:1], b"3")
            self.assertEqual([listing[i+10:i+18].strip() for i in (1, 19, 37)], [b"SLOTA", b"SLOTB", b"SLOTC"])
            self.assertEqual(post("sheet/0", me)[:24].rstrip(), b"S001Human Warrior Tough")

            spawn = post("room", me)[1:7]
            db.execute("""UPDATE player_positions SET x=72, y=16 WHERE player_id =
                          (SELECT player_id FROM characters WHERE name='SLOTA')""")
            self.assertEqual(post("room", me)[1:7], b"072016")

            # Entering another hero parks the first at its spot and starts its offline clock.
            self.assertEqual(post("characters/SLOTB/enter", me), b"OK")
            self.assertEqual(post("sheet/0", me)[:24].rstrip(), b"S001Elf Mage Wise")
            self.assertEqual(post("room", me)[1:7], spawn)
            parked = db.execute("""SELECT active, saved_x, saved_y, saved_area, offline_since_ms IS NOT NULL
                                   FROM characters WHERE name='SLOTA'""").fetchone()
            self.assertEqual(parked, (False, 72, 16, 1, True))
            arrivals = [e["name"] for e in dashboard()["events"] if e["kind"] == "arrival"]
            self.assertEqual(arrivals[-1], "SLOTB")
            self.assertEqual(post("characters/SLOTB/enter", me), b"OK")  # Re-entering keeps playing.
            self.assertEqual(post("characters/SLOTA/enter", me), b"OK")
            self.assertEqual(post("room", me)[1:7], b"072016")
            self.assertEqual(post("characters/SLOTX/enter", me), b"GONE")
            self.assertEqual(post("characters/NOBODY/enter", me), b"GONE")
            self.assertEqual(post("characters/slota/enter", me), b"BADNM")

            # Deleting removes the hero's quests and items; another player's hero is untouched.
            slot_c = db.execute("SELECT character_id FROM characters WHERE name='SLOTC'").fetchone()[0]
            db.execute("INSERT INTO character_quests (character_id, quest_id) VALUES (%s, 'wolf_problem')", (slot_c,))
            db.execute("INSERT INTO character_inventory (character_id, item_id, quantity) VALUES (%s, 'lake_fish', 2)",
                       (slot_c,))
            self.assertEqual(post("characters/SLOTX/delete", me), post("characters", me))  # Not mine.
            after = post("characters/SLOTC/delete", me)
            self.assertEqual(after[:1], b"2")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM character_quests WHERE character_id=%s",
                                        (slot_c,)).fetchone()[0], 0)
            self.assertEqual(post("characters/SLOTC/delete", me), after)  # A retried delete is harmless.
            self.assertEqual(post("characters", other)[:1], b"1")

            # Deleting the active hero hands play to the earliest remaining one.
            self.assertEqual(post("characters/SLOTA/delete", me)[:1], b"1")
            self.assertEqual(post("sheet/0", me)[:24].rstrip(), b"S001Elf Mage Wise")
            self.assertEqual(post("characters/SLOTB/delete", me), b"0")
            self.assertEqual(post("room", me), b"NOCHR")
            # The freed slots can be filled again, and the first new hero plays at once.
            post("characters/0/0/0/0/SLOTA", me)
            self.assertEqual(post("room", me)[1:7], spawn)

    def test_saved_stat_pages(self):
        with server() as (post, _):
            mage, warrior = post("players"), post("players")
            self.assertEqual(post("sheet/0", mage), b"NOCHR")
            post("characters/1/2/2/2/LARK", mage)
            post("characters/0/0/0/0/KITE", warrior)
            # Exercise actual saved values, including the widest supported signed percentage.
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                db.execute("UPDATE characters SET experience=44000, health=137, critical_strike=-2147483648 WHERE name='LARK'")

            def fields(packet):
                self.assertEqual(len(packet), 108)
                return [packet[i:i+12].strip() for i in range(24, 108, 12)]

            attrs, combat = post("sheet/0", mage), post("sheet/1", mage)
            self.assertEqual(attrs[:24].rstrip(), b"S012Elf Mage Wise")
            self.assertEqual(fields(attrs), [b"137", b"10", b"10", b"12", b"10", b"10", b"10"])
            self.assertEqual(combat[:24].rstrip(), b"S112Elf Mage Wise")
            self.assertEqual(fields(combat), [b"0", b"18", b"52%", b"-2147483648%", b"12%", b"12%", b"10%"])
            other = post("sheet/0", warrior)
            self.assertEqual(other[:24].rstrip(), b"S001Human Warrior Tough")
            self.assertEqual(fields(other)[:2], [b"100", b"12"])

    def test_wolf_fight(self):
        # A higher-level hero can line up the first shot without passive aggro.
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            db.execute("UPDATE room_presence SET last_seen=0")  # Release the capacity-test roster.
            token = post("players")
            post("characters/0/0/2/0/HUNTER", token)
            cid, pid = db.execute("UPDATE characters SET experience=7600 WHERE name='HUNTER' "
                                  "RETURNING character_id,player_id").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,40,8,4)", (pid,))
            db.execute("INSERT INTO character_quests(character_id,quest_id) VALUES (%s,'wolf_problem')", (cid,))
            poll = lambda: post("play/4?fight=1", token)
            shoot = lambda serial: post(f"play/4/40/8?fight=1&d=2&s={serial}", token)
            wolf = lambda: db.execute("SELECT health,target FROM forest_wolves "
                                      "WHERE area_id=4 AND home_x=5 AND home_y=3").fetchone()
            self.assertTrue(poll().startswith(b"!1001000010"))
            self.assertEqual(wolf(), (6, None))
            self.assertEqual(shoot(1)[7:11], b"0027")
            self.assertEqual(wolf(), (4, cid))
            # Two concurrent replays cannot spend the hit twice.
            race([lambda: shoot(1), lambda: shoot(1)])
            self.assertEqual(wolf(), (4, cid))
            for serial in (2, 3):
                db.execute("UPDATE characters SET attack_ready=0 WHERE character_id=%s", (cid,))
                shoot(serial)
            self.assertEqual(wolf(), (0, None))
            # Measure the deadline against the lethal request, independent of test latency.
            delay_ms = db.execute("""SELECT round(w.next_step * 1000)::bigint - r.vitals_ms
                FROM forest_wolves w JOIN room_presence r ON r.player_id=%s
                WHERE w.home_x=5 AND w.area_id=4""", (pid,)).fetchone()[0]
            self.assertIn(delay_ms, (180000, 180001))
            shoot(3)
            self.assertEqual(wolf(), (0, None))
            defeats = db.execute("SELECT defeats FROM character_quests WHERE character_id=%s", (cid,)).fetchone()
            self.assertEqual(defeats, (1,))
            db.execute("UPDATE forest_wolves SET next_step=0 WHERE home_x=5")
            poll()
            self.assertEqual(wolf(), (6, None))
            # Leave by the open east edge with a live target, then immediately re-enter.
            db.execute("UPDATE player_positions SET x=152,y=48 WHERE player_id=%s", (pid,))
            db.execute("UPDATE forest_wolves SET target=%s WHERE home_x=5", (cid,))
            self.assertEqual(post("cross/4/152/48/14?e=E", token), b"OK")
            self.assertEqual(wolf(), (6, None))
            self.assertEqual(post("cross/14/0/48/4?e=W", token), b"OK")
            poll()
            self.assertEqual(wolf(), (6, None))
            # A lethal adjacent bite releases the target. The body stays where the
            # hero fell and the spirit rises in the graveyard with no health.
            db.execute("UPDATE player_positions SET x=40,y=16 WHERE player_id=%s", (pid,))
            db.execute("UPDATE characters SET health=2 WHERE character_id=%s", (cid,))
            db.execute("UPDATE forest_wolves SET x=5,y=3,target=%s,next_step=0 WHERE home_x=5", (cid,))
            self.assertEqual(poll(), b"RELOAD")
            self.assertEqual(db.execute("SELECT x,y,area_id FROM player_positions WHERE player_id=%s",
                                        (pid,)).fetchone(), (88, 40, 6))
            spirit = "SELECT health,corpse_area,corpse_x,corpse_y FROM characters WHERE character_id=%s"
            self.assertEqual(db.execute(spirit, (cid,)).fetchone(), (0, 4, 40, 16))
            self.assertEqual(db.execute("SELECT energy FROM characters WHERE character_id=%s", (cid,)).fetchone(),
                             (0,))  # a spirit has no energy either
            self.assertEqual(post("corpse", token), b"04040016")
            self.assertEqual(post("play/6", token)[7:8], b"5")  # A mage's spirit: class 2 + 3.
            self.assertEqual(wolf(), (6, None))
            # Back in the forest, a wolf beside the spirit ignores it and it does not heal.
            db.execute("UPDATE player_positions SET x=48,y=16,area_id=4 WHERE player_id=%s", (pid,))
            db.execute("UPDATE forest_wolves SET x=6,y=3,target=NULL,next_step=0,next_bite=0 WHERE home_x=5")
            for _ in range(3):
                self.assertTrue(poll().startswith(b"!000"))
            self.assertEqual(wolf(), (6, None))
            self.assertEqual(db.execute(spirit, (cid,)).fetchone(), (0, 4, 40, 16))
            # Touching the body revives the hero three seconds later, wherever it has
            # walked by then, at half health and energy.
            self.assertTrue(post("play/4/40/16?fight=1", token).startswith(b"!000"))
            self.assertEqual(db.execute(spirit, (cid,)).fetchone(), (0, 4, 40, 16))
            self.assertTrue(post("play/4/48/16?fight=1", token).startswith(b"!000"))  # still counting
            db.execute("UPDATE characters SET corpse_touch_ms=corpse_touch_ms-3000 WHERE character_id=%s", (cid,))
            self.assertTrue(post("play/4/48/16?fight=1", token).startswith(b"!050"))
            self.assertEqual(db.execute(spirit, (cid,)).fetchone(), (50, None, None, None))
            self.assertEqual(db.execute("SELECT energy FROM characters WHERE character_id=%s", (cid,)).fetchone(),
                             (50,))
            self.assertEqual(post("corpse", token), b"NONE")

    def test_wolf_overlap_and_recovery(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            db.execute("UPDATE room_presence SET last_seen=0")
            db.execute("DELETE FROM forest_wolves")
            token = post("players")
            post("characters/0/0/2/0/STRIDR", token)
            cid, pid = db.execute("UPDATE characters SET experience=7600,will=15,health=40,energy=10 "
                                  "WHERE name='STRIDR' RETURNING character_id,player_id").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,40,16,4)", (pid,))
            def play(route):
                return post("play/" + route, token)

            def check_recovery(route, *, in_combat=False):
                health, energy = db.execute("SELECT health,energy FROM characters WHERE player_id=%s",
                                            (pid,)).fetchone()
                # Simulate five seconds so 15 Will restores at least two HP outside combat.
                start, = db.execute("""UPDATE room_presence
                    SET vitals_ms=floor(extract(epoch from now())*1000)-5000,
                        health_after_ms=0,health_fraction=0,energy_fraction=0
                    WHERE player_id=%s RETURNING vitals_ms""", (pid,)).fetchone()
                packet = play(route)
                seen, = db.execute("SELECT last_seen FROM room_presence WHERE player_id=%s", (pid,)).fetchone()
                elapsed = int(seen * 1000) - start
                self.assertGreaterEqual(elapsed, 5000)
                expected_hp = health if in_combat else min(100, health + elapsed * 45 // 100000)
                # Energy: full rate out of combat, a quarter of it in combat.
                expected_energy = min(100, energy + (elapsed * 25 // 100 if in_combat else elapsed) // 200)
                self.assertEqual(packet[1:7], f"{expected_hp:03}{expected_energy:03}".encode())

            self.assertEqual(play("4?fight=1")[1:7], b"040010")
            check_recovery("4/40/24?fight=1")
            self.assertEqual(db.execute("SELECT x,y FROM player_positions WHERE player_id=%s", (pid,)).fetchone(),
                             (40, 24))  # Same card as the wolf.
            db.execute("UPDATE forest_wolves SET target=%s, next_bite=extract(epoch from now())+60 "
                       "WHERE home_x=5", (cid,))
            check_recovery("4/40/32?fight=1", in_combat=True)
            self.assertEqual(db.execute("SELECT x,y FROM player_positions WHERE player_id=%s", (pid,)).fetchone(),
                             (40, 32))  # Leave the overlap through the far side.
            db.execute("UPDATE player_positions SET x=152,y=48 WHERE player_id=%s", (pid,))
            self.assertEqual(post("cross/4/152/48/14?e=E", token), b"OK")
            check_recovery("14?fight=1")
            self.assertEqual(play("14/0/48?fight=1&d=4&s=1")[10:11], b"4")  # Clear spell path outside combat.


@unittest.skipUnless(os.getenv("PARALELLIA_TEST_DATABASE") == "1", "requires disposable database")
class QuestAndRecoveryTest(unittest.TestCase):
    def setUp(self):
        # Each realm starts with its own schema, including its presence and spawn clocks.
        schema = "quest_test_" + uuid4().hex
        admin = psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True)
        self.addCleanup(admin.close)
        name = psycopg.sql.Identifier(schema)
        admin.execute(psycopg.sql.SQL("CREATE SCHEMA {}").format(name))
        self.addCleanup(admin.execute, psycopg.sql.SQL("DROP SCHEMA {} CASCADE").format(name))
        dsn = psycopg.conninfo.make_conninfo(os.environ["INTV_DATABASE_URL"], options=f"-c search_path={schema}")
        self.enterContext(patch.dict(os.environ, INTV_DATABASE_URL=dsn))
        migrate()

    @patch.dict(os.environ, INTV_GOOGLE_CLIENT_ID="client", INTV_DASHBOARD_OWNER_EMAIL="Owner@gmail.com",
                INTV_BETA_ADMIN_SHA256=sha256(b"preview-admin").hexdigest())
    def test_google_dashboard(self):
        from fastapi.testclient import TestClient
        from main import create_app

        migrate()
        with patch.dict(os.environ, INTV_DASHBOARD_OWNER_EMAIL="other@gmail.com"):
            migrate()

        def browser():
            return TestClient(create_app(), base_url="https://testserver", headers={"X-Dashboard": "1"})

        def login(client, email, **changes):
            nonce = client.post("/v1/admin/challenge").json()["nonce"]
            claims = dict(sub=email, email=email, email_verified=True, nonce=nonce,
                          aud="client", iss="https://accounts.google.com")
            claims.update(changes)
            with patch("dashboard_access.id_token.verify_oauth2_token", return_value=claims) as verify:
                result = client.post("/v1/admin/session", json={"credential": "test"})
                verify.assert_called_once()
                self.assertEqual(verify.call_args.args[2], "client")
                return result

        staff, keys = "/v1/admin/staff", "/v1/admin/beta-keys"
        report, records = "/v1/admin/analytics", "/v1/dashboard/database/characters"
        with browser() as owner, browser() as member:
            assets = "/dashboard/assets/"
            for url in ("/dashboard", "/v1/armory", assets + "dashboard.js", assets + "armory-terrace.webp"):
                self.assertEqual(member.get(url).status_code, 200)
            private = ("/v1/dashboard", assets + "backlog.md", assets + "techdebt.md", assets + "playtesting.css",
                       assets + "playtesting/reports.json", assets + "playtesting/valley.svg",
                       assets + "playtesting/finkeep/abandon-ask.png")
            for url in (staff, keys, report, records, *private):
                self.assertEqual(member.get(url).status_code, 401)
                self.assertEqual(member.get(url, headers={"Authorization": "Bearer preview-admin"}).status_code, 401)
            self.assertEqual(member.post("/v1/admin/challenge", headers={"Origin": "https://foreign.test"}).status_code, 403)
            self.assertEqual(login(member, "other@gmail.com").status_code, 403)
            for invalid in ({"email_verified": False}, {"nonce": "wrong"}, {"aud": "other"}, {"iss": "wrong"}):
                self.assertEqual(login(member, "owner@gmail.com", **invalid).status_code, 401)
            self.assertEqual(member.post("/v1/admin/session", json={"credential": "test"}).status_code, 401)
            signed = login(owner, "owner@gmail.com")
            self.assertEqual(signed.json()["user"]["role"], "owner")
            for flag in ("HttpOnly", "Secure", "SameSite=strict"):
                self.assertIn(flag, signed.headers["set-cookie"])
            self.assertEqual(login(member, "owner@gmail.com", sub="different").status_code, 403)
            self.assertEqual(owner.get(records).headers["cache-control"], "no-store")
            self.assertEqual(owner.get(staff, headers={"X-Dashboard": ""}).status_code, 403)
            self.assertEqual(owner.post(staff, json={"email": "owner@gmail.com", "role": "revoke"}).status_code, 409)
            grant = {"email": "helper@gmail.com", "role": "moderator"}
            self.assertEqual(owner.post(staff, json=grant, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
            self.assertEqual(owner.post(staff, json=grant).status_code, 200)
            self.assertEqual(login(member, grant["email"]).status_code, 200)
            self.assertEqual(member.get(report).status_code, 200)
            for url in private:
                result = member.get(url)
                self.assertEqual(result.status_code, 200)
                self.assertIn("no-store", result.headers["cache-control"])
            image = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Dest": "image", "X-Dashboard": ""}
            self.assertEqual(member.get(private[-1], headers=image).status_code, 200)
            self.assertEqual(member.get(private[-1], headers={**image, "Sec-Fetch-Site": "cross-site"}).status_code, 403)
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                db.execute("UPDATE dashboard_sessions SET seen_at=now()-interval '10 minutes' WHERE google_sub=%s",
                           (grant["email"],))
                db.commit()
                self.assertEqual(member.get("/v1/dashboard").status_code, 200)
                self.assertTrue(db.execute("SELECT seen_at < now()-interval '9 minutes' FROM dashboard_sessions WHERE google_sub=%s",
                                           (grant["email"],)).fetchone()[0])
            for url in (staff, keys, records):
                self.assertEqual(member.get(url).status_code, 403)
            self.assertEqual(member.post(keys, json={"labels": ["tester"]}).status_code, 403)
            grant["role"] = "admin"
            self.assertEqual(owner.post(staff, json=grant).status_code, 200)
            self.assertEqual(member.get(report).status_code, 401)
            self.assertEqual(login(member, grant["email"]).status_code, 200)
            self.assertEqual(member.get(records).status_code, 200)
            self.assertEqual(member.post(keys, json={"labels": ["tester"]}).status_code, 200)
            self.assertEqual(member.post(staff, json=grant).status_code, 403)
            self.assertEqual(owner.get(staff).json()["audit"][0]["action"], "beta.create")
            grant["role"] = "revoke"
            self.assertEqual(owner.post(staff, json=grant).status_code, 200)
            self.assertEqual(member.get(keys).status_code, 401)
            for url in private:
                self.assertEqual(member.get(url).status_code, 401)
            self.assertEqual(login(member, grant["email"]).status_code, 403)
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                db.execute("UPDATE dashboard_sessions SET seen_at=now()-interval '16 minutes'")
            self.assertEqual(owner.get(staff).status_code, 401)
            self.assertEqual(login(owner, "owner@gmail.com").status_code, 200)
            self.assertEqual(owner.post("/v1/admin/logout").status_code, 200)
            self.assertEqual(owner.get(staff).status_code, 401)

    def inn_choice(self, packet, label):
        self.assertEqual((packet[:1], len(packet)), (b"C", 121), packet)
        for index in range(3):
            if label in packet[21 + 20*index:41 + 20*index]:
                return packet[81 + 12*index:93 + 12*index].decode()
        self.fail(f"{label!r} missing from {packet!r}")

    def test_branst_cellar_rats(self):
        import analytics

        with server() as (post, dashboard), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/PEST", token)
            db.execute("INSERT INTO player_positions SELECT player_id,72,48,12 FROM characters")
            talk = "talk/12/9/5/0?"
            menu = post(talk + "menu=1", token)
            self.assertIn(b"Set as Home", menu)
            self.assertIn(b"Sell goods", menu)
            key = self.inn_choice(menu, b"! Cellar Rats")
            quest = talk + "q=" + key

            def marker():
                cell = 5 * 20 + 9
                packet = post("discovery/12/0?h=PEST", token)
                return ((packet[33 + cell // 3] - 33) >> (2 * (cell % 3))) & 3

            self.assertEqual(marker(), 1)
            self.assertIn(b"Rats in my grain!", post(quest, token))
            self.assertIn(b"Take the stairs", post("accept/12/9/5?q=" + key, token))
            self.assertEqual(marker(), 2)
            self.assertIn(b"Cellar Rats 0/5", post("journal/0", token))
            db.execute("INSERT INTO character_quests(character_id,quest_id) SELECT character_id,'wolf_problem' FROM characters")
            db.execute("UPDATE player_positions SET x=136,y=64")
            self.assertEqual(post("cross/12/136/72/13?h=PEST", token), b"OK")
            poll = post("play/13?fight=1&order=1&h=PEST", token)
            self.assertEqual(len(poll[12:].split(b"!")[0]), 10)
            # Hold the five rats still and stand immediately south of each one.
            rats = db.execute("""UPDATE forest_wolves SET next_step=extract(epoch from now())+30
                                 WHERE area_id=13 RETURNING x,y""").fetchall()
            self.assertEqual(len(rats), 5)
            for serial, (x, y) in enumerate(rats, 1):
                db.execute("UPDATE player_positions SET x=%s,y=%s", (8*x, 8*(y+1)))
                db.execute("UPDATE characters SET attack_ready=0")
                swing = f"play/13/{8*x}/{8*(y+1)}?fight=1&order=1&h=PEST&d=1&s={serial}"
                hit = post(swing, token)
                self.assertEqual(hit[10:11], b"6")
                self.assertEqual(len(hit[12:].split(b"!")[0]), 2 * (5 - serial))
                post(swing, token)
                self.assertIn(f"Cellar Rats {serial}/5".encode(), post("journal/0", token))

            basement = next(a for a in dashboard()["areas"] if a["id"] == 13)
            self.assertEqual(basement["connections"], [12])
            kills = db.execute("""SELECT name,detail->>'monster' FROM analytics_events
                                  JOIN characters USING (player_id,character_id)
                                  WHERE kind='kill' AND area_id=13""").fetchall()
            self.assertEqual(kills, [("PEST", "cellar_rat")] * 5)
            rooms = analytics.report(db, 7, {})["rooms"]
            self.assertEqual(next(row["kills"] for row in rooms if row["area_id"] == 13), 5)
            self.assertIn(b"The Wolf Problem 0/6", post("journal/0", token))
            db.execute("UPDATE player_positions SET x=112,y=8")
            self.assertEqual(post("cross/13/112/0/12?h=PEST", token), b"OK")
            db.execute("UPDATE player_positions SET x=72,y=48")
            self.assertEqual(marker(), 3)
            self.assertEqual(self.inn_choice(post(talk + "menu=1", token), b"? Cellar Rats"), key)
            before = db.execute("SELECT copper,experience FROM characters").fetchone()
            self.assertIn(b"Five fewer mouths", post(quest, token))
            reward = quest.replace("/0?", "/1?")
            self.assertIn(b"50c / 20 XP", post(reward, token))
            post(reward, token)
            self.assertEqual(db.execute("SELECT copper,experience FROM characters").fetchone(),
                             (before[0] + 50, before[1] + 20))
            self.assertEqual(marker(), 0)
            self.assertNotIn(b"Cellar Rats", post(talk + "menu=1", token))

    def test_copper_bell_door_home_and_travel(self):
        pick = self.inn_choice
        with server() as (post, dashboard), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/BELL", token)
            cid, pid = db.execute("SELECT character_id,player_id FROM characters").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,112,32,3)", (pid,))
            self.assertIn(b"No Home set", post("home/3?h=BELL", token))
            self.assertEqual(post("gate/3/112/24", token)[:2], b"12")
            self.assertEqual(post("map", token)[:2], b"03")
            self.assertEqual(post("cross/3/112/24/12?h=BELL", token), b"OK")
            self.assertEqual(post("play/12", token)[1:7], b"072072")
            talk = "talk/12/9/5/0?"
            self.assertEqual(post(talk + "menu=1", token), b"BLOCKED")
            post("play/12/72/48", token)
            menu = post(talk + "menu=1", token)
            self.assertIn(b"Innkeeper Branst", menu)
            key = pick(menu, b"Set as Home")
            accept = "accept/12/9/5?q=" + key
            self.assertEqual(post(accept, token), b"BLOCKED")
            self.assertIn(b"your new Home?", post(talk + "q=" + key, token))
            self.assertIsNone(db.execute("SELECT home_map_id FROM characters").fetchone()[0])
            receipts = race([lambda: post(accept, token)] * 2)
            self.assertEqual(receipts[0], receipts[1])
            self.assertIn(b"is now your Home.", receipts[0])
            self.assertNotIn(b"Home", post(talk + "menu=1", token))  # nothing to set at your own inn
            self.assertEqual(db.execute("SELECT home_map_id FROM characters").fetchone(), ("copper_bell_inn",))
            self.assertIn(b"Already home", post("home/12?h=BELL", token))
            self.assertEqual(dashboard()["players"][0]["area_id"], 12)
            post("play/12/72/56", token)
            post("play/12/72/72", token)
            self.assertEqual(post("cross/12/72/80/3", token), b"OK")
            self.assertEqual(post("play/3", token)[1:7], b"112032")
            post("characters/0/0/0/0/OTHER", token)
            post("characters/OTHER/enter", token)
            post("play/1", token)
            self.assertIn(b"No Home set", post("home/1?h=OTHER", token))
            self.assertEqual(post("home/1?h=BELL", token), b"RESELECT")
            post("characters/BELL/enter", token)
            db.execute("UPDATE characters SET chapter=2 WHERE character_id=%s", (cid,))

        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            self.assertEqual(post("map", token)[:2], b"03")
            travel = "home/3?h=BELL"
            stale = pick(post(travel, token), b"The Copper Bell Inn")
            post("play/3/112/40", token)
            self.assertIn(b"expired", post(travel + "&q=" + stale, token))
            preview = pick(post(travel, token), b"The Copper Bell Inn")
            db.execute("UPDATE characters SET corpse_area=4 WHERE active")
            self.assertIn(b"Spirits", post(travel + "&q=" + preview, token))
            db.execute("UPDATE characters SET corpse_area=NULL WHERE active")
            db.execute("INSERT INTO forest_wolves(area_id,home_x,home_y,x,y,health,target,next_step) "
                       "VALUES (1003,1,1,1,1,12,%s,0)", (cid,))
            self.assertIn(b"In combat", post(travel + "&q=" + preview, token))
            db.execute("DELETE FROM forest_wolves")
            self.assertEqual(post("map", token)[:2], b"03")
            key = pick(post(travel, token), b"The Copper Bell Inn")
            self.assertIn(b"expired", post(travel + "&q=" + preview, token))
            self.assertIsNone(db.execute("SELECT home_ready_at FROM characters WHERE active").fetchone()[0])
            self.assertEqual(race([lambda: post(travel + "&q=" + key, token)] * 2), [b"RELOAD"] * 2)
            self.assertEqual(post("play/3/112/32", token), b"RELOAD")
            self.assertEqual(post("play/12", token)[1:7], b"072064")
            post("play/12/72/72", token)
            post("cross/12/72/80/3", token)
            self.assertIn(b"Ready in", post(travel + "&q=" + key, token))
            self.assertEqual(post("map", token)[:2], b"03")
            deadline, left = db.execute(
                "SELECT home_ready_at,extract(epoch FROM home_ready_at-clock_timestamp()) FROM characters WHERE active"
            ).fetchone()
            self.assertTrue(590 < left <= 600)

        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            self.assertRegex(post(travel, token), rb"Ready in [0-9]+:[0-5][0-9]")
            self.assertEqual(db.execute("SELECT home_ready_at FROM characters WHERE active").fetchone(), (deadline,))
            post("characters/OTHER/enter", token)
            db.execute("UPDATE characters SET home_map_id='copper_bell_inn' WHERE active")
            pick(post("home/1?h=OTHER", token), b"The Copper Bell Inn")
            post("characters/BELL/enter", token)
            self.assertIn(b"10 min cooldown", post(travel, token))
            db.execute("UPDATE characters SET home_ready_at=clock_timestamp()-interval '1 second' WHERE active")
            self.assertIn(b"expired", post(travel + "&q=" + key, token))
            new_key = pick(post(travel, token), b"The Copper Bell Inn")
            self.assertEqual(post(travel + "&q=" + new_key, token), b"RELOAD")

    def test_basement_stairs_both_ways_during_home_cooldown(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/CASK", token)
            db.execute("INSERT INTO player_positions SELECT player_id,136,64,12 FROM characters")
            deadline, = db.execute("""
                UPDATE characters SET home_map_id='copper_bell_inn', home_ready_at=clock_timestamp()+interval '4 minutes'
                RETURNING home_ready_at
            """).fetchone()
            self.assertEqual(post("gate/12/136/72", token)[:2], b"13")
            self.assertEqual(post("map", token)[:2], b"12")
            for _ in range(2):
                self.assertEqual(post("cross/12/136/72/13?h=CASK", token), b"OK")
            self.assertEqual(post("play/13", token)[1:7], b"112008")
            self.assertIn(b"Ready in", post("home/13?h=CASK", token))
            self.assertEqual(post("gate/13/112/0", token)[:2], b"12")
            self.assertEqual(post("cross/13/112/0/12?h=CASK", token), b"OK")
            self.assertEqual(post("play/12", token)[1:7], b"136064")
            self.assertEqual(db.execute("SELECT home_ready_at FROM characters").fetchone(), (deadline,))

    def test_inn_expansion_recovers_an_old_village_position(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/GUEST", token)
            # Previously open grass at (12, 2) is now under the eaves.
            db.execute("INSERT INTO player_positions SELECT player_id,96,16,3 FROM characters")
            self.assertEqual(post("play/3?fight=1&order=1&h=GUEST", token), b"RELOAD")
            self.assertEqual(post("map", token)[:2], b"03")
            self.assertEqual(post("play/3", token)[1:7], b"072056")
            self.assertEqual(post("play/3/72/48", token)[1:7], b"072048")

    def test_inn_door_arrivals_are_distinct_and_safe_to_retry(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            tokens = [post("players") for _ in range(3)]
            for i, token in enumerate(tokens):
                post(f"characters/0/0/0/0/GUEST{i}", token)
            db.execute("INSERT INTO player_positions SELECT player_id,112,32,3 FROM characters")
            for token in tokens:
                post("play/3", token)
            cross = "cross/3/112/24/12"
            self.assertEqual(race([lambda t=t: post(cross, t) for t in tokens]), [b"OK"] * 3)
            positions = dict(db.execute("SELECT player_id,(x,y) FROM player_positions WHERE area_id=12"))
            self.assertEqual(len(set(positions.values())), 3)
            for token in tokens:
                self.assertEqual(post(cross, token), b"OK")
                self.assertEqual(len(post("play/12", token)), 24)
            self.assertEqual(dict(db.execute("SELECT player_id,(x,y) FROM player_positions")), positions)

    def test_inn_home_replacement_and_shared_arrivals(self):
        # Another inn is a world definition, not a second Home slot.
        root = Path(self.enterContext(TemporaryDirectory())) / "world"
        copytree(Path(__file__).resolve().parents[1] / "world", root)
        for directory, source, dest in (("maps", "copper_bell_inn", "pine_inn"),
                                        ("npcs", "innkeeper_branst", "pine_keeper")):
            data = (root / directory / f"{source}.yaml").read_text()
            data = data.replace("copper_bell_inn", "pine_inn").replace("innkeeper_branst", "pine_keeper")
            data = data.replace("The Copper Bell Inn", "Pine Inn").replace("area_id: 12", "area_id: 98")
            if dest == "pine_keeper":  # The quests stay with Branst.
                data = data[:data.index("dialogue_id:")]
            (root / directory / f"{dest}.yaml").write_text(data)
        with server(root) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            tokens = [post("players") for _ in range(3)]
            for i, token in enumerate(tokens):
                post(f"characters/0/0/0/0/HERO{i}", token)
            db.execute("INSERT INTO player_positions SELECT player_id,72,48,12 FROM characters")
            for area in (12, 98):
                db.execute("UPDATE player_positions SET area_id=%s", (area,))
                if area == 98:
                    db.execute("UPDATE characters SET home_ready_at=clock_timestamp()+interval '5 minutes' "
                               "WHERE name='HERO0'")
                for token in tokens:
                    talk = f"talk/{area}/9/5/0?"
                    key = self.inn_choice(post(talk + "menu=1", token), b"Set as Home")
                    self.assertIn(b"new Home?", post(talk + "q=" + key, token))
                    self.assertIn(b"is now your Home", post(f"accept/{area}/9/5?q=" + key, token))
            db.execute("UPDATE player_positions SET area_id=3")
            self.assertIn(b"Ready in", post("home/3?h=HERO0", tokens[0]))
            db.execute("UPDATE characters SET home_ready_at=NULL WHERE name='HERO0'")
            jobs = []
            for i, token in enumerate(tokens):
                post("play/3", token)
                path = f"home/3?h=HERO{i}"
                key = self.inn_choice(post(path, token), b"Pine Inn")
                jobs.append(lambda t=token, path=path, k=key: post(path + "&q=" + k, t))
            self.assertEqual(race(jobs), [b"RELOAD"] * 3)
            for token in tokens:
                roster = post("play/98", token)
                self.assertEqual(len({roster[i+1:i+7] for i in range(0, len(roster), 8)}), 3)

    def test_inn_sales_reserve_deliveries_and_pay_once(self):
        pick = self.inn_choice
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/SELLER", token)
            cid, pid = db.execute("SELECT character_id,player_id FROM characters").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,72,48,12)", (pid,))
            talk, accept = "talk/12/9/5/0?q=", "accept/12/9/5?q="
            sell = pick(post("talk/12/9/5/0?menu=1", token), b"Sell goods")
            world = initialize_world()
            db.execute("INSERT INTO character_quests(character_id,quest_id) VALUES (%s,'six_yellow_perch')", (cid,))
            for key, count in (("iron_sword", 1), ("fine_pole", 1), ("yellow_perch", 6)):
                grant_item(db, world, cid, key, count)
            self.assertIn(b"Nothing to sell", post(talk + sell, token))
            for key, count in (("yellow_perch", 2), ("wolf_pelt", 4), ("fenris_claw", 1),
                               ("wolf_fang", 2), ("health_potion", 1)):
                grant_item(db, world, cid, key, count)
            first = post(talk + sell, token)
            self.assertEqual(first[117:118], b"1")
            fang = pick(first, b"Wolf Fang x2")
            one = pick(post(talk + fang, token), b"Sell one  15c")
            self.assertEqual(post(accept + one, token), b"BLOCKED")
            self.assertIn(b"15c?", post(talk + one, token))
            post("play/12/72/56", token)
            self.assertEqual(post(accept + one, token), b"BLOCKED")
            post("play/12/72/48", token)
            replies = race([lambda: post(accept + one, token)] * 2)
            self.assertEqual(replies[0], replies[1])
            self.assertIn(b"+15c", replies[0])
            last_page = "talk/12/9/5/1?q=" + sell
            pelt = pick(post(last_page, token), b"Wolf Pelt x4")
            stack = pick(post(talk + pelt, token), b"Sell 4  32c")
            self.assertIn(b"32c?", post(talk + stack, token))
            grant_item(db, world, cid, "wolf_pelt", 1)
            self.assertIn(b"changed", post(accept + stack, token))
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (15,))
            perch = pick(post(last_page, token), b"Yellow Perch x2")
            spare = pick(post(talk + perch, token), b"Sell 2  6c")
            self.assertIn(b"Keep 6", post(talk + spare, token))
            self.assertIn(b"21c total", post(accept + spare, token))
            pelt = pick(post(last_page, token), b"Wolf Pelt x5")
            stack = pick(post(talk + pelt, token), b"Sell 5  40c")
            self.assertIn(b"Sell 5 for", post(talk + stack, token))
            self.assertIn(b"61c total", post(accept + stack, token))
            claw = pick(post(talk + sell, token), b"Fenris Claw")
            self.assertIn(b"1s?", post(talk + claw, token))
            self.assertIn(b"1s 61c total", post(accept + claw, token))
            self.assertEqual(dict(db.execute("SELECT item_id,quantity FROM character_inventory")),
                             {"iron_sword": 1, "fine_pole": 1, "yellow_perch": 6,
                              "wolf_fang": 1, "health_potion": 1})
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (161,))

    def test_sale_quantity_preview_and_confirmation(self):
        pick = self.inn_choice
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/SELLER", token)
            cid, pid = db.execute("SELECT character_id,player_id FROM characters").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,72,48,12)", (pid,))
            db.execute("INSERT INTO character_quests(character_id,quest_id) VALUES (%s,'six_yellow_perch')", (cid,))
            world = initialize_world()
            grant_item(db, world, cid, "yellow_perch", 18)
            grant_item(db, world, cid, "wolf_fang", 1)
            talk, accept = "talk/12/9/5/0?q=", "accept/12/9/5?q="
            sell = pick(post("talk/12/9/5/0?menu=1", token), b"Sell goods")
            goods = post(talk + sell + "&qty=0", token)
            fang = pick(goods, b"Wolf Fang x1")
            self.assertIn(b"Sell 1 for", post(talk + fang + "&qty=0", token))
            perch = pick(goods, b"Yellow Perch x12")
            picker = post(talk + perch + "&qty=0", token)
            self.assertEqual((len(picker), picker[:1], picker[41:60]), (121, b"Q", b"0000000000000000012"))
            self.assertIn(b"Each 3c", picker)
            self.assertEqual(post(accept + perch + "&qty=1", token), b"BLOCKED")
            self.assertEqual(post(talk + perch + "&qty=13", token), b"BLOCKED")
            self.assertIn(b"Keep 6", post(talk + perch + "&qty=12", token))
            partial = perch + "&qty=0000000000000000010"
            preview = post(talk + partial, token)
            for text in (b"Sell 10 for", b"30c?", b"Keep 8"):
                self.assertIn(text, preview)
            self.assertEqual(post(accept + perch + "&qty=12", token), b"BLOCKED")
            self.assertEqual(post(accept + perch, token), b"BLOCKED")
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (0,))
            receipts = race([lambda: post(accept + partial, token)] * 2)
            self.assertEqual(receipts[0], receipts[1])
            self.assertIn(b"+30c", receipts[0])
            self.assertEqual(post(accept + perch + "&qty=11", token), b"BLOCKED")
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (30,))

            # Tull uses the same picker and leaves all six reserved fish in the bag.
            db.execute("UPDATE player_positions SET area_id=5,x=112,y=64")
            talk, accept = "talk/5/14/9/0?q=", "accept/5/14/9?q="
            sell = pick(post("talk/5/14/9/0?menu=1", token), b"Sell fish")
            goods = post(talk + sell + "&qty=0", token)
            self.assertNotIn(b"Fang", goods)
            perch = pick(goods, b"Yellow Perch x2")
            self.assertEqual(post(talk + perch + "&qty=0", token)[:1], b"Q")
            self.assertIn(b"Keep 7", post(talk + perch + "&qty=1", token))
            grant_item(db, world, cid, "yellow_perch", 1)
            self.assertIn(b"changed", post(accept + perch + "&qty=1", token))
            perch = pick(post(talk + sell, token), b"Yellow Perch x3") + "&qty=3"
            self.assertIn(b"Keep 6", post(talk + perch, token))
            self.assertIn(b"39c total", post(accept + perch, token))
            self.assertEqual(dict(db.execute("SELECT item_id,quantity FROM character_inventory")),
                             {"yellow_perch": 6, "wolf_fang": 1})

    def test_all_slots_start_in_training_grounds(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            pid, = db.execute("SELECT player_id FROM players").fetchone()
            # Even a legacy profile's orphaned position must not be inherited.
            db.execute("INSERT INTO player_positions VALUES (%s,48,48,5)", (pid,))
            for index, name in enumerate(("FIRST", "SECOND", "THIRD")):
                post(f"characters/0/{index}/{index}/0/{name}", token)
                self.assertEqual(post(f"characters/{name}/enter", token), b"OK")
                self.assertEqual(post("map", token)[:2], b"01")
                self.assertEqual(post("play/5", token), b"RELOAD")
                self.assertEqual(post("play/1", token)[1:7], b"072032")
                db.execute("UPDATE player_positions SET x=48,y=48,area_id=5")
            post("characters/FIRST/enter", token)
            self.assertEqual(post("map", token)[:2], b"05")
            self.assertEqual(post("play/5", token)[1:7], b"048048")

    def test_a_new_level_refills_health_and_energy_but_not_a_spirit(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/LUCKY", token)
            post("characters/0/0/0/0/GHOST", token)
            db.execute("UPDATE characters SET health = 40, energy = 20")
            db.execute("UPDATE characters SET corpse_area = 1, corpse_x = 8, corpse_y = 8 WHERE name = 'GHOST'")
            db.execute("UPDATE characters SET experience = (SELECT starting_xp FROM experience_levels"
                       " WHERE level = 2)")
            vitals = dict((name, (level, health, energy)) for name, level, health, energy in db.execute(
                "SELECT name, level, health, energy FROM characters"))
            self.assertEqual(vitals["LUCKY"], (2, 100, 100))
            self.assertEqual(vitals["GHOST"], (2, 40, 20))
            # XP that leaves the level alone leaves the meters alone.
            db.execute("UPDATE characters SET health = 40 WHERE name = 'LUCKY'")
            db.execute("UPDATE characters SET experience = experience + 1 WHERE name = 'LUCKY'")
            self.assertEqual(db.execute("SELECT health FROM characters WHERE name = 'LUCKY'").fetchone(), (40,))

    def test_chapters_split_heroes_gear_and_talents(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            veteran, newcomer = post("players"), post("players")
            post("characters/0/0/0/0/VET", veteran)
            post("characters/0/0/0/0/NEWB", newcomer)
            # A Chapter 1 keepsake in VET's bag, then levelling to 15 moves VET into Chapter 2.
            db.execute("INSERT INTO character_inventory (character_id, item_id, quantity)"
                       " SELECT character_id, 'lake_fish', 3 FROM characters WHERE name = 'VET'")
            db.execute("UPDATE characters SET experience = (SELECT starting_xp FROM experience_levels"
                       " WHERE level = 15) WHERE name = 'VET'")
            for token, name in ((veteran, "VET"), (newcomer, "NEWB")):
                self.assertEqual(post(f"characters/{name}/enter", token), b"OK")

            def heroes_seen(token):
                reply = post("play/1?fight=1", token)
                return (len(reply) - reply.index(b"$") - 8) // 4

            self.assertEqual(db.execute("SELECT chapter FROM characters WHERE name = 'VET'").fetchone(), (2,))
            heroes_seen(newcomer)
            self.assertEqual((heroes_seen(veteran), heroes_seen(newcomer)), (1, 1))  # chapters never meet
            picker = post("screen/9/0/0", veteran).decode()
            self.assertTrue(picker.startswith("W12*"))  # two chapters, ENTER picks
            self.assertLess(picker.index("CHAPTER 2"), picker.index("CHAPTER 1"))  # newest first
            self.assertIn("LV 15", picker)
            self.assertIn("LV 10", picker)
            self.assertTrue(post("screen/9/0/0", newcomer).decode().startswith("W11*"))

            # Chapter 2 began as a copy of Chapter 1; a find there stays there.
            db.execute("INSERT INTO character_inventory (character_id, item_id, quantity)"
                       " SELECT character_id, 'fishing_bait', 5 FROM characters WHERE name = 'VET'")
            vet = db.execute("SELECT character_id FROM characters WHERE name = 'VET'").fetchone()[0]
            self.assertEqual(sorted(db.execute("SELECT item_id, quantity FROM character_inventory"
                                               " WHERE character_id = %s", (vet,)).fetchall()),
                             [("fishing_bait", 5), ("lake_fish", 3)])  # playing Chapter 2
            self.assertEqual(db.execute("SELECT chapter, item_id, quantity FROM chapter_inventory"
                                        " WHERE character_id = %s", (vet,)).fetchall(),
                             [(1, "lake_fish", 3)])  # Chapter 1 waits
            self.assertIn("LEARNED!", post("screen/8/1/0", veteran).decode())  # a Chapter 2 talent

            self.assertEqual(post("screen/9/1/1", veteran), b"OK")  # play Chapter 1
            self.assertEqual((heroes_seen(veteran), heroes_seen(newcomer)), (2, 2))
            self.assertEqual(int(post("sheet/0", veteran)[2:4]), 10)  # capped at the chapter's top
            self.assertTrue(post("sheet/0?xp=1", veteran)[108:].strip().startswith(b"MAX"))
            self.assertNotIn(b"FISHING BAIT", post("screen/0/6/0", veteran))
            self.assertIn("POINTS 9", post("screen/8/0/0", veteran).decode())  # its own talents
            self.assertIn("NO XP IN CHAPTER 1", post("screen/0/0/0", veteran).decode())

    def test_trainers_reset_their_own_class(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            fighter, caster = post("players"), post("players")
            post("characters/0/0/0/0/FIGHT", fighter)
            post("characters/0/0/2/0/CAST", caster)
            db.execute("UPDATE characters SET experience = 1300")  # level 3
            for token, name in ((fighter, "FIGHT"), (caster, "CAST")):
                post(f"characters/{name}/enter", token)
                post("play/1", token)
            post("screen/8/1/0", fighter)
            self.assertEqual(db.execute("SELECT count(*) FROM character_talents").fetchone(), (1,))
            # Stand south of the Warrior Trainer (Trainers Hall, area 11).
            db.execute("UPDATE player_positions SET area_id = 11, x = 32, y = 24")
            menu = post("talk/11/4/2/0?menu=1", fighter).decode()
            self.assertTrue(menu.startswith("C"))
            self.assertIn("Reset talents", menu)
            reset = menu[81:81 + 36][12:24]  # the second choice's key
            self.assertIn("Forget every talent?", post(f"talk/11/4/2/0?q={reset}", fighter).decode())
            self.assertIn("I train only", post(f"accept/11/4/2?q={reset}", caster).decode())
            self.assertIn("reset", post(f"accept/11/4/2?q={reset}", fighter).decode())
            self.assertEqual(db.execute("SELECT count(*) FROM character_talents").fetchone(), (0,))
            self.assertIn("POINTS 2", post("screen/8/0/0", fighter).decode())

    def test_trainer_teaches_the_next_move_for_coin_and_it_takes_a_key(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            fighter = post("players")
            post("characters/0/0/0/0/FIGHT", fighter)
            db.execute("UPDATE characters SET experience = 1300, copper = 100")  # level 3
            post("characters/FIGHT/enter", fighter)
            post("play/1", fighter)
            # Power Strike, the level 1 move, sits on key 4 from the start.
            self.assertIn("4 POWER STRIKE", post("screen/0/4/0", fighter).decode())
            db.execute("UPDATE player_positions SET area_id = 11, x = 32, y = 24")
            menu = post("talk/11/4/2/0?menu=1", fighter).decode()
            learn = re.findall(r"[0-9A-F]{12}", menu)[0]  # Learn new moves
            offer = post(f"talk/11/4/2/0?q={learn}", fighter).decode()
            self.assertIn("Charge", offer)
            self.assertIn("32c", offer)
            self.assertIn("It is on key 2.", post(f"accept/11/4/2?q={learn}", fighter).decode())
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (68,))
            # Taunt is level 4: come back then.
            self.assertIn("level 4", post(f"talk/11/4/2/0?q={learn}", fighter).decode())
            self.assertIn("2 CHARGE", post("screen/0/4/1", fighter).decode())
            self.assertIn("NOW ON KEY 6", post("screen/22/1/0", fighter).decode())
            self.assertIn("6 CHARGE", post("screen/0/4/1", fighter).decode())

    def test_graveyard_angel_returns_a_spirit_to_life(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/GHOST", token)
            post("characters/GHOST/enter", token)
            post("play/1", token)
            # Only spirits see her: the living get the Graveyard without her.
            living = post("figures/6", token), post("objects/6", token)
            # A spirit (body in Forest Entrance) stands south of the angel.
            db.execute("UPDATE characters SET health = 0, corpse_area = 4, corpse_x = 40, corpse_y = 40")
            self.assertNotEqual(post("figures/6", token), living[0])
            self.assertNotEqual(post("objects/6", token), living[1])
            db.execute("UPDATE player_positions SET area_id = 6, x = 88, y = 32")
            menu = post("talk/6/11/3/0?menu=1", token).decode()
            self.assertIn("Return to life", menu)
            lost, key = re.findall(r"[0-9A-F]{12}", menu)  # I am lost, help me; Return to life
            self.assertIn("I am lost", menu)
            self.assertIn("Return to your body", post(f"talk/6/11/3/0?q={lost}", token).decode())
            self.assertIn("far", post(f"talk/6/11/3/0?q={key}", token).decode())
            self.assertIn("Rise", post(f"accept/6/11/3?q={key}", token).decode())
            self.assertEqual(db.execute("SELECT health, corpse_area FROM characters").fetchone(), (50, None))
            self.assertEqual((post("figures/6", token), post("objects/6", token)), living)
            self.assertIn("still live", post(f"accept/6/11/3?q={key}", token).decode())

    def test_bodies_show_to_everyone_and_linger_after_revival(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            fallen, watcher = post("players"), post("players")
            post("characters/0/0/0/0/FALLEN", fallen)
            post("characters/0/0/0/0/WATCHR", watcher)
            pid = db.execute("SELECT player_id FROM characters WHERE name = 'WATCHR'").fetchone()[0]
            db.execute("INSERT INTO player_positions VALUES (%s,72,8,3)", (pid,))

            def bodies():
                reply = post("play/3?fight=1&b=1", watcher).decode()
                star = reply.index("$") + 8
                return reply[star:star + 2 + 2 * int(reply[star + 1])] if reply[star] == "*" else None

            self.assertEqual(bodies(), "*0")
            self.assertNotIn("*", post("play/3?fight=1", watcher).decode()[1:])  # only with b=1
            # A spirit's body lies in Village Exterior at card (5,6).
            db.execute("UPDATE characters SET health = 0, corpse_area = 3, corpse_x = 40, corpse_y = 48"
                       " WHERE name = 'FALLEN'")
            self.assertEqual(bodies(), "*1FG")
            # Returned to life: the body stays for five minutes, then it is gone.
            db.execute("UPDATE characters SET health = 50, corpse_area = NULL, corpse_x = NULL, corpse_y = NULL"
                       " WHERE name = 'FALLEN'")
            self.assertEqual(bodies(), "*1FG")
            left = db.execute("SELECT expires_at - extract(epoch FROM now()) FROM lingering_bodies").fetchone()[0]
            self.assertAlmostEqual(left, 300, delta=5)
            db.execute("UPDATE lingering_bodies SET expires_at = 0")
            self.assertEqual(bodies(), "*0")

    def test_greeting_only_npc_talks(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/GUEST", token)
            post("characters/GUEST/enter", token)
            pid, = db.execute("SELECT player_id FROM characters WHERE name = 'GUEST'").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,104,72,19)", (pid,))  # below Brom (13,8)
            for query in ("", "?menu=1"):
                reply = post("talk/19/13/8/0" + query, token)
                self.assertEqual(reply[:21], b"A" + b"Castellan Brom".ljust(20))
                self.assertIn(b"Welcome to Castle", reply)
            self.assertEqual(post("talk/19/13/8/1", token), b"BLOCKED")
            self.assertEqual(post("accept/19/13/8", token), b"BLOCKED")

    def test_each_party_plays_its_own_haunted_cellar(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            tokens, cids = {}, {}
            for name in ("TANK", "HEAL", "SOLO"):
                token = post("players")
                post(f"characters/0/0/0/0/{name}", token)
                post(f"characters/{name}/enter", token)
                cid, pid = db.execute("SELECT character_id, player_id FROM characters WHERE name = %s",
                                      (name,)).fetchone()
                db.execute("INSERT INTO player_positions VALUES (%s,144,40,37)", (pid,))  # by the iron door
                tokens[name], cids[name] = token, cid
            party, = db.execute("INSERT INTO parties DEFAULT VALUES RETURNING party_id").fetchone()
            for position, name in enumerate(("TANK", "HEAL")):
                db.execute("INSERT INTO party_members VALUES (%s,%s,%s)", (cids[name], party, position))

            def copy(name):
                return db.execute("SELECT instance_id FROM characters WHERE name = %s", (name,)).fetchone()[0]
            for name in ("TANK", "HEAL", "SOLO"):
                self.assertEqual(post("cross/37/152/40/38", tokens[name]), b"OK")
                self.assertEqual(post("play/38", tokens[name])[1:7], b"008040")
            self.assertNotEqual(copy("TANK"), 0)
            self.assertEqual(copy("HEAL"), copy("TANK"))
            self.assertNotIn(copy("SOLO"), (0, copy("TANK")))
            # Each copy sees only its own heroes, and keeps its own ghosts.
            self.assertEqual(len(post("play/38", tokens["TANK"])), 16)
            self.assertEqual(len(post("play/38", tokens["SOLO"])), 8)
            for name in ("TANK", "SOLO"):
                post("play/38?fight=1", tokens[name])
            stores = {row[0] for row in db.execute("SELECT DISTINCT area_id FROM forest_wolves WHERE area_id % 1000 = 38")}
            self.assertEqual(stores, {38 + 100000 * copy("TANK"), 38 + 100000 * copy("SOLO")})
            # Stepping out and back keeps the copy; one left idle too long starts over.
            first = copy("TANK")
            self.assertEqual(post("cross/38/0/40/37", tokens["TANK"]), b"OK")
            self.assertEqual(post("cross/37/152/40/38", tokens["TANK"]), b"OK")
            self.assertEqual(copy("TANK"), first)
            self.assertEqual(post("cross/38/0/40/37", tokens["TANK"]), b"OK")
            db.execute("UPDATE instances SET last_seen = 0")
            self.assertEqual(post("cross/37/152/40/38", tokens["TANK"]), b"OK")
            self.assertNotIn(copy("TANK"), (0, first))
            self.assertEqual(db.execute("SELECT count(*) FROM forest_wolves WHERE area_id / 100000 = %s",
                                        (first,)).fetchone()[0], 0)

    def test_potion_vendor_sells_for_coin_once(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/BUYER", token)
            post("characters/BUYER/enter", token)
            cid, pid = db.execute("UPDATE characters SET copper = 150, health = 40, energy = 50"
                                  " RETURNING character_id, player_id").fetchone()
            db.execute("DELETE FROM character_inventory WHERE character_id = %s", (cid,))
            db.execute("INSERT INTO player_positions VALUES (%s,80,32,10)", (pid,))  # below Wren (10,3)

            def pick(packet, label):
                self.assertEqual(packet[:1], b"C")
                index = next(i for i in range(3) if label in packet[21+20*i:41+20*i])
                return packet[81+12*index:93+12*index].decode()

            talk, accept = "talk/10/10/3/0?q=", "accept/10/10/3?q="
            wares = pick(post("talk/10/10/3/0?menu=1", token), b"Browse wares")
            listing = post(talk + wares, token)
            self.assertIn(b"Buy  1s 50c", listing)
            self.assertIn(b"Energy Potion 1s", listing)
            potion = pick(listing, b"Health Potion 1s")
            self.assertEqual(post(accept + potion, token), b"BLOCKED")  # confirm first
            self.assertIn(b"Heals 25", post(talk + potion, token))
            replies = race([lambda: post(accept + potion, token)] * 2)
            self.assertEqual(replies[0], replies[1])
            self.assertIn(b"50c left", replies[0])
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (50,))
            self.assertEqual(db.execute("SELECT quantity FROM character_inventory WHERE item_id='health_potion'")
                             .fetchone(), (1,))
            energy = pick(post(talk + wares, token), b"Energy Potion")
            self.assertIn(b"Not enough coin", post(talk + energy, token))
            # The potion restores a quarter of the pool.
            handle, = db.execute("SELECT handle FROM character_inventory WHERE item_id='health_potion'").fetchone()
            self.assertIn(b"Restored 25 HP", post(f"item/use/{handle:010d}", token))
            # Spirits can't shop.
            db.execute("UPDATE characters SET corpse_area = 4, corpse_x = 8, corpse_y = 8")
            self.assertEqual(post(talk + wares, token), b"BLOCKED")

    def test_fishing_needs_reeds_training_and_a_rod_from_the_fishmonger(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/ANGLER", token)
            post("characters/ANGLER/enter", token)
            cid, pid = db.execute("UPDATE characters SET copper = 35 RETURNING character_id, player_id").fetchone()
            db.execute("DELETE FROM character_inventory WHERE character_id = %s", (cid,))
            db.execute("INSERT INTO player_positions VALUES (%s,48,48,5)", (pid,))  # shore by Reed

            def pick(packet, label):
                self.assertEqual(packet[:1], b"C")
                index = next(i for i in range(3) if label in packet[21+20*i:41+20*i])
                return packet[81+12*index:93+12*index].decode()

            def notice():
                return post("discovery/5/0?h=ANGLER", token)[13:33].rstrip()

            cast = "play/5/48/48?fight=1&order=1&h=ANGLER&d=8&s="
            serial = int(post("play/5?fight=1&order=1&h=ANGLER", token)[7:10])
            self.assertEqual(post(cast + str(serial), token)[10:11], b"0")
            self.assertEqual(notice(), b"TRAIN TO FISH")
            # Reed (5,5) teaches fishing.
            db.execute("UPDATE player_positions SET x=48,y=40 WHERE player_id=%s", (pid,))  # beside Reed
            def reed_menu():
                pages, page = b"", 0
                while True:
                    packet = post(f"talk/5/5/5/{page}?menu=1", token)
                    pages += packet
                    if packet[:1] != b"C" or packet[117:118] != b"1":
                        return pages
                    page += 1

            self.assertNotIn(b"Six Yellow Perch", reed_menu())  # quests wait for the training
            menu = post("talk/5/5/5/0?menu=1", token)
            while b"Learn fishing" not in menu:
                menu = post(f"talk/5/5/5/{int(menu[117:118]) and 1}?menu=1", token)
            train = pick(menu, b"Learn fishing")
            self.assertIn(b"for 10c. Then buy", post("talk/5/5/5/0?q=" + train, token))
            self.assertIn(b"ENTER", post("accept/5/5/5?q=" + train, token))
            self.assertIn(b"already", post("talk/5/5/5/0?q=" + train, token))
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (25,))
            self.assertIn(b"Six Yellow Perch", reed_menu())
            db.execute("UPDATE player_positions SET x=48,y=48 WHERE player_id=%s", (pid,))
            db.execute("UPDATE characters SET fish_ready = 0")
            self.assertEqual(post(cast + str(serial + 1), token)[10:11], b"0")
            self.assertEqual(notice(), b"NEED A FISHING ROD")
            # Fishmonger Tull (14,9) across the lake sells a used rod and buys fish.
            db.execute("UPDATE player_positions SET x=112,y=64 WHERE player_id=%s", (pid,))
            tull = "talk/14/9"
            menu = post("talk/5/14/9/0?menu=1", token)
            rods = post("talk/5/14/9/0?q=" + pick(menu, b"Browse wares"), token)
            rod = pick(rods, b"Used Fishing Rod 20c")
            self.assertIn(b"Buy 20c", post("talk/5/14/9/0?q=" + rod, token))
            self.assertIn(b"5c left", post("accept/5/14/9?q=" + rod, token))  # 35 - 10 - 20
            db.execute("INSERT INTO character_inventory(character_id,item_id,quantity) VALUES (%s,'lake_trout',2)", (cid,))
            fish = post("talk/5/14/9/0?q=" + pick(menu, b"Sell fish"), token)
            self.assertNotIn(b"Rod", fish)  # only fish
            trout = pick(fish, b"Lake Trout x2")
            both = pick(post("talk/5/14/9/0?q=" + trout, token), b"Sell 2  12c")
            self.assertIn(b"12c?", post("talk/5/14/9/0?q=" + both, token))
            self.assertIn(b"17c total", post("accept/5/14/9?q=" + both, token))
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (17,))
            # With the rod, a cast goes out.
            db.execute("UPDATE player_positions SET x=48,y=48 WHERE player_id=%s", (pid,))
            db.execute("UPDATE characters SET fish_ready = 0")
            post(cast + str(serial + 2), token)
            self.assertEqual(db.execute("SELECT fish_caught > 0 OR fish_ready > 0 FROM characters").fetchone(), (True,))

    def test_harvest_spots_and_wolf_bodies_need_training(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/GATHER", token)
            post("characters/GATHER/enter", token)
            pid = db.execute("SELECT player_id FROM characters WHERE name='GATHER'").fetchone()[0]
            db.execute("INSERT INTO player_positions VALUES (%s,128,16,4)", (pid,))  # on the copper node

            def spots(reply):
                reply = reply.decode()
                at = reply.find("^")
                return reply[at:at + 2 + 3 * int(reply[at + 1])] if at >= 0 else None

            poll = "play/4?fight=1&order=1&elite=1&b=1&h=GATHER"
            self.assertIsNone(spots(post(poll, token)))  # only with n=1
            first = post(poll + "&n=1", token)
            self.assertEqual(spots(first), "^2QCC" + "DJH")
            serial = int(first[7:10])
            here = f"play/4/128/16?fight=1&order=1&elite=1&b=1&n=1&h=GATHER&d=9&s={serial:03d}"
            self.assertEqual(post(here, token)[10:11], b"0")
            notice = post("discovery/4/0?h=GATHER", token)
            self.assertEqual(notice[13:33].rstrip(), b"LEARN MINING FIRST")
            # A wolf's body lies where it died for five minutes.
            db.execute("""UPDATE forest_wolves SET body_x=4, body_y=4,
                          body_until=extract(epoch FROM now()) + 299 WHERE area_id=4 AND home_x=5""")
            self.assertIn("EEW", spots(post(poll + "&n=1", token)))
            db.execute("UPDATE player_positions SET x=32,y=32 WHERE player_id=%s", (pid,))
            serial = int(post(poll + "&n=1", token)[7:10])
            post(f"play/4/32/32?fight=1&order=1&elite=1&b=1&n=1&h=GATHER&d=9&s={serial:03d}", token)
            self.assertEqual(post("discovery/4/0?h=GATHER", token)[13:33].rstrip(), b"LEARN SKINNING")
            db.execute("UPDATE forest_wolves SET body_until=0")
            self.assertNotIn("W", spots(post(poll + "&n=1", token)))
            # The hero is still within aggro range of the live wolf beside the body.
            # Hold its AI tick so each poll sees the target we set, even on slow runs.
            db.execute("""UPDATE forest_wolves SET target=NULL, next_step=extract(epoch FROM now()) + 60
                          WHERE area_id=4""")
            # k=1 adds the combat flag: "~1" while a wolf is after the hero.
            reply = post(poll + "&n=1&k=1", token).decode()
            self.assertIn("~0", reply[reply.index("^"):])
            cid = db.execute("SELECT character_id FROM characters WHERE name='GATHER'").fetchone()[0]
            db.execute("UPDATE forest_wolves SET target=%s WHERE area_id=4 AND home_x=5", (cid,))
            reply = post(poll + "&n=1&k=1", token).decode()
            self.assertIn("~1", reply[reply.index("^"):])

    def test_signposts_name_the_next_room(self):
        with server() as (post, _):
            token = post("players")
            signs = post("signs/3", token)
            self.assertEqual(signs[:2], b"N4")
            self.assertEqual(len(signs), 2 + 4 * 23)
            self.assertIn(b"188TRAINING GROUNDS    ", signs)  # (8, 9), beside the road south
            self.assertEqual(post("signs/1", token), b"N0")

    def test_stance_travels_with_the_attack(self):
        # Keypad 5 sends t=1: a holy priest's bolt with no one in line heals her.
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/1/0/HALO", token)
            pid = db.execute("UPDATE characters SET health = 50 WHERE name = 'HALO' RETURNING player_id").fetchone()[0]
            db.execute("INSERT INTO player_positions VALUES (%s,72,8,3)", (pid,))
            serial = int(post("play/3?fight=1", token)[7:10])
            reply = post(f"play/3/72/8?fight=1&d=2&s={serial}&t=1", token)
            self.assertIn(int(reply[1:4]), (53, 54))  # a heal is 3 or 4
            # Shadow (t=0) heals no one.
            reply = post(f"play/3/72/8?fight=1&d=2&s={(serial + 1) % 1000}&t=0", token)
            self.assertLessEqual(int(reply[1:4]), 61)
            # Each spell costs 10 energy; with less, nothing is cast.
            self.assertEqual(int(reply[4:7]), 90)  # the first spell (the second came too soon)
            db.execute("UPDATE characters SET energy = 5, attack_ready = 0, health = 50 WHERE name = 'HALO'")
            db.execute("UPDATE room_presence SET vitals_ms = floor(extract(epoch from now()) * 1000) WHERE player_id = %s",
                       (pid,))
            reply = post(f"play/3/72/8?fight=1&d=2&s={(serial + 2) % 1000}&t=1", token)
            self.assertEqual(int(reply[1:4]), 50)  # no heal
            self.assertEqual(post("discovery/3/0?h=HALO", token)[13:33].rstrip(), b"OUT OF ENERGY")

    def test_icon_bag_opens_uses_and_destroys_stacks(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/SATCHL", token)
            self.assertEqual(post("characters/SATCHL/enter", token), b"OK")
            cid = db.execute("SELECT character_id FROM characters WHERE name = 'SATCHL'").fetchone()[0]
            db.execute("DELETE FROM character_inventory WHERE character_id = %s", (cid,))
            for item_id, quantity in (("fish_stew", 2), ("leather_cap", 1), ("wolf_fang", 3)):
                db.execute("INSERT INTO character_inventory(character_id,item_id,quantity) VALUES (%s,%s,%s)",
                           (cid, item_id, quantity))
            db.execute("UPDATE characters SET copper = 4050 WHERE character_id = %s", (cid,))
            bag = post("screen/10/0/0", token).decode()
            self.assertTrue(bag.startswith("Wd84"))  # a top-down 4-column grid of 8 slots, ENTER opens screen 4
            self.assertIn("40S 50C", bag)  # money shows in the title, not as a slot
            self.assertIn("FISH STEW", bag)
            self.assertEqual(len(post("screen/1/4/0", token)), 128)
            self.assertEqual(len(post("screen/1/5/0", token)), 128)
            self.assertIn("LEATHER CAP", post("screen/10/0/1", token).decode())
            # Slots sort by item id: fish_stew, leather_cap, wolf_fang.
            stew = post("screen/4/0/0", token).decode()
            self.assertTrue(stew.startswith("W12;"))  # USE (screen 11) highlighted, then DESTROY
            self.assertIn(">USE", stew)
            self.assertIn(">EQUIP", post("screen/4/1/0", token).decode())
            fang = post("screen/4/2/0", token).decode()
            self.assertTrue(fang.startswith("W11<"))  # only DESTROY (screen 12)
            self.assertIn("DESTROY ALL 3", post("screen/12/2/0", token).decode())
            self.assertIn("DESTROYED", post("screen/13/2/0", token).decode())
            self.assertNotIn("WOLF FANG", post("screen/10/0/0", token).decode())
            post("screen/11/0/0", token)  # eat a stew
            self.assertEqual(db.execute("SELECT quantity FROM character_inventory WHERE character_id = %s"
                                        " AND item_id = 'fish_stew'", (cid,)).fetchone()[0], 1)

    def test_beta_key_signs_in_as_its_player(self):
        import beta
        from urllib.error import HTTPError

        def status(call):
            try:
                call()
            except HTTPError as error:
                return error.code
            return 200

        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            key = beta.issue(db, ["TESTER"])["TESTER"]
            token = post("beta-key", key.encode())
            self.assertRegex(token.decode(), "^[0-9a-f]{32}$")
            self.assertEqual(post("pin/" + key), token)  # any browser gets the same token
            post("characters/0/0/0/0/PINNED", token)
            self.assertEqual(post("characters/PINNED/enter", token), b"OK")
            self.assertEqual(status(lambda: post("pin/1234567")), 422)  # eight digits
            beta.change(db, "TESTER", regenerate=False)
            self.assertEqual(status(lambda: post("pin/" + key)), 404)
            self.assertEqual(status(lambda: post("characters/PINNED/enter", token)), 401)

    @patch.dict(os.environ, INTV_BETA_ADMIN_SHA256=sha256(b"preview-admin").hexdigest())
    def test_analytics_records_play_and_reports_to_admins(self):
        admin = {"Authorization": "Bearer preview-admin"}
        with server(json_base="/v1/admin/analytics") as (post, get), \
                psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            with self.assertRaises(HTTPError) as error:
                get()
            self.assertEqual(error.exception.code, 401)
            token = post("players")
            post("characters/0/0/1/0/TALLY", token)  # a priest (gender/race/class/specialization)
            # The web player's requests carry Origin; FujiNet's don't.
            self.assertEqual(post("characters/TALLY/enter", token, {"Origin": "https://leliaonline.com"}), b"OK")
            post("play/1", token)
            cid, pid = db.execute("SELECT character_id, player_id FROM characters WHERE name = 'TALLY'").fetchone()
            # Twenty minutes of heartbeats, then a room change, a level and a death.
            start = time.time() - 1500
            db.execute("UPDATE analytics_sessions SET started_at = to_timestamp(%s), last_seen = to_timestamp(%s)"
                       " WHERE player_id = %s", (start, start, pid))
            for beat in range(1, 61):
                db.execute("UPDATE room_presence SET last_seen = %s WHERE player_id = %s", (start + beat * 20, pid))
            db.execute("UPDATE player_positions SET area_id = 3 WHERE player_id = %s", (pid,))
            db.execute("UPDATE characters SET experience = 500 WHERE character_id = %s", (cid,))
            db.execute("UPDATE characters SET corpse_area = 3, corpse_x = 8, corpse_y = 8 WHERE character_id = %s",
                       (cid,))
            report = get("?days=7", admin)
            self.assertEqual(report["summary"]["players_total"], 1)
            self.assertEqual(report["summary"]["active_today"], 1)
            self.assertAlmostEqual(report["summary"]["play_hours"], 1 / 3, delta=0.02)
            self.assertEqual(report["clients"][0]["client"], "web")
            self.assertEqual(report["classes"][0]["class"], 1)
            self.assertEqual(report["classes"][0]["deaths"], 1)
            self.assertEqual(report["progression"][0]["level"], 2)
            steps = {row["step"]: row["players"] for row in report["funnel"]}
            self.assertEqual((steps["Made a hero"], steps["Played 10+ minutes"], steps["Reached level 2"],
                              steps["Came back another day"]), (1, 1, 1, 0))
            rooms = {row["area_id"]: row for row in report["rooms"]}
            self.assertAlmostEqual(rooms[1]["minutes"], 20, delta=1)
            self.assertEqual(rooms[3]["deaths"], 1)
            self.assertEqual(report["names"]["areas"]["3"], "Village Exterior")
            self.assertEqual(report["cohorts"][0]["players"], 1)
            # Older detail becomes daily totals.
            db.execute("UPDATE analytics_events SET at = now() - interval '200 days' WHERE kind = 'hero_created'")
            get("", admin)
            self.assertEqual(db.execute("SELECT events FROM analytics_daily WHERE kind = 'hero_created'").fetchone(),
                             (1,))
            self.assertIsNone(db.execute("SELECT 1 FROM analytics_events WHERE kind = 'hero_created'").fetchone())

    @patch.dict(os.environ, INTV_BETA_ADMIN_SHA256="")
    def test_beta_admin_disabled_by_default(self):
        with server(json_base="/v1/admin/beta-keys") as (_, get):
            with self.assertRaises(HTTPError) as error:
                get()
            self.assertEqual(error.exception.code, 503)

    @patch.dict(os.environ, INTV_BETA_ADMIN_SHA256=sha256(b"preview-admin").hexdigest())
    def test_beta_key_admin(self):
        headers = {"Authorization": "Bearer preview-admin", "Content-Type": "application/json"}
        with server(json_base="/v1/admin/beta-keys") as (post, get):
            def manage(command, auth=headers):
                return json.loads(post("admin/beta-keys", json.dumps(command).encode(), auth))

            def denied(code, call, *args):
                with self.assertRaises(HTTPError) as error:
                    call(*args)
                self.assertEqual(error.exception.code, code)

            denied(401, get)
            denied(401, manage, {"labels": ["FORBIDDEN"]}, {**headers, "Authorization": "Bearer wrong"})
            labels = [f"TESTER{i:02d}" for i in range(1, 31)]
            keys = manage({"labels": labels})["keys"]
            self.assertEqual(set(keys), set(labels))
            self.assertEqual(len(set(keys.values())), 30)
            for key in keys.values():
                self.assertRegex(key, r"^[0-9]{8}$")
            denied(409, manage, {"labels": ["ROLLBACK", "tester01"]})
            denied(409, manage, {"labels": ["BAD/NAME"]})
            denied(422, post, "beta-key", b"1234567")
            key = keys["TESTER01"].encode()
            token = post("beta-key", key)
            post("characters/0/0/0/0/DAWN", token)
            listing = get(headers=headers)
            self.assertEqual(len(listing["testers"]), 30)
            row = listing["testers"][0]
            self.assertEqual(set(row), {"label", "last_used", "heroes", "revision", "revoked_at"})
            self.assertTrue(row["last_used"])
            self.assertEqual(row["heroes"], ["DAWN"])
            change = {"label": "TESTER01", "revision": 1, "action": "regenerate"}
            fresh = manage(change)["keys"]["TESTER01"].encode()
            denied(409, manage, change)
            denied(401, post, "characters", token)
            denied(404, post, "beta-key", key)
            replacement = post("beta-key", fresh)
            self.assertIn(b"DAWN", post("characters", replacement))
            revoked = manage({**change, "action": "revoke", "revision": 2})
            self.assertTrue(revoked["testers"][0]["revoked_at"])
            self.assertEqual(revoked["keys"], {})
            denied(401, post, "characters", replacement)
            denied(404, post, "beta-key", fresh)
            restored = manage({**change, "revision": 3})["keys"]["TESTER01"].encode()
            self.assertIn(b"DAWN", post("characters", post("beta-key", restored)))
            self.assertEqual(len(post("beta-key", keys["TESTER30"].encode())), 32)

    def test_talent_points_ladder_and_bonuses(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/CRAG", token)
            self.assertEqual(post("characters/CRAG/enter", token), b"OK")
            tree = post("screen/8/0/0", token).decode()
            self.assertTrue(tree.startswith("WC?-w"))  # a three-column grid of 15 boxes, warrior art
            self.assertIn("POINTS 0", tree)  # level 1: no level-ups yet
            self.assertIn("NO POINTS", post("screen/8/1/0", token).decode())
            self.assertEqual(len(post("screen/1/2/0", token)), 128)
            self.assertEqual(len(post("screen/1/3/0", token)), 128)

            db.execute("UPDATE characters SET experience = 1300 WHERE name = 'CRAG'")  # level 3: two points
            self.assertIn("NEEDS THE ONE BELOW", post("screen/8/1/3", token).decode())  # nothing below it yet
            learned = post("screen/8/1/0", token).decode()
            self.assertIn("LEARNED!", learned)
            self.assertIn("POINTS 1", learned)
            self.assertIn("LEARNED!", post("screen/8/1/3", token).decode())
            self.assertIn("NO POINTS", post("screen/8/1/0", token).decode())
            self.assertIn("NEEDS THE ONE BELOW", post("screen/8/0/14", token).decode())  # two-digit selection
            self.assertEqual(db.execute("SELECT talent_id, rank FROM character_talents ORDER BY talent_id").fetchall(),
                             [("keen_eye", 1), ("sharp_edge", 1)])
            combat = post("screen/0/2/0", token).decode()
            self.assertIn("DAMAGE RATE       ~519", combat)  # 18 + Sharp Edge, green
            self.assertIn("CRITICAL          ~53%", combat)  # 2 + Keen Eye, green
            self.assertIn("TALENTS DMG+1 CRT+1%", combat)  # what raised them, below
            summary = post("screen/0/3/0", token).decode()
            self.assertTrue(summary.startswith("W818"))  # ENTER opens the tree
            self.assertIn("TIER 1 OF 5", summary)  # no points: the bottom row
            self.assertRegex(summary, r"DAMAGE +2")

    def test_party_invite_chat_and_leave(self):
        with server() as (post, _):
            heroes = {}
            for name in ("LEAD", "JOIN"):
                token = post("players")
                post(f"characters/0/0/0/0/{name}", token)
                self.assertEqual(post(f"characters/{name}/enter", token), b"OK")
                post("play/1", token)
                heroes[name] = token
            lead, join = heroes["LEAD"], heroes["JOIN"]

            def social(token):
                reply = post("play/1?fight=1", token)
                return reply[reply.index(b"$") + 1:reply.index(b"$") + 8].decode()

            self.assertEqual(social(lead), "-------")
            self.assertIn("NOT IN A PARTY", post("screen/6/0/0", lead).decode())  # YOUR PARTY tab
            screen = post("screen/6/1/0", lead).decode()  # INVITE tab: the other heroes here
            self.assertTrue(screen.startswith("W217-"), screen)
            self.assertIn(">JOIN", screen)
            self.assertIn("INVITE SENT", post("screen/7/0/0", lead).decode())
            inviter = social(join)[6]
            self.assertNotEqual(inviter, "-")
            self.assertEqual(post("party/1", join), b"OK")
            block = social(join)
            self.assertEqual(block[0], inviter)  # the inviter leads at position 0
            self.assertNotEqual(block[1], "-")
            self.assertEqual(block[2] + block[6], "--")
            self.assertEqual(social(lead)[:3], block[:3])  # everyone sees the same colors
            joined = post("screen/6/0/0", join).decode()
            self.assertIn("LEAVE PARTY", joined)
            self.assertNotIn("REMOVE", joined)  # only the leader removes
            self.assertIn("REMOVE JOIN", post("screen/6/0/0", lead).decode())
            self.assertNotIn("JOIN", post("screen/6/1/0", lead).decode())  # members aren't offered
            # p=1 ends the combat flag with the other members' vitals, wherever they are.
            vitals = post("play/1?fight=1&b=1&n=1&k=1&p=1", lead).decode()
            self.assertIn("%11JO99", vitals)
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                db.execute("UPDATE characters SET health = 35, energy = 0 WHERE name = 'JOIN'")
            self.assertIn("%11JO40", post("play/1?fight=1&b=1&n=1&k=1&p=1", lead).decode())
            self.assertNotIn("%", post("play/1?fight=1&b=1&n=1&k=1", lead).decode())
            # l=1 adds the light radii: the caller's, then each listed member's.
            self.assertIn("%11JO40*11", post("play/1?fight=1&b=1&n=1&k=1&p=1&l=1", lead).decode())
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                cid = db.execute("SELECT character_id FROM characters WHERE name = 'JOIN'").fetchone()[0]
                world = initialize_world()
                grant_item(db, world, cid, "lantern", 1)
                grant_item(db, world, cid, "starter_torch", 1)  # no better: ignored
                self.assertEqual(tools.light_radius(db, world, cid), 2)
                self.assertFalse(db.execute("SELECT 1 FROM character_inventory WHERE character_id = %s "
                                            "AND item_id IN ('lantern', 'starter_torch')", (cid,)).fetchone())
            self.assertIn("%11JO40*12", post("play/1?fight=1&b=1&n=1&k=1&p=1&l=1", lead).decode())
            self.assertIn("$11JO 35  0*12", post("play/1?fight=1&b=1&n=1&k=1&p=1&f=1&l=1&m=9", lead).decode())
            self.assertIn("$11JO 35  0", post("play/1?fight=1&b=1&n=1&k=1&p=2", lead).decode())
            self.assertIn("#11JOIN   35  0*12", post("play/1?fight=1&b=1&n=1&k=1&p=1&f=1&w=1&l=1", lead).decode())
            party = post("screen/6/0/0", lead).decode()
            self.assertIn("YOU 150MS SRV ", party)
            self.assertIn("LIGHTS 2 SPACES", post("screen/0/7/0", join).decode())
            self.assertIn("LIGHTS 1 SPACE", post("screen/0/7/0", lead).decode())

            self.assertEqual(post("say/5", lead), b"OK")
            self.assertEqual(social(join)[3:6], inviter + "51")
            self.assertEqual(post("say/5", lead), b"OK")
            self.assertEqual(social(join)[3:6], inviter + "52")
            with self.assertRaises(HTTPError):
                post("say/7", lead)

            self.assertIn("REMOVED", post("screen/14/0/0", lead).decode())  # the leader removes JOIN
            self.assertEqual(social(lead)[:3], "---")  # a party of one is no party
            self.assertEqual(post("party/2", join), b"OK")

    def test_drawbridge_uses_realm_clock_and_returns_stranded_heroes(self):
        def cards(packet):
            return [code for pair in packet[2:] for code in divmod(pair - 33, 9)]

        with patch.dict(os.environ, INTV_NIGHT_SECONDS="0"), server() as (post, dashboard):
            hero = post("players")
            post("characters/0/0/0/0/BRIDGE", hero)
            self.assertEqual(cards(post("map", hero))[168:172], [4, 1, 1, 4])
            self.assertEqual(cards(post("objects/1", hero))[168:172], [8, 8, 8, 8])
            self.assertEqual(dashboard()["map"][8][8:12], "~::~")
            post("play/1", hero)
            self.assertEqual(post("play/1/72/56", hero)[1:7], b"072056")
            self.assertEqual(post("play/1/64/64", hero)[1:7], b"072056")
            self.assertEqual(post("play/1/72/72", hero)[1:7], b"072072")
            self.assertEqual(post("play/1/80/72", hero)[1:7], b"080072")
        with patch.dict(os.environ, INTV_DAY_SECONDS="0"), server() as (post, dashboard):
            self.assertEqual(cards(post("map", hero))[169:171], [4, 4])
            self.assertEqual(cards(post("map", hero))[189:191], [2, 2])
            self.assertEqual(cards(post("objects/1", hero))[169:171], [8, 8])
            self.assertEqual(cards(post("objects/1", hero))[189:191], [8, 8])
            self.assertEqual(dashboard()["map"][8][8:12], "~~~~")
            query = "?fight=1&order=1&h=BRIDGE"
            self.assertEqual(post("play/1" + query, hero), b"RELOAD")
            self.assertEqual(post("play/1", hero)[1:7], b"080056")
            self.assertEqual(post("play/1/80/64" + query + "&s=1&d=0", hero), b"RELOAD")
            self.assertEqual(post("room/80/60", hero)[1:7], b"080056")
            self.assertEqual(post("play/1/80/72", hero)[1:7], b"080056")
        with patch.dict(os.environ, INTV_NIGHT_SECONDS="0"), server() as (post, _):
            self.assertEqual(post("play/1/80/72", hero)[1:7], b"080072")

    def test_training_dummy_and_personal_gate(self):
        def states(post, token, name):
            packet = post(f"discovery/1/0?h={name}", token)
            # Two gate leaves, dummy at (7,2), and the trainer at (10,5).
            return tuple(((packet[33 + i // 3] - 33) >> (2 * (i % 3))) & 3 for i in (9, 10, 47, 110))

        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            hero, peer = post("players"), post("players")
            for token, name, hero_class in ((hero, "CADET", 0), (peer, "SQUIRE", 2)):
                post(f"characters/0/0/{hero_class}/0/{name}", token)
                post("play/1", token)
                self.assertEqual(states(post, token, name), (0, 0, 0, 1))
                finish(db, name, "training_basics", "pack_and_gear")
            greeted(db)

            def check_gate(token, allowed):
                for x in (72, 80):
                    self.assertEqual(post(f"play/1/{x}/8", token)[1:7], f"{x:03}008".encode())
                    preview = post(f"gate/1/{x}/0", token)
                    self.assertEqual(preview[:2] if allowed else preview, b"03" if allowed else b"BLOCKED")
                    if not allowed:
                        self.assertEqual(post(f"cross/1/{x}/0/3", token), b"BLOCKED")

            check_gate(hero, False)
            post("play/1/72/32", hero)
            post("play/1/72/40", hero)
            key = choice_key("meet_the_elder")
            self.assertEqual(post("talk/1/10/5/0?q=" + key, hero), b"BLOCKED")
            for token in (hero, peer):
                post("play/1/72/32", token)
                post("play/1/72/40", token)
                self.assertTrue(post("talk/1/10/5/0", token).startswith(b"MDrillmaster Vale"))
                post("accept/1/10/5", token)
                self.assertIn(b"The Gate Trial 0/2", post("journal/0", token))
                active = post("talk/1/10/5/0", token)
                # Each class reads its own how-to (the peer is a mage).
                if token == hero:
                    self.assertIn(b"Stand next to a", active)
                    self.assertIn(b"hold the top fire", active)
                else:
                    self.assertIn(b"Be within range of", active)
                    self.assertIn(b"hold the fire button", active)
            check_gate(hero, False)

            post("play/1/64/16", hero)  # Immediately east of the dummy.
            def strike(serial, direction):
                return post(f"play/1/64/16?fight=1&order=1&h=CADET&s={serial}&d={direction}", hero)
            self.assertEqual(strike(1, 1)[10:11], b"1")  # Swing north into empty ground.
            for serial in (2, 3, 4):
                db.execute("UPDATE characters SET attack_ready=0 WHERE name='CADET'")
                reply = strike(serial, 3)
                self.assertEqual(reply[10:11], b"6")
                self.assertEqual(strike(serial, 3), reply)  # Lost reply replays only the effect.
                if serial < 4:
                    self.assertEqual(states(post, hero, "CADET"), (0, 0, 0, 2))
            self.assertIn(b"The Gate Trial 1/2", post("journal/0", hero))
            db.execute("UPDATE characters SET attack_ready=0 WHERE name='CADET'")
            post("play/1/64/16?fight=1&order=1&h=CADET&s=5&d=1&t=1", hero)  # Any attack in the second stance.
            self.assertEqual(post("discovery/1/0?h=CADET", hero)[13:33].strip(), b"DONE! TALK TO VALE")
            greeted(db)
            journal = post("journal/0", hero)
            self.assertIn(b"The Gate Trial 2/2", journal)
            entry = journal[2:12].decode()
            detail = b"".join(post(f"quest/{entry}/{page}", hero) for page in range(4))
            self.assertIn(b"Ready to turn in", detail)
            self.assertIn(b"Drillmaster Vale", detail)
            self.assertIn(b"50c / 20 XP", detail)
            self.assertEqual(states(post, hero, "CADET"), (0, 0, 1, 3))
            check_gate(hero, False)
            self.assertEqual(post("talk/1/10/5/0", hero), b"BLOCKED")  # Too far from Vale.
            balance = "SELECT copper,experience FROM characters WHERE name='CADET'"
            self.assertEqual(db.execute(balance).fetchone(), (0, 0))
            post("play/1/72/32", hero)
            post("play/1/72/40", hero)
            self.assertIn(b"Well struck", post("talk/1/10/5/0?menu=1", hero))
            replies = race([lambda: post("talk/1/10/5/1", hero)] * 2)
            self.assertEqual(sum(b"50c / 20 XP" in reply for reply in replies), 1)
            self.assertEqual(db.execute(balance).fetchone(), (50, 20))
            self.assertEqual(post("journal/0", hero), b"L0")
            self.assertEqual(states(post, hero, "CADET"), (1, 1, 1, 1))
            self.assertEqual(post("discovery/1/0?h=CADET", hero)[13:33].strip(), b"QUEST: VALE")
            self.assertEqual(states(post, peer, "SQUIRE"), (0, 0, 1, 2))
            self.assertIn(b"Skip training", post("talk/1/10/5/0?menu=1", hero))
            post("talk/1/10/5/0", hero)
            self.assertIn(b"Go north", post("accept/1/10/5", hero))
            self.assertIn(b"Meet the Elder", post("journal/0", hero))
            check_gate(peer, False)
            post("characters/0/0/0/0/ROOKIE", hero)
            post("characters/ROOKIE/enter", hero)
            post("play/1", hero)
            self.assertEqual(states(post, hero, "ROOKIE"), (0, 0, 1, 1))
            check_gate(hero, False)
            post("characters/CADET/enter", hero)
            db.execute("UPDATE training_dummies SET respawn_at=0")

        with server() as (post, _):
            self.assertEqual(states(post, hero, "CADET"), (1, 1, 0, 2))
            check_gate(hero, True)
            self.assertEqual(post("cross/1/80/0/3?h=CADET", hero), b"OK")
            self.assertEqual(post("cross/1/80/0/3?h=CADET", hero), b"OK")
            self.assertEqual(post("play/3", hero)[1:7], b"072072")
            self.assertEqual(post("cross/3/72/80/1", hero), b"OK")
            self.assertEqual(states(post, hero, "CADET"), (1, 1, 0, 2))

        # The Elder's selected conversation should credit and pay exactly once.
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            db.execute("""UPDATE player_positions SET x=72,y=32,area_id=3 WHERE player_id =
                          (SELECT player_id FROM characters WHERE name='CADET')""")
            self.assertIn(b"Meet the Elder", post("talk/3/8/4/0?menu=1", hero))
            replies = race([lambda: post("talk/3/8/4/0?q=" + key, hero)] * 2)
            self.assertEqual(sum(b"25c / 10 XP" in reply for reply in replies), 1)
            self.assertEqual(post("journal/0", hero), b"L0")
            self.assertEqual(db.execute(balance).fetchone(), (75, 30))
            self.assertEqual(db.execute("""SELECT completed,objective_counts FROM character_quests
                                           WHERE quest_id='meet_the_elder'""").fetchone(),
                             (True, {"speak_to/village_elder": 1}))
            self.assertIn(b"Every hero needs a", post("talk/3/8/4/0", hero))

    def test_previous_gate_trial_kill_is_ready_for_vales_reward(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/VETRAN", token)
            post("play/1", token)
            post("play/1/72/40", token)
            db.execute("""INSERT INTO character_quests(character_id,quest_id,completed,objective_counts)
                          SELECT character_id,'gate_trial',true,
                                 '{"break_dummy/training_grounds":1,"practice/second_stance":1}'
                          FROM characters WHERE name='VETRAN'""")
            db.execute("DELETE FROM schema_migrations WHERE version='023_gate_trial_turn_in.sql'")
            migrate()
            self.assertIn(b"The Gate Trial 2/2", post("journal/0", token))
            post("play/1/72/8", token)
            self.assertEqual(post("cross/1/72/0/3", token), b"BLOCKED")
            post("play/1/72/40", token)
            self.assertIn(b"Well struck", post("talk/1/10/5/0", token))
            self.assertIn(b"50c / 20 XP", post("talk/1/10/5/1", token))
            migrate()
            self.assertEqual(post("journal/0", token), b"L0")
            self.assertNotIn(b"50c / 20 XP", post("talk/1/10/5/0", token))
            self.assertEqual(db.execute("SELECT copper,experience FROM characters WHERE name='VETRAN'").fetchone(),
                             (50, 20))

    def test_ordered_walks_and_retries(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/WALKER", token)
            db.execute("UPDATE characters SET attack_serial=999 WHERE name='WALKER'")
            db.execute("""INSERT INTO character_quests(character_id,quest_id,completed)
                          SELECT character_id,'gate_trial',true FROM characters WHERE name='WALKER'""")

            def play(path="", serial=None, direction=0):
                query = "?fight=1&order=1&h=WALKER"
                if serial is not None:
                    query += f"&s={serial}&d={direction}"
                return post("play/1" + path + query, token)

            initial = play()
            self.assertEqual((initial[:1], initial[7:11]), (b"%", b"9990"))
            # The first reply is lost. Two retries race, and the command wraps exactly once.
            walk = lambda: play("/80/32", 999)
            accepted = walk()
            self.assertEqual(accepted[7:11], b"0000")
            self.assertEqual(race([walk, walk]), [accepted, accepted])
            self.assertEqual(play("/80/32", 999, 4), b"RELOAD")  # Different action, same serial.
            self.assertEqual(play("/88/32", 999), b"RELOAD")     # Different card, same serial.

            attack = play("/72/32", 0, 4)
            self.assertEqual(attack[7:11], b"0011")
            self.assertEqual(play("/72/32", 0, 4), attack)
            self.assertEqual(walk(), b"RELOAD")  # Late write after returning to the starting card.
            self.assertEqual(play("/40/32", 2), b"RELOAD")  # Future serial.
            self.assertEqual(play("/32/32", 1, 4), b"RELOAD")  # Five cards, including an action.
            self.assertEqual(play("/64/64", 1), b"RELOAD")  # Water.
            self.assertEqual(play()[7:11], b"0010")
            self.assertEqual(post("play/1", token)[1:7], b"072032")

            self.assertEqual(play("/72/8", 1)[7:11], b"0020")
            self.assertEqual(post("cross/1/72/0/3", token), b"OK")
            self.assertEqual(play("/72/8", 1), b"RELOAD")
            self.assertEqual(post("play/3", token)[1:7], b"072072")

            # A second client on the same profile selects a different hero.
            post("characters/0/0/0/0/RUNNER", token)
            self.assertEqual(post("characters/RUNNER/enter", token), b"OK")
            self.assertEqual(play(), b"RESELECT")
            self.assertEqual(play("/80/32", 1), b"RESELECT")  # Same serial as the new hero.
            self.assertEqual(post("play/1?fight=1&order=1&h=RUNNER", token)[7:11], b"0010")
            post("play/1/72/8", token)
            self.assertEqual(post("cross/1/72/0/3?h=WALKER", token), b"BLOCKED")
            self.assertEqual(post("play/1", token)[1:7], b"072008")

    def fishing_world(self, chance):
        temp = self.enterContext(TemporaryDirectory())
        custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(temp) / "world")
        lake = custom / "maps/grobers_lake.yaml"
        data = yaml.safe_load(lake.read_text())
        data["fishing_chance_percent"] = chance
        lake.write_text(yaml.safe_dump(data))
        return custom

    def test_target_water_selects_bonus_without_a_visible_marker(self):
        custom = self.fishing_world(0)
        lake = custom / "maps/grobers_lake.yaml"
        data = yaml.safe_load(lake.read_text())
        data["fishing_spots"] = [{"at": {"x": 6, "y": 5}, "bonus_percent": 100}]
        lake.write_text(yaml.safe_dump(data))
        with server(custom) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/REEL", token)
            db.execute("INSERT INTO player_positions SELECT player_id,48,48,5 FROM characters")
            fishers(db)  # trained, with a rod
            markers = post("discovery/5/0?h=REEL", token)
            for cell in (106, 127):
                self.assertEqual(((markers[33 + cell // 3] - 33) >> (2 * (cell % 3))) & 3, 0)
            # From the very same bank, east is ordinary water and north is a bonus spot.
            cast = "play/5/48/48?fight=1&order=1&h=REEL"
            self.assertEqual(post(cast + "&d=8&s=1", token)[10:11], b"0")
            db.execute("UPDATE characters SET fish_ready=0")
            north = cast + "&d=5&s=2"
            self.assertEqual(post(north, token)[10:11], b"5")
            self.assertEqual(post(north, token)[10:11], b"5")
            self.assertEqual(db.execute("SELECT fish_caught FROM characters").fetchone(), (1,))

    def test_no_bite_consumes_valid_cast_and_preserves_last_catch(self):
        with server(self.fishing_world(0)) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/EMPTY", token)
            cid, pid = db.execute("""UPDATE characters SET last_fish_id='lake_trout',fish_caught=1,
                                  last_fishing_gain=true,fishing_level=2 RETURNING character_id,player_id""").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,48,48,5)", (pid,))
            fishers(db)  # trained, with a rod
            db.execute("INSERT INTO character_quests(character_id,quest_id) VALUES (%s,'six_yellow_perch')", (cid,))
            skill = post("professions", token)
            cast = "play/5/48/48?fight=1&order=1&h=EMPTY&d=8&s=1"
            replies = race([lambda: post(cast, token)] * 2)
            for reply in replies:
                self.assertEqual(reply[7:11], b"0020")
            self.assertEqual(post("professions", token), skill)
            self.assertEqual(post("inventory/0", token)[12:].rstrip(), b"Used Fishing Rod x1")  # no fish
            self.assertIn(b"0/6", post("journal/0", token))
            self.assertEqual(db.execute("SELECT fish_caught,fish_ready>0 FROM characters").fetchone(), (1, True))

    def test_reed_shop_cooking_and_meal(self):
        with server(self.fishing_world(100)) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/COOK", token)
            cid, pid = db.execute("SELECT character_id,player_id FROM characters").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,40,48,5)", (pid,))
            fishers(db)  # trained, with a rod
            talk, accept = "talk/5/5/5/0?q=", "accept/5/5/5?q="

            def pick(packet, label):
                self.assertEqual((packet[:1], len(packet)), (b"C", 121))
                index = next(i for i in range(3) if label in packet[21+20*i:41+20*i])
                return packet[81+12*index:93+12*index].decode()

            menu = post("talk/5/5/5/0?menu=1", token)
            shop = pick(menu, b"Tackle shop")
            cook = pick(menu, b"Cook fish")
            bait = pick(post(talk + shop, token), b"Bait x5")
            self.assertEqual(post(accept + bait, token), b"BLOCKED")
            self.assertIn(b"Need more coin", post(talk + bait, token))
            db.execute("UPDATE characters SET copper=263")
            bait = pick(post(talk + shop, token), b"Bait x5")
            self.assertIn(b"Buy 10c", post(talk + bait, token))
            post("play/5/48/48", token)
            self.assertEqual(post(accept + bait, token), b"BLOCKED")
            post("play/5/40/48", token)
            replies = race([lambda: post(accept + bait, token)] * 2)
            self.assertEqual(replies[0], replies[1])
            self.assertIn(b"2s 53c left", replies[0])
            pole = pick(post(talk + shop, token), b"Fine Pole")
            self.assertEqual(post(accept + bait, token), b"BLOCKED")
            self.assertIn(b"Buy 2s50c", post(talk + pole, token))
            self.assertIn(b"Pole equipped", post(accept + pole, token))
            owned = pick(post(talk + shop, token), b"Fine Pole")
            self.assertIn(b"Already equipped", post(talk + owned, token))
            self.assertEqual(db.execute("SELECT copper FROM characters").fetchone(), (3,))
            post("play/5/48/48", token)
            cast = "play/5/48/48?fight=1&order=1&h=COOK"
            post(cast + "&d=7&s=1", token)  # Facing land.
            for reply in race([lambda: post(cast + "&d=8&s=2", token)] * 2):
                self.assertEqual(reply[7:11], b"0035")
            db.execute("UPDATE characters SET fish_ready=extract(epoch FROM now())+60")
            post(cast + "&d=8&s=3", token)
            bag = post("inventory/0", token)
            self.assertIn(b"Fishing Bait x4", bag)
            self.assertIn(b"Fine Pole x1", bag)
            post("play/5/40/48", token)
            world = initialize_world()
            grant_item(db, world, cid, "lake_fish", 1)
            stew = pick(post(talk + cook, token), b"Lake Fish")
            self.assertIn(b"Cook one", post(talk + stew, token))
            raw, = db.execute("SELECT handle FROM character_inventory WHERE item_id='lake_fish'").fetchone()
            self.assertIn(b"Discarded one", post(f"item/discard/{raw}", token))
            self.assertEqual(post(accept + stew, token), b"BLOCKED")
            self.assertIsNone(db.execute("SELECT 1 FROM character_inventory WHERE item_id='fish_stew'").fetchone())
            last_page = post("talk/5/5/5/2?q=" + cook, token)
            unavailable = pick(last_page, b"Lake Fish x0")
            self.assertIn(b"Need Lake Fish", post(talk + unavailable, token))
            grant_item(db, world, cid, "gilded_sturgeon", 1)
            recipes = post(talk + cook, token)
            self.assertEqual(recipes[117:118], b"1")
            recipe = pick(recipes, b"Gilded Sturgeon")
            self.assertIn(b"Cook one", post(talk + recipe, token))
            replies = race([lambda: post(accept + recipe, token)] * 2)
            self.assertEqual(replies[0], replies[1])
            self.assertIn(b"Gilded Feast", replies[0])
            db.execute("UPDATE characters SET health=5")
            handle, count = db.execute("SELECT handle,quantity FROM character_inventory WHERE item_id='gilded_feast'").fetchone()
            self.assertEqual(count, 1)
            use = f"item/use/{handle}"
            self.assertIn(b"+75 HP +25 Will", post(use, token))
            self.assertIn(b"Stack changed", post(use, token))
            self.assertEqual(db.execute("SELECT health,will FROM characters").fetchone(), (80, 10))
            self.assertEqual(int(post("sheet/0", token)[72:84]), 35)
            grant_item(db, world, cid, "minnow_crisps", 1)
            crisps, = db.execute("SELECT handle FROM character_inventory WHERE item_id='minnow_crisps'").fetchone()
            self.assertIn(b"Restored 6 HP", post(f"item/use/{crisps}", token))
            self.assertEqual(int(post("sheet/0", token)[72:84]), 35)
            db.execute("UPDATE characters SET meal_until_ms=0")
            self.assertEqual(int(post("sheet/0", token)[72:84]), 10)

    def test_shoreline_casts_use_fishable_water_and_credit_once(self):
        custom = self.fishing_world(100)
        court = custom / "maps/finkeep_courtyard.yaml"
        court.write_text(court.read_text() + "\nfishing_chance_percent: 100\n")
        with server(custom) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            self.assertEqual(post("professions", token), b"NOCHR")
            post("characters/0/0/0/0/ANGLER", token)
            new_skill = b"P0" + b"Fishing Lv1".ljust(20) + b"0".ljust(20) + b" " * 20
            self.assertEqual(post("professions", token), new_skill)
            pid, = db.execute("SELECT player_id FROM characters WHERE name='ANGLER'").fetchone()
            db.execute("INSERT INTO player_positions(player_id,x,y,area_id) VALUES (%s,48,48,5)", (pid,))
            fishers(db)  # trained, with a rod
            objects = post("objects/5", token)
            cards = [code for pair in objects[2:] for code in divmod(pair - 33, 9)]
            self.assertEqual(cards[126:128], [0, 8])  # Shore and the water to its east.
            objects = post("objects/2", token)
            cards = [code for pair in objects[2:] for code in divmod(pair - 33, 9)]
            self.assertEqual(cards[129:131], [8, 8])  # Both tiles in the fountain pool.

            cast = "play/5/48/48?fight=1&audio=1"
            self.assertEqual(post(cast + "&d=7&s=1", token)[10:11], b"0")  # Facing land.
            self.assertEqual(post("professions", token), new_skill)
            east = cast + "&d=8&s=2"
            for reply in race([lambda: post(east, token)] * 2):
                self.assertEqual(reply[7:11], b"0035")
            self.assertEqual(post(cast + "&d=4&s=2", token)[10:11], b"0")  # Retry as an attack.
            self.assertEqual(db.execute("SELECT fish_caught,attack_ready FROM characters WHERE player_id=%s",
                                        (pid,)).fetchone(), (1, 0))
            skill = post("professions", token)
            world = initialize_world()
            item_id, = db.execute("SELECT last_fish_id FROM characters WHERE player_id=%s", (pid,)).fetchone()
            entries = world.loot_tables[world.maps["grobers_lake"].fishing_loot_table_id].entries
            self.assertIn(item_id, {e.item_id for e in entries})
            fish = world.items[item_id]
            level = 1 + int(skill[1:2])
            self.assertEqual(skill[2:22].rstrip(), f"Fishing Lv{level}".encode())
            self.assertEqual(skill[22:42].rstrip(), f"{fish.rarity_code}{fish.name}".encode())
            self.assertEqual(skill[42:].rstrip(), fish.rarity.encode())
        with server(custom) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            self.assertEqual(post(east, token)[7:11], b"0035")  # Reconnect after a lost catch reply.
            self.assertEqual(post("professions", token), skill)
            # The bag sorts by item ID: the rod, then the catch.
            self.assertEqual(post("inventory/0", token)[42:].rstrip(), f"{fish.name} x1".encode())
            bag = post("inventory/0?rarity=1", token)
            self.assertEqual((bag[:2], bag[42:].rstrip()), (b"I0", f"{fish.rarity_code}{fish.name} x1".encode()))
            db.execute("UPDATE characters SET fish_ready=extract(epoch from now())+60 WHERE player_id=%s", (pid,))
            self.assertEqual(post(cast + "&d=8&s=3", token)[7:11], b"0040")
            self.assertEqual(post("professions", token), skill)
            db.execute("UPDATE characters SET fish_ready=0 WHERE player_id=%s", (pid,))
            self.assertEqual(post(cast + "&d=8&s=4", token)[7:11], b"0055")
            second = post("professions", token)
            self.assertEqual(second[2:22].rstrip(), f"Fishing Lv{level + int(second[1:2])}".encode())
            db.execute("UPDATE player_positions SET area_id=2,x=64,y=48 WHERE player_id=%s", (pid,))
            db.execute("UPDATE characters SET fish_ready=0 WHERE player_id=%s", (pid,))
            courtyard = "play/2/64/48?fight=1&d=8&s=5"
            self.assertEqual(post(courtyard, token)[10:11], b"5")
            self.assertEqual(post(courtyard, token)[10:11], b"5")  # No duplicate fish on retry.
            self.assertEqual(db.execute("SELECT fish_caught FROM characters WHERE player_id=%s", (pid,)).fetchone(),
                             (3,))
            self.assertEqual(db.execute("""
                SELECT sum(quantity) FROM character_inventory JOIN characters USING (character_id)
                WHERE player_id=%s AND item_id <> 'fishing_rod'""", (pid,)).fetchone(), (3,))

    def test_public_armory_lists_saved_slots_with_separate_inventories(self):
        with server(json_base="/v1/armory") as (post, armory):
            self.assertEqual(armory(), {"characters": [], "next_after": None})
            owner = post("players")
            post("characters/0/0/0/0/ASTER", owner)
            post("characters/1/2/2/2/ASH", owner)
            self.assertIsNone(armory("/ash")["color_slot"])
            post("characters/ASTER/enter", owner)
            post("room", owner)
            with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
                db.execute("""
                    INSERT INTO character_inventory (character_id, item_id, quantity)
                    SELECT character_id, 'moonfin_char', 3 FROM characters WHERE name = 'ASH'
                """)
            self.assertEqual([r["name"] for r in armory("?search=aS")["characters"]], ["ASH", "ASTER"])
            self.assertEqual(armory("/ash")["inventory"], [{"name": "Moonfin Char", "quantity": 3, "rarity": "epic"}])
            self.assertEqual(armory("/aster")["inventory"], [])
            self.assertIsInstance(armory("/aster")["color_slot"], int)
            for i in range(11):
                post(f"characters/0/1/1/0/P{i:02}", post("players"))
            first = armory("?search=p")
            last = armory("?search=p&after=" + first["next_after"])
            self.assertEqual(len(first["characters"]), 10)
            self.assertEqual(last, {"characters": [{"name": "P10", "hero_class": "Priest", "level": 1}],
                                    "next_after": None})

    def test_experience_thresholds_and_character_views(self):
        with server() as (post, dashboard), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            self.assertEqual(post("sheet/0?xp=1", token), b"NOCHR")
            post("characters/0/0/1/0/DUSK", token)
            for total, level, bar in [(0, 1, b"XP 0 / 400"), (399, 1, b"XP 399 / 400"),
                                      (400, 2, b"XP 0 / 900"), (475, 2, b"XP 75 / 900"),
                                      (1300, 3, b"XP 0 / 1400"), (4084699, 59, b"XP 209799 / 209800"),
                                      (4084700, 60, b"MAX LEVEL"), (5000000, 60, b"MAX LEVEL")]:
                if total:
                    db.execute("UPDATE characters SET experience=%s WHERE name='DUSK'", (total,))
                self.assertEqual(int(post("characters", token)[9:11]), level)
                for page in (0, 1):
                    sheet = post(f"sheet/{page}?xp=1", token)
                    self.assertEqual(len(sheet), 128)
                    self.assertEqual(sheet[:108], post(f"sheet/{page}", token))
                    self.assertEqual(int(sheet[2:4]), level)
                    self.assertEqual(sheet[108:].strip(), bar)
            rows = dashboard("/database/characters")["rows"]
            hero = next(row for row in rows if row["name"] == "DUSK")
            self.assertEqual((hero["level"], hero["experience"], hero["experience_needed"]), (60, 5000000, 0))

    def test_quest_markers_track_each_heroes_dialogue_without_selecting_it(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            owner, other = post("players"), post("players")
            for token, name in ((owner, "HUNTER"), (other, "FRIEND")):
                post("characters/0/0/0/0/" + name, token)
                db.execute("""INSERT INTO player_positions(player_id,x,y,area_id)
                              SELECT player_id,72,32,3 FROM characters WHERE name=%s""", (name,))
            cid, = db.execute("SELECT character_id FROM characters WHERE name='HUNTER'").fetchone()

            def marker(token, name, col):
                packet = post("discovery/3/0000000000?h=" + name, token)
                self.assertEqual((len(packet), packet[:3]), (107, b"Q03"))
                cell = 4 * 20 + col
                return ((packet[33 + cell // 3] - 33) >> (2 * (cell % 3))) & 3

            self.assertEqual(marker(owner, "HUNTER", 10), 1)
            self.assertEqual(post("accept/3/10/4", owner), b"BLOCKED")
            post("talk/3/10/4/0", owner)
            post("accept/3/10/4", owner)
            self.assertEqual(marker(owner, "HUNTER", 10), 2)
            self.assertEqual(marker(owner, "HUNTER", 8), 1)
            self.assertEqual(marker(other, "FRIEND", 10), 1)
            db.execute("""UPDATE character_quests SET objective_counts='{"defeat/forest_wolf/wolf_forest": 8}'
                          WHERE character_id=%s""", (cid,))
            self.assertEqual(marker(owner, "HUNTER", 10), 3)
            self.assertEqual(db.execute("SELECT copper FROM characters WHERE character_id=%s", (cid,)).fetchone(), (0,))
            post("talk/3/10/4/0", owner)
            post("talk/3/10/4/1", owner)
            self.assertEqual(marker(owner, "HUNTER", 10), 0)
            db.execute("UPDATE characters SET experience=1300 WHERE character_id=%s", (cid,))
            self.assertEqual(marker(owner, "HUNTER", 10), 1)
            post("talk/3/10/4/0", owner)
            post("accept/3/10/4", owner)
            entry = post("journal/0", owner)[2:12].decode()
            post("abandon/" + entry, owner)
            self.assertEqual(marker(owner, "HUNTER", 10), 1)

    def test_level_crossing_notice_survives_restart_until_its_hero_acknowledges(self):
        with psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            with server() as (post, _):
                owner = post("players")
                post("characters/0/0/0/0/MINER", owner)
                post("characters/0/0/0/0/SCOUT", owner)
                route = "discovery/1/0?h=MINER"
                greeting = post(route, owner)
                self.assertEqual(greeting[13:33].strip(), b"TALK TO VALE: SEE !")
                post(f"discovery/1/{int(greeting[3:13])}?h=MINER", owner)
                greeted(db)
                self.assertEqual(post(route, owner)[3:33], b"0000000000" + b" " * 20)
                db.execute("UPDATE characters SET experience=1299 WHERE name='MINER'")
                self.assertEqual(post(route, owner)[3:13], b"0000000000")
                db.execute("UPDATE characters SET experience=1300 WHERE name='MINER'")
                replies = race([lambda: post(route, owner)] * 2)
                self.assertEqual(replies[0], replies[1])
                notice_id = int(replies[0][3:13])
                self.assertGreater(notice_id, 0)
                self.assertEqual(replies[0][13:33].strip(), b"QUEST: BASH")
                self.assertEqual(post("discovery/3/0?h=MINER", owner), b"RELOAD")
                post("characters/SCOUT/enter", owner)
                self.assertEqual(post(route, owner), b"RESELECT")
                self.assertEqual(post(f"discovery/1/{notice_id}?h=SCOUT", owner)[3:13], b"0000000000")
                post("characters/MINER/enter", owner)
            with server() as (post, _):
                self.assertEqual(post(route, owner), replies[0])
                ack = f"discovery/1/{notice_id}?h=MINER"
                self.assertEqual(post(ack, owner)[3:13], b"0000000000")
                self.assertEqual(post(ack, owner), post(route, owner))
                db.execute("UPDATE characters SET experience=0 WHERE name='MINER'")
                post(route, owner)
                db.execute("UPDATE characters SET experience=1300 WHERE name='MINER'")
                self.assertEqual(post(route, owner)[3:13], b"0000000000")

    def test_copper_mines_turn_in_unlocks_the_elders_follow_up_for_one_hero(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token, other = post("players"), post("players")
            for player, name in ((token, "MINER"), (other, "SMITH")):
                post("characters/0/0/0/0/" + name, player)
                db.execute("""UPDATE characters SET experience=1300 WHERE name=%s""", (name,))
                db.execute("""INSERT INTO player_positions(player_id,x,y,area_id)
                              SELECT player_id,72,32,3 FROM characters WHERE name=%s""", (name,))
                for quest_id in ("wolf_problem", "village_request"):
                    db.execute("""INSERT INTO character_quests(character_id,quest_id,completed)
                                  SELECT character_id,%s,true FROM characters WHERE name=%s""", (quest_id, name))
            greeted(db)
            finish(db, "MINER", "meet_the_elder", "a_warm_bed", "market_day", "stronger_together", "new_tricks")
            cid, = db.execute("SELECT character_id FROM characters WHERE name='MINER'").fetchone()
            elder, bash = "talk/3/8/4/", "talk/3/10/4/"
            discover = "discovery/3/0?h=MINER"

            def elder_marker(packet):
                cell = 4 * 20 + 8
                return ((packet[33 + cell // 3] - 33) >> (2 * (cell % 3))) & 3

            initial = post(discover, token)
            self.assertEqual((initial[13:33].strip(), elder_marker(initial)), (b"QUEST: BASH", 0))
            ack = f"discovery/3/{int(initial[3:13])}?h=MINER"
            self.assertEqual(int(post(ack, token)[3:13]), 0)
            post(bash + "0", token)
            post("accept/3/10/4", token)
            entry = post("journal/0", token)[2:12].decode()
            self.assertEqual(post("abandon/" + entry, token), b"OK")
            self.assertEqual(elder_marker(post(discover, token)), 0)
            post(bash + "0", token)
            post("accept/3/10/4", token)

            def finish_objectives(quest_id):
                db.execute("""UPDATE character_quests SET objective_counts='{"defeat/forest_wolf/wolf_forest":6}'
                              WHERE character_id=%s AND quest_id=%s""", (cid, quest_id))

            finish_objectives("copper_mines")
            self.assertIn(b"The carts got in", post(bash + "0", token))
            before_reward = post(discover, token)
            self.assertEqual((int(before_reward[3:13]), elder_marker(before_reward)), (0, 0))
            self.assertEqual(post(elder + "0", token)[:1], b"A")
            replies = race([lambda: post(bash + "1", token)] * 2)
            self.assertEqual(sum(b"2s 50c / 100 XP" in reply for reply in replies), 1)
            unlocked = post(discover, token)
            self.assertEqual(post(discover, token), unlocked)
            self.assertEqual((unlocked[13:33].strip(), elder_marker(unlocked)), (b"QUEST: VILLAGE ELDER", 1))
            self.assertGreater(int(unlocked[3:13]), 0)
            self.assertEqual(int(post(f"discovery/3/{int(unlocked[3:13])}?h=MINER", token)[3:13]), 0)
            self.assertEqual(elder_marker(post("discovery/3/0?h=SMITH", other)), 0)
            self.assertEqual(post(elder + "0", other)[:1], b"A")

            self.assertIn(b"The copper is ready.", post(elder + "0", token))
            self.assertIn(b"Wolf Forest for us?", post(elder + "1", token))
            self.assertIn(b"Four wolves to find.", post("accept/3/8/4", token))
            entry = post("journal/0", token)[2:12].decode()
            self.assertIn(b"The Miners' Return", post(f"quest/{entry}/0", token))
            self.assertEqual(elder_marker(post(discover, token)), 2)
            finish_objectives("miners_return")
            self.assertEqual(elder_marker(post(discover, token)), 3)
            self.assertIn(b"The carts are home.", post(elder + "0", token))
            self.assertIn(b"2s 75c / 110 XP", post(elder + "1", token))
            self.assertEqual(elder_marker(post(discover, token)), 1)
            self.assertIn(b"Our copper went into", post(elder + "0", token))
            self.assertEqual(post("journal/0", token), b"L0")
            self.assertEqual(db.execute("SELECT copper,experience FROM characters WHERE character_id=%s",
                                        (cid,)).fetchone(), (525, 1510))

    def test_quest_menu_selects_by_id_and_credits_the_selected_speaker(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/BELL", token)
            cid, pid = db.execute("""UPDATE characters SET experience=(SELECT starting_xp FROM experience_levels
                                    WHERE level=10) WHERE name='BELL' RETURNING character_id,player_id""").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,72,32,3)", (pid,))
            for previous in ("copper_mines", "miners_return"):
                db.execute("INSERT INTO character_quests(character_id,quest_id,completed) VALUES (%s,%s,true)",
                           (cid, previous))
            elder, bash = "talk/3/8/4/", "talk/3/10/4/"

            def menu(route, page):
                packet = post(route + str(page) + "?menu=1", token)
                self.assertEqual((packet[:1], len(packet)), (b"C", 121))
                labels = [packet[start:start + 20].strip() for start in (21, 41, 61)]
                keys = [packet[start:start + 12].decode() for start in (81, 93, 105)]
                return dict(zip(labels, keys)), packet[117:118]

            choices, more = menu(elder, 0)
            self.assertEqual(more, b"1")
            key = choices[b"! The Copper Bell"]
            second, more = menu(elder, 1)
            self.assertEqual(more, b"0")
            self.assertIn(b"! A Village Request", second)
            self.assertEqual(post(elder + "2?menu=1", token), b"BLOCKED")
            self.assertEqual(post("accept/3/8/4?q=" + key, token), b"BLOCKED")  # Browsing never pins.
            self.assertIn(b"Our copper went", post(elder + "0?q=" + key, token))
            post(elder + "0?q=" + second[b"! A Village Request"], token)
            self.assertEqual(post("accept/3/8/4?q=" + key, token), b"BLOCKED")
            post(elder + "0?q=" + key, token)
            self.assertIn(b"when the mold broke", post(elder + "1?q=" + key, token))
            self.assertIn(b"Bash is just across", post("accept/3/8/4?q=" + key, token))
            entry = post("journal/0", token)[2:12].decode()
            self.assertIn(b"Speak to Bash", post(f"quest/{entry}/0", token) + post(f"quest/{entry}/1", token))
            at_bash, _ = menu(bash, 0)
            self.assertEqual(at_bash[b"? The Copper Bell"], key)
            db.execute("UPDATE player_positions SET x=64 WHERE player_id=%s", (pid,))
            self.assertEqual(post(bash + "0?q=" + key, token), b"BLOCKED")
            db.execute("UPDATE player_positions SET x=72 WHERE player_id=%s", (pid,))
            self.assertIn(b"Hear that high note", post(bash + "0?q=" + key, token))
            self.assertTrue(post("journal/0", token).rstrip().endswith(b"0/1"))
            replies = race([lambda: post(bash + "1?q=" + key, token)] * 2)
            self.assertTrue(all(b"bell rings clear" in reply for reply in replies))
            self.assertTrue(post("journal/0", token).rstrip().endswith(b"1/1"))
            self.assertNotIn(b"? The Copper Bell", menu(bash, 0)[0])
            self.assertIn(b"A clear high note!", post(elder + "0?q=" + key, token))
            self.assertIn(b"1s / 60 XP", post(elder + "1?q=" + key, token))
            self.assertEqual(post("journal/0", token), b"L0")

    def test_fisherman_takes_six_carried_perch_and_pays_once(self):
        with psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            custom = self.fishing_world(100)
            loot = custom / "loot_tables/grobers_lake.yaml"
            table = yaml.safe_load(loot.read_text())

            def stock_lake(species):
                table["entries"] = [{"item_id": species, "quantity": 1, "chance_percent": 100}]
                loot.write_text(yaml.safe_dump(table))

            def marker(post, token):
                packet = post("discovery/5/0?h=PERCH", token)
                cell = 5 * 20 + 5
                return ((packet[33 + cell // 3] - 33) >> (2 * (cell % 3))) & 3

            talk = "talk/5/5/5/"
            cast = "play/5/48/48?fight=1&audio=1&d=8&s="
            stock_lake("mud_minnow")
            with server(custom) as (post, _):
                token = post("players")
                post("characters/0/0/0/0/PERCH", token)
                cid, pid = db.execute("SELECT character_id,player_id FROM characters WHERE name='PERCH'").fetchone()
                db.execute("INSERT INTO player_positions VALUES (%s,8,48,5)", (pid,))
                fishers(db)  # trained, with a rod
                self.assertEqual(post("accept/5/5/5", token), b"BLOCKED")
                post("play/5/40/48", token)  # Four steps east from the lake gate.
                self.assertEqual(marker(post, token), 1)
                menu = post(talk + "0?menu=1", token)
                self.assertTrue(menu.startswith(b"CFisherman Reed"))
                self.assertIn(b"See those reeds?", post(talk + "0?q=" + menu[81:93].decode(), token))
                self.assertIn(b"bag already count", post(talk + "1", token))
                self.assertIn(b"Cast from the bank", post("accept/5/5/5", token))
                # Perch caught before the quest count; other fish don't.
                grant_item(db, initialize_world(custom), cid, "yellow_perch", 2)
                self.assertEqual(post(cast + "1", token)[10:11], b"5")
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"2/6"))
                self.assertEqual(marker(post, token), 2)

            stock_lake("yellow_perch")
            with server(custom) as (post, _):
                for caught in range(1, 5):
                    db.execute("UPDATE characters SET fish_ready=0 WHERE character_id=%s", (cid,))
                    action = cast + str(caught + 1)
                    for reply in race([lambda: post(action, token)] * 2):
                        self.assertEqual(reply[10:11], b"5")
                    self.assertTrue(post("journal/0", token).rstrip().endswith(f"{caught + 2}/6".encode()))
                    self.assertEqual(marker(post, token), 3 if caught == 4 else 2)
                entry = post("journal/0", token)[2:12].decode()
                pages = post(f"quest/{entry}/0", token) + post(f"quest/{entry}/1", token)
                self.assertIn(b"Deliver 6 Yellow", pages)
                self.assertIn(b"6 in bag", pages)
                post("play/5/40/48", token)
                self.assertIn(b"Six yellow perch!", post(talk + "0", token))
                rewards = race([lambda: post(talk + "1", token)] * 2)
                self.assertEqual(sum(b"3s / 120 XP" in reply for reply in rewards), 1)
                self.assertEqual(post("journal/0", token), b"L0")
                self.assertNotIn(b"Yellow Perch", post("inventory/0", token))  # Reed kept all six.
                self.assertEqual(db.execute("SELECT copper,experience FROM characters WHERE character_id=%s",
                                            (cid,)).fetchone(), (300, 120))
                self.assertEqual(marker(post, token), 1)
                self.assertIn(b"The perch still bite", post("accept/5/5/5", token))  # Lost first-run reply.
                self.assertEqual(post("journal/0", token), b"L0")

            # A paid run from an earlier session becomes a new offer on page zero.
            with server(custom) as (post, _):
                self.assertIn(b"See those reeds?", post(talk + "0", token))
                self.assertIn(b"bag already count", post(talk + "1", token))
                accepts = race([lambda: post("accept/5/5/5", token)] * 2)
                self.assertEqual(accepts[0], accepts[1])
                second = post("journal/0", token)
                self.assertTrue(second.rstrip().endswith(b"0/6"))
                self.assertNotEqual(second[2:12].decode(), entry)
                post("abandon/" + entry, token)  # A stale action cannot abandon the new run.
                self.assertEqual(post("journal/0", token), second)
                self.assertEqual(post(f"quest/{entry}/0", token), b"GONE")
                for caught in range(1, 7):
                    db.execute("UPDATE characters SET fish_ready=0 WHERE character_id=%s", (cid,))
                    reply = post(cast + str(5 + caught), token)
                    self.assertEqual(reply[10:11], b"5", (caught, reply[:40]))
                post("play/5/40/48", token)
                self.assertIn(b"Six yellow perch!", post(talk + "0", token))
                self.assertIn(b"3s / 120 XP", post(talk + "1", token))
                self.assertEqual(db.execute("SELECT copper,experience FROM characters WHERE character_id=%s",
                                            (cid,)).fetchone(), (600, 240))

    def test_perch_delivery_uses_current_inventory_and_pays_once(self):
        key = choice_key("perch_for_the_village")
        select = "?q=" + key
        reed = "talk/5/5/5/"
        elder = "talk/3/8/4/"
        with psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            with server() as (post, _):
                token = post("players")
                post("characters/0/0/0/0/COURIR", token)
                cid, pid = db.execute("SELECT character_id,player_id FROM characters WHERE name='COURIR'").fetchone()
                db.execute("INSERT INTO player_positions VALUES (%s,40,48,5)", (pid,))
                fishers(db)  # fishing quests need Reed's training
                world = initialize_world("world")
                grant_item(db, world, cid, "yellow_perch", 3)
                audio = "discovery/5/0?h=COURIR&audio=1"
                self.assertEqual(post(audio, token), post("discovery/5/0?h=COURIR", token) + b"!")
                self.assertNotIn(key.encode(), post(reed + "0?menu=1", token))
                self.assertEqual(post("accept/5/5/5" + select, token), b"BLOCKED")
                # A paid catch from an older realm also unlocks the delivery.
                db.execute("INSERT INTO character_quests(character_id,quest_id,completed) "
                           "VALUES (%s,'six_yellow_perch',true)", (cid,))
                self.assertIn(key.encode(), post(reed + "0?menu=1", token))
                self.assertIn(b"3 Yellow Perch?", post(reed + "0" + select, token))
                post("accept/5/5/5" + select, token)
                # Already carrying the delivery. Concurrent polls away from the
                # recipient see the same transition, even if a reply is lost.
                packets = race([lambda: post(audio, token)] * 2)
                self.assertEqual(packets[0], packets[1])
                self.assertEqual(packets[0][107:], b'"')
                entry = post("journal/0", token)[2:12].decode()
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"3/3"))
                post("abandon/" + entry, token)
                self.assertIn(b"Yellow Perch x3", post("inventory/0", token))
                post(reed + "0" + select, token)
                post("accept/5/5/5" + select, token)
                entry = post("journal/0", token)[2:12].decode()
                self.assertIn(b"to the Village Elder", post(reed + "0" + select, token))
                packet = post("discovery/5/0?h=COURIR", token)
                # A new acceptance replaces the old one between audio polls.
                self.assertEqual(post(audio, token), packet + b"#")
                cell = 5 * 20 + 5
                self.assertEqual(((packet[33 + cell // 3] - 33) >> (2 * (cell % 3))) & 3, 1)  # Reed offers a repeat.
                self.assertEqual(post(elder + "0" + select, token), b"BLOCKED")
                db.execute("UPDATE player_positions SET area_id=3,x=72,y=32 WHERE player_id=%s", (pid,))

            with server() as (post, _):
                def elder_marker():
                    packet = post("discovery/3/0?h=COURIR", token)
                    cell = 4 * 20 + 8
                    return ((packet[33 + cell // 3] - 33) >> (2 * (cell % 3))) & 3

                self.assertEqual(elder_marker(), 3)
                audio = "discovery/3/0?h=COURIR&audio=1"
                self.assertEqual(post(audio, token)[107:], b"#")
                self.assertIn(b"Hand over 3 perch", post(elder + "0" + select, token))
                handle = "%010d" % db.execute("SELECT handle FROM character_inventory WHERE item_id='yellow_perch'"
                                               " AND character_id=%s", (cid,)).fetchone()[0]
                post("item/discard/" + handle, token)
                self.assertEqual(post(elder + "1" + select, token), b"BLOCKED")
                self.assertEqual(elder_marker(), 2)
                self.assertEqual(post(audio, token)[107:], b"#")
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"2/3"))
                self.assertIn(b"Yellow Perch x2", post("inventory/0", token))
                grant_item(db, world, cid, "yellow_perch", 3)
                detail = post(f"quest/{entry}/0", token) + post(f"quest/{entry}/1", token)
                for line in (b"Deliver 3 Yellow", b"5 in bag", b"Village Elder", b"Ready to turn in"):
                    self.assertIn(line, detail)
                self.assertEqual(elder_marker(), 3)
                self.assertEqual(post(audio, token)[107:], b"$")
                self.assertIn(b"Hand over 3 perch", post(elder + "0" + select, token))
                handle = "%010d" % db.execute("SELECT handle FROM character_inventory WHERE item_id='yellow_perch'"
                                               " AND character_id=%s", (cid,)).fetchone()[0]
                rewards = race([lambda: post(elder + "1" + select, token)] * 2)
                self.assertCountEqual([reply[21:41].strip() for reply in rewards],
                                      [b"1s 50c / 50 XP", b"Supper is served!"])
                self.assertIn(b"Stack changed", post("item/discard/" + handle, token))
                self.assertIn(b"Yellow Perch x2", post("inventory/0", token))
                self.assertEqual(post("journal/0", token), b"L0")
                self.assertEqual(post(audio, token)[107:], b"$")
                self.assertEqual(db.execute("SELECT copper,experience FROM characters WHERE character_id=%s",
                                            (cid,)).fetchone(), (150, 50))
                db.execute("UPDATE player_positions SET area_id=5,x=40,y=48 WHERE player_id=%s", (pid,))
                self.assertNotIn(key.encode(), post(reed + "0?menu=1", token))
                self.assertIn(b"See those reeds?", post(reed + "0", token))

    def test_delivery_requires_all_items_and_deletes_exact_stacks(self):
        with TemporaryDirectory() as temp, psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(temp) / "world")
            path = custom / "quests/perch_for_the_village.yaml"
            quest = yaml.safe_load(path.read_text())
            quest["objectives"] += [{"type": "deliver", "item_id": "yellow_perch", "count": 1},
                                    {"type": "deliver", "item_id": "mud_minnow", "count": 1}]
            path.write_text(yaml.safe_dump(quest))
            world = initialize_world(custom)
            with server(custom) as (post, _):
                token = post("players")
                post("characters/0/0/0/0/SUPPER", token)
                cid, pid = db.execute("SELECT character_id,player_id FROM characters WHERE name='SUPPER'").fetchone()
                db.execute("INSERT INTO player_positions VALUES (%s,72,32,3)", (pid,))
                db.execute("INSERT INTO character_quests(character_id,quest_id) VALUES (%s,'perch_for_the_village')", (cid,))
                grant_item(db, world, cid, "yellow_perch", 3)
                grant_item(db, world, cid, "mud_minnow", 1)
                select = "?q=" + choice_key("perch_for_the_village")
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"4/5"))
                audio = "discovery/3/0?h=SUPPER&audio=1"
                self.assertEqual(post(audio, token)[107:], b"!")
                self.assertIn(b"Bring 3 Yellow Perch", post("talk/3/8/4/0" + select, token))
                self.assertEqual(post("talk/3/8/4/1" + select, token), b"BLOCKED")
                grant_item(db, world, cid, "yellow_perch", 1)
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"5/5"))
                self.assertEqual(post(audio, token)[107:], b'"')
                self.assertIn(b"Hand over 3 perch", post("talk/3/8/4/0" + select, token))
                self.assertIn(b"1s 50c / 50 XP", post("talk/3/8/4/1" + select, token))
                self.assertEqual(post("inventory/0", token), b"L0")

    def test_abandoned_repeat_preserves_saved_prerequisite_and_rechecks_level(self):
        with TemporaryDirectory() as temp, psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(temp) / "world")
            for name, requirements in (("six_yellow_perch", {"min_level": 3}),
                                       ("minnow_census", {"completed_quest_ids": ["six_yellow_perch"]})):
                source = custom / f"quests/{name}.yaml"
                quest = yaml.safe_load(source.read_text())
                quest["requirements"] = requirements
                source.write_text(yaml.safe_dump(quest))
            source = custom / "npcs/lake_fisherman.yaml"
            npc = yaml.safe_load(source.read_text())
            npc["additional_dialogue_ids"].insert(0, "minnow_census")
            npc["quest_ids"].append("minnow_census")
            source.write_text(yaml.safe_dump(npc))
            with server(custom) as (post, _):
                token = post("players")
                post("characters/0/0/0/0/RECAST", token)
                cid, pid = db.execute("UPDATE characters SET experience=1300 WHERE name='RECAST' "
                                      "RETURNING character_id,player_id").fetchone()
                db.execute("INSERT INTO player_positions VALUES (%s,40,48,5)", (pid,))
                # This is how the original, one-time version saved a completion.
                db.execute("INSERT INTO character_quests(character_id,quest_id,completed) "
                           "VALUES (%s,'six_yellow_perch',true)", (cid,))
                talk, accept = "talk/5/5/5/0", "accept/5/5/5"
                menu = post(talk + "?menu=1", token)
                self.assertEqual(menu[:1], b"C")
                self.assertIn(b"! Six Yellow Perch", menu[21:41])
                self.assertIn(b"! A Perch Census", menu[41:61])
                self.assertIn(b"See those reeds?", post(talk, token))
                db.execute("UPDATE characters SET experience=0 WHERE character_id=%s", (cid,))
                self.assertEqual(post(accept, token), b"BLOCKED")
                db.execute("UPDATE characters SET experience=1300 WHERE character_id=%s", (cid,))
                post(talk, token)
                post(accept, token)
                entry = post("journal/0", token)[2:12].decode()
                db.execute("UPDATE player_positions SET area_id=3,x=72,y=32 WHERE player_id=%s", (pid,))
                menu = "talk/3/10/4/0?menu=1"
                self.assertIn(b"! A Perch Census", post(menu, token))
                post("abandon/" + entry, token)
                self.assertEqual(post("journal/0", token), b"L0")
                self.assertIn(b"! A Perch Census", post(menu, token))
                db.execute("UPDATE player_positions SET area_id=5,x=40,y=48 WHERE player_id=%s", (pid,))
                self.assertEqual(post(accept, token), b"BLOCKED")
                self.assertIn(b"See those reeds?", post(talk, token))
                self.assertIn(b"Cast from the bank", post(accept, token))
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"0/6"))

    def test_bash_counts_ten_owned_perch_immediately_and_pays_once(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/TALLY", token)
            cid, pid = db.execute("SELECT character_id,player_id FROM characters").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,72,32,3)", (pid,))
            fishers(db)  # fishing quests need Reed's training
            db.execute("INSERT INTO character_quests(character_id,quest_id,completed) VALUES (%s,'village_request',true)", (cid,))
            db.execute("INSERT INTO character_inventory(character_id,item_id,quantity) VALUES (%s,'yellow_perch',10)", (cid,))
            key = choice_key("minnow_census")
            talk = "talk/3/10/4/0?q=" + key
            post(talk, token)
            self.assertIn(b"Check your bag", post("accept/3/10/4?q=" + key, token))
            self.assertIn(b"A Perch Census 2/2", post("journal/0", token))
            self.assertIn(b"? A Perch Census", post("talk/3/10/4/0?menu=1", token))
            self.assertIn(b"Two Yellow Perch!", post(talk, token))
            reward = "talk/3/10/4/1?q=" + key
            self.assertIn(b"1s 75c / 70 XP", post(reward, token))
            post(reward, token)
            self.assertEqual(db.execute("SELECT copper,experience FROM characters").fetchone(), (175, 70))
            self.assertIn(b"Yellow Perch x10", post("inventory/0", token))

    def test_existing_perch_census_gets_inventory_credit_without_reaccepting(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/ANGLER", token)
            cid, pid = db.execute("SELECT character_id,player_id FROM characters").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,72,32,3)", (pid,))
            db.execute("INSERT INTO character_quests(character_id,quest_id) VALUES (%s,'minnow_census')", (cid,))
            db.execute("INSERT INTO character_inventory(character_id,item_id,quantity) VALUES (%s,'yellow_perch',10)", (cid,))
            self.assertIn(b"A Perch Census 0/2", post("journal/0", token))
            db.execute("DELETE FROM schema_migrations WHERE version='032_perch_census.sql'")
            migrate()
            self.assertIn(b"A Perch Census 2/2", post("journal/0", token))
            key = choice_key("minnow_census")
            self.assertIn(b"Two Yellow Perch!", post("talk/3/10/4/0?q=" + key, token))
            self.assertIn(b"1s 75c / 70 XP", post("talk/3/10/4/1?q=" + key, token))
            self.assertIn(b"Yellow Perch x10", post("inventory/0", token))

    def test_collection_credits_owned_fish_and_new_catches_once(self):
        with psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            custom = self.fishing_world(100)
            path = custom / "loot_tables/grobers_lake.yaml"
            table = yaml.safe_load(path.read_text())
            table["entries"] = [{"item_id": "yellow_perch", "quantity": 1, "chance_percent": 100}]
            path.write_text(yaml.safe_dump(table))
            with server(custom) as (post, _):
                token = post("players")
                post("characters/0/0/0/0/CREEL", token)
                cid, pid = db.execute("SELECT character_id,player_id FROM characters WHERE name='CREEL'").fetchone()
                db.execute("INSERT INTO player_positions VALUES (%s,72,32,3)", (pid,))
                fishers(db)  # fishing quests need Reed's training
                db.execute("INSERT INTO character_quests(character_id,quest_id,completed) VALUES (%s,'village_request',true)", (cid,))
                db.execute("INSERT INTO character_inventory(character_id,item_id,quantity) VALUES (%s,'yellow_perch',1)", (cid,))
                offer = post("talk/3/10/4/0?menu=1", token)
                self.assertIn(b"! A Perch Census", offer[41:61])
                key = offer[93:105].decode()
                post("talk/3/10/4/0?q=" + key, token)
                post("accept/3/10/4?q=" + key, token)
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"1/2"))
                db.execute("UPDATE player_positions SET area_id=5,x=48,y=48 WHERE player_id=%s", (pid,))
                fishers(db)  # trained, with a rod
                cast = "play/5/48/48?fight=1&audio=1&d=8&s=1"
                self.assertEqual(post(cast, token), post(cast, token))
                self.assertTrue(post("journal/0", token).rstrip().endswith(b"2/2"))
                db.execute("UPDATE player_positions SET area_id=3,x=72,y=32 WHERE player_id=%s", (pid,))
                self.assertIn(b"Two Yellow Perch!", post("talk/3/10/4/0?q=" + key, token))
                self.assertIn(b"1s 75c / 70 XP", post("talk/3/10/4/1?q=" + key, token))
                self.assertIn(b"Yellow Perch x2", post("inventory/0", token))

    def test_chain_checks_all_saved_completions_and_level_when_opening_and_accepting(self):
        with TemporaryDirectory() as temp, psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(temp) / "world")
            path = custom / "quests/miners_return.yaml"
            quest = yaml.safe_load(path.read_text())
            parents = ["copper_mines", "bash_wolf_hunt"]
            quest["requirements"] = {"min_level": 4, "completed_quest_ids": parents}
            path.write_text(yaml.safe_dump(quest))
            elder = "talk/3/8/4/"
            with server(custom) as (post, _):
                token = post("players")
                post("characters/0/0/0/0/CHAIN", token)
                greeted(db)
                cid, pid = db.execute("""UPDATE characters SET experience=2700 WHERE name='CHAIN'
                                         RETURNING character_id,player_id""").fetchone()
                db.execute("INSERT INTO player_positions(player_id,x,y,area_id) VALUES (%s,72,32,3)", (pid,))
                db.execute("INSERT INTO character_quests(character_id,quest_id,completed) VALUES (%s,%s,true)",
                           (cid, parents[0]))
                self.assertNotIn(b"The copper is ready.", post(elder + "0", token))
                db.execute("UPDATE characters SET experience=1300 WHERE character_id=%s", (cid,))
                db.execute("INSERT INTO character_quests(character_id,quest_id,completed) VALUES (%s,%s,true)",
                           (cid, parents[1]))
                self.assertNotIn(b"The copper is ready.", post(elder + "0", token))
                route = "discovery/3/0?h=CHAIN"
                self.assertEqual(int(post(route, token)[3:13]), 0)
                db.execute("UPDATE characters SET experience=2700 WHERE character_id=%s", (cid,))
                self.assertEqual(post(route, token)[13:33].strip(), b"QUEST: VILLAGE ELDER")
                self.assertIn(b"The copper is ready.", post(elder + "0", token))

            # A new content snapshot must recheck the pinned offer against the same saved hero.
            parents.append("mountain_expedition")
            path.write_text(yaml.safe_dump(quest))
            with server(custom) as (post, _):
                self.assertEqual(post(elder + "1", token), b"BLOCKED")
                self.assertEqual(post("accept/3/8/4", token), b"BLOCKED")
                self.assertEqual(post("journal/0", token), b"L0")
                self.assertEqual(int(post(route, token)[3:13]), 0)

    def test_level_offers_follow_the_hero_and_keep_the_displayed_quest(self):
        with psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            with server() as (post, _):
                owner, other = post("players"), post("players")
                for token, name in ((owner, "MINER"), (other, "NOVICE")):
                    post("characters/0/0/0/0/" + name, token)
                    db.execute("""INSERT INTO player_positions(player_id,x,y,area_id)
                                  SELECT player_id,72,32,3 FROM characters WHERE name=%s""", (name,))
                cid, = db.execute("SELECT character_id FROM characters WHERE name='MINER'").fetchone()

                def level(value):
                    db.execute("""UPDATE characters SET experience=(SELECT starting_xp FROM experience_levels
                                  WHERE level=%s) WHERE character_id=%s""", (value, cid))

                bash = "talk/3/10/4/"
                elder = "talk/3/8/4/"
                accept = "accept/3/10/4"
                self.assertEqual(post(accept, owner), b"BLOCKED")
                level(2)
                self.assertIn(b"Hunt eight of them", post(bash + "0", owner))
                level(3)
                opening = post(bash + "0", owner)
                self.assertEqual((opening[:1], len(opening)), (b"M", 121))
                self.assertIn(b"The copper crew", opening)
                level(2)
                self.assertEqual(post(bash + "1", owner), b"BLOCKED")
                self.assertEqual(post(accept, owner), b"BLOCKED")
                self.assertEqual(post("journal/0", owner), b"L0")
                level(3)
                self.assertEqual(post(bash + "0", owner), opening)
                self.assertIn(b"Hunt eight of them", post(bash + "0", other))
                level(4)
                self.assertIn(b"Wolves stalk", post(elder + "0", owner))
                self.assertEqual(post(bash + "0", owner), opening)
                level(5)
                self.assertIn(b"Eight wolves haunt", post(elder + "0", owner))

            # A different worker still knows which offer Bash actually showed.
            with server() as (post, _):
                final = post(bash + "1", owner)
                self.assertEqual((final[:1], len(final)), (b"O", 121))
                self.assertIn(b"the old mine road", final)
                replies = race([lambda: post(accept, owner)] * 2)
                self.assertEqual(replies[0], replies[1])
                self.assertIn(b"Look for six", replies[0])
                self.assertIn(b"The Copper Mines", post("journal/0", owner))
                self.assertEqual(post("journal/0", other), b"L0")
                self.assertIn(b"Twelve wolves trail", post(bash + "0", owner))
                self.assertIn(b"Then we can climb", post(accept, owner))
                db.execute("""UPDATE character_quests SET objective_counts='{"defeat/forest_wolf/wolf_forest": 12}'
                              WHERE character_id=%s""", (cid,))
                # A level change cannot strand accepted quests. Both are ready.
                level(1)
                self.assertIn(b"The carts got in", post(bash + "0", owner))
                replies = race([lambda: post(bash + "1", owner)] * 2)
                self.assertEqual(sum(b"2s 50c / 100 XP" in reply for reply in replies), 1)
                self.assertEqual(sum(b"The mine is working" in reply for reply in replies), 1)
                self.assertIn(b"The packs are tied", post(bash + "0", owner))
                self.assertIn(b"4s / 160 XP", post(bash + "1", owner))
                self.assertEqual(db.execute("SELECT copper FROM characters WHERE character_id=%s",
                                            (cid,)).fetchone(), (650,))
                self.assertEqual(post("journal/0", owner), b"L0")

    def test_village_request_and_abandoned_offer_retry(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/WOOD", token)
            cid, pid = db.execute("SELECT character_id,player_id FROM characters WHERE name='WOOD'").fetchone()
            db.execute("INSERT INTO player_positions(player_id,x,y,area_id) VALUES (%s,72,32,3)", (pid,))
            talk, accept = "talk/3/8/4/", "accept/3/8/4"
            self.assertIn(b"Wolves stalk", post(talk + "0", token))
            post(accept, token)
            db.execute("UPDATE character_quests SET defeats=6 WHERE character_id=%s", (cid,))
            self.assertIn(b"The road is quiet", post(talk + "0", token))
            self.assertIn(b"2s 50c / 100 XP", post(talk + "1", token))
            self.assertIn(b"Two wolves wait", post(talk + "0", token))
            self.assertIn(b"there for me?", post(talk + "1", token))
            self.assertIn(b"in Briarwood, west", post(accept, token))
            entry = post("journal/0", token)[2:12].decode()
            post("abandon/" + entry, token)
            self.assertEqual(post(accept, token), b"BLOCKED")
            self.assertEqual(post("journal/0", token), b"L0")
            self.assertIn(b"Two wolves wait", post(talk + "0", token))

            # Reopening this hero after a slot switch requires a fresh offer.
            post("characters/0/0/0/0/ALT", token)
            self.assertEqual(post("characters/ALT/enter", token), b"OK")
            self.assertEqual(post("characters/WOOD/enter", token), b"OK")
            self.assertEqual(post(accept, token), b"BLOCKED")
            self.assertIn(b"Two wolves wait", post(talk + "0", token))

    def test_locked_single_conversation_has_no_offer_or_acceptance(self):
        with TemporaryDirectory() as temp:
            custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(temp) / "world")
            source = custom / "npcs/bash.yaml"
            npc = yaml.safe_load(source.read_text())
            npc.update(dialogue_id="copper_mines", quest_ids=["copper_mines"])
            npc.pop("additional_dialogue_ids")
            source.write_text(yaml.safe_dump(npc))
            # Keep this fixture's single Bash conversation, and put the bell objective at the Elder.
            bell = custom / "quests/copper_bell.yaml"
            quest = yaml.safe_load(bell.read_text())
            quest["objectives"][0]["npc_id"] = "village_elder"
            bell.write_text(yaml.safe_dump(quest))
            with server(custom) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
                token = post("players")
                post("characters/0/0/0/0/LOCKED", token)
                db.execute("""INSERT INTO player_positions(player_id,x,y,area_id)
                              SELECT player_id,72,32,3 FROM characters WHERE name='LOCKED'""")
                talk, accept = "talk/3/10/4/0", "accept/3/10/4"
                greeting = post(talk, token)
                self.assertEqual((len(greeting), greeting[:1], greeting[81:].strip()), (121, b"A", b""))
                self.assertNotIn(b"copper", greeting)
                self.assertEqual(post(accept, token), b"BLOCKED")
                self.assertEqual(post("journal/0", token), b"L0")
                db.execute("UPDATE characters SET experience=1300 WHERE name='LOCKED'")
                self.assertIn(b"Look for six", post(accept, token))

    def test_legacy_single_dialogue_elder_and_bash_wolf_quests(self):
        # An older world still uses direct acceptance and its original turn-in pagination.
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(temp.name) / "world")
        for relative in ("quests/copper_bell.yaml", "dialogue/copper_bell.yaml", "dialogue/copper_bell_foundry.yaml",
                         "quests/perch_for_the_village.yaml", "dialogue/perch_for_the_village.yaml",
                         "dialogue/perch_delivery_elder.yaml", "quests/meet_the_elder.yaml",
                         "dialogue/meet_the_elder.yaml", "dialogue/vales_recruit.yaml",
                         *(f"quests/{key}.yaml" for key in ("a_warm_bed", "stronger_together", "market_day", "new_tricks")),
                         *(f"dialogue/{key}.yaml" for key in ("a_warm_bed", "a_warm_bed_branst", "stronger_together",
                                                              "market_day", "market_day_wren", "new_tricks"))):
            (custom / relative).unlink()
        for name, old, new in (("village_elder", "dialogue_id: vales_recruit", "dialogue_id: village_elder"),
                               ("village_elder", "  - a_warm_bed\n  - stronger_together\n", ""),
                               ("innkeeper_branst", "a_warm_bed_branst", "cellar_rats"),
                               ("innkeeper_branst", "additional_dialogue_ids: [market_day, cellar_rats, new_tricks]\n", ""),
                               ("innkeeper_branst", "  - market_day\n", ""), ("innkeeper_branst", "  - new_tricks\n", ""),
                               ("potion_seller", "dialogue_id: market_day_wren\n", "")):
            path = custom / "npcs" / f"{name}.yaml"
            self.assertIn(old, path.read_text())
            path.write_text(path.read_text().replace(old, new))
        for name in ("village_elder", "bash", "lake_fisherman", "drillmaster"):
            path = custom / "npcs" / f"{name}.yaml"
            npc = yaml.safe_load(path.read_text())
            npc.pop("additional_dialogue_ids")
            npc["quest_ids"] = npc["quest_ids"][:1]
            path.write_text(yaml.safe_dump(npc))
        with server(custom) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/2/0/ELDRQA", token)
            cid, pid = db.execute("UPDATE characters SET experience=11000 WHERE name='ELDRQA' "
                                  "RETURNING character_id,player_id").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,72,32,3)", (pid,))
            talk = "talk/3/8/4/0"
            post("accept/3/8/4", token)
            entry = post("journal/0", token)[2:12].decode()
            self.assertIn(b"Go behind the castle", post(talk, token))
            bash = "talk/3/10/4/0"
            cards = [code for pair in post("objects/3", token)[2:] for code in divmod(pair - 33, 9)]
            self.assertEqual(cards[4*20 + 8:4*20 + 11], [5, 0, 7])  # Elder, open road, Bash.
            offer = post(bash, token)
            self.assertTrue(offer.startswith(b"OBash "))
            self.assertIn(b"Hunt eight of them", offer)
            self.assertIn(b"I'll keep the sheep", post("accept/3/10/4", token))
            serial = 0
            spawns = [(5, 3), (13, 5), (6, 8)]
            for kills in range(1, 9):
                x, y = spawns[(kills - 1) % len(spawns)]
                if kills > len(spawns):
                    # Advance only the next wolf's respawn deadline.
                    db.execute("UPDATE forest_wolves SET next_step=0 WHERE area_id=4 AND home_x=%s AND home_y=%s",
                               (x, y))
                db.execute("UPDATE player_positions SET x=%s,y=%s,area_id=4 WHERE player_id=%s",
                           (x * 8, (y-1) * 8, pid))
                post("play/4?fight=1", token)
                for _ in range(3):
                    serial += 1
                    db.execute("UPDATE characters SET attack_ready=0, energy=100 WHERE character_id=%s", (cid,))
                    hit = post(f"play/4/{x*8}/{(y-1)*8}?fight=1&d=2&s={serial}", token)
                    self.assertEqual(hit[10:11], b"6")
                review = post(f"quest/{entry}/0", token)
                self.assertIn(f"{min(kills, 6)}/6 in Wolf Forest".encode(), review)
                self.assertIn(f"Bash's Wolf Hunt {kills}/8".encode(), post("journal/0", token))
                self.assertEqual(b"Ready to turn in" in review, kills >= 6)
                if kills == 6:
                    db.execute("UPDATE player_positions SET x=72,y=32,area_id=3 WHERE player_id=%s", (pid,))
                    self.assertIn(b"I'll keep the sheep", post(bash, token))
            self.assertIn(b"Ready to turn in", review)
            self.assertEqual(post(talk, token), b"BLOCKED")
            db.execute("UPDATE player_positions SET x=72,y=32,area_id=3 WHERE player_id=%s", (pid,))
            self.assertEqual(post("talk/3/8/4/9", token), b"BLOCKED")
            replies = race([lambda: post(talk, token), lambda: post(talk, token)])
            self.assertEqual(sum(b"2s 50c / 100 XP" in r for r in replies), 1)
            self.assertEqual(sum(b"Safe travels" in r for r in replies), 1)
            self.assertIn(b"Bash's Wolf Hunt 8/8", post("journal/0", token))
            post(f"abandon/{entry}", token)
            self.assertIn(b"Safe travels", post("accept/3/8/4", token))
            # 2s 50c reward on top of the copper the eight wolves dropped.
            copper, experience = db.execute("SELECT copper,experience FROM characters WHERE character_id=%s",
                                            (cid,)).fetchone()
            self.assertEqual(experience, 11000 + 8 * 24 + 100)
            self.assertGreaterEqual(copper, 250 + 8 * 2)
            self.assertEqual(post("sheet/0?xp=1", token)[108:].strip(), b"XP 92 / 4500")
            self.assertEqual(post("characters", token)[9:11], b"07")
            self.assertIn(b"I owe you for that.", post(bash, token))
            potions = "SELECT COALESCE(sum(quantity),0) FROM character_inventory WHERE character_id=%s AND item_id='health_potion'"
            before = db.execute(potions, (cid,)).fetchone()[0]
            turn_in = "talk/3/10/4/1"
            replies = race([lambda: post(turn_in, token)] * 2)
            self.assertEqual(sum(b"1 x Health Potion" in reply for reply in replies), 1)
            self.assertEqual(sum(b"The flock's out!" in reply for reply in replies), 1)
            self.assertEqual(db.execute(potions, (cid,)).fetchone()[0], before + 1)
            self.assertIn(b"The flock's out!", post(bash, token))
            self.assertEqual(post("journal/0", token), b"L0")
            self.assertEqual(db.execute("SELECT copper,experience FROM characters WHERE character_id=%s",
                                        (cid,)).fetchone(), (copper + 250, 11000 + 8 * 24 + 200))

    def test_inventory_actions_and_stack_revisions(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            owner, other = post("players"), post("players")
            post("characters/0/0/0/0/PACK", owner)
            post("characters/0/0/0/0/OTHER", other)
            self.assertEqual(post("inventory/0", owner), b"L0")
            cid, = db.execute("SELECT character_id FROM characters WHERE name='PACK'").fetchone()
            for item_id in ("lake_fish", "iron_sword", "health_potion", "leather_armor", "retired_item"):
                db.execute("INSERT INTO character_inventory(character_id,item_id,quantity) VALUES (%s,%s,2)",
                           (cid, item_id))
            page = post("inventory/0", owner)
            self.assertEqual((page[:2], len(page)), (b"L1", 122))
            self.assertEqual(post("inventory/1", owner)[12:].rstrip(), b"retired item x2")
            self.assertEqual(post("inventory/2", owner), b"L0")
            use = "item/use/" + page[2:12].decode()
            self.assertEqual(post(use, other).rstrip(), b"RStack changed")
            self.assertEqual(post(use, owner).rstrip(), b"RHealth is full")
            self.assertEqual(post("item/use/" + page[32:42].decode(), owner).rstrip(), b"RCannot use this item")
            db.execute("UPDATE characters SET health=98 WHERE character_id=%s", (cid,))
            replies = race([lambda: post(use, owner).rstrip()] * 2)
            self.assertCountEqual(replies, [b"RRestored 2 HP", b"RStack changed"])
        with server() as (post, _):
            page = post("inventory/0", owner)
            self.assertEqual(page[12:32].rstrip(), b"Health Potion x1")
            discard = "item/discard/" + page[2:12].decode()
            self.assertEqual(post(discard, other).rstrip(), b"RStack changed")
            self.assertEqual(post(discard, owner).rstrip(), b"RDiscarded one")
            self.assertEqual(post(discard, owner).rstrip(), b"RStack changed")
            self.assertNotIn(b"Health Potion", post("inventory/0", owner))
            self.assertEqual(post("inventory/1", owner), b"L0")
            self.assertEqual(post("inventory/0", other), b"L0")

    def test_offline_health_catchup(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            owner, other = post("players"), post("players")
            post("characters/0/0/1/0/RESTNG", owner)
            post("characters/0/0/1/0/WAKE", other)
            pid = db.execute("UPDATE characters SET health=40,will=15,energy=11 WHERE name='RESTNG' "
                             "RETURNING player_id").fetchone()[0]
            poll = "play/1?fight=1"
            self.assertEqual(post(poll, owner)[1:7], b"040011")
            # 10 seconds of presence timeout plus 5 seconds offline at 0.45 HP/s.
            db.execute("UPDATE room_presence SET last_seen=extract(epoch from now())-15.1,"
                       "health_fraction=0 WHERE player_id=%s", (pid,))
            post(poll, other)
            self.assertIsNone(db.execute("SELECT 1 FROM room_presence WHERE player_id=%s", (pid,)).fetchone())
            for reply in race([lambda: post(poll, owner), lambda: post(poll, owner)]):
                self.assertEqual(reply[1:7], b"042011")
            db.execute("UPDATE room_presence SET last_seen=extract(epoch from now())-86400 WHERE player_id=%s", (pid,))
            self.assertEqual(post(poll, owner)[1:7], b"100011")

    def test_bash_fenris_follow_up_pays_only_coin_xp_and_wearable_pants_once(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            token = post("players")
            post("characters/0/0/0/0/TRACKR", token)
            cid, pid = db.execute("""UPDATE characters SET experience=(
                SELECT starting_xp FROM experience_levels WHERE level=4)
                RETURNING character_id,player_id""").fetchone()
            db.execute("INSERT INTO player_positions VALUES (%s,72,32,3)", (pid,))
            bash = "talk/3/10/4/"
            expedition = "?q=" + choice_key("mountain_expedition")
            self.assertEqual(post(bash + "0" + expedition, token), b"BLOCKED")
            db.execute("UPDATE characters SET experience=(SELECT starting_xp FROM experience_levels WHERE level=5)")
            self.assertIn(b"Twelve wolves trail", post(bash + "0" + expedition, token))
            self.assertIn(b"Drive off twelve", post("accept/3/10/4" + expedition, token))
            db.execute("""UPDATE character_quests SET objective_counts='{"defeat/forest_wolf/wolf_forest":12}'
                          WHERE character_id=%s AND quest_id='mountain_expedition'""", (cid,))
            select = "?q=" + choice_key("hunt_for_fenris")
            self.assertEqual(post(bash + "0" + select, token), b"BLOCKED")
            self.assertIn(b"The packs are tied", post(bash + "0", token))
            self.assertIn(b"4s / 160 XP", post(bash + "1", token))
            self.assertIn(b"! Hunt for Fenris", post(bash + "0?menu=1", token))
            self.assertIn(b"The horses made it.", post(bash + "0" + select, token))
            self.assertIn(b"two silver.", post(bash + "1" + select, token))
            self.assertIn(b"Pine", post("accept/3/10/4" + select, token))
            self.assertIn(b"Hunt for Fenris 0/1", post("journal/0", token))

            # A regular wolf in the same den cannot satisfy the named hunt.
            db.execute("UPDATE player_positions SET area_id=9,x=112,y=32 WHERE player_id=%s", (pid,))
            post("play/9?fight=1&elite=1", token)
            for serial in range(1, 31):  # Three hits on a regular wolf, then 27 on Fenris.
                if serial == 4:
                    self.assertIn(b"Hunt for Fenris 0/1", post("journal/0", token))
                    db.execute("UPDATE player_positions SET x=40 WHERE player_id=%s", (pid,))
                db.execute("UPDATE characters SET attack_ready=0, energy=100")  # each swing costs 5
                x = 112 if serial <= 3 else 40
                strike = f"play/9/{x}/32?fight=1&order=1&elite=1&h=TRACKR&d=1&s={serial}"
                self.assertEqual(post(strike, token)[10:11], b"6")
            self.assertIn(b"Hunt for Fenris 1/1", post("journal/0", token))
            db.execute("UPDATE player_positions SET area_id=3,x=72,y=32 WHERE player_id=%s", (pid,))
            before = db.execute("SELECT copper,experience FROM characters").fetchone()
            self.assertIn(b"pants are yours.", post(bash + "0" + select, token))
            reward = bash + "1" + select
            reply = post(reward, token)
            for line in (b"2s / 500 XP", b"1 x Gray Pants"):
                self.assertIn(line, reply)
            self.assertNotIn(b"gold", reply)
            post(reward, token)
            self.assertNotIn(b"Hunt for Fenris", post(bash + "0?menu=1", token))
            self.assertEqual(db.execute("SELECT copper,experience FROM characters").fetchone(),
                             (before[0] + 200, before[1] + 500))
            items = dict(db.execute("SELECT item_id,quantity FROM character_inventory ORDER BY item_id"))
            self.assertEqual(items["gray_pants"], 1)
            index = list(items).index("gray_pants")
            self.assertIn(b"1Gray Pants x1", post("inventory/0?rarity=1", token))
            self.assertIn(b"EQUIPPED", post(f"screen/5/{index}/0", token))
            legs = post("screen/2/2/0", token)
            for label in (b"GRAY PANTS", b"POOR", b"ARMOR +1", b"DUR 20/20"):
                self.assertIn(label, legs)

    def test_fenris_shared_kill_loot_notice_and_respawn(self):
        with server() as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
            fighter, observer = post("players"), post("players")
            # Keep the observer outside both regular wolves' aggro range across simulation ticks.
            for token, name, x, y in ((fighter, "HUNT", 40, 32), (observer, "LOOK", 144, 64)):
                post(f"characters/0/0/0/0/{name}", token)
                cid, pid = db.execute("SELECT character_id,player_id FROM characters WHERE name=%s", (name,)).fetchone()
                db.execute("INSERT INTO player_positions VALUES (%s,%s,%s,9)", (pid, x, y))
                db.execute("INSERT INTO character_quests(character_id,quest_id) VALUES (%s,'wolf_problem')", (cid,))
            poll = "play/9?fight=1&audio=1"
            self.assertEqual(post(poll, observer)[12:19], b"ODHIFD!")
            self.assertEqual(post(poll + "&elite=1", fighter)[12:19], b"ODHIfD!")
            # Exercise a movement tick even when the 27 requests take less than half a second.
            db.execute("UPDATE forest_wolves SET next_step=extract(epoch from now()) WHERE area_id=9")
            for serial in range(1, 28):  # (energy topped up: each swing costs 5)
                db.execute("UPDATE characters SET attack_ready=0, energy=100 WHERE name='HUNT'")
                strike = f"play/9/40/32?fight=1&order=1&elite=1&h=HUNT&d=1&s={serial}"
                reply = post(strike, fighter)
                self.assertEqual(reply[10:12], b"60" if serial < 27 else b"61")
            self.assertEqual(reply[12:17], b"ODHI!")
            delay, = db.execute("""SELECT round(next_step * 1000)::bigint - vitals_ms
                FROM forest_wolves, room_presence JOIN characters USING(player_id)
                WHERE area_id=9 AND home_x=5 AND name='HUNT'""").fetchone()
            self.assertIn(delay, (600000, 600001))
            self.assertEqual(post(strike, fighter)[10:12], b"61")
            self.assertEqual(post(poll, observer)[11:17], b"1ODHI!")
            self.assertEqual(db.execute("""SELECT name,detail->>'monster' FROM analytics_events
                                           JOIN characters USING (player_id,character_id)
                                           WHERE kind='kill'""").fetchall(), [("HUNT", "fenris")])
            self.assertEqual(post("inventory/0", observer), b"L0")
            stacks = dict(db.execute("SELECT item_id,quantity FROM character_inventory"))
            self.assertEqual(stacks["wolf_pelt"], 2)
            copper = db.execute("SELECT copper FROM characters WHERE name = 'HUNT'").fetchone()[0]
            self.assertTrue(150 <= copper <= 300 + 8 * 8)  # Fenris's coin, plus any from the den's wolves
            self.assertEqual(dict(db.execute("SELECT name, defeats FROM characters JOIN character_quests "
                                             "USING(character_id)")), {"HUNT": 1, "LOOK": 0})
            db.execute("UPDATE characters SET loot_notice_id=NULL, loot_message=NULL WHERE name='LOOK'")
            notice = post("discovery/9/0?h=HUNT", fighter)
            self.assertEqual(len(notice), 107)
            self.assertRegex(notice[13:33], rb"^\+[0-9]S")
            ack = int(notice[3:13])
            self.assertGreater(ack, 0)
            self.assertEqual(post(f"discovery/9/{ack}?h=LOOK", observer)[3:13], b"0000000000")
            self.assertEqual(post("discovery/9/0?h=HUNT", fighter), notice)
            self.assertEqual(post(f"discovery/9/{ack}?h=HUNT", fighter)[3:13], b"0000000000")
            db.execute("UPDATE forest_wolves SET next_step=extract(epoch from now())-.05 WHERE home_x=5")
            self.assertEqual(post(poll + "&elite=1", observer)[12:19], b"ODHIfD!")
            self.assertEqual(db.execute("SELECT health,death_count FROM forest_wolves WHERE home_x=5").fetchone(),
                             (54, 1))

    def test_objective_counts_and_room_death_audio(self):
        with TemporaryDirectory() as folder:
            custom = copytree(Path(__file__).resolve().parent.parent / "world", Path(folder) / "world")
            loot_path = custom / "loot_tables/forest_wolf.yaml"
            loot = yaml.safe_load(loot_path.read_text())
            loot["entries"] = [dict(item_id="health_potion", quantity=2, chance_percent=100),
                               dict(item_id="iron_sword", quantity=1, chance_percent=0)]
            loot_path.write_text(yaml.safe_dump(loot))
            boar = yaml.safe_load((custom / "monsters/forest_wolf.yaml").read_text())
            boar.update(id="boar", name="Boar")
            (custom / "monsters/boar.yaml").write_text(yaml.safe_dump(boar))
            quest = yaml.safe_load((custom / "quests/wolf_problem.yaml").read_text())
            quest.update(id="forest_watch", name="Forest Watch")
            quest["objectives"] = [dict(quest["objectives"][0], monster_id="boar", count=1),
                                   dict(quest["objectives"][0], count=2)]
            (custom / "quests/forest_watch.yaml").write_text(yaml.safe_dump(quest))
            with server(custom) as (post, _), psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True) as db:
                fighter, observer = post("players"), post("players")
                for token, name, x in [(fighter, "STRIKE", 40), (observer, "WATCH", 80)]:
                    post(f"characters/0/0/2/0/{name}", token)
                    cid, pid = db.execute("UPDATE characters SET experience=7600 WHERE name=%s RETURNING character_id,player_id",
                                          (name,)).fetchone()
                    db.execute("INSERT INTO player_positions VALUES (%s,%s,16,4)", (pid, x))
                    if token == fighter:
                        db.execute("INSERT INTO character_quests(character_id,quest_id,defeats) "
                                   "VALUES (%s,'wolf_problem',1)", (cid,))
                        entry = db.execute("INSERT INTO character_quests(character_id,quest_id) "
                                           "VALUES (%s,'forest_watch') RETURNING entry_id", (cid,)).fetchone()[0]
                poll = "play/4?fight=1&audio=1"
                self.assertTrue(post(poll, observer).startswith(b"#10010000100"))
                self.assertIn(b"The Wolf Problem 1/6", post("journal/0", fighter))
                for serial in (1, 2, 3):
                    db.execute("UPDATE characters SET attack_ready=0 WHERE name='STRIKE'")
                    shot = f"play/4/40/16?fight=1&audio=1&d=2&s={serial}"
                    response = post(shot, fighter)
                    self.assertEqual(response[10:12], b"61" if serial == 3 else b"60")
                self.assertEqual(post(shot, fighter)[10:12], b"61")  # Lost reply, same kill.
                self.assertEqual(post("inventory/0", fighter)[12:].rstrip(), b"Health Potion x2")
                self.assertEqual(post("inventory/0", observer), b"L0")
                self.assertEqual(post(poll, observer)[10:12], b"01")
                self.assertTrue(post("play/4?fight=1", observer).startswith(b"!"))
                for owner, expected in [(fighter, b"XP 24 / 3600"), (observer, b"XP 0 / 3600")]:
                    self.assertEqual(post("sheet/0?xp=1", owner)[108:].strip(), expected)
                journal = post("journal/0", fighter)
                self.assertIn(b"The Wolf Problem 2/6", journal)
                self.assertIn(b"Forest Watch 1/3", journal)
                details = post(f"quest/{entry}/0", fighter)
                self.assertIn(b"0/1 in Wolf Forest", details)
                self.assertIn(b"1/2 in Wolf Forest", details)
                self.assertNotIn(b"Ready to turn in", details)
