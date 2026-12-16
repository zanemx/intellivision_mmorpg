"""Per-hero map markers and quest unlock notices for the cartridge."""
import re
import time

from quest_dialogue import can_offer, conversation_choices, has_offer, npc_dialogues, read_journal


def marker_for(npc, world, level, journal):
    for quest_id in conversation_choices(npc, world, level, npc_dialogues(npc, world), journal):
        quest = world.quests[quest_id]
        if has_offer(npc, quest, level, journal):
            return 1  # Available
        entry = journal[quest_id]
        if not entry.completed:
            if quest.completes_by_talking and quest.turn_in_npc_id == npc.id:
                return 3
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
            if len(name) > 13:
                # Leave room for the name itself when the title won't fit.
                name = name.split()[-1]
            return notice_id, f"QUEST: {name}"[:20]
        db.execute("UPDATE quest_notices SET acknowledged=true WHERE notice_id=%s", (notice_id,))
    return 0, ""


def ready_sound_serial(db, world, cid, journal, previous, serial):
    # Acceptance IDs distinguish repeat runs. Compare the whole journal, even
    # when the turn-in NPC is in another area or shares a marker with a quest.
    ready = sorted(entry.entry_id for key, entry in journal.items()
                   if not entry.completed and key in world.quests and entry.ready(world.quests[key]))
    if ready != previous:
        if set(ready).difference(previous):
            serial = (serial + 1) % 64
        db.execute("UPDATE characters SET ready_quest_entries=%s, quest_ready_serial=%s WHERE character_id=%s",
                   (ready, serial, cid))
    return serial


def discovery_packet(db, areas, world, player, hero_name, area_id, ack, audio=False):
    hero = db.execute("""SELECT c.character_id,c.level,c.quest_discovery_level,COALESCE(p.area_id,1),
                                c.ready_quest_entries,c.quest_ready_serial,c.loot_notice_id,c.loot_message
                         FROM characters c LEFT JOIN player_positions p USING (player_id)
                         WHERE c.player_id=%s AND c.active AND c.name=%s FOR UPDATE OF c""",
                      (player, hero_name)).fetchone()
    if hero is None:
        return "RESELECT"
    cid, level, previous_level, saved_area, previous_ready, serial, loot_id, loot_message = hero
    if saved_area != area_id:
        return "RELOAD"
    journal = read_journal(db, world, cid)
    notice_id, message = next_notice(db, areas, world, cid, previous_level, level, journal, ack)
    if loot_id and ack == loot_id:
        db.execute("UPDATE characters SET loot_notice_id=NULL, loot_message=NULL WHERE character_id=%s", (cid,))
    elif loot_id and not notice_id:
        notice_id, message = loot_id, loot_message
    # Three 2-bit states per printable byte; the final two unused cells stay zero.
    packed = [0] * 74
    area = areas[area_id]

    def set_cell(pos, state):
        col, row = pos
        cell = row * 20 + col
        packed[cell // 3] |= state << (2 * (cell % 3))

    for pos, npc in area.npcs.items():
        set_cell(pos, marker_for(npc, world, level, journal))
    for pos, gate in area.exits.items():
        if gate.required_quest_id:
            entry = journal.get(gate.required_quest_id)
            if entry and (entry.completed or entry.completed_before):
                set_cell(pos, 1)
        else:
            # The courtyard side is a freely opening double gate, including for
            # heroes already saved outside the training grounds before the trial.
            col, row = pos
            if area.layout.rows[row][col] == "g" and any(
                area.exits.get((col + dx, row)) == gate for dx in (-1, 1)
            ):
                set_cell(pos, 1)
    if area.dummy_tiles:
        down = db.execute("""SELECT x,y FROM training_dummies
                             WHERE area_id=%s + 1000 * (current_chapter(%s) - 1)
                             AND health=0 AND respawn_at>%s""", (area_id, cid, time.time()))
        for pos in down:
            if pos in area.dummy_tiles:
                set_cell(pos, 1)
    packet = f"Q{area_id:02d}{notice_id:010d}{message:<20}" + "".join(chr(33 + b) for b in packed)
    if audio:
        packet += chr(33 + ready_sound_serial(db, world, cid, journal, previous_ready, serial))
    return packet
