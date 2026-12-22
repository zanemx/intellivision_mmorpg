"""Test long-running progression in a real ROM through Reed's repeatable quest.

Start on solid ground at (6,6) beside the reeds at Grobers Lake after finishing
the unique quests. Face north toward the water. No other hero should be using
Reed. Each cast, acceptance and turn-in goes through the emulator controller.
Armory and the loopback realm log serve only as observers. Stop on mismatch.
"""
import argparse
import json
import time
from urllib.parse import parse_qs
from PIL import Image

from fish import armory, perch
from play import BASE, Pad
from trail import roster

LOG = BASE / "logs/requests.jsonl"
TALK = "/v1/talk/005/005/005"
ACCEPT = "/v1/accept/005/005/005"


def recent(offset):
    with LOG.open("rb") as log:
        log.seek(offset)
        return [json.loads(line) for line in log if line.endswith(b"\n")]


def ready_to_cast(frame):
    """Only repeat a missed input on the known ENTER TO FISH banner."""
    evidence = BASE.parent / "server/dashboard/public/playtesting/finkeep/bank-again.png"
    if not evidence.is_file():
        return False
    prompt = (0, 0, 416, 44)
    with Image.open(evidence) as reference:
        return frame.crop(prompt).tobytes() == reference.convert("RGB").crop(prompt).tobytes()


def assert_cast(events, name):
    casts = [e for e in events if e["path"] == "/v1/play/005/048/048"
             and parse_qs(e["query"]).get("h") == [name]
             and parse_qs(e["query"]).get("d") == ["5"]]
    if not casts:
        return None
    if len({parse_qs(e["query"]).get("s", [""])[0] for e in casts}) != 1:
        raise RuntimeError("More than one cast serial for a single keypress")
    event = casts[-1]
    reply = event.get("reply", "")
    serial = parse_qs(event["query"]).get("s", [""])[0]
    if (event["status"] != 200 or not reply.startswith("%")
            or len(reply) < 12 or reply[10] not in "05" or not serial.isdecimal()
            or reply[7:10] != f"{(int(serial)+1) % 1000:03}"):
        raise RuntimeError("Unexpected fishing response")
    return int(reply[10] == "5")


class Reed:
    def __init__(self, profile, hero):
        self.pad = Pad(profile)
        self.hero = hero
        self.checkpoint = self.pad.folder / "reed.json"
        self.log = BASE / "logs" / f"reed-{profile}.jsonl"
        self.pad.check()

    def snapshot(self, label):
        self.pad.shot().save(self.pad.folder / f"{time.time():.3f}-{label}.png")

    def save(self, kind, sheet, **extra):
        event = dict(t=round(time.time(), 3), kind=kind, hero=self.hero,
                     level=sheet["level"], xp=sheet["experience"],
                     chapter=sheet["chapter"], perch=perch(sheet), **extra)
        raw = json.dumps(event) + "\n"
        with self.log.open("a") as out:
            out.write(raw)
        temp = self.checkpoint.with_suffix(".tmp")
        temp.write_text(raw)
        temp.replace(self.checkpoint)
        print(raw, end="", flush=True)

    def at(self, x):
        area, pos, hp, _, stamp = roster(self.hero)
        if area != 5 or pos != (x, 6) or hp < 1 or time.time() - stamp > 5:
            raise RuntimeError(f"Unexpected map state: {area} {pos} {hp} HP, last poll {stamp}")

    def cast(self):
        self.at(6)
        offset = LOG.stat().st_size
        self.pad.check()
        self.pad.key("e", .19, 4.27)
        result = assert_cast(recent(offset), self.hero)
        if result is None:
            self.pad.check()
            time.sleep(1)
            self.at(6)
            result = assert_cast(recent(offset), self.hero)
        if result is None and ready_to_cast(self.pad.shot()):
            self.snapshot("missed-key")
            print("No request. Retrying once on the fishing prompt.", flush=True)
            self.pad.key("e", .28, 4.7)
            result = assert_cast(recent(offset), self.hero)
        if result is None:
            raise RuntimeError("No cast observed. Inspect the frame and the active prompt.")
        return result

    def page(self, key, kind, text):
        offset = LOG.stat().st_size
        self.pad.key(key, .21, 1.02)
        replies = [e.get("reply", "") for e in recent(offset)
                   if e["path"].startswith((TALK, ACCEPT)) and e["status"] == 200]
        if len(replies) != 1 or not replies[0].startswith(kind + "Fisherman Reed") or text not in replies[0]:
            raise RuntimeError(f"Unexpected quest page, expected {kind} {text!r}, got {replies}")
        return replies[0]

    def deliver(self, sheet):
        self.at(6)
        self.pad.key("l", .14, .55)
        self.at(5)
        menu = self.page("u", "C", "Six Yellow Perch")
        if "! Six Yellow Perch" in menu:
            self.page("e", "M", "See those reeds?")
            self.page("e", "O", "I'll cast a line.")
            self.page("e", "A", "Cast from the bank.")
            self.pad.key("e", .26, 1.9)
            self.at(5)
            menu = self.page("u", "C", "Six Yellow Perch")
        if "? Six Yellow Perch" not in menu:
            raise RuntimeError("No ready delivery. Inspect journal and bag.")
        self.page("e", "M", "Six yellow perch!")
        self.page("e", "A", "60 gold / 120 XP")
        self.snapshot("perch-reward")
        after = armory(self.hero)
        if perch(after) != perch(sheet) - 6 or after["experience"] != sheet["experience"] + 120:
            raise RuntimeError("Reward or bag delta differs from the offer.")
        self.pad.key("e", .26, 1.96)
        self.snapshot("perch-map")
        self.pad.run("r:.14:.55 u:.15:.6")
        self.at(6)
        return after

    def run(self, level, deliveries, budget):
        self.at(6)
        sheet = armory(self.hero)
        if sheet.get("chapter_capped") or sheet["chapter"] != (sheet["level"] - 1) // 10 + 1:
            raise RuntimeError("Earlier chapter selected. Stop rather than consume items without XP.")
        self.save("start", sheet)
        for _ in range(deliveries):
            if sheet["level"] >= level:
                break
            casts = catches = 0
            start = time.time()
            while perch(sheet) < 6:
                if casts >= budget:
                    self.save("limit", sheet, casts=casts, catches=catches)
                    raise RuntimeError("Cast budget exhausted")
                catches += self.cast()
                casts += 1
                sheet = armory(self.hero)
                if not casts % 20 or perch(sheet) == 6:
                    self.save("fishing", sheet, casts=casts, catches=catches)
                    self.snapshot("perch-fishing")
            sheet = self.deliver(sheet)
            self.save("paid", sheet, casts=casts, catches=catches, seconds=round(time.time() - start, 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    parser.add_argument("hero")
    parser.add_argument("--level", type=int, default=11)
    parser.add_argument("--deliveries", type=int, default=1)
    parser.add_argument("--casts", type=int, default=150, help="Maximum tries per delivery")
    args = parser.parse_args()
    driver = Reed(args.profile, args.hero)
    try:
        driver.run(args.level, args.deliveries, args.casts)
    except Exception:
        driver.snapshot("check-reed")
        raise
