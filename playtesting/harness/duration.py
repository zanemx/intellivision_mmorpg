"""Estimate active controller time. Overlapping intervals count only once."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from itertools import chain
import json
from pathlib import Path

from metrics import readings


def summarize(inputs):
    spans = sorted((v["t"], v["t"] + v["hold"] + v["rest"]) for v in inputs
                   if v["key"] != "quit")
    if not spans:
        raise ValueError("No inputs")
    start = spans[0][0]
    end = start
    total = 0
    for first, last in spans:
        total += max(0, last - max(first, end))
        end = max(end, last)
    return dict(first_utc=datetime.fromtimestamp(start, timezone.utc).isoformat(),
                last_utc=datetime.fromtimestamp(end, timezone.utc).isoformat(),
                keys=len(spans), interaction_seconds=round(total, 1),
                elapsed_seconds=round(end - start, 1))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("traces", nargs="+", type=Path)
    traces = parser.parse_args().traces
    print(json.dumps(summarize(chain.from_iterable(map(readings, traces)))))
