"""Character-owned item stacks shared by combat, quests and the cartridge menu."""
import random
import re
import time

from quest_progress import credit_objective
from world_data.schemas import ConsumableDefinition

MEAL_DURATION_MS = 5 * 60 * 1000


def delivery_stacks(db, world, cid, quest_ids, *, for_update=False):
    items = {item for key in quest_ids if key in world.quests for item in world.quests[key].delivery_items}
    return item_stacks(db, cid, items, for_update=for_update)


def item_stacks(db, cid, items, *, for_update=False):
    if not items:
        return {}
    sql = """SELECT item_id,quantity FROM character_inventory
             WHERE character_id=%s AND item_id=ANY(%s) AND chapter = current_chapter(character_id) ORDER BY item_id"""
    return dict(db.execute(sql + (" FOR UPDATE" if for_update else ""), (cid, list(items))).fetchall())


def remove_from_stack(db, cid, item_id, quantity, amount):
    """Remove units from a locked stack and invalidate its previous handle."""
    if quantity == amount:
        db.execute("DELETE FROM character_inventory WHERE character_id=%s AND item_id=%s"
                   " AND chapter = current_chapter(character_id)", (cid, item_id))
    else:
        db.execute("""UPDATE character_inventory SET quantity=quantity-%s,handle=DEFAULT
                      WHERE character_id=%s AND item_id=%s AND chapter = current_chapter(character_id)""", (amount, cid, item_id))


def grant_item(db, world, character_id, item_id, quantity):
    db.execute("""
        INSERT INTO character_inventory (character_id, item_id, quantity) VALUES (%s, %s, %s)
        ON CONFLICT (character_id, chapter, item_id) DO UPDATE
        SET quantity = character_inventory.quantity + excluded.quantity, handle = DEFAULT
    """, (character_id, item_id, quantity))
    credit_objective(db, world, character_id, f"collect/{item_id}", quantity)


def loot_summary(world, drops):
    """Fit the most valuable material and the silver amount on the HUD."""
    silver = sum(entry.quantity for entry in drops if entry.item_id == "silver")
    items = [entry for entry in drops if entry.item_id != "silver"]
    if not items:
        return f"+{silver} SILVER"[:20]
    best = max(items, key=lambda entry: world.items[entry.item_id].rarity_rank)
    name = re.sub(r"[^ -~]", "?", world.items[best.item_id].name.upper())
    amount = f"{best.quantity} " if best.quantity > 1 else ""
    prefix = f"+{silver}S " if silver else ""
    more = f" +{len(items) - 1}" if len(items) > 1 else ""
    return (prefix + "+" + amount + name)[:20 - len(more)] + more


def grant_loot(db, world, character_id, table):
    drops = []
    for entry in table.entries:
        if random.random() * 100 < entry.chance_percent:
            grant_item(db, world, character_id, entry.item_id, entry.quantity)
            drops.append(entry)
    if drops:
        db.execute("""UPDATE characters SET loot_notice_id=nextval('quest_notices_notice_id_seq'),
                      loot_message=%s WHERE character_id=%s""",
                   (loot_summary(world, drops), character_id))


def item_label(world, item_id, suffix="", *, rarity=False):
    item = world.items.get(item_id)
    name = re.sub(r"[^ -~]", "?", item.name if item else item_id.replace("_", " "))
    prefix = str(item.rarity_code if item else 0) if rarity else ""
    width = 20 - len(prefix) - len(suffix)
    return f"{prefix}{name[:width]}{suffix}".ljust(20)


def inventory_page(db, world, player, page, rarity=False):
    rows = db.execute("""
        SELECT handle, item_id, quantity FROM character_inventory JOIN characters USING (character_id)
        WHERE player_id = %s AND active AND character_inventory.chapter = characters.chapter
        ORDER BY item_id LIMIT 5 OFFSET %s
    """, (player, page * 4)).fetchall()
    reply = [("I" if rarity else "L") + str(int(len(rows) > 4))]
    for handle, item_id, quantity in rows[:4]:
        count = str(quantity) if quantity < 1000000 else "999999+"
        label = item_label(world, item_id, f" x{count}", rarity=rarity)
        reply.append(f"{handle:010d}{label}")
    return "".join(reply)


def act_on_stack(db, world, player, handle, use):
    # Combat also writes health from the current room snapshot.
    db.execute("LOCK TABLE room_presence IN EXCLUSIVE MODE")
    stack = db.execute("""
        SELECT i.item_id, i.quantity, c.character_id, c.health, c.meal_will, c.meal_until_ms
        FROM character_inventory i JOIN characters c USING (character_id)
        WHERE c.player_id = %s AND c.active AND i.handle = %s AND i.chapter = c.chapter FOR UPDATE OF i, c
    """, (player, handle)).fetchone()
    if stack is None:
        return "Stack changed"
    item_id, quantity, character_id, health, meal_will, meal_until = stack
    message = "Discarded one"
    if use:
        item = world.items.get(item_id)
        if item_id == "fine_pole":
            return "Pole auto-equipped"
        if item_id == "fishing_bait":
            return "Auto-used per cast"
        if not isinstance(item, ConsumableDefinition):
            return "Cannot use this item"
        gained = min(item.heal_amount, 100 - health)
        now_ms = int(time.time() * 1000)
        if item.will_bonus and (meal_until <= now_ms or item.will_bonus >= meal_will):
            db.execute("""UPDATE characters SET health=health+%s,meal_will=%s,meal_until_ms=%s
                          WHERE character_id=%s""", (gained, item.will_bonus, now_ms + MEAL_DURATION_MS, character_id))
            message = f"+{gained} HP +{item.will_bonus} Will 5m"
        else:
            if gained <= 0:
                return "Health is full"
            db.execute("UPDATE characters SET health = health + %s WHERE character_id = %s",
                       (gained, character_id))
            message = f"Restored {gained} HP"
    remove_from_stack(db, character_id, item_id, quantity, 1)
    return message
