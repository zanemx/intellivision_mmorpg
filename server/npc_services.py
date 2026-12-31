"""Menus for vendors and class trainers (world NPCs with a `role`).

Vendors with `wares` sell them for coin (shop.py); the rest only greet. A trainer teaches its
class's special moves as heroes reach their levels (moves.py), and resets talents for its own class
(free while there is no money).
"""
from psycopg.types.json import Jsonb

from combat import FULL_HEALTH
import moves
import tutorial
from lakeside import services as lakeside_services
from service_orders import dialogue
from quest_dialogue import choice_key

WARES = choice_key("service/wares")
MOVES = choice_key("service/moves")
RESET = choice_key("service/reset_talents")
REVIVE = choice_key("service/revive")
LOST = choice_key("service/lost")
SKIP = choice_key("service/skip_tutorial")
SKIP_LABEL = "Skip training"
KEYS = {WARES, MOVES, RESET, REVIVE, LOST}  # SELL_FISH is the vendor's (shop.py)
REVIVE_HEALTH = FULL_HEALTH // 2  # as when a spirit reaches its body
CLASS_IDS = ("warrior", "priest", "mage")
VENDORS = ("weapon_vendor", "armor_vendor", "potion_vendor", "fishmonger")
SELL_FISH = choice_key("service/sell_fish")


def services(npc):
    options = lakeside_services(npc)
    if npc.buys_fish:
        options.append(("Sell fish", SELL_FISH))
    if npc.role in VENDORS:
        options.append(("Browse wares", WARES))
    elif npc.role == "trainer":
        options += [("Learn new moves", MOVES), ("Reset talents", RESET)]
    elif npc.role == "spirit_healer":
        options += [("I am lost, help me", LOST), ("Return to life", REVIVE)]
    return options


def respond(db, npc, character_id: int, hero_class: int, selected: str, accept: bool,
            spirit: bool = False, world=None) -> str:
    """The reply for a chosen service; `accept` confirms a reset or a revival."""
    greeting = list(npc.greeting or ())
    if selected == REVIVE and npc.role == "spirit_healer":
        return revive(db, npc, character_id, accept, spirit)
    if selected == LOST and npc.role == "spirit_healer":
        if not spirit:
            return dialogue(npc.name, ["You still live,", "child. Go in", "peace."])
        return dialogue(npc.name, ["You have died.", "Return to your body", "to live again."])
    if selected == WARES and npc.role in VENDORS:
        return dialogue(npc.name, (greeting or ["Nothing for sale yet."])[:3])
    if npc.role != "trainer" or selected not in (MOVES, RESET):
        return "BLOCKED"
    if CLASS_IDS[hero_class] != npc.trainer_class:
        return dialogue(npc.name, ["I train only", f"{npc.trainer_class}s.", "Find your own trainer."])
    if selected == MOVES:
        level, = db.execute("SELECT LEAST(level, chapter * 10) FROM characters WHERE character_id = %s",
                            (character_id,)).fetchone()
        lines, confirm = moves.learn(db, world, character_id, hero_class, level, accept)
        return dialogue(npc.name, lines, confirm)
    if not accept:
        return dialogue(npc.name, ["Forget every talent?", "Your points return", "for you to spend."], "Reset talents")
    db.execute("DELETE FROM character_talents WHERE character_id = %s", (character_id,))
    return dialogue(npc.name, ["Your talents are", "reset. Spend your", "points anew."])


def revive(db, npc, character_id: int, accept: bool, spirit: bool) -> str:
    """A spirit healer brings a spirit back to life here, leaving its body.

    For a hero who would rather not run back (to restock for the party, or
    to go elsewhere). Revives at half health and energy, as reaching the body does.
    """
    if not spirit:
        return dialogue(npc.name, ["You still live,", "child. Go in", "peace."])
    if not accept:
        return dialogue(npc.name, ["Shall I return you", "to life here, far", "from your body?"], "Return to life")
    db.execute("""UPDATE characters SET health = %s, energy = 50, corpse_area = NULL, corpse_x = NULL,
                  corpse_y = NULL, corpse_touch_ms = NULL WHERE character_id = %s AND corpse_area IS NOT NULL""",
               (REVIVE_HEALTH, character_id))
    return dialogue(npc.name, ["Rise, and walk in", "the light again."])


def offers_skip(npc, world, journal) -> bool:
    """The guide offers it between its lessons, not while one is under way or
    waiting for its reward, so those conversations open in one press."""
    if not npc.skips_tutorial:
        return False
    here = [quest for quest in tutorial.unfinished(world, journal) if quest.id in npc.quest_ids]
    return bool(here) and not any(quest.id in journal for quest in here)


def skip_tutorial(db, world, npc, cid, journal, accept):
    """Count every lesson left as finished, with no rewards. Lessons go to
    quest_first_completions, so gates and follow-ups open while the analytics
    don't mistake a skipped lesson for one that was accepted."""
    left = tutorial.unfinished(world, journal)
    if not left:  # also the answer to a confirmation sent twice
        return dialogue(npc.name, ["As you wish. The", "north gate is open.", "Good hunting!"])
    if not accept:
        return dialogue(npc.name, ["Played before? The", "gate opens now, but", "no lesson rewards."], SKIP_LABEL)
    for quest in left:
        db.execute("""INSERT INTO quest_first_completions (character_id,quest_id,entry_id) VALUES (%s,%s,%s)
                      ON CONFLICT (character_id,quest_id) DO NOTHING""",
                   (cid, quest.id, journal[quest.id].entry_id if quest.id in journal else 0))
    db.execute("DELETE FROM character_quests WHERE character_id=%s AND NOT completed AND quest_id=ANY(%s)",
               (cid, [quest.id for quest in left]))
    db.execute("DELETE FROM npc_conversations WHERE character_id=%s AND quest_id=ANY(%s)",
               (cid, [quest.id for quest in left]))
    db.execute("""INSERT INTO analytics_events (player_id,character_id,kind,detail)
                  SELECT player_id,character_id,'tutorial_skip',%s FROM characters WHERE character_id=%s""",
               (Jsonb({"lessons": len(left)}), cid))
    return dialogue(npc.name, ["As you wish. The", "north gate is open.", "Good hunting!"])
