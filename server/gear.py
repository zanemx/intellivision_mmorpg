"""Worn gear: the eight slots, equipping and removing, and the 16x16 icon art."""
from world_data.schemas.item import GearDefinition

SLOT_NAMES = ("HEAD", "CHEST", "LEGS", "FEET", "HANDS", "NECK", "WEAPON 1", "WEAPON 2")
SLOT_OF = {"head": (0,), "chest": (1,), "legs": (2,), "feet": (3,), "hands": (4,), "neck": (5,),
           "weapon": (6, 7)}
STAT_LABELS = {"strength": "STR", "agility": "AGI", "intelligence": "INT", "will": "WIL",
               "stamina": "STA", "luck": "LCK"}
# Icon colors by rarity: poor gray, common white, rare cyan, epic violet,
# legendary orange. Text can only use colors 0-7, so names of the last three
# show in white.
RARITY_COLOR = {None: 7, "poor": 8, "common": 7, "rare": 9, "epic": 13, "legendary": 10}
EMPTY_COLOR = 8

# Gray outlines shown in empty slots, in SLOT_NAMES order.
EMPTY_ICONS = (
    ["................", ".....######.....", "...##########...", "..############..",
     ".##############.", ".##############.", ".##############.", ".###........###.",
     ".###.##..##.###.", ".###.##..##.###.", ".###...##...###.", ".###...##...###.",
     "..##...##...##..", "................", "................", "................"],
    ["................", "..###......###..", ".#####.##.#####.", ".##############.",
     ".##############.", "..############..", "...##########...", "...##.####.##...",
     "...##########...", "...##.####.##...", "...##########...", "...##.####.##...",
     "...##########...", "...##########...", "................", "................"],
    ["................", "...##########...", "...##########...", "...##########...",
     "...####..####...", "...####..####...", "...###....###...", "...###....###...",
     "...###....###...", "...###....###...", "...###....###...", "...###....###...",
     "...###....###...", "...####...####..", "................", "................"],
    ["................", "....####........", "....####........", "....####........",
     "....####........", "....####........", "....####........", "....#####.......",
     "....######......", "....#######.....", "....#########...", "....##########..",
     "....##########..", "....##########..", "................", "................"],
    ["................", "......#.#.......", ".....##.##.#....", ".....##.##.##...",
     ".....##.##.##...", "..#..########...", "..##.########...", "..###########...",
     "...##########...", "....#########...", ".....#######....", ".....#######....",
     ".....#######....", ".....#######....", "................", "................"],
    ["................", "...#........#...", "...#........#...", "....#......#....",
     "....#......#....", ".....#....#.....", ".....#....#.....", "......#..#......",
     ".......##.......", "......####......", ".....##..##.....", ".....#....#.....",
     ".....##..##.....", "......####......", "................", "................"],
    ["................", ".............##.", "............###.", "...........###..",
     "..........###...", ".........###....", "........###.....", ".......###......",
     "..##..###.......", "...####.........", "....###.........", "...##.##........",
     "..##....#.......", ".##.............", "................", "................"],
    ["................", "..############..", "..##...##...##..", "..##...##...##..",
     "..############..", "..##...##...##..", "..##...##...##..", "...##..##..##...",
     "...##..##..##...", "....##.##.##....", ".....######.....", "......####......",
     ".......##.......", "................", "................", "................"],
)


def worn(db, character_id: int) -> dict[int, tuple[str, int]]:
    """slot -> (item id, durability)."""
    rows = db.execute("SELECT slot, item_id, durability FROM character_equipment WHERE character_id = %s"
                      " AND chapter = current_chapter(character_id)", (character_id,)).fetchall()
    return {slot: (item_id, durability) for slot, item_id, durability in rows}


def gear_item(world, item_id: str) -> GearDefinition | None:
    item = world.items.get(item_id)
    return item if isinstance(item, GearDefinition) else None


