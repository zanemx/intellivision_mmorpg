"""Server-composed cartridge screens.

The cartridge draws whatever page the realm sends, so screens can grow without
ROM space. A page is ASCII: ``W``, the page count digit, the count of
selectable items (0-9), the screen ENTER opens (``-`` for none), the icon art
version (``-`` for none), then up to twelve screen rows separated by ``|``.
``~`` and a hex digit switch the color (text only takes 0-7); ``^`` and a
character draw one card: ``0``-``2`` class figures, ``3``-``9`` rarity gems,
``A`` onward GRAM cards 26 onward loaded from screen 1's icon art. ``{`` and
a character jump to column (character - 48) of the current row.
Rows hold at most twenty visible cards.

Screens: 0 character pages, 1 icon art (raw bytes; pages 2-3 talent icons),
2 a gear slot's item, 3 remove that item, 4 a bag item, 5 equip that bag item,
6 the party screen, 7 invite the hero picked there (or leave the party),
8 the talent tree (page 1 learns the selected talent).

A page count of ``A`` onward instead marks a grid of (letter - 64) columns:
the disc moves the selection in two directions (Up adds a row's worth) and
ENTER fetches page 1 once.
"""
import textwrap
import time

import chapters
import gear
from coins import coins
import inventory
import moves
import social
import tools
import talents
import tutorial

WHITE, YELLOW, RED, GREEN, GRAY = 7, 6, 2, 5, 8
FOOTER = ""  # no control hints: the top button selects, CLEAR goes back
TITLES = ("SUMMARY", "ATTRIBUTES", "COMBAT", "TALENTS", "MOVES", "GEAR", "INVENTORY", "TOOLS")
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
    return "".join(c if " " <= c <= "}" and c not in "|~^`{" else "?" for c in text.upper())


def title_row(page: int, count: int) -> str:
    return f"~{YELLOW}{TITLES[page]:<16}{page + 1}/{count}"


def stat_row(label: str, value: str, color: int = WHITE) -> str:
    return f"~{WHITE}{label:<{20 - len(value)}}~{color}{value}"


def summary_rows(sheet: dict, hero_class: int) -> list[str]:
    level = f"LV {sheet['level']}"
    progress = (f"XP {sheet['level_experience']} / {sheet['experience_needed']}"
                if sheet["experience_needed"] else "MAX LEVEL")
    if sheet.get("chapter_capped"):
        progress = f"NO XP IN CHAPTER {sheet['chapter']}"
    about = (f"A {sheet['race']} {sheet['hero_class']} who "
             f"{CLASS_LINES[sheet['hero_class']]} {SPECIALIZATION_LINES[sheet['specialization']]}")
    # ^n is the class figure: one card, two characters of text.
    name = f"{sheet['name']:<{18 - len(level)}}"
    rows = [f"~{YELLOW}^{hero_class} {name}~{WHITE}{level}",
            f"~{WHITE}" + clean(f"{sheet['race']} {sheet['gender']}"),
            f"~{WHITE}" + clean(f"{sheet['specialization']} {sheet['hero_class']}"),
            f"~{YELLOW}{progress}", ""]
    return rows + [f"~{WHITE}" + clean(line) for line in textwrap.wrap(about, 20)[:4]]


def shift_color(amount: int) -> int:
    """Green for a value something raises, red for one something lowers."""
    return GREEN if amount > 0 else RED if amount < 0 else WHITE


def attribute_rows(sheet: dict, shifts: dict[str, int]) -> list[str]:
    return [stat_row(label, str(sheet[key]), shift_color(shifts.get(key, 0)))
            for label, key in ATTRIBUTE_ROWS]


def combat_rows(sheet: dict, shifts: dict[str, int]) -> list[str]:
    return [stat_row(label, f"{sheet[key]}{'%' if key in PERCENT else ''}", shift_color(shifts.get(key, 0)))
            for label, key in COMBAT_ROWS]


# Short stat names for the lines under the attributes and combat pages.
SHORT = {"health": "HP", "strength": "STR", "agility": "AGI", "intelligence": "INT", "will": "WIL",
         "stamina": "STA", "luck": "LCK", "armor": "ARM", "damage_rate": "DMG", "hit_rate": "HIT",
         "critical_strike": "CRT", "dodge": "DOD", "resist_magic": "RES", "skill_chance": "SKL",
         "spell_power": "MAG", "heal_power": "HEAL", "cast_speed": "CAST", "energy_cost": "EN COST",
         "energy_regen": "EN REGEN", "threat": "THREAT"}


