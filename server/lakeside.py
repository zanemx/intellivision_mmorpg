"""Reed's tackle counter and cooking fire use the cartridge's NPC menus."""
from inventory import grant_item, remove_from_stack
from quest_dialogue import choice_key, choice_menu, menu_field

SHOP = choice_key("service/tackle")
COOK = choice_key("service/cook")
STOCK = {"fishing_bait": 5, "fine_pole": 1}


def services(npc):
    options = []
    if npc.fishing_shop:
        options.append(("Tackle shop", SHOP))
    if npc.recipe_ids:
        options.append(("Cook fish", COOK))
    return options


def dialogue(title, lines, confirm=None):
    kind = "O" if confirm else "A"
    body = "".join(menu_field(line) for line in lines).ljust(60)
    choices = menu_field(confirm) + menu_field("Leave") if confirm else " " * 40
    return kind + menu_field(title) + body + choices


def offer_key(revision, item, stacks):
    # Bind the quote to this visit and the precise raw stack or shop price.
    if item.id in STOCK:
        terms = f"{item.price}/{STOCK[item.id]}"
    else:
        terms = f"{item.ingredient_id}/{stacks.get(item.ingredient_id, (0, 0))[0]}"
    return choice_key(f"order/{revision}/{item.id}/{terms}")


def service_menu(db, world, npc, cid, gold, stacks, service, page):
    if service == SHOP and npc.fishing_shop:
        title = f"Tackle   {gold} gold"
        items = list(STOCK)
    elif service == COOK and npc.recipe_ids:
        title = "Cook fish"
        items = sorted(npc.recipe_ids, key=lambda key: world.items[key].ingredient_id not in stacks)
    else:
        return "BLOCKED"
    if page * 3 >= len(items):
        return "BLOCKED"
    revision, = db.execute("""
        INSERT INTO lakeside_orders(character_id,npc_id) VALUES (%s,%s)
        ON CONFLICT (character_id) DO UPDATE SET revision=DEFAULT,npc_id=excluded.npc_id,
            selection=NULL,receipt=NULL RETURNING revision""", (cid, npc.id)).fetchone()
    options = []
    for key in items:
        item = world.items[key]
        if service == SHOP:
            label = f"Bait x{STOCK[key]}   {item.price} gold" if key == "fishing_bait" else f"Fine Pole   {item.price} gold"
            if key == "fine_pole" and key in stacks:
                label = "Fine Pole   Equipped"
        else:
            count = stacks.get(item.ingredient_id, (0, 0))[1]
            label = f"{world.items[item.ingredient_id].name} x{count}"
        options.append((label, offer_key(revision, item, stacks)))
    return choice_menu(title, options, page)


def tackle(db, world, cid, gold, item, stacks, accept):
    bait = item.id == "fishing_bait"
    quantity = STOCK[item.id]
    title = f"{item.name} x{quantity}" if bait else item.name
    if not bait and item.id in stacks:
        return dialogue(title, ["Already equipped.", "Better bite odds", "and rarer fish."])
    effect = "One used per cast." if bait else "Auto-equipped."
    if gold < item.price:
        return dialogue(title, [effect, "Better bites & fish", "Need more gold."])
    if not accept:
        return dialogue(title, [effect, "More bites and", "better fish."], f"Buy for {item.price} gold")
    db.execute("UPDATE characters SET gold=gold-%s WHERE character_id=%s", (item.price, cid))
    grant_item(db, world, cid, item.id, quantity)
    status = f"Bait left: {stacks.get(item.id, (0, 0))[1] + quantity}" if bait else "Pole equipped."
    return dialogue(title, [status, f"{gold - item.price} gold left.", "Good fishing!"])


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


def lakeside_dialogue(db, world, npc, cid, gold, selected, page, accept):
    """The caller has locked the room and hero and verified NPC adjacency."""
    stacks = {key: (handle, quantity) for key, handle, quantity in db.execute("""
        SELECT item_id,handle,quantity FROM character_inventory
        WHERE character_id=%s AND chapter = current_chapter(character_id) ORDER BY item_id FOR UPDATE""", (cid,))}
    if selected in (SHOP, COOK) and not accept:
        return service_menu(db, world, npc, cid, gold, stacks, selected, page)
    order = db.execute("""SELECT revision,selection,receipt FROM lakeside_orders
                          WHERE character_id=%s AND npc_id=%s""", (cid, npc.id)).fetchone()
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
            reply = tackle(db, world, cid, gold, item, stacks, accept)
        else:
            reply = cook(db, world, cid, item, stacks, accept)
        # A receipt makes the last confirmation safe to replay after a lost reply.
        db.execute("UPDATE lakeside_orders SET selection=%s,receipt=%s WHERE character_id=%s",
                   (selected, reply if reply.startswith("A") else None, cid))
        return reply
    return "BLOCKED"
