"""An assisted forest circuit for the level 6–8 transitions on a ranged hero."""
import argparse
import json
import time

from fish import armory
from play import Pad, BASE
from trail import Trail


def circuit(profile, name, level, rounds):
    pad = Pad(profile)
    trail = Trail(pad, name)
    log = BASE / "logs" / f"circuit-{profile}.jsonl"

    def mark(kind, lap):
        area, pos, hp, wolves = trail.state()
        sheet = armory(name)
        result = dict(t=round(time.time(), 3), hero=name, kind=kind, lap=lap, area=area,
                      pos=pos, hp=hp, living=len(wolves), level=sheet["level"], xp=sheet["experience"])
        with log.open("a") as out:
            print(json.dumps(result), file=out)
        print(json.dumps(result), flush=True)
        trail.capture(kind)
        return sheet["level"]

    start = armory(name)
    if start["hero_class"] == "Warrior" or not 6 <= start["level"] < level <= 8:
        raise ValueError("Expected a level 6 or 7 caster working toward 7 or 8")
    for lap in range(1, rounds + 1):
        for area, dest in [(4, 7), (7, 9), (9, 8), (8, 4)]:
            before = time.monotonic()
            while True:
                current, _, hp, wolves = trail.state()
                if current != area or hp <= 0:
                    raise RuntimeError(f"Unexpected state in area {current}, {hp} HP")
                available = sum(not elite for elite in wolves.values())
                if available >= (2 if area == 9 else 3) and hp >= 52:
                    break
                if time.monotonic() - before > 215:
                    raise RuntimeError("Waited more than one respawn cycle")
                pad.check()
                time.sleep(2)
            mark("start", lap)
            trail.go(hunt=True)
            if mark("cleared", lap) >= level:
                return
            trail.go(dest=dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    parser.add_argument("hero")
    parser.add_argument("--level", type=int, default=7)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    circuit(args.profile, args.hero, args.level, args.rounds)