def source_lines(sources: list[tuple[str, dict[str, int]]], stats: set[str]) -> list[str]:
    """What raises (green) or lowers (red) the page's stats, one source after
    another: "GEAR STR+2 AGI+1". A debuff such as a poison will be a source
    whose stats go down."""
    lines = []
    for name, bonus in sources:
        for good in (True, False):
            parts = []
            for stat, amount in bonus.items():
                if stat not in stats or not amount:
                    continue
                helps = amount > 0  # a lower energy cost is the talent's +amount
                if helps != good:
                    continue
                unit = "%" if stat in PERCENT or talents.STAT_TEXT.get(stat, ("",))[0] else ""
                sign = "-" if stat == "energy_cost" else ("+" if amount > 0 else "-")
                parts.append(f"{SHORT[stat]}{sign}{abs(amount)}{unit}")
            line = name
            for part in parts:
                if len(line) + 1 + len(part) > 20:
                    lines.append(f"~{GREEN if good else RED}{line}")
                    line = " " + part
                else:
                    line += " " + part
            if parts:
                lines.append(f"~{GREEN if good else RED}{line}")
    return lines


def moves_rows(known, selected: int, fishing_level: int) -> list[str]:
    """The MOVES page: each known move with its key (4, 2, 6 or -), the
    selected one yellow; ENTER opens it (screen 19) to give it a key."""
    rows = []
    for i, (move, slot, _) in enumerate(known[:6]):
        key = moves.KEYS[slot] if slot is not None else "-"
        rows.append(f"~{YELLOW if i == selected else WHITE}{key} " + clean(move.name)[:18])
    rows = rows or [f"~{WHITE}NONE YET"]
    rows += ["", f"~{YELLOW}PROFESSIONS", stat_row("FISHING", f"LV {fishing_level}")]
    return rows


SCREEN_MOVE = 19  # a known move; its choices (screens 20-22) put it on key 4, 2 or 6


def move_screen(db, world, player: int, screen: int, index: int, selected: int) -> str | None:
    """Screen 19: move `index` of the MOVES page, with KEY 4, KEY 2 and KEY 6;
    screens 20-22 put it on that key, then confirm."""
    row = active_hero(db, player)
    if row is None:
        return None
    character_id, hero_class = row[0], row[1]
    known = moves.known(db, world, character_id, hero_class)
    if index >= len(known):
        return detail_page("MOVES", [("NO SUCH MOVE", WHITE)], "")
    move, slot, _ = known[index]
    if screen > SCREEN_MOVE:
        moves.assign(db, character_id, move.id, screen - SCREEN_MOVE - 1)
        return detail_page(move.name, [("", WHITE), (f"NOW ON KEY {moves.KEYS[screen - SCREEN_MOVE - 1]}", GREEN)], "")
    lines = [(line, WHITE) for line in textwrap.wrap(clean(move.description), 20)[:4]]
    lines.append((f"ENERGY {move.energy}  WAIT {move.cooldown_seconds:g}S", GREEN))
    lines.append((f"ON KEY {moves.KEYS[slot]}" if slot is not None else "NO KEY YET", YELLOW))
    options = [(f"PUT ON KEY {key}", chr(48 + SCREEN_MOVE + 1 + i)) for i, key in enumerate(moves.KEYS)]
    return options_page(move.name, lines, options, selected, "")


def grid_rows(cells: dict) -> list[str]:
    """Rows 1-10 from {(row, col): (token, color)}; a token is one character
    or a two-character "^x" icon."""
    rows = []
    for r in range(1, 11):
        text, c = "", 0
        filled = sorted(col for (rr, col) in cells if rr == r)
        for col in filled:
            if col - c >= 2:
                text += "{" + chr(48 + col)  # jump over the blank run
            else:
                text += " " * (col - c)
            token, color = cells[(r, col)]
            text += f"~{color:X}{token}"
            c = col + 1
        rows.append(text)
    return rows


def put(cells: dict, row: int, col: int, text: str, color: int = WHITE) -> None:
    for i, ch in enumerate(clean(text)[:20 - col]):
        cells[(row, col + i)] = (ch, color)


def item_lines(world, item, durability=None) -> list[tuple[str, int]]:
    """Short stat lines for an item, (text, color)."""
    lines = []
    if hasattr(item, "attack"):
        lines.append((f"ATTACK {item.attack}", WHITE))
    if hasattr(item, "defense"):
        lines.append((f"ARMOR +{item.defense}", GREEN))
    for stat, amount in item.bonuses.items():
        lines.append((f"{gear.STAT_LABELS[stat]} {amount:+d}", GREEN if amount > 0 else RED))
    if durability is not None:
        lines.append((f"DUR {durability}/{item.durability}", RED if durability == 0 else WHITE))
    return lines


