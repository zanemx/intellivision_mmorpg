"""Route a real ROM by arrow and number keys. Use the same roster the ROM
receives as a position sensor. This knows the map and can see unlit wolves,
so treat its hunts as assisted play, never as unaided player discovery."""
import argparse
from collections import deque
from itertools import groupby
import json
import os
import time
from urllib.parse import parse_qs
import yaml

from play import Pad, BASE

WORLD = BASE.parent / "world"
MAPS = {m["area_id"]: m for m in (yaml.safe_load(p.read_text()) for p in (WORLD / "maps").glob("*.yaml"))}
STEPS = {"u": (0,-1), "d": (0,1), "l": (-1,0), "r": (1,0)}
ATTACK = dict(zip(STEPS, "2846"))


def xy(p):
    return p["x"], p["y"]


def floor(area):
    room = MAPS[area]
    tiles = {(x,y) for y, row in enumerate(room["terrain"]) for x,c in enumerate(row) if c in ".:S"}
    for path in (WORLD / "npcs").glob("*.yaml"):
        npc = yaml.safe_load(path.read_text())
        if npc["map_id"] == room["id"]:
            tiles.discard(xy(npc["position"]))
    return tiles


FLOORS = {area: floor(area) for area in MAPS}


def path(tiles, start, goals):
    queue = deque([(start, "")])
    seen = {start}
    while queue:
        (x,y), route = queue.popleft()
        if (x,y) in goals:
            return route
        for direction, (dx,dy) in STEPS.items():
            pos = x+dx, y+dy
            if pos not in seen and (pos in tiles or pos in goals):
                seen.add(pos)
                queue.append((pos, route + direction))
    raise ValueError((start, goals))


def roster(name):
    logfile = "audience.jsonl" if os.environ.get("QA_AUDIENCE") == "1" else "requests.jsonl"
    with (BASE / "logs" / logfile).open("rb") as log:
        log.seek(max(0, log.seek(0, 2) - 65536))
        for raw in reversed(log.readlines()):
            if not raw.endswith(b"\n") or not raw.startswith(b"{"):
                continue
            event = json.loads(raw)
            reply = event.get("reply", "")
            if not event["path"].startswith("/v1/play/") or not reply.startswith("%"):
                continue
            if parse_qs(event["query"]).get("h") != [name]:
                continue
            pack, team = reply[12:].split("!$")
            wolves = {(ord(x.upper())-65, ord(y)-65): x.islower() for x,y in zip(pack[::2], pack[1::2])}
            return (int(event["path"].split("/")[3]), tuple((ord(c)-33)//2 for c in team[8:10]),
                    int(reply[1:4]), wolves, event["t"])
    raise RuntimeError(f"No recent combat roster for {name}")


class Trail:
    def __init__(self, pad, name, reach=4):
        self.pad, self.name, self.reach = pad, name, reach
        self.pad.check()

    def capture(self, label):
        file = self.pad.folder / f"{time.time():.3f}-{label}.png"
        self.pad.shot().save(file)

    def state(self):
        area, pos, hp, wolves, t = roster(self.name)
        if time.time() - t > 5:
            self.pad.check()
            raise RuntimeError("Stale roster. Check the screen and realm log.")
        return area, pos, hp, wolves

    def walk(self, route, limit=6):
        key, keys = next(groupby(route))
        n = min(limit, len(list(keys)))
        self.pad.key(key, .115+.245*(n-1), .43)

    def go(self, target=None, dest=None, hunt=False, skip_boss=False, stop_after_first=False):
        start = self.state()[0]
        if dest:
            target = next(xy(g["at"]) for g in MAPS[start]["transitions"] if g["to_map_id"] == MAPS[dest]["id"])
        elif target is not None and target not in FLOORS[start]:
            raise ValueError(f"{target} is not open floor in area {start}. Move beside it first.")
        last = None
        pack_size = 0
        stuck = 0
        self.capture(f"area{start}")
        for _ in range(140):
            area, pos, hp, wolves = self.state()
            if area != start:
                if area == dest:
                    time.sleep(.65)
                    self.capture(f"enter{dest}")
                    return
                raise RuntimeError(f"Unexpected area {area}")
            if hp <= 0 and hunt:
                raise RuntimeError("Spirit recovery required")
            if skip_boss:
                wolves = {w: v for w, v in wolves.items() if not v}
            if stop_after_first and len(wolves) < pack_size:
                self.capture(f"kill{area}")
                return
            pack_size = len(wolves)
            status = area, pos, tuple(wolves), hp
            stuck = stuck+1 if last == status else 0
            last = status
            if stuck > 17:
                raise RuntimeError(f"No visible progress {status}")
            tiles = FLOORS[area]
            if hunt and wolves:
                shots = {}
                for x,y in wolves:
                    for key,(dx,dy) in STEPS.items():
                        for dist in range(1, self.reach+1):
                            origin = x-dx*dist, y-dy*dist
                            if origin not in tiles:
                                break
                            if origin not in wolves and (origin not in shots or dist < shots[origin][0]):
                                shots[origin] = dist, key
                if pos in shots:
                    _, key = shots[pos]
                    self.pad.key(ATTACK[key], .145, .62)
                    self.capture(f"shot{area}")
                else:
                    self.walk(path(tiles - wolves.keys(), pos, shots), 3)
                continue
            if not target or target == pos:
                self.capture(f"done{area}")
                return
            route = path(tiles, pos, {target})
            if dest and len(route) == 1:
                self.pad.key(route, .18, 3.9)
            else:
                self.walk(route[:-1] if dest else route)
        raise RuntimeError("Walk budget exhausted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-p", "--profile", default="rook")
    parser.add_argument("-n", "--name", default="ADA")
    parser.add_argument("--melee", action="store_true")
    parser.add_argument("route", nargs="*")
    args = parser.parse_args()
    run = Trail(Pad(args.profile), args.name, 1 if args.melee else 4)
    for cmd in args.route:
        print(cmd, run.state(), flush=True)
        if cmd in ("hunt","ordinary","one"):
            run.go(hunt=True, skip_boss=cmd != "hunt", stop_after_first=cmd == "one")
        elif cmd.isdecimal():
            run.go(dest=int(cmd))
        elif "," in cmd:
            run.go(tuple(map(int,cmd.split(","))))
        else:
            run.pad.run(cmd)
    print(run.state())
