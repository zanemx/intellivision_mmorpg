"""Headless jzIntv keyboard driver and RGB capture."""
import argparse
import json
import math
import mmap
import os
from pathlib import Path
import re
import struct
import time
from PIL import Image

BASE = Path(__file__).resolve().parents[1]
KEYS = dict(r=79, l=80, d=81, u=82, e=46, c=45, quit=0)
KEYS.update({n: i for i, n in enumerate("1234567890", 30)})


def identifier(name):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(f"Invalid profile or capture name: {name!r}")
    return name


class Pad:
    def __init__(self, profile="rook"):
        self.name = identifier(profile)
        self.folder = BASE / "state/local" / profile
        self.log = BASE / "logs" / f"{profile}.jsonl"
        with (self.folder / "frame").open("rb") as f:
            self.frame = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)

    def check(self):
        prev = self.frame[12:16]
        for _ in range(20):
            time.sleep(.05)
            if prev != self.frame[12:16]:
                return
        raise RuntimeError("No SDL heartbeat for one second")

    def shot(self, name=None):
        for _ in range(100):
            version, w, h = struct.unpack_from("III", self.frame)
            if version and not version % 2:
                pixels = self.frame[16:16+w*h*3]
                if version == struct.unpack_from("I", self.frame)[0]:
                    image = Image.frombytes("RGB", (w,h), pixels)
                    if name:
                        image.save(BASE / "screenshots" / f"{identifier(name)}.png")
                    return image
            time.sleep(.01)
        raise RuntimeError("No complete frame within one second")

    def key(self, key, hold=.11, rest=.16):
        if key not in KEYS or not all(math.isfinite(n) and n >= 0 for n in (hold, rest)):
            raise ValueError(f"Invalid key or timing: {key!r} {hold!r} {rest!r}")
        with os.fdopen(os.open(self.folder / "pad", os.O_WRONLY|os.O_NONBLOCK), "wb", buffering=0) as pipe:
            code = KEYS[key]
            try:
                pipe.write(bytes([code]))
                with self.log.open("a") as out:
                    print(json.dumps(dict(t=round(time.time(),3), key=key, hold=hold, rest=rest)), file=out)
                if code:
                    time.sleep(hold)
            finally:
                if code:
                    pipe.write(bytes([code | 128]))
        time.sleep(rest)

    def run(self, sequence):
        for token in sequence.split():
            if token.startswith("@"):
                self.shot(token[1:])
            elif token.startswith("+"):
                time.sleep(float(token[1:]))
            else:
                command, _, count = token.partition("*")
                key, *times = command.split(":")
                repeat = int(count or 1)
                if repeat < 0 or len(times) > 2:
                    raise ValueError(f"Invalid key sequence: {token!r}")
                for _ in range(repeat):
                    self.key(key, *map(float, times))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-p", "--profile", default="rook")
    parser.add_argument("sequence", nargs="*")
    args = parser.parse_args()
    pad = Pad(args.profile)
    pad.check()
    pad.run(" ".join(args.sequence))
    pad.shot().save(pad.folder / "latest.png")
