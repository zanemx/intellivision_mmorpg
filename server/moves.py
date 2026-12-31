"""Special moves: which a hero knows, which key each sits on, and learning them.

Each class learns a move at levels 2, 4, 6 and on from its trainer, for
8 x level² copper; its level 1 move is known from the start. A hero has three
move keys, keypad 4, 2 and 6 (slots 0, 1 and 2). A newly learned move takes
the first free key by itself; the MOVES page (screens.py) moves it to another.
The moves themselves happen in combat.py (Forest.use_move).
"""
from coins import coins
import tutorial

CLASS_IDS = ("warrior", "priest", "mage")
KEYS = ("4", "2", "6")


def price(level: int) -> int:
    """Copper a trainer charges for a move of this level (0 for level 1)."""
    return 0 if level <= 1 else 8 * level * level


def class_moves(world, hero_class: int):
    """The class's moves in the order it learns them."""
    name = CLASS_IDS[hero_class]
    return sorted((s for s in world.skills.values() if s.hero_class == name and s.effect),
                  key=lambda s: (s.level, s.id))


def known(db, world, character_id: int, hero_class: int):
    """[(move, slot or None, ready_at)] the hero knows, by level. Level 1 moves
    are added (onto a free key) the first time anyone asks."""
    rows = {move_id: (slot, ready) for move_id, slot, ready in db.execute(
        "SELECT move_id, slot, ready_at FROM character_moves WHERE character_id = %s", (character_id,))}
    for move in class_moves(world, hero_class):
        if move.level == 1 and move.id not in rows:
            rows[move.id] = (add(db, character_id, move.id), 0)
    return [(m, rows[m.id][0], rows[m.id][1]) for m in class_moves(world, hero_class) if m.id in rows]


def add(db, character_id: int, move_id: str):
    """Record a learned move on the first free key; the key, or None."""
    taken = {slot for slot, in db.execute(
        "SELECT slot FROM character_moves WHERE character_id = %s AND slot IS NOT NULL", (character_id,))}
    slot = next((s for s in range(3) if s not in taken), None)
    db.execute("""INSERT INTO character_moves (character_id, move_id, slot) VALUES (%s, %s, %s)
                  ON CONFLICT (character_id, move_id) DO NOTHING""", (character_id, move_id, slot))
    return slot


def next_to_learn(db, world, character_id: int, hero_class: int):
    """The lowest-level move the hero hasn't learned, or None."""
    have = {m.id for m, _, _ in known(db, world, character_id, hero_class)}
    return next((m for m in class_moves(world, hero_class) if m.id not in have), None)


def learn(db, world, character_id: int, hero_class: int, level: int, accept: bool):
    """A trainer's answer: (lines, confirm label or None)."""
    move = next_to_learn(db, world, character_id, hero_class)
    if move is None:
        return ["You know every move", "I can teach for now."], None
    if move.level > level:
        return ["No new moves yet.", f"Come back at", f"level {move.level}."], None
    cost = price(move.level)
    if not accept:
        return [move.name[:20], f"for {coins(cost)}."[:20], "Shall I teach you?"], "Learn"
    copper, = db.execute("SELECT copper FROM characters WHERE character_id = %s FOR UPDATE",
                         (character_id,)).fetchone()
    if copper < cost:
        return ["You need", f"{coins(cost)} for", move.name[:20] + "."], None
    db.execute("UPDATE characters SET copper = copper - %s WHERE character_id = %s", (cost, character_id))
    slot = add(db, character_id, move.id)
    tutorial.did(db, world, character_id, "learn_move")
    where = f"It is on key {KEYS[slot]}." if slot is not None else "Give it a key: 7."
    return ["You learned", move.name[:19] + "!", where], None


def assign(db, character_id: int, move_id: str, slot: int) -> None:
    """Put a move on key `slot`, taking that key from whichever move had it."""
    db.execute("UPDATE character_moves SET slot = NULL WHERE character_id = %s AND slot = %s",
               (character_id, slot))
    db.execute("UPDATE character_moves SET slot = %s WHERE character_id = %s AND move_id = %s",
               (slot, character_id, move_id))


def on_key(db, world, character_id: int, hero_class: int, slot: int):
    """(move, ready_at) on key `slot`, or None."""
    for move, key, ready in known(db, world, character_id, hero_class):
        if key == slot:
            return move, ready
    return None
