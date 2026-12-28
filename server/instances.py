"""Instances: each party gets its own copy of an instanced zone's rooms.

A zone whose rules say `instance: true` (the Haunted Cellar) is played in
copies. Walking in from outside the zone puts the hero in the newest live copy
held by the hero or a party member, or in a fresh one. Inside, heroes see only
heroes in the same copy, and its monsters are saved apart from every other
copy's (see `store_key`). A copy stays alive for INSTANCE_IDLE_SECONDS after
anyone last stood in it; after that, walking in starts over with every monster
back. Leaving does not end it, so a party can step out, or run back from the
graveyard, and find the fights where it left them.
"""
INSTANCE_IDLE_SECONDS = 30 * 60
INSTANCE_STRIDE = 100_000  # store keys: area + 1000 per chapter + this per copy


def store_key(area_id: int, chapter: int, instance_id: int) -> int:
    """Where a room's monsters and dummies are saved: one key per chapter and copy."""
    return area_id + 1000 * (chapter - 1) + INSTANCE_STRIDE * instance_id


def enter(db, character_id: int, zone_id: str, now: float) -> int:
    """Put the hero in its own or its party's live copy of the zone, or a new one."""
    live = db.execute("""
        SELECT i.instance_id FROM instances i JOIN characters c ON c.instance_id = i.instance_id
        WHERE i.zone_id = %s AND i.last_seen > %s AND (c.character_id = %s OR c.character_id IN (
            SELECT m.character_id FROM party_members m JOIN party_members me USING (party_id)
            WHERE me.character_id = %s))
        ORDER BY i.last_seen DESC LIMIT 1
        """, (zone_id, now - INSTANCE_IDLE_SECONDS, character_id, character_id)).fetchone()
    if live:
        instance_id = live[0]
    else:
        # Copies nobody can come back to any more take their monsters with them.
        db.execute("""DELETE FROM forest_wolves WHERE area_id >= %s AND area_id / %s IN
                      (SELECT instance_id FROM instances WHERE last_seen <= %s)""",
                   (INSTANCE_STRIDE, INSTANCE_STRIDE, now - INSTANCE_IDLE_SECONDS))
        db.execute("DELETE FROM instances WHERE last_seen <= %s", (now - INSTANCE_IDLE_SECONDS,))
        instance_id = db.execute("""INSERT INTO instances (zone_id, created_at, last_seen)
                                    VALUES (%s, %s, %s) RETURNING instance_id""", (zone_id, now, now)).fetchone()[0]
    db.execute("UPDATE characters SET instance_id = %s WHERE character_id = %s", (instance_id, character_id))
    db.execute("UPDATE instances SET last_seen = %s WHERE instance_id = %s", (now, instance_id))
    return instance_id


def touch(db, instance_id: int, now: float) -> None:
    if instance_id:
        db.execute("UPDATE instances SET last_seen = %s WHERE instance_id = %s AND last_seen < %s",
                   (now, instance_id, now - 5))
