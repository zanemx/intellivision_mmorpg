"""Report play latency from the local audience run, without credentials or raw packets."""
import argparse
import json
import math
from pathlib import Path
from statistics import median
from urllib.parse import parse_qs


def summarize(checkpoints, requests):
    start = None
    for event in checkpoints:
        if event["action"] == "start":
            start = event
        if not start or event["action"] != "move" or event["clients"] != start["clients"]:
            continue
        sample = [r for r in requests if start["t"] <= r["t"] <= event["t"]
                  and r["path"].startswith("/v1/play/")]
        times = sorted(r["ms"] for r in sample)
        if not times:
            raise ValueError("No play requests within the cohort window")
        movers = {parse_qs(r["query"])["h"][0] for r in sample if r["path"].count("/") == 5}
        yield dict(clients=event["clients"], admitted=event["online"],
                   waiting=event["clients"]-event["online"], moving_profiles=len(movers),
                   play_requests=len(sample), full_replies=sum(r.get("reply") == "FULL" for r in sample),
                   median_ms=round(median(times),2), p95_ms=times[math.ceil(.95 * len(times))-1],
                   max_ms=times[-1])
        start = None


def readings(path):
    with path.open() as log:
        for line in log:
            if line.startswith("{") and line.endswith("\n"):
                yield json.loads(line)


if __name__ == "__main__":
    logs = Path(__file__).resolve().parents[1] / "logs"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=logs / "bench.log")
    parser.add_argument("--requests", type=Path, default=logs / "audience.jsonl")
    args = parser.parse_args()
    for row in summarize(readings(args.bench), list(readings(args.requests))):
        print(json.dumps(row))
