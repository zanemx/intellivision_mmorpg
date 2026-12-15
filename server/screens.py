"""Server-composed cartridge screens.

The cartridge draws whatever page the realm sends, so screens can grow without
ROM space. A page is ASCII: ``W``, the page count digit, the count of
selectable rows (0-9), then up to twelve screen rows separated by ``|``.
``~`` and a digit 0-7 switch the text color; ``^`` and a digit draw an icon
(0-2 class figures in the current color, 3-8 rarity gems for tiers 0-5).
Rows hold at most twenty visible cards.
"""
import textwrap
import time

WHITE, YELLOW, RED, GREEN = 7, 6, 2, 5
FOOTER = f"~{RED}L/R:PAGE ENTER:BACK"
TITLES = ("SUMMARY", "ATTRIBUTES", "COMBAT", "TALENTS", "MOVES", "GEAR", "INVENTORY")
GEAR_SLOTS = ("HEAD", "SHOULDERS", "CHEST", "BACK", "HANDS", "LEGS", "FEET",
              "WEAPON", "OFF HAND", "NECK", "RING", "RING")
ATTRIBUTE_ROWS = (("HEALTH", "health"), ("STRENGTH", "strength"), ("AGILITY", "agility"),
                  ("INTELLIGENCE", "intelligence"), ("WILL", "will"), ("STAMINA", "stamina"),
                  ("LUCK", "luck"))
COMBAT_ROWS = (("ARMOR", "armor"), ("DAMAGE RATE", "damage_rate"), ("HIT RATE", "hit_rate"),
               ("CRITICAL", "critical_strike"), ("DODGE", "dodge"),
               ("RESIST MAGIC", "resist_magic"), ("SKILL CHANCE", "skill_chance"))
PERCENT = {"hit_rate", "critical_strike", "dodge", "resist_magic", "skill_chance"}
# Default descriptions until players can write their own.
CLASS_LINES = {
    "Warrior": "holds the front line with steel.",
    "Priest": "keeps the party standing.",
    "Mage": "wields the old magic of Lelia.",
}
SPECIALIZATION_LINES = {"Tough": "Hard to bring down.", "Quick": "Fast on their feet.",
                        "Wise": "Sees what others miss."}


def clean(text: str) -> str:
    return "".join(c if " " <= c <= "}" and c not in "|~^" else "?" for c in text.upper())


def title_row(page: int, count: int) -> str:
    return f"~{YELLOW}{TITLES[page]:<16}{page + 1}/{count}"


def stat_row(label: str, value: str, color: int = WHITE) -> str:
    return f"~{WHITE}{label:<{20 - len(value)}}~{color}{value}"


def summary_rows(sheet: dict, hero_class: int) -> list[str]:
    level = f"LV {sheet['level']}"
    progress = (f"XP {sheet['level_experience']} / {sheet['experience_needed']}"
                if sheet["experience_needed"] else "MAX LEVEL")
    about = (f"A {sheet['race']} {sheet['hero_class']} who "
             f"{CLASS_LINES[sheet['hero_class']]} {SPECIALIZATION_LINES[sheet['specialization']]}")
    # ^n is the class figure: one card, two characters of text.
    name = f"{sheet['name']:<{18 - len(level)}}"
    rows = [f"~{YELLOW}^{hero_class} {name}~{WHITE}{level}",
            f"~{WHITE}" + clean(f"{sheet['race']} {sheet['gender']}"),
            f"~{WHITE}" + clean(f"{sheet['hero_class']} {sheet['specialization']}"),
            f"~{YELLOW}{progress}", ""]
    return rows + [f"~{WHITE}" + clean(line) for line in textwrap.wrap(about, 20)[:4]]


def attribute_rows(sheet: dict, boosted: set[str]) -> list[str]:
    # Green marks a value raised by food or gear; red "now/full" will mark a debuff.
    return [stat_row(label, str(sheet[key]), GREEN if key in boosted else WHITE)
            for label, key in ATTRIBUTE_ROWS]


