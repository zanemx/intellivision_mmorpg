"""Per-acceptance progress shared by the journal, combat, and turn-in."""
from psycopg.types.json import Jsonb


def objective_key(obj):
    if obj.type == "break_dummy":
        return f"break_dummy/{obj.map_id}"
    if obj.type == "speak_to":
        return f"speak_to/{obj.npc_id}"
    if obj.type == "practice":
        return f"practice/{obj.action}"
    if obj.type in ("collect", "catch", "deliver"):
        return f"{obj.type.value}/{obj.item_id}"
    if getattr(obj, "map_id", None):
        return f"defeat/{obj.monster_id}/map/{obj.map_id}"
    return f"defeat/{obj.monster_id}/{obj.zone_id}"


# Keep the original counter authoritative for existing saves and older realms.
WOLF_OBJECTIVE = "defeat/forest_wolf/wolf_forest"


def saved_counts(quest_id, counts, defeats):
    if quest_id == "wolf_problem":
        return {**counts, WOLF_OBJECTIVE: defeats}
    return counts


def objective_totals(quest, counts, carried):
    remaining = dict(carried)
    totals = []
    for obj in quest.objectives:
        if obj.type == "deliver":
            available = remaining.get(obj.item_id, 0)
            done = min(available, obj.count)
            remaining[obj.item_id] = available - done
        else:
            done = min(counts.get(objective_key(obj), 0), obj.count)
        totals.append((done, obj.count))
    return totals


def credit_defeat(db, world, cid, monster_id, zone_id, map_id=None):
    finish = credit_objective(db, world, cid, f"defeat/{monster_id}/{zone_id}")
    if map_id:
        finish += credit_objective(db, world, cid, f"defeat/{monster_id}/map/{map_id}")
    return finish


def credit_objective(db, world, cid, key, quantity=1, *, only_quest=None):
    finish = []
    rows = db.execute("""SELECT quest_id,objective_counts,defeats FROM character_quests
                         WHERE character_id=%s AND NOT completed FOR UPDATE""", (cid,))
    for quest_id, counts, defeats in rows:
        if only_quest is not None and quest_id != only_quest:
            continue
        definition = world.quests.get(quest_id)
        if definition is None:
            continue
        target = max((obj.count for obj in definition.objectives if objective_key(obj) == key), default=0)
        current = saved_counts(quest_id, counts, defeats).get(key, 0)
        if current >= target:
            continue
        updated = min(current + quantity, target)
        if quest_id == "wolf_problem" and key == WOLF_OBJECTIVE:
            defeats = updated
        else:
            counts[key] = updated
        db.execute("""UPDATE character_quests SET objective_counts=%s,defeats=%s
                      WHERE character_id=%s AND quest_id=%s""", (Jsonb(counts), defeats, cid, quest_id))
        if definition.complete_on_defeat:
            totals = objective_totals(definition, saved_counts(quest_id, counts, defeats), {})
            if all(done == needed for done, needed in totals):
                finish.append(quest_id)
    return finish
