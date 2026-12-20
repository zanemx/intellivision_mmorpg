"""Bounded, incremental jzIntv cohorts on the separate loopback audience realm."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

from play import Pad, BASE
from session import running, start, stop

STATE = BASE / "state/local"
ORIGIN = "http://127.0.0.1:28744"
local = build_opener(ProxyHandler({}))


def profile(index):
    return f"bench-{index:02}"


def has_hero(index):
    """A realm credential can exist even if creation was interrupted."""
    hero = "ABCDE"[index % 5] + " ABC"[index // 5].strip()
    try:
        with local.open(f"{ORIGIN}/v1/armory/{hero}", timeout=5) as response:
            if json.load(response).get("name") != hero:
                raise RuntimeError(f"Unexpected audience character for {hero}")
    except HTTPError as error:
        if error.code == 404:
            return False
        raise
    # Key 16 + realm 1. Check existence only, never read the credential.
    key = (STATE / "profiles/intellivision-mmorpg/profiles" / profile(index) /
           "http_127.0.0.1_28744/FujiNet/494d0111.key")
    if not key.is_file():
        raise RuntimeError(f"Existing hero {hero} has no corresponding bench profile")
    return True


def launch(index):
    name = profile(index)
    folder = STATE / name
    if running(folder):
        return
    existing = has_hero(index)
    start(name, folder)
    pad = Pad(name)
    pad.run("+2.2 e:.22:.6 c:.22:1.4 e:.26:2.4")
    pad.shot().save(folder / "slots.png")
    if not existing:
        # First dial starts at A. Later dials start blank. A..E, AA..EA, AB..EB, AC..EC.
        pad.run(f"u:.15:.19*{index % 5}")
        if index >= 5:
            pad.run(f"r:.15:.19 u:.15:.19*{index // 5}")
        pad.shot().save(folder / "name.png")
        pad.run("e:.17:.28 d:.16:.22*4 e:.27:2.75")
        pad.shot().save(folder / "created.png")
    pad.run("e:.3:4.3")
    pad.shot().save(folder / "entered.png")


def client(index, action, count):
    name = profile(index)
    if action == "start":
        launch(index)
    elif action == "stop":
        stop(name, STATE / name)
        return
    pad = Pad(name)
    pad.check()
    if action == "move":
        pad.run("l:.72:.9 r:.72:1.4")
    pad.shot().save(pad.folder / f"{action}-{count}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "move", "check", "stop"))
    parser.add_argument("count", type=int, choices=range(1,21))
    args = parser.parse_args()
    os.environ["QA_AUDIENCE"] = "1"
    if args.action != "stop":
        with local.open(ORIGIN + "/readyz", timeout=5) as result:
            if json.load(result)["status"] != "ready":
                raise RuntimeError("Local audience realm is offline")
    with ThreadPoolExecutor(max_workers=5 if args.action == "start" else args.count) as workers:
        list(workers.map(lambda i: client(i, args.action, args.count), range(args.count)))
    if args.action != "stop":
        time.sleep(3.2)
        password = (STATE / "dashboard-28744.key").read_text().strip()
        snapshot = Request(ORIGIN + "/v1/dashboard", headers={"Authorization": "Bearer " + password})
        with local.open(snapshot, timeout=10) as result:
            data = json.load(result)
        print(json.dumps(dict(t=time.time(), clients=args.count, action=args.action, heroes=data["heroes"],
                              online=len(data["players"]), names=[p["name"] for p in data["players"]])))
