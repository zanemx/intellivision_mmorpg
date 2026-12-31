"""Select an NPC conversation and bind ROM follow-up requests to that quest."""
from hashlib import sha256
import re
from typing import NamedTuple

from psycopg.types.json import Jsonb

from inventory import delivery_stacks, item_stacks
from quest_progress import objective_key, objective_totals, saved_counts


TRAINED = "@trained/"  # journal keys for trainings, outside the quest ID alphabet


class JournalState(NamedTuple):
    quest_id: str
    entry_id: int
    defeats: int
    completed: bool
    objective_counts: dict
    carried: dict[str, int]
    completed_before: bool = False

    def ready(self, quest):
        counts = saved_counts(quest.id, self.objective_counts, self.defeats)
        return all(done == need for done, need in objective_totals(quest, counts, self.carried))


def read_journal(db, world, cid, *, for_update=False):
    sql = """SELECT quest_id,entry_id,defeats,completed,objective_counts
             FROM character_quests WHERE character_id=%s"""
    rows = db.execute(sql + (" FOR UPDATE" if for_update else ""), (cid,)).fetchall()
    active_ids = [quest_id for quest_id, _, _, completed, _ in rows if not completed]
    carried = delivery_stacks(db, world, cid, active_ids, for_update=for_update)
    journal = {row[0]: JournalState(*row, carried=carried) for row in rows}
    history = db.execute("SELECT quest_id,entry_id FROM quest_first_completions WHERE character_id=%s", (cid,))
    for quest_id, first_entry in history:
        if quest_id in journal:
            journal[quest_id] = journal[quest_id]._replace(completed_before=True)
        else:
            # A hero can abandon a repeat and still qualify for its follow-ups.
            journal[quest_id] = JournalState(quest_id, first_entry, 0, True, {}, {}, completed_before=True)
    # Trainings count as finished pseudo-quests for requirements.trained.
    trained, = db.execute("SELECT fishing_trained FROM characters WHERE character_id=%s", (cid,)).fetchone()
    if trained:
        journal[TRAINED + "fishing"] = JournalState(TRAINED + "fishing", 0, 0, True, {}, {})
    return journal


def initial_counts(db, world, cid, quest):
    import tutorial  # It builds on this module's selectors.
    # Snapshot once. Future grants add credit, and spending items keeps it.
    goals = [obj for obj in quest.objectives if obj.type == "collect" and obj.include_owned]
    stacks = item_stacks(db, cid, {obj.item_id for obj in goals}, for_update=True)
    owned = {objective_key(obj): min(stacks[obj.item_id], obj.count)
             for obj in goals if obj.item_id in stacks}
    return {**owned, **tutorial.already_done(db, world, cid, quest)}


def can_offer(npc, quest, level, journal):
    requirements = quest.requirements
    return (quest.id in npc.quest_ids and level >= requirements.min_level
            and all(key in journal and (journal[key].completed or journal[key].completed_before)
                    for key in requirements.completed_quest_ids)
            and all(TRAINED + skill in journal for skill in requirements.trained))


def has_offer(npc, quest, level, journal):
    entry = journal.get(quest.id)
    return (entry is None or (entry.completed and quest.repeatable)) and can_offer(npc, quest, level, journal)


def npc_dialogues(npc, world):
    conversations = (world.dialogue[key] for key in npc.dialogue_ids)
    return {dialogue.quest_id: dialogue for dialogue in conversations}


def conversation_choices(npc, world, level, dialogues, journal, *, include_completed=True):
    # Equal priorities retain the NPC's authored dialogue order.
    choices = []
    for quest_id in dialogues:
        quest = world.quests[quest_id]
        entry = journal.get(quest_id)
        speech = any(obj.type == "speak_to" and obj.npc_id == npc.id for obj in quest.objectives)
        needs_speech = speech and entry and not entry.completed and not entry.objective_counts.get(f"speak_to/{npc.id}")
        if quest_id not in npc.quest_ids and quest.turn_in_npc_id != npc.id and not needs_speech:
            continue
        if has_offer(npc, quest, level, journal):
            priority = (1, quest.requirements.min_level, 0)
        elif entry is None:
            continue
        elif entry.completed:
            priority = (0, 0, 0)
        elif npc.id == quest.turn_in_npc_id and entry.ready(quest):
            priority = (3, 0, 0)
        elif needs_speech:
            priority = (2, 0, 0)
        else:
            priority = (1, quest.requirements.min_level, 1)
        choices.append((priority, quest_id))
    choices.sort(key=lambda choice: choice[0], reverse=True)
    current = [quest_id for priority, quest_id in choices if priority[0]]
    if current or not include_completed:
        return current
    return [quest_id for _, quest_id in choices[:1]]