def bonuses(world, equipped: dict) -> dict[str, int]:
    """Attribute bonuses from everything worn, plus "armor" from armor pieces."""
    total: dict[str, int] = {}
    for item_id, durability in equipped.values():
        item = gear_item(world, item_id)
        if item is None or durability == 0:  # broken gear stops helping
            continue
        for stat, amount in item.bonuses.items():
            total[stat] = total.get(stat, 0) + amount
        if hasattr(item, "defense"):
            total["armor"] = total.get("armor", 0) + item.defense
    return total


def wear_starting_gear(db, world, character_id: int, class_id: str) -> None:
    definition = world.classes.get(class_id)
    for item_id in definition.starting_item_ids if definition else ():
        item = gear_item(world, item_id)
        if item is not None:
            equip_item(db, item, character_id, item_id, worn(db, character_id), from_bag=False)


def equip_item(db, item: GearDefinition, character_id: int, item_id: str, equipped: dict,
               from_bag: bool = True) -> int:
    """Wear `item` in its slot (the first free weapon slot for a weapon); whatever
    was there goes back to the bag. Returns the slot."""
    slots = SLOT_OF[item.slot]
    slot = next((s for s in slots if s not in equipped), slots[0])
    if from_bag:
        db.execute("DELETE FROM character_inventory WHERE character_id = %s AND item_id = %s AND quantity = 1"
                   " AND chapter = current_chapter(character_id)", (character_id, item_id))
        db.execute("""UPDATE character_inventory SET quantity = quantity - 1, handle = DEFAULT
                      WHERE character_id = %s AND item_id = %s AND chapter = current_chapter(character_id)""", (character_id, item_id))
    if slot in equipped:
        to_bag(db, character_id, equipped[slot][0])
    db.execute("""INSERT INTO character_equipment (character_id, slot, item_id, durability)
                  VALUES (%s, %s, %s, %s) ON CONFLICT (character_id, chapter, slot)
                  DO UPDATE SET item_id = excluded.item_id, durability = excluded.durability""",
               (character_id, slot, item_id, item.durability))
    return slot


def to_bag(db, character_id: int, item_id: str) -> None:
    db.execute("""INSERT INTO character_inventory (character_id, item_id, quantity) VALUES (%s, %s, 1)
                  ON CONFLICT (character_id, chapter, item_id) DO UPDATE
                  SET quantity = character_inventory.quantity + 1, handle = DEFAULT""", (character_id, item_id))


def remove_item(db, character_id: int, slot: int) -> str | None:
    row = db.execute("DELETE FROM character_equipment WHERE character_id = %s AND slot = %s"
                     " AND chapter = current_chapter(character_id) RETURNING item_id", (character_id, slot)).fetchone()
    if row:
        to_bag(db, character_id, row[0])
    return row[0] if row else None


def slot_icon(world, equipped: dict, slot: int) -> tuple[list[str], int]:
    """The rows and color of the icon shown in `slot`."""
    if slot in equipped:
        item = gear_item(world, equipped[slot][0])
        if item is not None:
            return item.icon or EMPTY_ICONS[slot], RARITY_COLOR[item.rarity]
    return EMPTY_ICONS[slot], EMPTY_COLOR


def icon_art(rows: list[str]) -> bytes:
    """Four GRAM cards (top left, top right, bottom left, bottom right), 8 bytes each."""
    out = bytearray()
    for top, left in ((0, 0), (0, 8), (8, 0), (8, 8)):
        for row in rows[top:top + 8]:
            out.append(int(row[left:left + 8].replace("#", "1").replace(".", "0"), 2))
    return bytes(out)


def art_version(world, equipped: dict) -> str:
    """One character that changes whenever the icons do, so the cartridge
    reloads the art only after gear changes."""
    key = "|".join(f"{slot}:{equipped[slot][0]}" for slot in sorted(equipped))
    return chr(ord("A") + sum(map(ord, key)) % 26)
