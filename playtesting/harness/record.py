"""Record a bounded sample of emulator frames without capturing the desktop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import subprocess
import time

from fish import armory, perch
from play import Pad, BASE


def wait_for_xp(pad, hero, minimum, timeout, fish=0):
    """Use the local Armory as a read-only trigger for a short video."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pad.check()
        sheet = armory(hero)
        if sheet["experience"] >= minimum and (not fish or perch(sheet) >= fish):
            return
        time.sleep(2)
    raise RuntimeError(f"Timed out waiting for {hero} at {minimum} XP")


def record(pad, seconds, fps=8):
    if seconds < 1 or not 1 <= fps <= 60:
        raise ValueError("Expected a positive duration and 1–60 fps")
    pad.check()
    filename = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + pad.name + ".mp4"
    destination = BASE / "recordings" / filename
    stamps = []
    with subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "rawvideo",
                           "-pix_fmt", "rgb24", "-s", "640x480", "-r", str(fps), "-i", "-",
                           "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p", "-crf", "19",
                           str(destination)], stdin=subprocess.PIPE) as encoder:
        start = time.monotonic()
        heartbeat = pad.frame[12:16]
        try:
            for i in range(seconds * fps):
                if i and i % fps == 0:
                    if heartbeat == pad.frame[12:16]:
                        raise RuntimeError("Lost SDL heartbeat while recording")
                    heartbeat = pad.frame[12:16]
                frame = pad.shot()
                stamps.append(round(time.time(), 4))
                encoder.stdin.write(frame.tobytes())
                time.sleep(max(0, start + (i+1)/fps - time.monotonic()))
        finally:
            encoder.stdin.close()
    if encoder.returncode:
        raise RuntimeError("ffmpeg failed")
    destination.with_suffix(".json").write_text(json.dumps(dict(fps=fps, timestamps=stamps)))
    print(destination)


def together(profiles, seconds, fps):
    if not profiles or len(profiles) > 20 or len(set(profiles)) != len(profiles):
        raise ValueError("Use one to twenty distinct profiles")
    pads = [Pad(name) for name in profiles]
    with ThreadPoolExecutor(max_workers=len(pads)) as pool:
        runs = [pool.submit(record, pad, seconds, fps) for pad in pads]
        for run in runs:
            run.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("profile")
    parser.add_argument("seconds", type=int)
    parser.add_argument("--also", action="append", default=[], metavar="PROFILE",
                        help="Record another running profile at the same time")
    parser.add_argument("--fps", type=int, default=8)
    parser.add_argument("--when-xp", nargs=2, metavar=("HERO", "MINIMUM"))
    parser.add_argument("--perch", type=int, default=0, help="Also require this many Yellow Perch")
    parser.add_argument("--timeout", type=int, default=600, help="Maximum wait for XP, in seconds")
    args = parser.parse_args()
    if args.perch < 0 or (args.perch and not args.when_xp):
        parser.error("--perch needs --when-xp and a non-negative count")
    if args.when_xp:
        name, xp = args.when_xp
        wait_for_xp(Pad(args.profile), name, int(xp), args.timeout, args.perch)
    together([args.profile, *args.also], args.seconds, args.fps)
