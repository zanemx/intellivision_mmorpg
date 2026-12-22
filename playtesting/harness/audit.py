"""Reconcile room visits, individual gates and NPC contact from local ROM logs."""
import argparse
from collections import Counter
import json
from pathlib import Path
from urllib.parse import parse_qs

import yaml

from metrics import readings
from trail import MAPS, WORLD, BASE


def inventory():
    ids = {room["id"]: area for area, room in MAPS.items()}
    gates = set()
    for area, room in MAPS.items():
        for gate in room["transitions"]:
            pos = gate["at"]
            gates.add((area, pos["x"], pos["y"], ids[gate["to_map_id"]]))
    npcs = {}
    for path in (WORLD / "npcs").glob("*.yaml"):
        npc = yaml.safe_load(path.read_text())
        pos = npc["position"]
        npcs[ids[npc["map_id"]], pos["x"], pos["y"]] = npc["name"]
    return gates, npcs


def audit(events):
    gates, npcs = inventory()
    visits, crossed, contacts, pending = set(), set(), set(), {}
    statuses = Counter()
    for e in events:
        if not e["path"].startswith("/v1/"):
            continue
        statuses[e["status"]] += 1
        if e["status"] != 200:
            continue
        action, *params = e["path"].split("/")[2:]
        name = parse_qs(e["query"]).get("h", [None])[0]
        if action == "talk":
            contacts.add(tuple(map(int, params[:3])))
        if name and action == "cross":
            area, x, y, dest = map(int, params)
            pending[name] = (area, x // 8, y // 8, dest), e["t"]
        if name and action == "play" and e.get("reply", "").startswith("%"):
            area = int(params[0])
            visits.add(area)
            if name in pending:
                route, start = pending.pop(name)
                if route[-1] == area and 0 <= e["t"] - start < 15:
                    crossed.add(route)
    return dict(rooms=len(visits.intersection(MAPS)), rooms_total=len(MAPS),
                missing_rooms=sorted(set(MAPS) - visits),
                contacted=len(contacts.intersection(npcs)), npcs_total=len(npcs),
                missing_npcs=sorted(npcs[key] for key in set(npcs) - contacts),
                gates=len(crossed & gates), gates_total=len(gates),
                missing_gates=sorted(gates - crossed), unexpected=sorted(crossed - gates),
                statuses=dict(statuses))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", default=BASE / "logs/requests.jsonl", type=Path)
    print(json.dumps(audit(readings(parser.parse_args().requests))))