def gear_cells(world, equipped: dict, selected: int) -> dict:
    """Icons down both edges (slots 0-3 left, 4-7 right), the selected slot's
    item in the middle; a yellow arrow points at the selected icon."""
    cells = {}
    for slot in range(8):
        col = 1 if slot < 4 else 17
        row = 1 + (slot % 4) * 2
        _, color = gear.slot_icon(world, equipped, slot)
        for q, (dr, dc) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1))):
            cells[(row + dr, col + dc)] = (f"^{chr(65 + slot * 4 + q)}", color)
    row = 1 + (selected % 4) * 2
    cells[(row, 0 if selected < 4 else 19)] = (">" if selected < 4 else "<", YELLOW)
    put(cells, 2, 4, gear.SLOT_NAMES[selected], YELLOW)
    if selected in equipped and gear.gear_item(world, equipped[selected][0]):
        item = gear.gear_item(world, equipped[selected][0])
        name = textwrap.wrap(clean(item.name), 12)
        for i, line in enumerate(name[:2]):
            put(cells, 3 + i, 4, line, min(gear.RARITY_COLOR[item.rarity], WHITE))
        for i, (text, color) in enumerate(item_lines(world, item, equipped[selected][1])[:4]):
            put(cells, 6 + i, 4, text[:12], color)
    else:
        put(cells, 3, 4, "EMPTY", WHITE)
    return cells


def inventory_rows(world, stacks, selected: int = -1) -> list[str]:
    if not stacks:
        return [f"~{WHITE}YOUR BAG IS EMPTY"]
    rows = []
    for index, (item_id, quantity) in enumerate(stacks[:9]):
        item = world.items.get(item_id)
        name = clean(item.name if item else item_id.replace("_", " "))
        tier = item.rarity_code if item else 0
        count = f"x{min(quantity, 9999)}"
        color = YELLOW if index == selected else WHITE
        rows.append(f"^{3 + tier}~{color}{name[:18 - len(count)]:<{18 - len(count)}} {count}")
    if len(stacks) > 9:
        rows.append(f"~{WHITE}AND {len(stacks) - 9} MORE")
    return rows


def bag(db, character_id: int):
    """The bag's slots in order (money is shown in the title, not as a stack)."""
    return db.execute("SELECT item_id, quantity FROM character_inventory"
                      " WHERE character_id = %s ORDER BY item_id", (character_id,)).fetchall()


BAG_SLOTS = 8          # one page of icons; bag upgrades will start heroes at 4
BAG_COLS = (1, 6, 11, 16)
SCREEN_USE, SCREEN_DESTROY_ASK, SCREEN_DESTROY = 11, 12, 13
BLANK_ICON = ["." * 16] * 16


def copper_of(db, character_id: int) -> int:
    row = db.execute("SELECT copper FROM characters WHERE character_id = %s", (character_id,)).fetchone()
    return row[0] if row else 0


def restores(item) -> str:
    """'HEALS 25', 'ENERGY 25' or both, for a consumable."""
    parts = []
    if getattr(item, "heal_amount", 0):
        parts.append(f"HEALS {item.heal_amount}")
    if getattr(item, "energy_amount", 0):
        parts.append(f"ENERGY {item.energy_amount}")
    return " ".join(parts)


def item_summary(world, item) -> str:
    """One short line under the bag grid: what the item is for."""
    if hasattr(item, "attack"):
        return f"WEAPON  ATTACK {item.attack}"
    if hasattr(item, "defense"):
        return f"{item.slot.upper()} ARMOR"
    if restores(item):
        will = f" +{item.will_bonus}WIL" if getattr(item, "will_bonus", 0) else ""
        return f"{restores(item)}{will}"[:20]
    if item.id == "fishing_bait":
        return "USED AS YOU CAST"
    if item.id == "fishing_rod":
        return "NEEDED TO FISH"
    if item.id == "fine_pole":
        return "A BETTER FISHING POLE"
    return "MATERIAL"


def bag_art(world, stacks, selected: int, part: int) -> bytes:
    """Screen 1 pages 4-5: icons for slots 0-3 / 4-7 of the bag page holding
    the selection (the cartridge sends its selection with the request)."""
    first = (selected // BAG_SLOTS) * BAG_SLOTS + part * 4
    art = b""
    for index in range(first, first + 4):
        item = world.items.get(stacks[index][0]) if index < len(stacks) else None
        art += gear.icon_art((item.icon if item else None) or BLANK_ICON)
    return art


def bag_screen(db, world, player: int, selected: int) -> str | None:
    """Screen 10 (keypad 9): a page of eight 16x16 icons in two rows of four
    with their counts, the selected item described below. Up to two pages
    (sixteen kinds of item); ENTER opens the item (screen 4)."""
    row = active_hero(db, player)
    if row is None:
        return None
    character_id = row[0]
    stacks = bag(db, character_id)
    pages = 2 if len(stacks) > BAG_SLOTS else 1
    selected = min(selected, pages * BAG_SLOTS - 1)
    first = (selected // BAG_SLOTS) * BAG_SLOTS
    cells = {}
    for i in range(BAG_SLOTS):
        index = first + i
        r, c = (2 if i < 4 else 6), BAG_COLS[i % 4]
        if index < len(stacks):
            item_id, quantity = stacks[index]
            item = world.items.get(item_id)
            color = gear.RARITY_COLOR[item.rarity] if item else WHITE
            for q, (dr, dc) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1))):
                cells[(r + dr, c + dc)] = (f"^{chr(65 + i * 4 + q)}", color)
            put(cells, r + 2, c - 1, f"x{min(quantity, 999)}", WHITE)
        if index == selected:
            cells[(r, c - 1)] = (">", YELLOW)
    if selected < len(stacks):
        item_id, quantity = stacks[selected]
        item = world.items.get(item_id)
        name = clean(item.name if item else item_id)
        put(cells, 9, 0, name[:20], min(gear.RARITY_COLOR[item.rarity], WHITE) if item else WHITE)
        put(cells, 10, 0, item_summary(world, item) if item else "", GREEN)
    else:
        put(cells, 9, 0, "EMPTY", WHITE)
    right = f"PAGE {first // BAG_SLOTS + 1}/2" if pages > 1 else coins(copper_of(db, character_id)).upper()
    title = f"~{YELLOW}BAG~{WHITE}{right:>17}"
    page_ids = "|".join(item_id for item_id, _ in stacks[first:first + BAG_SLOTS])
    version = chr(48 + (sum(map(ord, page_ids)) + first) % 17)  # "0"-"@": bag art
    header = f"Wd{chr(48 + pages * BAG_SLOTS)}4{version}"
    return pack(header, [title] + grid_rows(cells) + [""])


