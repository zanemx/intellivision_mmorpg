"""Reconcile saved hero XP and completed controller runs without a running lab.

A delta is attributed to the level before it was earned. A gap in the
observer can combine multiple actions. Keep the delta histogram as evidence
and use input traces or video to identify which actions caused those deltas.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from statistics import median

from metrics import readings
from play import BASE, identifier


def checkpoints(records, hero):
    previous = None
    changes = Counter()
    for record in records:
        stamp, name, level, xp, gold, fish, rank, _, quests = record
        if name != hero:
            continue
        if previous is None:
            start = record
        else:
            if stamp < previous[0] or xp < previous[3] or level < previous[2]:
                raise ValueError("Check for an out-of-order capture or reused hero name")
            if xp > previous[3]:
                changes[xp - previous[3]] += 1
        row = dict(level=start[2], at=datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
                   advanced=level > start[2], seconds=round(stamp - start[0], 2),
                   initial_xp=start[3], xp=xp, changes=dict(sorted(changes.items())),
                   gold=gold, fish=fish, rank=rank, finished=len(quests))
        if row["advanced"]:
            yield row
            start = record
            changes.clear()
        previous = record
    if previous is not None and not row["advanced"]:
        yield row


def batches(events, hero):
    """Count only completed payments. A stopped attempt is visible in the trace."""
    prior = None
    paid = {}
    for e in events:
        if e["hero"] != hero:
            continue
        if e["kind"] == "paid":
            if not prior or e["xp"] - prior["xp"] != 120:
                raise ValueError("Payment does not match the preceding checkpoint")
            paid.setdefault(prior["level"], []).append(e)
        prior = e
    for level, records in paid.items():
        casts = [r["casts"] for r in records]
        seconds = sum(r["seconds"] for r in records)
        yield dict(level=level, deliveries=len(records), xp=120 * len(records),
                   casts=sum(casts), catches=sum(r["catches"] for r in records),
                   fewest=min(casts), median=median(casts), most=max(casts),
                   seconds=round(seconds, 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hero")
    parser.add_argument("--profile", type=identifier, help="Also summarize completed Reed runs")
    args = parser.parse_args()
    logs = BASE / "logs"
    with (logs / "progress.jsonl").open() as source:
        records = (json.loads(line) for line in source if line.endswith("\n"))
        for checkpoint in checkpoints(records, args.hero):
            print(json.dumps(checkpoint))
    if args.profile:
        for batch in batches(readings(logs / f"reed-{args.profile}.jsonl"), args.hero):
            print(json.dumps(batch))
