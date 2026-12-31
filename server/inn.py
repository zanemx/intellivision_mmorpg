"""Innkeeper services and the game menu's Return Home command."""
from collections import Counter

from coins import coins
from inventory import remove_from_stack
from quest_dialogue import choice_key, choice_menu, menu_field
import service_orders
from service_orders import dialogue
import tutorial
from world import CARD, HERO_HEIGHT, HERO_WIDTH

SELL = choice_key("service/sell")
TRAVEL = "@home"  # Outside the world NPC ID alphabet.
HOME_COOLDOWN_MINUTES = 10


def sale_stacks(db, world, cid, allowed=None):
    """Reserve deliveries already promised to quest givers. Worn gear lives elsewhere.

    `allowed(item)` narrows the goods (a fishmonger buys only fish)."""
    reserved = Counter()
    for key, in db.execute("SELECT quest_id FROM character_quests WHERE character_id=%s AND NOT completed", (cid,)):
        if key in world.quests:
            reserved.update(world.quests[key].delivery_items)
    for key, handle, quantity in db.execute("""
            SELECT item_id,handle,quantity FROM character_inventory
            WHERE character_id=%s ORDER BY item_id FOR UPDATE""", (cid,)):
        item = world.items.get(key)
        if item and item.sell_price and quantity > reserved[key] and (allowed is None or allowed(item)):
            yield item, handle, quantity, quantity - reserved[key]


def sale_selection(selected, qty):
    """Bind the preview and its retry receipt to both the stack and the exact count."""
    return f"{selected}/{qty}" if qty else selected


def services(db, npc, cid, home):
    revision = service_orders.begin(db, cid, npc.id)
    if home == npc.map_id:  # already home: nothing to set
        return [("Sell goods", SELL)]
    return [("Set as Home", choice_key(f"home/{revision}/{npc.map_id}")), ("Sell goods", SELL)]


def innkeeper(db, world, npc, cid, copper, home, selected, page, accept, qty=None):
    """The caller has verified the living hero is beside this innkeeper."""
    room = world.maps[npc.map_id]
    if not accept and not qty and selected == SELL:
        revision = service_orders.begin(db, cid, npc.id)
        options = sale_options(db, world, cid, revision)
        if not options:
            return dialogue(npc.name, ["Nothing to sell.", "I keep quest goods", "in your bag."])
        return choice_menu(f"Sell  {coins(copper)}"[:20], options, page)

    order = service_orders.current(db, cid, npc.id)
    if not order or page or not selected:
        return "BLOCKED"
    revision, preview, receipt = order
    selection = sale_selection(selected, qty)
    if receipt:
        return receipt if selection == preview else "BLOCKED"
    if accept and selection != preview:
        return "BLOCKED"

    if not qty and selected == choice_key(f"home/{revision}/{room.id}"):
        if home == room.id:
            return dialogue(npc.name, ["Welcome home!", room.name, "is your Home."])
        if not accept:
            service_orders.remember(db, cid, selected)
            return dialogue(room.name, ["Make this inn", "your new Home?",
                                        "Replaces old Home." if home else ""], "Yes")
        db.execute("UPDATE characters SET home_map_id=%s WHERE character_id=%s", (room.id, cid))
        tutorial.did(db, world, cid, "set_home")
        reply = dialogue(npc.name, ["Welcome home!", room.name, "is now your Home."])
        service_orders.remember(db, cid, selected, reply)
        return reply

    reply = sell(db, world, npc, cid, copper, revision, selected, accept, qty=qty)
    if reply:
        return reply
    return dialogue(npc.name, ["Goods changed.", "Please ask again."])


def sale_options(db, world, cid, revision, allowed=None):
    options = []
    for item, handle, _, count in sale_stacks(db, world, cid, allowed):
        suffix = f" x{count}" if count < 1000000 else " x999999+"
        options.append((item.name[:20-len(suffix)] + suffix, sale_key(revision, item, handle, count)))
    return options