def options_page(title: str, lines: list[tuple[str, int]], options: list[tuple[str, str]],
                 selected: int, footer: str) -> str:
    """A detail page whose last rows are choices; ENTER goes to the selected
    choice's screen (each choice names its own target)."""
    selected = min(selected, len(options) - 1)
    rows = [f"~{YELLOW}{clean(title)[:20]}", ""] + [f"~{color}{clean(text)[:20]}" for text, color in lines][:6]
    rows += [""] * (8 - len(rows))
    for i, (label, _) in enumerate(options[:3]):
        rows.append(f"~{YELLOW}>{label}" if i == selected else f"~{WHITE} {label}")
    rows += [""] * (11 - len(rows))
    return pack(f"W1{len(options)}{options[selected][1]}-", rows + [f"~{RED}{footer}"])


def bag_item(db, world, character_id: int, stacks, slot: int, selected: int) -> str:
    """Screen 4: one bag item with USE, EQUIP and DESTROY as they apply."""
    item_id, quantity = stacks[slot]
    item = world.items.get(item_id)
    if item is None:
        return detail_page("BAG", [(clean(item_id), WHITE)], "")
    wearable = gear.gear_item(world, item_id)
    if wearable is not None:
        lines = describe(world, wearable)[:5]
        options = [("EQUIP", "5")]
    else:
        lines = [(line, min(gear.RARITY_COLOR[item.rarity], WHITE)) for line in textwrap.wrap(clean(item.name), 20)[:2]]
        lines += [((item.rarity or "common").upper(), WHITE), (item_summary(world, item), GREEN)]
        options = [("USE", chr(48 + SCREEN_USE))] if restores(item) else []
    lines.append((f"YOU HAVE {quantity}", WHITE))
    options.append(("DESTROY", chr(48 + SCREEN_DESTROY_ASK)))
    return options_page("BAG", lines, options, selected, "")


def bag_action(db, world, player: int, character_id: int, stacks, screen: int, slot: int) -> str:
    """Screens 11-13 for bag slot `slot`: use one, ask before destroying, destroy."""
    item_id, quantity = stacks[slot]
    item = world.items.get(item_id)
    name = clean(item.name if item else item_id)
    if screen == SCREEN_DESTROY_ASK:
        count = f"ALL {quantity} " if quantity > 1 else ""
        return options_page("DESTROY", [(f"DESTROY {count}", WHITE), (name[:19] + "?", WHITE), ("", WHITE),
                                        ("IT CANNOT BE UNDONE.", WHITE)],
                            [("DESTROY", chr(48 + SCREEN_DESTROY))], 0, "")
    if screen == SCREEN_DESTROY:
        db.execute("DELETE FROM character_inventory WHERE character_id = %s AND item_id = %s",
                   (character_id, item_id))
        return detail_page("BAG", [("DESTROYED", WHITE), (name, WHITE)], "")
    handle = db.execute("SELECT handle FROM character_inventory WHERE character_id = %s AND item_id = %s",
                        (character_id, item_id)).fetchone()[0]
    message = inventory.act_on_stack(db, world, player, handle, True)
    return detail_page("BAG", [(name, WHITE), ("", WHITE), (message.upper()[:20], GREEN)], "")


def active_hero(db, player: int):
    return db.execute("SELECT character_id, class, fishing_level, meal_until_ms, meal_will"
                      " FROM characters WHERE player_id = %s AND active", (player,)).fetchone()


