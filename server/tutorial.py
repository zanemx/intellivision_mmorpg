"""The new player tutorial: lessons are quests (`tutorial: true` in world/quests).

A lesson's `practice` objectives count things the hero does with the controls:
opening the bag, wearing gear, setting a Home. The server sees each of them
in the request it already answers, so no cartridge needs to change. `did`
records one and shows a short message at the lower left. Skipping the lessons
is a service of the guide NPC (npc_services.skip_tutorial).
"""
from quest_progress import credit_objective, objective_key, objective_totals

# What the journal calls each action, wrapped to the 20-column screen.
ACTIONS = {
    "read_journal": "Read this quest: KEY 1",
    "open_character": "See your hero: KEY 7",
    "open_map": "Open the map: KEY 8",
    "open_bag": "Open your bag: KEY 9",
    "equip_item": "Equip something from your bag",
    "use_item": "Use a potion from your bag",
    "second_stance": "Change stance (KEY 5), then attack",
    "set_home": "Set an inn as your Home",
    "sell_goods": "Sell something to an innkeeper",
    "buy_item": "Buy something from a vendor",
    "open_party": "Open the party screen: KEY 0",
    "quick_chat": "Say a quick phrase: KEY 0",
    "spend_talent": "Spend a talent point: KEY 7",
    "learn_move": "Learn a new move from your trainer",
    "use_move": "Use a special move: KEY 4, 2 or 6",
}


def notice(db, cid, message):
    """Queue a line for the lower left of the screen."""
    db.execute("""UPDATE characters SET loot_notice_id=nextval('quest_notices_notice_id_seq'), loot_message=%s
                  WHERE character_id=%s""", (message[:20], cid))


def waiting(db, world, cid, action):
    """The hero's open quests that still want this action."""
    key = f"practice/{action}"
    rows = db.execute("SELECT quest_id,objective_counts FROM character_quests WHERE character_id=%s AND NOT completed",
                      (cid,)).fetchall()
    return [quest_id for quest_id, counts in rows if quest_id in world.quests and any(
        objective_key(obj) == key and counts.get(key, 0) < obj.count for obj in world.quests[quest_id].objectives)]


def did(db, world, cid, action):
    """The hero just did `action`: credit the lessons that ask for it."""
    quests = waiting(db, world, cid, action)
    if not quests:
        return
    # Combat also locks the hero before the journal.
    db.execute("SELECT 1 FROM characters WHERE character_id=%s FOR UPDATE", (cid,))
    credit_objective(db, world, cid, f"practice/{action}")
    quest = world.quests[quests[0]]
    counts, = db.execute("SELECT objective_counts FROM character_quests WHERE character_id=%s AND quest_id=%s",
                         (cid, quest.id)).fetchone()
    totals = objective_totals(quest, counts, {})
    done = sum(have == need for have, need in totals)
    if done == len(totals):
        name = world.npcs[quest.turn_in_npc_id].name.upper().split()[-1]
        notice(db, cid, f"DONE! TALK TO {name}")
    else:
        notice(db, cid, f"LESSON: {done} OF {len(totals)} DONE")


def player_did(db, world, player, action):
    row = db.execute("SELECT character_id FROM characters WHERE player_id=%s AND active", (player,)).fetchone()
    if row:
        did(db, world, row[0], action)


def already_done(db, world, cid, quest):
    """Credit, on acceptance, for lasting steps a hero can't take twice: a
    talent or move it has learned, or the Home it has set."""
    checks = {
        "spend_talent": lambda: db.execute("SELECT 1 FROM character_talents WHERE character_id=%s LIMIT 1",
                                           (cid,)).fetchone(),
        "learn_move": lambda: any(world.skills[key].level > 1 for key, in db.execute(
            "SELECT move_id FROM character_moves WHERE character_id=%s", (cid,)).fetchall() if key in world.skills),
        "set_home": lambda: db.execute("SELECT 1 FROM characters WHERE character_id=%s AND home_map_id IS NOT NULL",
                                       (cid,)).fetchone(),
    }
    return {objective_key(obj): 1 for obj in quest.objectives
            if obj.type == "practice" and obj.action in checks and checks[obj.action]()}


def unfinished(world, journal):
    return [quest for quest in world.quests.values() if quest.tutorial
            and not (quest.id in journal and (journal[quest.id].completed or journal[quest.id].completed_before))]
