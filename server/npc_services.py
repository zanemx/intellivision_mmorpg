"""Menus for vendors and class trainers (world NPCs with a `role`).

Vendors have nothing to sell until Lelia has coin. A trainer will teach new
moves as heroes reach their levels, and resets talents for its own class
(free while there is no money).
"""
from lakeside import dialogue, services as lakeside_services
from quest_dialogue import choice_key

WARES = choice_key("service/wares")
MOVES = choice_key("service/moves")
RESET = choice_key("service/reset_talents")
KEYS = {WARES, MOVES, RESET}
CLASS_IDS = ("warrior", "priest", "mage")


def services(npc):
    options = lakeside_services(npc)
    if npc.role in ("weapon_vendor", "armor_vendor"):
        options.append(("Browse wares", WARES))
    elif npc.role == "trainer":
        options += [("Learn new moves", MOVES), ("Reset talents", RESET)]
    return options


def respond(db, npc, character_id: int, hero_class: int, selected: str, accept: bool) -> str:
    """The reply for a chosen service; `accept` confirms a reset."""
    greeting = list(npc.greeting or ())
    if selected == WARES and npc.role in ("weapon_vendor", "armor_vendor"):
        return dialogue(npc.name, (greeting or ["Nothing for sale yet."])[:3])
    if npc.role != "trainer" or selected not in (MOVES, RESET):
        return "BLOCKED"
    if CLASS_IDS[hero_class] != npc.trainer_class:
        return dialogue(npc.name, ["I train only", f"{npc.trainer_class}s.", "Find your own trainer."])
    if selected == MOVES:
        return dialogue(npc.name, ["No new moves yet.", "Come back as you", "grow stronger."])
    if not accept:
        return dialogue(npc.name, ["Forget every talent?", "Your points return", "for you to spend."], "Reset talents")
    db.execute("DELETE FROM character_talents WHERE character_id = %s"
               " AND chapter = current_chapter(character_id)", (character_id,))
    return dialogue(npc.name, ["Your talents are", "reset. Spend your", "points anew."])
