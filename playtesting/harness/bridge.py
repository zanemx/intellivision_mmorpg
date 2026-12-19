"""Time three lab clients against a natural drawbridge change.

Use the separate audience realm and its first three players. At dusk no input
is needed. At dawn A tries to walk across, B opens a menu and C observes, or
both A and B walk while C opens a menu. The cast test compares the prompt
above the submerged bridge with the water beside it. Save synchronized
original frames and a time index to the ignored state folder.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import time

from play import Pad, BASE
from together import together
from trail import roster


def boundary(mode, now):
    # The lab unsets clock overrides. Ignore a boundary too close to capture.
    start = int(now) // 1200 * 1200
    target = start + (900 if mode == "dusk" else 1200)
    return target if target - now >= 20 else target + 1200


def keys(mode, pads, lead):
    if mode == "dusk":
        return []
    if mode == "dawn":
        return [(pads[0], f"+{lead+6} d:.17:.83 d:.17:1.12 d:.17:2.65 d:.17:1.02"),
                (pads[1], f"+{lead-6.5} 9:.34:8.15 c:.34:2.4")]
    if mode == "cross":
        return [(pads[0], f"+{lead+1.3} d:.14:.68*19"),
                (pads[1], f"+{lead+1.3} d:.14:.68*19"),
                (pads[2], f"+{lead-5} 9:.34:9.25 c:.34:2.4")]
    if mode == "cast":
        face = f"+{lead-10} d:.16:"
        return [(pads[0], face + "10.12 e:.29:5"),
                (pads[1], face + "4.84 9:.34:6.7 c:.34:2.75 e:.29:5"),
                (pads[2], face + "10.12 e:.29:5")]
    raise ValueError(mode)


def verify(mode, pads):
    for name, pad in zip("ABC", pads, strict=True):
        pad.check()
        area, pos, hp, _, stamp = roster(name)
        print(name, area, pos, hp, flush=True)
        if area != 1 or hp < 1 or time.time() - stamp > 5:
            raise RuntimeError(f"Expected {name} alive on the Training Grounds map")
        if mode != "dusk" and name in "AB" and pos != (9 + int(name == "B"), 7):
            raise RuntimeError(f"Move {name} to the north bank of its lane before dawn")
        if mode == "cast" and name == "C" and pos != (11, 7):
            raise RuntimeError("Move C to the water immediately east of the bridge")


def sample(pads, target, folder, count=275):
    start = time.monotonic()
    with (folder / "index.jsonl").open("x") as out:
        for i in range(count):
            frames = [(round(time.time()-target, 4), pad.shot()) for pad in pads]
            for name, (offset, img) in zip("ABC", frames, strict=True):
                title = f"{name}-{i:03}"
                img.save(folder / (title + ".png"))
                print(json.dumps([title, offset]), file=out)
            out.flush()
            time.sleep(max(0, start+(i+1)/5-time.monotonic()))


def run(mode):
    os.environ["QA_AUDIENCE"] = "1"
    target = boundary(mode, time.time())
    print("Capturing", mode, "at Unix time", target, flush=True)
    time.sleep(max(0, target - 20 - time.time()))
    pads = [Pad(f"bench-{i:02d}") for i in range(3)]
    verify(mode, pads)
    folder = BASE / "state/local" / f"phase-{target}"
    folder.mkdir()
    lead = target - time.time()
    if not 10 < lead <= 20:
        raise RuntimeError("Missed the start of the observation window")
    sequence = keys(mode, pads, lead)
    with ThreadPoolExecutor(max_workers=2) as pool:
        video = pool.submit(sample, pads, target, folder)
        if sequence:
            together(sequence)
        video.result()
    for name in "ABC":
        print(name, roster(name)[:3])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["dusk", "dawn", "cross", "cast"])
    run(parser.parse_args().mode)