def combat_rows(sheet: dict) -> list[str]:
    return [stat_row(label, f"{sheet[key]}{'%' if key in PERCENT else ''}") for label, key in COMBAT_ROWS]


def moves_rows(world, hero_class: str, fishing_level: int) -> list[str]:
    definition = world.classes.get(hero_class.lower())
    skills = [world.skills[s] for s in (definition.skill_ids if definition else []) if s in world.skills]
    rows = [f"~{YELLOW}SPECIAL MOVES"]
    rows += [f"~{WHITE}" + clean(skill.name)[:20] for skill in skills[:4]] or [f"~{WHITE}NONE YET"]
    rows += ["", f"~{YELLOW}PROFESSIONS", stat_row("FISHING", f"LV {fishing_level}")]
    return rows


def gear_rows() -> list[str]:
    # Equipment storage comes next; every slot shows empty until then.
    rows = []
    for left, right in zip(GEAR_SLOTS[0::2], GEAR_SLOTS[1::2]):
        rows.append(f"~{WHITE}{left:<9}~{RED}-~{WHITE}{right:<9}~{RED}-")
    return rows


def inventory_rows(world, stacks) -> list[str]:
    if not stacks:
        return [f"~{WHITE}YOUR BAG IS EMPTY"]
    rows = []
    for item_id, quantity in stacks[:9]:
        item = world.items.get(item_id)
        name = clean(item.name if item else item_id.replace("_", " "))
        tier = item.rarity_code if item else 0
        count = f"x{min(quantity, 9999)}"
        rows.append(f"^{3 + tier}~{WHITE}{name[:18 - len(count)]:<{18 - len(count)}} {count}")
    if len(stacks) > 9:
        rows.append(f"~{WHITE}AND {len(stacks) - 9} MORE")
    return rows


def character_screen(db, world, player: int, page: int, sheet_for) -> str | None:
    """Page ``page`` of the active hero's character screen, or None without a hero."""
    row = db.execute("SELECT character_id, class, fishing_level, meal_until_ms, meal_will"
                     " FROM characters WHERE player_id = %s AND active", (player,)).fetchone()
    if row is None:
        return None
    character_id, hero_class, fishing_level, meal_until, meal_will = row
    sheet = sheet_for(db, player)
    count = len(TITLES)
    page %= count
    if page == 0:
        body = summary_rows(sheet, hero_class)
    elif page == 1:
        boosted = {"will"} if meal_until > int(time.time() * 1000) and meal_will else set()
        body = attribute_rows(sheet, boosted)
    elif page == 2:
        body = combat_rows(sheet)
    elif page == 3:
        body = [f"~{WHITE}NO TALENTS YET", "", f"~{WHITE}LEVEL UP TO EARN", f"~{WHITE}TALENT POINTS."]
    elif page == 4:
        body = moves_rows(world, sheet["hero_class"], fishing_level)
    elif page == 5:
        body = gear_rows()
    else:
        stacks = db.execute("SELECT item_id, quantity FROM character_inventory"
                            " WHERE character_id = %s ORDER BY item_id", (character_id,)).fetchall()
        body = inventory_rows(world, stacks)
    body = body[:9]
    while True:
        rows = [title_row(page, count), ""] + body
        reply = pack(f"W{count}0", rows + [""] * (11 - len(rows)) + [FOOTER])
        if len(reply) <= 255 or not body:
            return reply
        body = body[:-1]  # The cartridge reads at most 255 bytes.


def pack(header: str, rows: list[str]) -> str:
    """Join rows, dropping color codes that repeat the current color, within 255 bytes."""
    color, out = None, []
    for row in rows:
        text, i = "", 0
        while i < len(row):
            if row[i] == "~":
                if row[i + 1] != color:
                    color = row[i + 1]
                    text += row[i:i + 2]
                i += 2
            else:
                text += row[i]
                i += 1
        out.append(text)
    return header + "|".join(out)
