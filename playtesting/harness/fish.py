"""Cast from a bank in the ROM. Stop at a bag target or after a fixed budget."""
import argparse
import json
from time import time
from urllib.request import build_opener, ProxyHandler

from play import Pad


local = build_opener(ProxyHandler({}))


def armory(hero):
    if not hero.isalnum():
        raise ValueError(hero)
    with local.open(f"http://127.0.0.1:28743/v1/armory/{hero}", timeout=4) as req:
        result = json.load(req)
    if result["name"] != hero:
        raise ValueError("Unexpected Armory profile")
    return result


def perch(sheet):
    return next((i["quantity"] for i in sheet["inventory"] if i["name"] == "Yellow Perch"), 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("profile")
    parser.add_argument("hero")
    parser.add_argument("goal", type=int)
    parser.add_argument("--casts", type=int, default=75)
    args = parser.parse_args()
    pad = Pad(args.profile)
    for cast in range(args.casts):
        n = perch(armory(args.hero))
        print(f"Cast {cast}: {n} perch", flush=True)
        if n >= args.goal:
            break
        pad.check()
        pad.key("e", .19, 4.85)
        pad.shot().save(pad.folder / f"{time():.3f}-cast.png")