def character_screen(db, world, player: int, page: int, sheet_for, selected: int = 0) -> str | None:
    """Page ``page`` of the active hero's character screen, or None without a hero."""
    row = active_hero(db, player)
    if row is None:
        return None
    character_id, hero_class, fishing_level, meal_until, meal_will = row
    sheet = sheet_for(db, player)
    equipped = gear.worn(db, character_id)
    worn = gear.bonuses(world, equipped)
    ranks = talents.learned(db, character_id)
    trained = talents.bonuses(world, sheet["hero_class"], ranks)
    extra = dict(worn)
    for stat, amount in trained.items():
        if amount:
            extra[stat] = extra.get(stat, 0) + amount
    left_ms = meal_until - int(time.time() * 1000)
    sources = []  # each worn piece by name ("IRON SWORD STR+1"), then talents and a meal
    for _, (item_id, durability) in sorted(equipped.items()):
        item = gear.gear_item(world, item_id)
        if item is not None and durability:
            bonus = dict(item.bonuses)
            if getattr(item, "defense", 0):
                bonus["armor"] = bonus.get("armor", 0) + item.defense
            sources.append((clean(item.name), bonus))
    sources.append(("TALENTS", trained))
    if left_ms > 0 and meal_will:
        sources.append((f"MEAL {-(-left_ms // 60000)}M", {"will": meal_will}))
    notes: list[str] = []  # up to three lines under the stats
    count = len(TITLES)
    page %= count
    items, target, art, footer = 0, "-", "-", FOOTER
    if page == 5:
        selected = min(selected, 7)
        rows = [title_row(page, count)] + grid_rows(gear_cells(world, equipped, selected))
        reply = pack(f"W{count}82{gear.art_version(world, equipped)}",
                     rows + [""])
        return reply
    if page == 1:
        stats = set(dict(ATTRIBUTE_ROWS).values())
        shifts = {stat: amount for stat, amount in extra.items() if stat in stats}
        for stat, amount in shifts.items():
            sheet[stat] += amount
        if left_ms > 0 and meal_will:
            shifts["will"] = shifts.get("will", 0) + meal_will
        body = attribute_rows(sheet, shifts)
        notes = source_lines(sources, stats)
    elif page == 2:
        for _, stat in COMBAT_ROWS:
            sheet[stat] += extra.get(stat, 0)
        body = combat_rows(sheet, extra)
        notes = source_lines(sources, set(dict(COMBAT_ROWS).values()) | set(dict(talents.EXTRA_ROWS).values()))
    elif page == 3:
        tree = talents.tree_of(world, sheet["hero_class"])
        if tree is None:
            body = [f"~{WHITE}NO TALENT TREE YET"]
        else:
            # The tree's lowest row with something to learn; ENTER climbs it.
            points = max(sheet["level"] - 1 - sum(ranks.values()), 0)
            tier = next((t.tier for t in sorted(tree.talents, key=lambda t: t.tier)
                         if talents.state(tree, ranks, t, points) == "OPEN"), 1)
            cells = tree_cells(tree, ranks, points, tier, None)
            spent = [sum(ranks.get(t.id, 0) for t in tree.talents if t.path == p) for p in range(3)]
            for i, (name, n) in enumerate(zip(tree.paths, spent)):
                put(cells, 7 + i, 1, f"{name:<14}{n:>4}", GREEN if n else WHITE)
            rows = [f"~{YELLOW}{TITLES[page]:<16}{page + 1}/{count}"] + grid_rows(cells)
            return pack(f"W{count}18{talents.ART_VERSION.get(sheet['hero_class'].lower(), '-')}",
                        rows + [f"~{WHITE}{'POINTS ' + str(points):>20}"])
    elif page == 4:
        known = moves.known(db, world, character_id, hero_class)
        items = min(len(known), 6)
        if items:
            target = chr(48 + SCREEN_MOVE)
        body = moves_rows(known, min(selected, max(items - 1, 0)), fishing_level)
    elif page == 0:
        body = summary_rows(sheet, hero_class)
    elif page == 7:
        body = tools_rows(db, world, character_id)
    else:
        stacks = bag(db, character_id)
        items = min(len(stacks), 9)
        if items:
            target, footer = "4", ""
        body = inventory_rows(world, stacks, min(selected, items - 1))
    body = body[:9]
    if notes:  # the bottom three rows say what moved the colored stats
        body = (body + [""] * 7)[:7] + notes[:2]
        footer = notes[2] if len(notes) > 2 else footer
    while True:
        rows = [title_row(page, count), ""] + body
        reply = pack(f"W{count}{items}{target}{art}", rows + [""] * (11 - len(rows)) + [footer])
        if len(reply) <= 255 or not body:
            return reply
        body = body[:-1]  # The cartridge reads at most 255 bytes.