def menu_field(text: str) -> str:
    return re.sub(r"[^ -~]", "?", text)[:20].ljust(20)


def choice_menu(title, options, page):
    start = page * 3
    visible = options[start:start + 3]
    if not visible:
        return "BLOCKED"
    labels = "".join(menu_field(label) for label, _ in visible)
    keys = "".join(key for _, key in visible)
    return ("C" + menu_field(title) + labels.ljust(60) + keys.ljust(36)
            + str(int(start + 3 < len(options))) + "   ")


def choice_key(quest_id):
    # Carry a fixed-width selector through the cartridge's 121-byte talk packet.
    return sha256(quest_id.encode("ascii")).hexdigest()[:12].upper()


def resolve_conversation(db, world, npc, cid, level, journal, page, accept, selected=None):
    dialogues = npc_dialogues(npc, world)
    multiple = bool(npc.additional_dialogue_ids)
    bind = multiple or any(world.quests[key].repeatable for key in dialogues)
    starting = page == 0 and not accept
    reading_offer = starting
    if starting:
        choices = conversation_choices(npc, world, level, dialogues, journal)
        if selected is None:
            quest_id = next(iter(choices), None)
        else:
            matches = [key for key in choices if choice_key(key) == selected]
            if len(matches) != 1:
                return None, None
            quest_id = matches[0]
    elif bind:
        pin = db.execute("SELECT quest_id,entry_id FROM npc_conversations WHERE character_id=%s AND npc_id=%s",
                         (cid, npc.id)).fetchone()
        if pin and pin[0] in dialogues:
            quest_id, previous_entry = pin
            current = journal.get(quest_id)
            if previous_entry is not None and (not current or current.entry_id != previous_entry):
                return None, None
            reading_offer = previous_entry is None
        elif multiple or pin:
            return None, None
        else:
            quest_id = world.dialogue[npc.dialogue_id].quest_id
    else:
        quest_id = world.dialogue[npc.dialogue_id].quest_id

    if selected is not None and (quest_id is None or choice_key(quest_id) != selected):
        return None, None
    if quest_id is None:
        if bind:
            db.execute("DELETE FROM npc_conversations WHERE character_id=%s AND npc_id=%s", (cid, npc.id))
        return None, None

    entry = journal.get(quest_id)
    quest = world.quests[quest_id]
    repeat_offer = reading_offer and entry is not None and entry.completed and quest.repeatable
    if (entry is None or repeat_offer) and not can_offer(npc, quest, level, journal):
        if starting and entry:
            repeat_offer = False  # The hero can still read their completed dialogue.
        else:
            return None, None
    if repeat_offer:
        if accept:
            db.execute("""INSERT INTO quest_first_completions (character_id,quest_id,entry_id)
                          VALUES (%s,%s,%s) ON CONFLICT (character_id,quest_id) DO NOTHING""",
                       (cid, quest_id, entry.entry_id))
            db.execute("DELETE FROM character_quests WHERE character_id=%s AND quest_id=%s AND completed",
                       (cid, quest_id))
        entry = None
    if accept:
        if quest_id not in npc.quest_ids:
            return None, None
        if entry is None:
            row = db.execute("""
                INSERT INTO character_quests (character_id,quest_id,objective_counts) VALUES (%s,%s,%s)
                RETURNING quest_id,entry_id,defeats,completed,objective_counts
            """, (cid, quest_id, Jsonb(initial_counts(db, world, cid, quest)))).fetchone()
            entry = JournalState(*row, carried={})
    if bind and (starting or accept):
        db.execute("""
            INSERT INTO npc_conversations (character_id,npc_id,quest_id,entry_id) VALUES (%s,%s,%s,%s)
            ON CONFLICT (character_id,npc_id) DO UPDATE SET quest_id=excluded.quest_id,entry_id=excluded.entry_id
        """, (cid, npc.id, quest_id, entry.entry_id if entry else None))
    return dialogues[quest_id], entry
