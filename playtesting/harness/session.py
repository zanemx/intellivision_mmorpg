"""Control a dedicated emulator process. A reset creates a new SD profile."""
import argparse
from contextlib import suppress
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from play import BASE, Pad, identifier


def running(folder):
    try:
        with (folder / "lock").open() as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True
    return False


def stop(profile, folder):
    if running(folder):
        Pad(profile).key("quit")
        for _ in range(100):
            if not running(folder):
                return
            time.sleep(.1)
        raise RuntimeError("Emulator did not stop. Check the launcher log.")


def start(profile, folder):
    if running(folder):
        raise RuntimeError(f"Profile {profile} is already running")
    log = BASE / "logs" / f"{profile}.log"
    with log.open("a") as output:
        launcher = subprocess.Popen(["sh", str(BASE / "harness/start.sh"), profile],
                                    stdin=subprocess.DEVNULL, stdout=output,
                                    stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(80):
        if launcher.poll() is not None:
            raise RuntimeError(f"Launch failed. Check {log}")
        with suppress(OSError, RuntimeError, ValueError):
            pad = Pad(profile)
            pad.check()
            pad.shot().save(folder / "latest.png")
            return
        time.sleep(.1)
    raise RuntimeError(f"Emulator is unresponsive. Check {log}")


def replay(pad, trace, preserve_idle=False):
    # Read once so the destination timeline can grow independently.
    events = [json.loads(line) for line in trace.read_text().splitlines() if line.strip()]
    first = time.monotonic()
    for event in events:
        if preserve_idle:
            time.sleep(max(0, first + event["t"] - events[0]["t"] - time.monotonic()))
        pad.key(event["key"], event["hold"], event["rest"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "restart", "fresh", "check", "replay"])
    parser.add_argument("profile", type=identifier)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--preserve-idle", action="store_true")
    args = parser.parse_args()
    profile = args.profile
    if args.action == "fresh":
        profile += "-" + uuid4().hex[:10]
        print(f"Creating isolated profile {profile}", file=sys.stderr)
    folder = BASE / "state/local" / profile
    if args.action in ("stop", "restart"):
        stop(profile, folder)
    if args.action in ("start", "restart", "fresh"):
        start(profile, folder)
    if args.action in ("check", "replay"):
        if not running(folder):
            raise RuntimeError(f"{profile} is offline")
        pad = Pad(profile)
        pad.check()
        if args.action == "replay":
            if not args.trace:
                parser.error("Provide --trace with recorded inputs")
            replay(pad, args.trace, args.preserve_idle)
        pad.shot().save(folder / "latest.png")
    print(profile)


if __name__ == "__main__":
    main()