def tools_rows(db, world, character_id: int) -> list[str]:
    """The TOOLS page: dedicated slots that never use the bag."""
    light = world.items[tools.tool_in(db, character_id, "light")]
    spaces = "SPACE" if light.light_radius == 1 else "SPACES"
    return [f"~{GREEN}LIGHT", f"~{WHITE} {clean(light.name)[:19]}", f"~{WHITE} LIGHTS {light.light_radius} {spaces}",
            "", f"~{WHITE}BETTER LIGHTS COME", f"~{WHITE}FROM VENDORS, QUESTS", f"~{WHITE}AND DROPS."]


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


def detail_page(title: str, lines: list[tuple[str, int]], footer: str, target: str = "-") -> str:
    rows = [f"~{YELLOW}{clean(title)[:20]}", ""] + [f"~{color}{clean(text)[:20]}" for text, color in lines][:9]
    return pack(f"W10{target}-", rows + [""] * (11 - len(rows)) + [f"~{RED}{footer}"])


def describe(world, item, durability=None) -> list[tuple[str, int]]:
    lines = [(line, min(gear.RARITY_COLOR[item.rarity], WHITE)) for line in textwrap.wrap(clean(item.name), 20)[:2]]
    lines += [((item.rarity or "common").upper(), WHITE), ("", WHITE)]
    lines += item_lines(world, item, durability)
    lines.append((f"NEEDS LEVEL {item.level}", WHITE))
    return lines


def item_screen(db, world, player: int, screen: int, page: int, selected: int = 0) -> str | bytes | None:
    """Screens 1-5: icon art, a worn item (and removing it), a bag item (and equipping it)."""
    row = active_hero(db, player)
    if row is None:
        return None
    character_id = row[0]
    equipped = gear.worn(db, character_id)
    if screen == 1 and page >= 4:
        return bag_art(world, bag(db, character_id), selected, page - 4)
    if screen == 1 and page >= 2:
        return talents.art(page)
    if screen == 1:
        art = b"".join(gear.icon_art(gear.slot_icon(world, equipped, slot)[0])
                       for slot in range(page * 4, page * 4 + 4))
        return art
    if screen == 3 and page in equipped:
        name = gear.remove_item(db, character_id, page)
        item = world.items.get(name)
        return detail_page(gear.SLOT_NAMES[page], [("REMOVED", WHITE), (clean(item.name if item else name), WHITE),
                                                   ("", WHITE), ("IT IS IN YOUR BAG.", WHITE)], "")
    if screen in (2, 3):
        slot = min(page, 7)
        item = gear.gear_item(world, equipped[slot][0]) if slot in equipped else None
        if item is None:
            return detail_page(gear.SLOT_NAMES[slot], [("NOTHING EQUIPPED", WHITE), ("", WHITE),
                                                       ("EQUIP GEAR FROM", WHITE), ("YOUR BAG (PAGE 7).", WHITE)],
                               "")
        return detail_page(gear.SLOT_NAMES[slot], describe(world, item, equipped[slot][1]),
                           "", "3")
    stacks = bag(db, character_id)
    if page >= len(stacks):
        return detail_page("BAG", [("THAT SPACE IS EMPTY", WHITE)], "")
    if screen in (SCREEN_USE, SCREEN_DESTROY_ASK, SCREEN_DESTROY):
        return bag_action(db, world, player, character_id, stacks, screen, page)
    if screen == 4:
        return bag_item(db, world, character_id, stacks, page, selected)
    item_id, quantity = stacks[page]
    item = world.items.get(item_id)
    wearable = gear.gear_item(world, item_id)
    if screen == 5 and wearable is not None:
        slot = gear.equip_item(db, wearable, character_id, item_id, equipped)
        tutorial.did(db, world, character_id, "equip_item")
        return detail_page(gear.SLOT_NAMES[slot], [("EQUIPPED", WHITE), (clean(wearable.name), WHITE)],
                           "")
    if item is None:
        return detail_page("BAG", [(clean(item_id), WHITE)], "")
    if wearable is not None:
        return detail_page(wearable.slot.upper(), describe(world, wearable)
                           + [("", WHITE), (f"YOU HAVE {quantity}", WHITE)], "", "5")
    lines = [(line, min(gear.RARITY_COLOR[item.rarity], WHITE)) for line in textwrap.wrap(clean(item.name), 20)[:2]]
    lines += [((item.rarity or "common").upper(), WHITE), ("", WHITE), (f"YOU HAVE {quantity}", WHITE)]
    if restores(item):
        lines.append((restores(item), GREEN))
    return detail_page("BAG", lines, "USE IT FROM KEY 9")




ICON_COLS = (3, 9, 15)  # the three paths, spread across the row


