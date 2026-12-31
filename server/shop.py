"""Vendors who sell their `wares` for coin (copper; see coins.py).

Browse wares lists each item and its price. Choosing one asks to confirm;
confirming pays and puts one in the bag. Like the innkeeper, each offer is
bound to a service order so a retried confirmation never charges twice.
"""
from coins import coins
from inventory import grant_item
from quest_dialogue import choice_key, choice_menu
import inn
import service_orders
from service_orders import dialogue
from screens import restores
from world_data.schemas import ToolDefinition
import tools
import tutorial


def offer_key(revision, item):
    return choice_key(f"buy/{revision}/{item.id}/{item.price}")


def is_fish(world):
    """Items any lake's fishing table can award."""
    tables = {room.fishing_loot_table_id for room in world.maps.values() if room.fishing_loot_table_id}
    fish = {entry.item_id for key in tables for entry in world.loot_tables[key].entries}
    return lambda item: item.id in fish


def vendor(db, world, npc, cid, copper, selected, page, accept, qty=None):
    """The caller has verified the living hero is beside this vendor."""
    from npc_services import SELL_FISH, WARES
    if not qty and selected == SELL_FISH and npc.buys_fish and not accept:
        revision = service_orders.begin(db, cid, npc.id)
        options = inn.sale_options(db, world, cid, revision, is_fish(world))
        if not options:
            return dialogue(npc.name, ["No fish to sell.", "Bring me your catch", "any time."])
        return choice_menu(f"Sell  {coins(copper)}"[:20], options, page)
    if not qty and selected == WARES and npc.wares and not accept:
        revision = service_orders.begin(db, cid, npc.id)
        options = []
        for item_id in npc.wares:
            item = world.items[item_id]
            price = coins(item.price, short=True)
            options.append((f"{item.name[:19 - len(price)]} {price}", offer_key(revision, item)))
        return choice_menu(f"Buy  {coins(copper)}"[:20], options, page)

    order = service_orders.current(db, cid, npc.id)
    if not order or page:
        return "BLOCKED"
    revision, preview, receipt = order
    selection = inn.sale_selection(selected, qty)
    if receipt:
        return receipt if selection == preview else "BLOCKED"
    if accept and selection != preview:
        return "BLOCKED"
    item = next((world.items[key] for key in npc.wares if offer_key(revision, world.items[key]) == selected), None)
    if item is not None and qty:
        return "BLOCKED"
    if item is None and npc.buys_fish:
        sold = inn.sell(db, world, npc, cid, copper, revision, selected, accept, is_fish(world), qty)
        if sold:
            return sold
    if item is None:
        return dialogue(npc.name, ["My wares changed.", "Please ask again."])
    what = restores(item).title() or "One for your bag."
    if isinstance(item, ToolDefinition):
        what = f"Lights {item.light_radius} around you."
        if not tools.is_upgrade(db, world, cid, item):
            return dialogue(item.name, [what, "Your light is as", "good already."])
    if copper < item.price:
        return dialogue(item.name, [what, f"Costs {coins(item.price)}.", "Not enough coin."])
    if not accept:
        service_orders.remember(db, cid, selected)
        return dialogue(item.name, [what, f"Costs {coins(item.price)}.", f"You have {coins(copper)}."[:20]],
                        f"Buy {coins(item.price, short=True)}")
    db.execute("UPDATE characters SET copper = copper - %s WHERE character_id = %s", (item.price, cid))
    grant_item(db, world, cid, item.id, 1)
    tutorial.did(db, world, cid, "buy_item")
    reply = dialogue(npc.name, [f"One {item.name}."[:20], "Thank you!", f"{coins(copper - item.price)} left."[:20]])
    service_orders.remember(db, cid, selected, reply)
    return reply
