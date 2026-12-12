"""Select an NPC conversation and bind ROM follow-up requests to that quest."""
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


def choose_quest(npc, world, level, dialogues, journal):
    # Equal priorities retain the NPC's authored dialogue order.
    choices = []
    for quest_id in dialogues:
        quest = world.quests[quest_id]
        entry = journal.get(quest_id)
        if entry and entry.completed:
            priority = (0, 0, 0)
        elif entry and npc.id == quest.turn_in_npc_id and entry.ready(quest):
            return quest_id
        elif entry or can_offer(npc, quest, level, journal):
            priority = (1, quest.requirements.min_level, int(entry is not None))
        else:
            continue
        choices.append((priority, quest_id))
    return max(choices, key=lambda choice: choice[0])[1] if choices else None


def resolve_conversation(db, world, npc, cid, level, journal, page, accept):
    dialogues = npc_dialogues(npc, world)
    multiple = bool(npc.additional_dialogue_ids)
    starting = page == 0 and not accept
    if starting:
        quest_id = choose_quest(npc, world, level, dialogues, journal)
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