def sell(db, world, npc, cid, copper, revision, selected, accept, allowed=None, qty=None):
    """One step of selling a stack bound to the service order, or None if
    `selected` names no current sale."""
    for item, handle, quantity, available in sale_stacks(db, world, cid, allowed):
        key = sale_key(revision, item, handle, available)
        if qty:
            if selected != key:
                continue
            if qty > available:
                return "BLOCKED"
            amount = qty
        elif available > 1:
            if selected == key and qty == 0:
                # A quantity-aware cartridge adjusts the count locally before previewing.
                return ("Q" + menu_field(item.name) + menu_field(f"Each {coins(item.sell_price)}")
                        + f"{available:019d}").ljust(121)
            one, all_units = choice_key(key + "/one"), choice_key(key + "/all")
            if selected == key and not accept:
                return choice_menu(item.name, [(f"Sell one  {coins(item.sell_price, short=True)}", one),
                                               (f"Sell {available}  {coins(available * item.sell_price, short=True)}",
                                                all_units)], 0)
            if selected not in (one, all_units):
                continue
            amount = 1 if selected == one else available
        elif selected == key:
            amount = 1
        else:
            continue

        selection = sale_selection(selected, qty)
        total = amount * item.sell_price
        if copper + total > 2**63 - 1:
            return dialogue(npc.name, ["Too much coin."])
        if not accept:
            service_orders.remember(db, cid, selection)
            return dialogue(item.name, [f"Sell {amount} for", f"{coins(total)}?",
                                        f"Keep {quantity - amount}"], "Sell")
        remove_from_stack(db, cid, item.id, quantity, amount)
        db.execute("UPDATE characters SET copper=copper+%s WHERE character_id=%s", (total, cid))
        tutorial.did(db, world, cid, "sell_goods")
        reply = dialogue(npc.name, [f"{item.name} x{amount}", f"+{coins(total)}", f"{coins(copper + total)} total"])
        service_orders.remember(db, cid, selection, reply)
        return reply
    return None


def sale_key(revision, item, handle, available):
    return choice_key(f"sell/{revision}/{item.id}/{handle}/{available}/{item.sell_price}")


def free_arrival(db, player, area, area_id, point):
    """The door and Return Home share this rule. Ignore offline heroes and other chapters."""
    occupied = db.execute("""
        SELECT p.x,p.y FROM player_positions p JOIN characters c USING (player_id)
        JOIN room_presence r USING (player_id)
        WHERE c.active AND p.area_id=%s AND r.last_seen > extract(epoch FROM now())-10
          AND c.chapter=(SELECT chapter FROM characters WHERE player_id=%s AND active)
    """, (area_id, player)).fetchall()
    def free(pos):
        return all(abs(pos[0]-x) >= HERO_WIDTH or abs(pos[1]-y) >= HERO_HEIGHT for x, y in occupied)

    if free(point):
        return point
    return min(filter(free, area.spawns),
               key=lambda pos: (pos[0]-point[0])**2 + (pos[1]-point[1])**2, default=None)


def return_home(db, world, areas, player, name, source, selected):
    """Preview a named destination and recheck the same hero and position on confirm."""
    db.execute("LOCK TABLE room_presence IN EXCLUSIVE MODE")
    row = db.execute("""
        SELECT c.character_id,c.home_map_id,c.corpse_area,c.chapter,c.attack_serial,p.area_id,p.x,p.y,
               ceil(extract(epoch FROM c.home_ready_at - clock_timestamp()))::int
        FROM characters c JOIN player_positions p USING (player_id)
        WHERE c.player_id=%s AND c.active AND c.name=%s FOR UPDATE OF c,p
    """, (player, name)).fetchone()
    if not row:
        return "RESELECT"
    cid, home, corpse, chapter, serial, area_id, x, y, remaining = row
    if source != area_id:
        return "RELOAD"
    title = "Return Home"
    room = world.maps.get(home)
    if not room or room.area_id not in areas or not areas[room.area_id].innkeeper:
        return dialogue(title, ["No Home set.", "Speak to an", "innkeeper first."])
    if corpse is not None:
        return dialogue(title, ["Spirits must first", "find their bodies."])
    if remaining is not None and remaining > 0:
        minutes, seconds = divmod(remaining, 60)
        return dialogue(title, [f"Ready in {minutes}:{seconds:02d}", f"{HOME_COOLDOWN_MINUTES} min cooldown."])
    if area_id == room.area_id:
        return dialogue(title, ["Already home!", room.name])
    if db.execute("SELECT 1 FROM forest_wolves WHERE target=%s", (cid,)).fetchone():
        return dialogue(title, ["In combat.", "Try again when", "the fight is over."])

    def travel_key(revision):
        return choice_key(f"travel/{revision}/{home}/{source}/{x}/{y}/{serial}/{chapter}")

    if not selected:
        revision = service_orders.begin(db, cid, TRAVEL)
        return choice_menu("Return Home?", [(room.name, travel_key(revision))], 0)
    order = service_orders.current(db, cid, TRAVEL)
    if not order or selected != travel_key(order[0]):
        return dialogue(title, ["Journey expired.", "Please try again."])

    point = room.spawn_points["home"]
    arrival = free_arrival(db, player, areas[room.area_id], room.area_id, (point.x * CARD, point.y * CARD))
    if arrival is None:
        return dialogue(title, ["The inn is full."])
    db.execute("UPDATE player_positions SET x=%s,y=%s,area_id=%s WHERE player_id=%s",
               (*arrival, room.area_id, player))
    db.execute("UPDATE characters SET home_ready_at=clock_timestamp() + make_interval(mins => %s) "
               "WHERE character_id=%s", (HOME_COOLDOWN_MINUTES, cid))
    service_orders.clear(db, cid)
    return "RELOAD"
