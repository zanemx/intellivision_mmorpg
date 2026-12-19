"""Local read-only checkpoints. Do not store credentials, player IDs or live data."""
import json
import time
import psycopg
from realm import ROOT, STATE

last = {}
with psycopg.connect(host=str(STATE), port=55374, dbname="field", autocommit=True) as db:
    db.read_only = True
    with (ROOT / "playtesting/logs/progress.jsonl").open("a", buffering=1) as log:
        while True:
            for row in db.execute("""SELECT name, level, experience, gold, fish_caught, fishing_level,
                        home_map_id, ARRAY(SELECT quest_id FROM character_quests q
                        WHERE q.character_id=c.character_id AND completed ORDER BY entry_id)
                        FROM characters c ORDER BY name"""):
                if last.get(row[0]) != row:
                    print(json.dumps([round(time.time(), 3), *row]), file=log)
                    last[row[0]] = row
            time.sleep(.5)
