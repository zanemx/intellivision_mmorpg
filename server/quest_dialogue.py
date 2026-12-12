"""Select an NPC conversation and bind ROM follow-up requests to that quest."""
from hashlib import sha256
from typing import NamedTuple

from quest_progress import objective_totals, saved_counts


class JournalState(NamedTuple):
    quest_id: str
    entry_id: int
    defeats: int
    completed: bool
    objective_counts: dict

    def ready(self, quest):
        counts = saved_counts(quest.id, self.objective_counts, self.defeats)
        return all(done == need for done, need in objective_totals(quest, counts))


def read_journal(db, cid, *, for_update=False):
    sql = """SELECT quest_id,entry_id,defeats,completed,objective_counts
             FROM character_quests WHERE character_id=%s"""
    rows = db.execute(sql + (" FOR UPDATE" if for_update else ""), (cid,))
    return {row[0]: JournalState(*row) for row in rows}


def can_offer(npc, quest, level, journal):
    requirements = quest.requirements
    return (quest.id in npc.quest_ids and level >= requirements.min_level
            and all(key in journal and journal[key].completed for key in requirements.completed_quest_ids))


def npc_dialogues(npc, world):
    conversations = (world.dialogue[key] for key in npc.dialogue_ids)
    return {dialogue.quest_id: dialogue for dialogue in conversations}


def conversation_choices(npc, world, level, dialogues, journal):
    # Equal priorities retain the NPC's authored dialogue order.
    choices = []
    for quest_id in dialogues:
        quest = world.quests[quest_id]
        entry = journal.get(quest_id)
        speech = any(obj.type == "speak_to" and obj.npc_id == npc.id for obj in quest.objectives)
        needs_speech = speech and entry and not entry.completed and not entry.objective_counts.get(f"speak_to/{npc.id}")
        if quest_id not in npc.quest_ids and quest.turn_in_npc_id != npc.id and not needs_speech:
            continue
        if entry and entry.completed:
            priority = (0, 0, 0)
        elif entry and npc.id == quest.turn_in_npc_id and entry.ready(quest):
            priority = (3, 0, 0)
        elif needs_speech:
            priority = (2, 0, 0)
        elif entry or can_offer(npc, quest, level, journal):
            priority = (1, quest.requirements.min_level, int(entry is not None))
        else:
            continue
        choices.append((priority, quest_id))
    choices.sort(key=lambda choice: choice[0], reverse=True)
    current = [quest_id for priority, quest_id in choices if priority[0]]
    return current or [quest_id for _, quest_id in choices[:1]]


def choose_quest(npc, world, level, dialogues, journal):
    return next(iter(conversation_choices(npc, world, level, dialogues, journal)), None)


def choice_key(quest_id):
    # Carry a fixed-width selector through the cartridge's 121-byte talk packet.
    return sha256(quest_id.encode("ascii")).hexdigest()[:12].upper()


def resolve_conversation(db, world, npc, cid, level, journal, page, accept, selected=None):
    dialogues = npc_dialogues(npc, world)
    multiple = bool(npc.additional_dialogue_ids)
    starting = page == 0 and not accept
    if starting:
        choices = conversation_choices(npc, world, level, dialogues, journal)
        if selected is None:
            quest_id = next(iter(choices), None)
        else:
            matches = [key for key in choices if choice_key(key) == selected]
            if len(matches) != 1:
                return None, None
            quest_id = matches[0]
    elif multiple:
        pin = db.execute("SELECT quest_id,entry_id FROM npc_conversations WHERE character_id=%s AND npc_id=%s",
                         (cid, npc.id)).fetchone()
        if not pin or pin[0] not in dialogues:
            return None, None
        quest_id, previous_entry = pin
        current = journal.get(quest_id)
        if previous_entry is not None and (not current or current.entry_id != previous_entry):
            return None, None
    else:
        quest_id = world.dialogue[npc.dialogue_id].quest_id

    if selected is not None and (quest_id is None or choice_key(quest_id) != selected):
        return None, None
    if quest_id is None:
        if multiple:
            db.execute("DELETE FROM npc_conversations WHERE character_id=%s AND npc_id=%s", (cid, npc.id))
        return None, None

    entry = journal.get(quest_id)
    if entry is None and not can_offer(npc, world.quests[quest_id], level, journal):
        return None, None
    if accept:
        if quest_id not in npc.quest_ids:
            return None, None
        if entry is None:
            row = db.execute("""
                INSERT INTO character_quests (character_id,quest_id) VALUES (%s,%s)
                RETURNING quest_id,entry_id,defeats,completed,objective_counts
            """, (cid, quest_id)).fetchone()
            entry = JournalState(*row)
    if multiple and (starting or accept):
        db.execute("""
            INSERT INTO npc_conversations (character_id,npc_id,quest_id,entry_id) VALUES (%s,%s,%s,%s)
            ON CONFLICT (character_id,npc_id) DO UPDATE SET quest_id=excluded.quest_id,entry_id=excluded.entry_id
        """, (cid, npc.id, quest_id, entry.entry_id if entry else None))
    return dialogues[quest_id], entry
