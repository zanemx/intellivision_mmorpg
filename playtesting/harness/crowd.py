"""Loopback HTTP players. Always create a new isolated database in the lab."""
from contextlib import chdir
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))
from migrate import migrate
from test_realm import server, race


def combat_pair(post, pair):
    def both(route):
        return race([lambda p=p: post(route, p) for p in pair])

    both("play/1")
    both("play/1/72/40")
    assert all(b"Drillmaster" in r for r in both("talk/1/10/5/0"))
    both("accept/1/10/5")
    assert all(b"0/1" in r for r in both("journal/0"))
    both("play/1/72/32")
    for p, (x,y) in zip(pair, [(64,16),(56,24)]):
        assert post(f"play/1/{x}/{y}", p)[1:7] == f"{x:03}{y:03}".encode()
    for serial in (1,2):
        hits = race([lambda i=i,x=x,y=y,d=d: post(f"play/1/{x}/{y}?fight=1&order=1&h=SIM{i}&s={serial}&d={d}", pair[i])
                     for i, (x,y,d) in enumerate([(64,16,3),(56,24,1)])])
        print("shared dummy", [h[10:11] for h in hits])
        time.sleep(.55)
    journals = both("journal/0")
    assert sum(b"1/1" in j for j in journals) == 1, journals
    print("Only one final-hit credit", journals)
    both("play/1/72/32")
    both("play/1/72/56")
    for p,x in zip(pair,[64,88]):
        post(f"play/1/{x}/56", p)
    def cast(i):
        x = [64,88][i]
        serial = post(f"play/1?fight=1&order=1&h=SIM{i}", pair[i])[7:10].decode()
        url = f"play/1/{x}/56?fight=1&order=1&h=SIM{i}&s={serial}&d=6"
        r = post(url, pair[i])
        return r[10:11], post(url, pair[i])[10:11]
    casts = race([lambda: cast(0), lambda: cast(1)])
    print("Simultaneous casts and identical retries", casts)
    assert all(a == b and a in (b"0",b"5") for a,b in casts)
    both("play/1/72/48")
    both("play/1/72/32")


def wave(post, dashboard, tokens):
    def call(i, step):
        route = "play/1" + (["", "/72/24", "/72/32", "/64/32", "/72/32"][step % 5])
        start = time.perf_counter()
        result = post(route, tokens[i])
        return (time.perf_counter() - start)*1000, result

    times = []
    moves = 0
    admitted = {}
    for step in range(10):
        answers = race([lambda i=i: call(i, step) for i in range(len(tokens))])
        times.extend(t for t,_ in answers)
        accepted = {i: r for i,(_,r) in enumerate(answers) if r != b"FULL"}
        assert len(accepted) == min(len(tokens),15)
        assert len({r[0] for r in accepted.values()}) == len(accepted)
        if step in (4,9):
            assert all(r[1:7] == b"072032" for r in accepted.values()), (step, accepted)
        if step % 5:
            moves += sum(r[1:7] == [b"",b"072024",b"072032",b"064032",b"072032"][step%5] for r in accepted.values())
        admitted = accepted
    assert all(len(r) == 8 * len(admitted) for r in admitted.values())
    if len(dashboard()["players"]) != len(admitted):
        time.sleep(3.1)  # Worker caches the public snapshot for three seconds.
    assert len(dashboard()["players"]) == len(admitted)
    print(json.dumps(dict(clients=len(tokens), admitted=len(admitted), full=len(tokens)-len(admitted),
                          requests=len(times), matched_moves=moves, median_ms=round(statistics.median(times),2),
                          p95_ms=round(sorted(times)[math.ceil(.95*len(times))-1],2), max_ms=round(max(times),2))))
    return admitted


def main():
    for key in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "INTV_DAY_SECONDS", "INTV_NIGHT_SECONDS"):
        os.environ.pop(key, None)
    state = ROOT / "playtesting/state/local"
    name = "wave_" + uuid4().hex[:12]
    config = dict(host=str(state), port=55374)
    with psycopg.connect(dbname="postgres", autocommit=True, **config) as db:
        db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    os.environ["INTV_DATABASE_URL"] = make_conninfo(dbname=name, **config)
    os.environ["WORLD_PATH"] = str(ROOT / "world")
    print("Local simulation database", name)
    migrate()
    with chdir(ROOT / "server"), server() as (post, dashboard):
        tokens = [post("players", b"x") for _ in range(20)]
        for i,t in enumerate(tokens):
            assert len(post(f"characters/0/0/0/0/SIM{i}", t)) == 19
        combat_pair(post, tokens[:2])
        for count in [2, 5, 10, 15, 20]:
            admitted = wave(post, dashboard, tokens[:count])
        # Let everyone except one disconnect, then admit a previously refused player.
        first = min(admitted)
        blocked = next(i for i in range(20) if i not in admitted)
        for _ in range(6):
            time.sleep(2)
            post("play/1", tokens[first])
        assert post("play/1", tokens[blocked]) != b"FULL"
        assert len(dashboard()["players"]) == 2
        print("Vacated slots reusable after presence expiry")


if __name__ == "__main__":
    main()