def tree_cells(tree, ranks: dict[str, int], points: int, tier: int, selected_path) -> dict:
    """One row of the tree at a time, climbing up: TIER n OF 5 on row 1, an
    arrow on row 2 above each talent that leads higher (green once the talent
    below has a rank), the row's icons on row 3 and their ranks on row 4.
    Rows 6-10 are free for describing the selected talent."""
    cells = {}
    by_box = talents.boxes(tree)
    put(cells, 1, 6, f"TIER {tier} OF {talents.TIERS}", WHITE)
    for path, col in enumerate(ICON_COLS):
        talent = by_box.get((tier - 1) * talents.PATHS + path)
        if talent is None:
            continue
        rank = ranks.get(talent.id, 0)
        status = talents.state(tree, ranks, talent, points)
        color = GREEN if rank else (GRAY if status == "LOCKED" else WHITE)
        cells[(3, col)] = (f"^{chr(65 + talents.ICON_ORDER.index(talent.icon))}", color)
        put(cells, 4, col - 1, f"{rank}/{talent.max_rank}", color)
        above = by_box.get(tier * talents.PATHS + path)
        if above is not None:
            cells[(2, col)] = ("^P", GREEN if rank else GRAY)
        if path == selected_path:
            cells[(3, col - 1)] = (">", YELLOW)
            cells[(3, col + 1)] = ("<", YELLOW)
    return cells


def talent_screen(db, world, player: int, page: int, selected: int) -> str | None:
    """Screen 8: one row of the class's tree, the selected talent described
    below it. Up climbs a row. Page 1 spends a point on the selected talent."""
    row = active_hero(db, player)
    if row is None:
        return None
    character_id, hero_class = row[0], row[1]
    level = db.execute("SELECT LEAST(level, chapter * 10) FROM characters WHERE character_id = %s",
                       (character_id,)).fetchone()[0]
    name = ("Warrior", "Priest", "Mage")[hero_class]
    tree = talents.tree_of(world, name)
    if tree is None:
        return detail_page("TALENTS", [("NO TALENT TREE YET", WHITE)], "")
    ranks = talents.learned(db, character_id)
    points = level - 1 - sum(ranks.values())  # one point per level-up
    by_box = talents.boxes(tree)
    selected = min(selected, talents.PATHS * talents.TIERS - 1)
    chosen = by_box.get(selected)
    note = None
    if page == 1 and chosen is not None and talents.learn(db, character_id, tree, chosen, ranks, points):
        points -= 1
        tutorial.did(db, world, character_id, "spend_talent")
        ranks = talents.learned(db, character_id)
        note = ("LEARNED!", GREEN)
    tier, path = divmod(selected, talents.PATHS)
    cells = tree_cells(tree, ranks, points, tier + 1, path)
    if chosen is None:
        put(cells, 6, 0, "NOTHING HERE YET", WHITE)
    else:
        put(cells, 6, 0, clean(chosen.name), YELLOW)
        put(cells, 7, 0, f"{tree.paths[path]:<12}RANK {ranks.get(chosen.id, 0)}/{chosen.max_rank}", WHITE)
        for i, (stat, amount) in enumerate(list(chosen.bonuses.items())[:2]):  # per rank
            put(cells, 8 + i, 0, f"{talents.effect(stat, amount)} PER RANK", GREEN)
        status = talents.state(tree, ranks, chosen, points)
        if note:
            put(cells, 10, 0, *note)
        else:
            put(cells, 10, 0, {"MAXED": "MAXED OUT", "NO POINTS": "NO POINTS TO SPEND",
                               "OPEN": "READY TO LEARN",
                               "LOCKED": "NEEDS THE ONE BELOW"}[status],
                GREEN if status in ("MAXED", "OPEN") else (GRAY if status == "LOCKED" else WHITE))
    title = f"~{YELLOW}TALENTS~{WHITE}{'POINTS ' + str(max(points, 0)):>13}"
    count = chr(48 + talents.PATHS * talents.TIERS)
    header = f"W{chr(64 + talents.PATHS)}{count}-{talents.ART_VERSION.get(name.lower(), '-')}"
    while True:
        reply = pack(header, [title] + grid_rows(cells) + [""])
        text = [key for key in cells if key[0] >= 8]
        if len(reply) <= 255 or not text:
            return reply
        del cells[max(text)]  # trim the description from the bottom (the cartridge reads 255 bytes)


def chapter_screen(db, player: int, page: int, selected: int) -> str | None:
    """Screen 9, after choosing a hero: the chapters they have reached, newest
    first. Page 1 plays the selected one. The ``*`` target tells the cartridge
    to send page 1 on ENTER and go straight into the world (and to skip the
    screen when there is only one chapter)."""
    row = db.execute("SELECT character_id, level, name FROM characters WHERE player_id = %s AND active",
                     (player,)).fetchone()
    if row is None:
        return None
    character_id, level, name = row
    newest = chapters.latest(level)
    shown = list(range(newest, max(newest - 9, 0), -1))  # newest first, at most nine
    selected = min(selected, len(shown) - 1)
    if page == 1:
        chapters.choose(db, character_id, shown[selected])
        return "OK"
    rows = [f"~{YELLOW}CHOOSE A CHAPTER", ""]
    for i, chapter in enumerate(shown):
        color = YELLOW if i == selected else WHITE
        rows.append(stat_row(f"{'>' if i == selected else ' '}CHAPTER {chapter}",
                             f"LV {chapters.effective_level(level, chapter)}", color).replace(f"~{WHITE}", f"~{color}", 1))
    rows += ["", f"~{WHITE}{clean(name)}"]
    rows = rows[:11]
    return pack(f"W1{len(shown)}*-", rows + [""] * (11 - len(rows)) + [""])


