"""Reed's tackle counter and cooking fire use the cartridge's NPC menus."""
from inventory import grant_item, remove_from_stack
from quest_dialogue import choice_key, choice_menu
import service_orders
from service_orders import dialogue
from coins import coins

SHOP = choice_key("service/tackle")
COOK = choice_key("service/cook")
TRAIN = choice_key("service/train_fishing")
STOCK = {"fishing_bait": 5, "fine_pole": 1}


def services(npc):
    options = []
    if npc.fishing_shop:
        options.append(("Tackle shop", SHOP))
    if npc.recipe_ids:
        options.append(("Cook fish", COOK))
    if npc.fishing_trainer:
        options.append(("Learn fishing", TRAIN))
    return options


def offer_key(revision, item, stacks):
    # Bind the quote to this visit and the precise raw stack or shop price.
    if item.id in STOCK:
        terms = f"{item.price}/{STOCK[item.id]}"
    else:
        terms = f"{item.ingredient_id}/{stacks.get(item.ingredient_id, (0, 0))[0]}"
    return choice_key(f"order/{revision}/{item.id}/{terms}")


def service_menu(db, world, npc, cid, copper, stacks, service, page):
    if service == SHOP and npc.fishing_shop:
        title = f"Tackle  {coins(copper)}"[:20]
        items = list(STOCK)
    elif service == COOK and npc.recipe_ids:
        title = "Cook fish"
        items = sorted(npc.recipe_ids, key=lambda key: world.items[key].ingredient_id not in stacks)
    else:
        return "BLOCKED"
    if page * 3 >= len(items):
        return "BLOCKED"
    revision = service_orders.begin(db, cid, npc.id)
    options = []
    for key in items:
        item = world.items[key]
        if service == SHOP:
            price = coins(item.price, short=True)
            label = f"Bait x{STOCK[key]}   {price}" if key == "fishing_bait" else f"Fine Pole   {price}"
            if key == "fine_pole" and key in stacks:
                label = "Fine Pole   Equipped"
        else:
            count = stacks.get(item.ingredient_id, (0, 0))[1]
            label = f"{world.items[item.ingredient_id].name} x{count}"
        options.append((label, offer_key(revision, item, stacks)))
    return choice_menu(title, options, page)


def tackle(db, world, cid, copper, item, stacks, accept):
    bait = item.id == "fishing_bait"
    quantity = STOCK[item.id]
    title = f"{item.name} x{quantity}" if bait else item.name
    if not bait and item.id in stacks:
        return dialogue(title, ["Already equipped.", "Better bite odds", "and rarer fish."])
    effect = "One used per cast." if bait else "Auto-equipped."
    if copper < item.price:
        return dialogue(title, [effect, "Better bites & fish", "Need more coin."])
    if not accept:
        return dialogue(title, [effect, "More bites and", "better fish."], f"Buy {coins(item.price, short=True)}")
    db.execute("UPDATE characters SET copper=copper-%s WHERE character_id=%s", (item.price, cid))
    grant_item(db, world, cid, item.id, quantity)
    status = f"Bait left: {stacks.get(item.id, (0, 0))[1] + quantity}" if bait else "Pole equipped."
    return dialogue(title, [status, f"{coins(copper - item.price)} left.", "Good fishing!"])


def cook(db, world, cid, dish, stacks, accept):
    ingredient = world.items[dish.ingredient_id]
    quantity = stacks.get(ingredient.id, (0, 0))[1]
    stats = [f"+{dish.heal_amount} HP", f"+{dish.will_bonus} Will for 5 min"]
    if not quantity:
        return dialogue(dish.name, [f"Need {ingredient.name}", *stats])
    if not accept:
        return dialogue(dish.name, [f"1 x {ingredient.name}", *stats], "Cook one")
    remove_from_stack(db, cid, ingredient.id, quantity, 1)
    grant_item(db, world, cid, dish.id, 1)
    return dialogue(dish.name, ["Cooked! Eat from bag", *stats])


def lakeside_dialogue(db, world, npc, cid, copper, selected, page, accept):
    """The caller has locked the room and hero and verified NPC adjacency."""
    if selected == TRAIN and npc.fishing_trainer:
        return train(db, npc, cid, accept)
    stacks = {key: (handle, quantity) for key, handle, quantity in db.execute("""
        SELECT item_id,handle,quantity FROM character_inventory
        WHERE character_id=%s ORDER BY item_id FOR UPDATE""", (cid,))}
    if selected in (SHOP, COOK) and not accept:
        return service_menu(db, world, npc, cid, copper, stacks, selected, page)
    order = service_orders.current(db, cid, npc.id)
    if not order or page:
        return "BLOCKED"
    revision, selection, receipt = order
    if receipt:
        return receipt if selection == selected else "BLOCKED"
    if accept and selection != selected:
        return "BLOCKED"
    products = list(STOCK) if npc.fishing_shop else []
    for key in [*products, *npc.recipe_ids]:
        item = world.items[key]
        if offer_key(revision, item, stacks) != selected:
            continue
        if key in products:
            reply = tackle(db, world, cid, copper, item, stacks, accept)
        else:
            reply = cook(db, world, cid, item, stacks, accept)
        # A receipt makes the last confirmation safe to replay after a lost reply.
        service_orders.remember(db, cid, selected, reply if reply.startswith("A") else None)
        return reply
    return "BLOCKED"


def train(db, npc, cid, accept):
    """Fishing must be learned before a hero can cast (combat.cast_line)."""
    trained, = db.execute("SELECT fishing_trained FROM characters WHERE character_id=%s", (cid,)).fetchone()
    if trained and not accept:
        return dialogue(npc.name, ["You know how to", "fish already. Cast", "from the shore!"])
    if not accept:
        return dialogue(npc.name, ["Want to learn how", "to fish? You'll need", "a rod in your bag."], "Teach me")
    db.execute("UPDATE characters SET fishing_trained=true WHERE character_id=%s", (cid,))
    return dialogue(npc.name, ["Face the water and", "press a side button.", "The fishmonger has rods."])
