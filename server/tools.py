"""Dedicated tool slots: items that never take a bag slot (the light for now).

A hero with nothing in the light slot carries the starter torch. Getting a
better light from a vendor, a quest or a drop replaces the current one; a
light that is no better is not taken.
"""
from world_data.schemas import ToolDefinition

STARTER = {"light": "starter_torch"}


def tool_in(db, character_id: int, slot: str) -> str:
    row = db.execute("SELECT item_id FROM character_tools WHERE character_id = %s AND slot = %s",
                     (character_id, slot)).fetchone()
    return row[0] if row else STARTER[slot]


def light_radius(db, world, character_id: int) -> int:
    item = world.items.get(tool_in(db, character_id, "light"))
    return item.light_radius if isinstance(item, ToolDefinition) else 1


def is_upgrade(db, world, character_id: int, item) -> bool:
    current = world.items.get(tool_in(db, character_id, item.tool_slot))
    return not isinstance(current, ToolDefinition) or item.light_radius > current.light_radius


def equip(db, world, character_id: int, item) -> bool:
    """Put a tool in its slot if it is better than the one there."""
    if not is_upgrade(db, world, character_id, item):
        return False
    db.execute("""INSERT INTO character_tools (character_id, slot, item_id) VALUES (%s, %s, %s)
                  ON CONFLICT (character_id, slot) DO UPDATE SET item_id = excluded.item_id""",
               (character_id, item.tool_slot, item.id))
    return True


def light_block(db, world, character_id: int, member_ids: list[int]) -> str:
    """`*`, the caller's light radius, then one digit per listed party member."""
    return "*" + "".join(str(light_radius(db, world, cid)) for cid in [character_id, *member_ids])
