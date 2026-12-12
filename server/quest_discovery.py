"""Per-hero map markers and quest unlock notices for the cartridge."""
import re

from quest_dialogue import can_offer, conversation_choices, has_offer, npc_dialogues, read_journal


def marker_for(npc, world, level, journal):
    for quest_id in conversation_choices(npc, world, level, npc_dialogues(npc, world), journal):
        quest = world.quests[quest_id]
        if has_offer(npc, quest, level, journal):
            return 1  # Available
        entry = journal[quest_id]
        if not entry.completed:
            if not entry.ready(quest):
                return 2  # In progress
            if quest.turn_in_npc_id == npc.id:
                return 3  # Ready here
            # A hand-in elsewhere can share this giver with another available quest.
    return 0


def queue_unlocks(db, areas, world, cid, level, journal, requirement_changed):
    for area in areas.values():
        for npc in area.npcs.values():
            for quest_id in npc.quest_ids:
                quest = world.quests[quest_id]
                if (quest_id not in journal and requirement_changed(quest.requirements)
                        and can_offer(npc, quest, level, journal)):
                    db.execute("""INSERT INTO quest_notices (character_id,quest_id,npc_id) VALUES (%s,%s,%s)
                                  ON CONFLICT (character_id,quest_id) DO NOTHING""", (cid, quest_id, npc.id))


def next_notice(db, areas, world, cid, previous_level, level, journal, ack):
    if ack:
        db.execute("UPDATE quest_notices SET acknowledged=true WHERE character_id=%s AND notice_id=%s "
                   "AND NOT acknowledged", (cid, ack))
    if level > previous_level:
        queue_unlocks(db, areas, world, cid, level, journal, lambda req: previous_level < req.min_level)
        db.execute("UPDATE characters SET quest_discovery_level=%s WHERE character_id=%s", (level, cid))

    pending = db.execute("""SELECT notice_id,quest_id,npc_id FROM quest_notices
                            WHERE character_id=%s AND NOT acknowledged ORDER BY notice_id""", (cid,))
    for notice_id, quest_id, npc_id in pending:
        npc, quest = world.npcs.get(npc_id), world.quests.get(quest_id)
        if npc and quest and quest_id not in journal and can_offer(npc, quest, level, journal):
            name = re.sub(r"[^ -~]", "?", npc.name.upper())
            return notice_id, f"QUEST: {name}"[:20]
        db.execute("UPDATE quest_notices SET acknowledged=true WHERE notice_id=%s", (notice_id,))
    return 0, ""


def discovery_packet(db, areas, world, player, hero_name, area_id, ack):
    hero = db.execute("""SELECT c.character_id,c.level,c.quest_discovery_level,COALESCE(p.area_id,1)
                         FROM characters c LEFT JOIN player_positions p USING (player_id)
                         WHERE c.player_id=%s AND c.active AND c.name=%s FOR UPDATE OF c""",
                      (player, hero_name)).fetchone()
    if hero is None:
        return "RESELECT"
    cid, level, previous_level, saved_area = hero
    if saved_area != area_id:
        return "RELOAD"
    journal = read_journal(db, world, cid)
    notice_id, message = next_notice(db, areas, world, cid, previous_level, level, journal, ack)
    # Three 2-bit states per printable byte; the final two unused cells stay zero.
    packed = [0] * 74
    for (col, row), npc in areas[area_id].npcs.items():
        cell = row * 20 + col
        packed[cell // 3] |= marker_for(npc, world, level, journal) << (2 * (cell % 3))
    return f"Q{area_id:02d}{notice_id:010d}{message:<20}" + "".join(chr(33 + b) for b in packed)
