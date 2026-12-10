"""Per-acceptance progress shared by the journal, combat, and turn-in."""
from psycopg.types.json import Jsonb


def objective_key(obj):
    return f"{obj.type.value}/{obj.monster_id}/{obj.zone_id}"


# Keep the original counter authoritative for existing saves and older realms.
WOLF_OBJECTIVE = "defeat/forest_wolf/wolf_forest"


def saved_counts(quest_id, counts, defeats):
    if quest_id == "wolf_problem":
        return {**counts, WOLF_OBJECTIVE: defeats}
    return counts


def objective_totals(quest, counts):
    return [(min(counts.get(objective_key(obj), 0), obj.count), obj.count)
            for obj in quest.objectives]


def credit_defeat(db, world, cid, monster_id, zone_id):
    key = f"defeat/{monster_id}/{zone_id}"
    rows = db.execute("""SELECT quest_id,objective_counts,defeats FROM character_quests
                         WHERE character_id=%s AND NOT completed FOR UPDATE""", (cid,))
    for quest_id, counts, defeats in rows:
        definition = world.quests.get(quest_id)
        if definition is None:
            continue
        target = max((obj.count for obj in definition.objectives if objective_key(obj) == key), default=0)
        current = saved_counts(quest_id, counts, defeats).get(key, 0)
        if current >= target:
            continue
        if quest_id == "wolf_problem" and key == WOLF_OBJECTIVE:
            defeats = current + 1
        else:
            counts[key] = current + 1
        db.execute("""UPDATE character_quests SET objective_counts=%s,defeats=%s
                      WHERE character_id=%s AND quest_id=%s""", (Jsonb(counts), defeats, cid, quest_id))