PARTY_INK = (1, 2, 7)  # blue, red, white by party position


def room_heroes(db, player: int) -> list[tuple[int, str]]:
    """(character id, name) of the other heroes in the caller's room, by name."""
    return db.execute("""SELECT c.character_id, c.name FROM room_presence r
                         JOIN player_positions p ON p.player_id = r.player_id
                         JOIN characters c ON c.player_id = r.player_id AND c.active
                         WHERE r.player_id <> %s AND r.last_seen > %s AND p.area_id =
                               (SELECT area_id FROM player_positions WHERE player_id = %s)
                           AND c.chapter = (SELECT chapter FROM characters WHERE player_id = %s AND active)
                         ORDER BY c.name LIMIT 8""", (player, time.time() - 10, player, player)).fetchall()


def online_pings(db) -> dict[int, str]:
    """character id -> the online hero's last round trip in ms (party screen)."""
    rows = db.execute("""SELECT c.character_id, r.ping_frames FROM room_presence r
                         JOIN characters c ON c.player_id = r.player_id AND c.active
                         WHERE r.last_seen > %s""", (time.time() - 10,)).fetchall()
    return {cid: social.ping_text(frames) for cid, frames in rows}


def party_screen(db, player: int, screen: int, page: int, selected: int) -> str | None:
    """Screen 6, two tabs (Left/Right): page 0 YOUR PARTY (members with ping,
    REMOVE NAME for the leader, LEAVE PARTY), page 1 INVITE (the other heroes
    in the room who aren't in your party, with ping). Screen 7 invites the
    picked hero; screen 14 removes the picked member or leaves."""
    row = active_hero(db, player)
    if row is None:
        return None
    character_id = row[0]
    members = social.party_of(db, character_id)
    member_ids = {cid for _, cid in members}
    heroes = [(cid, name) for cid, name in room_heroes(db, player) if cid not in member_ids]
    others = [cid for _, cid in members if cid != character_id]
    leader = bool(members) and members[0][1] == character_id
    if screen == 7:
        if page < len(heroes):
            status = social.invite(db, character_id, heroes[page][0])
            lines = [(status, WHITE), ("", WHITE), (heroes[page][1], WHITE)]
        else:
            lines = [("NOBODY TO INVITE", WHITE)]
        return detail_page("INVITE", lines, "")
    names = dict(db.execute("SELECT character_id, name FROM characters WHERE character_id = ANY(%s)",
                            ([c for _, c in members],)).fetchall()) if members else {}
    removable = others if leader else []
    if screen == 14:
        if page < len(removable):
            social.leave(db, removable[page])
            lines = [("REMOVED", WHITE), ("", WHITE), (names[removable[page]], WHITE)]
        elif members:
            social.leave(db, character_id)
            lines = [("YOU LEFT THE PARTY", WHITE)]
        else:
            lines = [("NOT IN A PARTY", WHITE)]
        return detail_page("YOUR PARTY", lines, "")
    page %= 2
    pings = online_pings(db)
    rows = [f"~{YELLOW}{'YOUR PARTY' if page == 0 else 'INVITE':<16}PING", ""]
    if page == 0:
        for position, member in members:
            rows.append(f"~{PARTY_INK[position]}{clean(names[member])[:15]:<15} {pings.get(member, '--'):>4}")
        if not members:
            rows.append(f"~{WHITE}NOT IN A PARTY")
        rows.append("")
        choices = [f"REMOVE {clean(names[cid])}"[:19] for cid in removable]
        if members:
            choices.append("LEAVE PARTY")
        target = chr(48 + 14)
    else:
        choices = [f"{clean(name)[:14]:<14} {pings.get(cid, '--'):>4}"[:19] for cid, name in heroes]
        if not choices:
            rows.append(f"~{WHITE}NOBODY ELSE IS HERE")
        target = "7"
    selected = min(selected, max(len(choices) - 1, 0))
    for i, choice in enumerate(choices):
        rows.append(f"~{YELLOW}>{choice}" if i == selected else f"~{WHITE} {choice}")
    rows = rows[:10] + [""] * (10 - len(rows[:10]))
    me = pings.get(character_id, "--")
    rows.append(f"~{GREEN}YOU {me}MS SRV {social.server_ms()}MS"[:22])
    return pack(f"W2{min(len(choices), 9)}{target if choices else '-'}-", rows + [""])
