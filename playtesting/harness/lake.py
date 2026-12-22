"""Replay two real clients attacking the east-bank wolf after a natural respawn.

Place the warrior on card (15,8) and the caster on (14,8) while the wolf is
absent. Both need time to recover. Nobody else should be near the east bank.
Swap the first attack to compare rewards while keeping movement identical.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import time

from fish import armory
from play import Pad, identifier
from record import record
from together import together
from trail import roster


def ready(hero, x):
    area, pos, hp, wolves, stamp = roster(hero)
    if time.time() - stamp > 4 or area != 5 or pos != (x, 8) or hp <= 0:
        raise RuntimeError(f"Check {hero} on the map. Expected lake ({x},8), got {area} {pos} {hp} HP")
    return hp, wolves


def fight(warrior, caster, first, prefix, video):
    a, b = (Pad(warrior[0]), warrior[1]), (Pad(caster[0]), caster[1])
    if a[0].name == b[0].name or a[1] == b[1]:
        raise ValueError("Use separate characters and clients")
    if armory(a[1])["hero_class"] != "Warrior" or armory(b[1])["hero_class"] == "Warrior":
        raise ValueError("Expected a warrior followed by a ranged hero")
    end = time.monotonic() + 200
    while time.monotonic() < end:
        a[0].check()
        b[0].check()
        hp, wolves = ready(a[1], 15)
        _, other = ready(b[1], 14)
        if wolves and other:
            if list(wolves) != [(18, 5)] or wolves != other or hp < 81:
                raise RuntimeError("Unsafe pull. Check wolf position and health before retrying.")
            break
        time.sleep(.4)
    else:
        raise RuntimeError("No matching respawn after 200 seconds")

    before = [armory(name)["experience"] for _, name in (a, b)]
    melee, ranged = (5.76, 6.17) if first == "warrior" else (6.11, 5.89)
    with ThreadPoolExecutor(max_workers=2) as pool:
        captures = [pool.submit(record, pad, 16) for pad, _ in (a, b)] if video else []
        together([(a[0], f"@{prefix}-warrior r:.13:{melee} @{prefix}-start 6:.15:.6*3 "
                          f"@{prefix}-mid 6:.15:.6*2 @{prefix}-end"),
                  (b[0], f"@{prefix}-priest +{ranged} @{prefix}-shoot 6:.15:.6*3 "
                          f"@{prefix}-mid-b 6:.15:.6*2 @{prefix}-end-b")])
        for (pad, name), xp in zip((a, b), before):
            area, pos, hp, wolves, _ = roster(name)
            print(json.dumps(dict(hero=name, area=area, pos=pos, hp=hp, living=len(wolves),
                                  xp_delta=armory(name)["experience"] - xp)), flush=True)
        for capture in captures:
            capture.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warrior", nargs=2, required=True, metavar=("PROFILE", "HERO"))
    parser.add_argument("--caster", nargs=2, required=True, metavar=("PROFILE", "HERO"))
    parser.add_argument("--first", choices=("warrior", "caster"), required=True)
    parser.add_argument("--prefix", type=identifier, required=True)
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    fight(args.warrior, args.caster, args.first, args.prefix, args.video)
